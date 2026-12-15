from collections import defaultdict
from datetime import date, datetime, timedelta
from decimal import Decimal

from django.db.models import Count, F, Q, Sum
from django.db.models.functions import Coalesce, TruncMonth
from django.utils import timezone

from agencyapp.models import (
    TblCommissionrecieve,
    TblEnquiryheader,
    TblGeneratedebitnote,
    TblMasterOrder,
    TblOrderDetails,
    TblQuotationheader,
    TblShipmentDetails,
    TblShipmentHeader,
)
from configapp.models import TblCurrencyMaster, TblProductCategory
from work_managementapp.models import Task


class ExecutiveDashboardSelector:
    """
    Dynamic SQL/ORM Aggregation Selector for Agency Executive Dashboards.
    All metrics, trends, and currency conversions are computed live from
    agencyapp, configapp, and work_managementapp models.
    """

    DEFAULT_CURRENCY = "EUR"
    CURRENCY_SYMBOLS = {
        "EUR": "€",
        "EURO": "€",
        "USD": "$",
        "INR": "₹",
        "GBP": "£",
        "AED": "AED ",
        "JPY": "¥",
        "CHF": "CHF ",
    }
    COUNTRY_CODE_MAP = {
        "USA": "US",
        "UNITED STATES": "US",
        "US": "US",
        "INDIA": "IN",
        "IN": "IN",
        "UAE": "AE",
        "UNITED ARAB EMIRATES": "AE",
        "AE": "AE",
        "GERMANY": "DE",
        "DEUTSCHLAND": "DE",
        "DE": "DE",
        "UK": "GB",
        "UNITED KINGDOM": "GB",
        "GB": "GB",
        "AUSTRALIA": "AU",
        "AU": "AU",
        "FRANCE": "FR",
        "FR": "FR",
        "ITALY": "IT",
        "IT": "IT",
        "CHINA": "CN",
        "CN": "CN",
        "SINGAPORE": "SG",
        "SG": "SG",
    }

    @staticmethod
    def _clean_param(val):
        if val is None:
            return None
        s = str(val).strip()
        if not s or s.lower() in ("null", "none", "undefined", "all"):
            return None
        return s

    @staticmethod
    def _parse_int(val):
        cleaned = ExecutiveDashboardSelector._clean_param(val)
        if not cleaned:
            return None
        try:
            return int(cleaned)
        except (TypeError, ValueError):
            return None

    @staticmethod
    def _parse_date(val):
        cleaned = ExecutiveDashboardSelector._clean_param(val)
        if not cleaned:
            return None
        for fmt in ("%Y-%m-%d", "%d-%m-%Y", "%Y/%m/%d"):
            try:
                return datetime.strptime(cleaned[:10], fmt).date()
            except ValueError:
                continue
        return None

    @classmethod
    def parse_filters(cls, request_data):
        return {
            "biz_type": "agency",
            "start_date": cls._parse_date(request_data.get("start_date")),
            "end_date": cls._parse_date(request_data.get("end_date")),
            "currency": cls._clean_param(request_data.get("currency")) or cls.DEFAULT_CURRENCY,
            "customer_id": cls._parse_int(request_data.get("customer_id")),
            "supplier_id": cls._parse_int(request_data.get("supplier_id")),
            "salesman_id": cls._parse_int(request_data.get("salesman_id")),
            "category_id": cls._parse_int(request_data.get("category_id")),
            "country_code": cls._clean_param(request_data.get("country_code")),
        }

    # ------------------------------------------------------------------ #
    # Currency helpers
    # ------------------------------------------------------------------ #
    @classmethod
    def _get_currency_context(cls, target_currency_input):
        rates = {}
        codes = {}
        symbols = dict(cls.CURRENCY_SYMBOLS)

        try:
            qs = TblCurrencyMaster.objects.filter(Q(deleted=False) | Q(deleted__isnull=True))
            for c in qs:
                code = (c.currency_code or "").strip().upper()
                rate = float(c.conversion_factor) if c.conversion_factor is not None else 1.0
                if rate <= 0:
                    rate = 1.0
                rates[c.id] = rate
                rates[str(c.id)] = rate
                if code:
                    rates[code] = rate
                    codes[c.id] = code
                    codes[str(c.id)] = code
                    if code == "EURO":
                        codes[c.id] = "EUR"
                        codes[str(c.id)] = "EUR"
                        rates["EUR"] = rate
                    elif code == "EUR":
                        rates["EURO"] = rate
        except Exception:
            pass

        raw = str(target_currency_input or cls.DEFAULT_CURRENCY).strip().upper()
        if raw in codes:
            target_code = codes[raw]
        elif raw == "EURO":
            target_code = "EUR"
        else:
            target_code = raw

        target_rate = rates.get(target_code) or rates.get("EURO" if target_code == "EUR" else target_code) or 1.0
        target_symbol = symbols.get(target_code, f"{target_code} ")

        return {
            "target_code": target_code,
            "target_rate": target_rate,
            "target_symbol": target_symbol,
            "rates": rates,
            "codes": codes,
            "symbols": symbols,
        }

    @classmethod
    def _resolve_code(cls, src_currency, ctx):
        if src_currency is None:
            return ctx["target_code"]
        key_str = str(src_currency).strip().upper()
        if key_str in ctx["codes"]:
            return ctx["codes"][key_str]
        if key_str == "EURO":
            return "EUR"
        if key_str in ctx["rates"] and not key_str.isdigit():
            return key_str
        return ctx["target_code"]

    @classmethod
    def _convert_amount(cls, amount, src_currency, ctx):
        val = float(amount or 0.0)
        if val == 0.0:
            return 0.0
        if src_currency is None:
            return val
        key_str = str(src_currency).strip().upper()
        src_rate = ctx["rates"].get(src_currency) or ctx["rates"].get(key_str)
        target_rate = ctx["target_rate"] or 1.0
        if not src_rate or src_rate == target_rate:
            return val
        return (val * src_rate) / target_rate

    @staticmethod
    def _format_compact(amount, symbol):
        val = float(amount or 0.0)
        abs_val = abs(val)
        sign = "-" if val < 0 else ""
        if abs_val >= 1_000_000:
            return f"{sign}{symbol}{abs_val / 1_000_000:.2f}M"
        if abs_val >= 1_000:
            return f"{sign}{symbol}{abs_val / 1_000:.1f}K"
        return f"{sign}{symbol}{abs_val:,.2f}"

    @staticmethod
    def _new_currency_buckets():
        return defaultdict(lambda: {"native": 0.0, "converted": 0.0, "count": 0})

    @staticmethod
    def _accumulate_currency(bucket_map, curr_code, native_val, converted_val):
        entry = bucket_map[curr_code]
        entry["native"] += float(native_val or 0.0)
        entry["converted"] += float(converted_val or 0.0)
        entry["count"] += 1

    @classmethod
    def _build_currency_breakdown(cls, bucket_map, total_converted, ctx):
        sym_default = ctx["target_symbol"]
        breakdown = []
        for curr_code, stats in sorted(bucket_map.items(), key=lambda x: x[1]["converted"], reverse=True):
            native_val = stats["native"]
            conv_val = stats["converted"]
            curr_sym = ctx["symbols"].get(curr_code, f"{curr_code} " if curr_code != ctx["target_code"] else sym_default)
            pct = round((conv_val / total_converted) * 100, 1) if total_converted > 0 else 0.0
            breakdown.append({
                "currency": curr_code,
                "currency_symbol": curr_sym.strip() or curr_code,
                "native_raw": round(native_val, 2),
                "native_formatted": cls._format_compact(native_val, curr_sym),
                "converted_raw": round(conv_val, 2),
                "converted_formatted": cls._format_compact(conv_val, sym_default),
                "count": stats["count"],
                "share_pct": pct,
            })
        return breakdown

    @classmethod
    def _country_code(cls, country_name):
        if not country_name:
            return "OTHER"
        cleaned = str(country_name).strip()
        upper = cleaned.upper()
        if upper in cls.COUNTRY_CODE_MAP:
            return cls.COUNTRY_CODE_MAP[upper]
        return upper[:2] if len(upper) >= 2 else "OTHER"

    # ------------------------------------------------------------------ #
    # Filter & shipment currency lookup helpers
    # ------------------------------------------------------------------ #
    @staticmethod
    def _deleted_q():
        return Q(deleted=False) | Q(deleted__isnull=True)

    @classmethod
    def _apply_date_range(cls, qs, field_name, start_date, end_date):
        if start_date:
            qs = qs.filter(**{f"{field_name}__date__gte" if "date" in field_name and field_name != "so_order_date" else f"{field_name}__gte": start_date})
        if end_date:
            qs = qs.filter(**{f"{field_name}__date__lte" if "date" in field_name and field_name != "so_order_date" else f"{field_name}__lte": end_date})
        return qs

    @classmethod
    def _build_shipment_currency_map(cls, shipment_ids):
        """
        Resolves shipment_id -> source currency id/code via linked schedules' orders
        or linked debit notes.
        """
        if not shipment_ids:
            return {}
        shp_curr = {}
        try:
            for dn in TblGeneratedebitnote.objects.filter(
                cls._deleted_q(), dn_shipment_id_id__in=shipment_ids
            ).values("dn_shipment_id_id", "dn_currency"):
                if dn["dn_currency"] is not None:
                    shp_curr[dn["dn_shipment_id_id"]] = dn["dn_currency"]
        except Exception:
            pass

        missing = [sid for sid in shipment_ids if sid not in shp_curr]
        if missing:
            try:
                for row in (
                    TblShipmentHeader.objects.filter(id__in=missing)
                    .values("id", "s_schedules__sh_order_id__so_cus_currency")
                ):
                    if row["s_schedules__sh_order_id__so_cus_currency"] is not None:
                        shp_curr.setdefault(row["id"], row["s_schedules__sh_order_id__so_cus_currency"])
            except Exception:
                pass
        return shp_curr

    @classmethod
    def _filtered_commissions(cls, filters, start_date=None, end_date=None):
        qs = TblCommissionrecieve.objects.filter(cls._deleted_q()).select_related(
            "cr_shipment_id",
            "cr_shipment_id__s_cust_sup",
            "cr_shipment_id__s_supplier_id",
            "cr_shipment_id__s_sales_person",
        )
        sd = start_date if start_date is not None else filters.get("start_date")
        ed = end_date if end_date is not None else filters.get("end_date")
        if sd:
            qs = qs.filter(cr_date__date__gte=sd)
        if ed:
            qs = qs.filter(cr_date__date__lte=ed)
        if filters.get("customer_id"):
            qs = qs.filter(cr_shipment_id__s_cust_sup_id=filters["customer_id"])
        if filters.get("supplier_id"):
            qs = qs.filter(cr_shipment_id__s_supplier_id_id=filters["supplier_id"])
        if filters.get("salesman_id"):
            qs = qs.filter(cr_shipment_id__s_sales_person_id=filters["salesman_id"])
        if filters.get("country_code"):
            qs = qs.filter(cr_shipment_id__s_cust_sup__com_country__iexact=filters["country_code"])
        return qs

    @classmethod
    def _filtered_shipments(cls, filters, start_date=None, end_date=None):
        qs = TblShipmentHeader.objects.filter(cls._deleted_q(), s_type=1).select_related(
            "s_cust_sup", "s_supplier_id", "s_sales_person"
        )
        sd = start_date if start_date is not None else filters.get("start_date")
        ed = end_date if end_date is not None else filters.get("end_date")
        if sd:
            qs = qs.filter(Q(s_inv_date__date__gte=sd) | Q(s_inv_date__isnull=True, created_date__date__gte=sd))
        if ed:
            qs = qs.filter(Q(s_inv_date__date__lte=ed) | Q(s_inv_date__isnull=True, created_date__date__lte=ed))
        if filters.get("customer_id"):
            qs = qs.filter(s_cust_sup_id=filters["customer_id"])
        if filters.get("supplier_id"):
            qs = qs.filter(s_supplier_id_id=filters["supplier_id"])
        if filters.get("salesman_id"):
            qs = qs.filter(s_sales_person_id=filters["salesman_id"])
        if filters.get("country_code"):
            qs = qs.filter(s_cust_sup__com_country__iexact=filters["country_code"])
        return qs

    @classmethod
    def _prior_period_dates(cls, filters):
        today = timezone.now().date()
        end_d = filters.get("end_date") or today
        start_d = filters.get("start_date") or (end_d - timedelta(days=365))
        span = max((end_d - start_d).days, 1)
        prev_end = start_d - timedelta(days=1)
        prev_start = prev_end - timedelta(days=span)
        return prev_start, prev_end

    # ------------------------------------------------------------------ #
    # 1. Summary Cards
    # ------------------------------------------------------------------ #
    @classmethod
    def get_summary_cards(cls, filters):
        ctx = cls._get_currency_context(filters.get("currency"))
        sym = ctx["target_symbol"]
        code = ctx["target_code"]

        comm_rows = list(cls._filtered_commissions(filters))
        shp_ids = [c.cr_shipment_id_id for c in comm_rows if c.cr_shipment_id_id]
        shp_curr_map = cls._build_shipment_currency_map(shp_ids)

        total_rev = 0.0
        monthly_rev = defaultdict(float)
        rev_by_curr = cls._new_currency_buckets()
        salesman_totals = defaultdict(lambda: {"name": "", "val": 0.0})
        salesman_curr_buckets = defaultdict(cls._new_currency_buckets)
        customer_totals = defaultdict(lambda: {"name": "", "val": 0.0})
        customer_curr_buckets = defaultdict(cls._new_currency_buckets)

        for c in comm_rows:
            src_curr = shp_curr_map.get(c.cr_shipment_id_id)
            src_code = cls._resolve_code(src_curr, ctx)
            native_amt = float(c.cr_commission_recieved or 0.0)
            amt = cls._convert_amount(native_amt, src_curr, ctx)
            total_rev += amt
            cls._accumulate_currency(rev_by_curr, src_code, native_amt, amt)
            if c.cr_date:
                monthly_rev[c.cr_date.strftime("%Y-%m")] += amt
            shp = c.cr_shipment_id
            if shp:
                if shp.s_sales_person:
                    sp = shp.s_sales_person
                    sp_name = getattr(sp, "display_name", None) or f"{sp.first_name} {sp.last_name}".strip() or sp.username
                    salesman_totals[sp.id]["name"] = sp_name
                    salesman_totals[sp.id]["val"] += amt
                    cls._accumulate_currency(salesman_curr_buckets[sp.id], src_code, native_amt, amt)
                if shp.s_cust_sup:
                    cust = shp.s_cust_sup
                    customer_totals[cust.id]["name"] = cust.com_displayname or cust.com_name or f"Customer #{cust.id}"
                    customer_totals[cust.id]["val"] += amt
                    cls._accumulate_currency(customer_curr_buckets[cust.id], src_code, native_amt, amt)

        # Prior period comparison for revenue
        prev_start, prev_end = cls._prior_period_dates(filters)
        prev_comm = list(cls._filtered_commissions(filters, start_date=prev_start, end_date=prev_end))
        prev_shp_curr = cls._build_shipment_currency_map([c.cr_shipment_id_id for c in prev_comm if c.cr_shipment_id_id])
        prev_rev = sum(cls._convert_amount(c.cr_commission_recieved, prev_shp_curr.get(c.cr_shipment_id_id), ctx) for c in prev_comm)
        rev_change_pct = round(((total_rev - prev_rev) / prev_rev) * 100, 1) if prev_rev > 0 else 0.0

        # Pending Debit Notes
        dn_qs = TblGeneratedebitnote.objects.filter(cls._deleted_q()).filter(
            Q(dn_shipment_id__s_commission_recieved_status=False) | Q(dn_shipment_id__s_commission_recieved_status__isnull=True)
        )
        if filters.get("start_date"):
            dn_qs = dn_qs.filter(created_date__date__gte=filters["start_date"])
        if filters.get("end_date"):
            dn_qs = dn_qs.filter(created_date__date__lte=filters["end_date"])
        if filters.get("customer_id"):
            dn_qs = dn_qs.filter(dn_shipment_id__s_cust_sup_id=filters["customer_id"])
        if filters.get("supplier_id"):
            dn_qs = dn_qs.filter(dn_shipment_id__s_supplier_id_id=filters["supplier_id"])
        if filters.get("salesman_id"):
            dn_qs = dn_qs.filter(dn_shipment_id__s_sales_person_id=filters["salesman_id"])

        dn_rows = list(dn_qs.values("dn_shipment_amount", "dn_currency", "created_date"))
        pending_dn_count = len(dn_rows)
        pending_dn_amount = 0.0
        dn_monthly = defaultdict(float)
        dn_by_curr = cls._new_currency_buckets()
        for row in dn_rows:
            native_dn = float(row["dn_shipment_amount"] or 0.0)
            src_code = cls._resolve_code(row["dn_currency"], ctx)
            conv = cls._convert_amount(native_dn, row["dn_currency"], ctx)
            pending_dn_amount += conv
            cls._accumulate_currency(dn_by_curr, src_code, native_dn, conv)
            if row["created_date"]:
                dn_monthly[row["created_date"].strftime("%Y-%m")] += conv

        # Shipments & Pending Invoices
        shipments_qs = cls._filtered_shipments(filters)
        total_shipments_cnt = shipments_qs.count()
        prev_shipments_cnt = cls._filtered_shipments(filters, start_date=prev_start, end_date=prev_end).count()
        shipments_change_pct = round(((total_shipments_cnt - prev_shipments_cnt) / prev_shipments_cnt) * 100, 1) if prev_shipments_cnt > 0 else 0.0

        pending_inv_qs = shipments_qs.filter(
            Q(s_commission_recieved_status=False) | Q(s_commission_recieved_status__isnull=True)
        )
        pending_inv_rows = list(pending_inv_qs.values("id", "s_inv_amt", "s_bal_amt", "s_inv_date", "created_date"))
        pending_inv_shp_curr = cls._build_shipment_currency_map([r["id"] for r in pending_inv_rows])
        pending_shipments_cnt = len(pending_inv_rows)
        pending_inv_val = 0.0
        pending_inv_monthly = defaultdict(float)
        inv_by_curr = cls._new_currency_buckets()
        for r in pending_inv_rows:
            raw_amt = r["s_bal_amt"] if r["s_bal_amt"] is not None else (r["s_inv_amt"] or 0)
            src_curr = pending_inv_shp_curr.get(r["id"])
            src_code = cls._resolve_code(src_curr, ctx)
            conv = cls._convert_amount(raw_amt, src_curr, ctx)
            pending_inv_val += conv
            cls._accumulate_currency(inv_by_curr, src_code, raw_amt, conv)
            dt = r["s_inv_date"] or r["created_date"]
            if dt:
                pending_inv_monthly[dt.strftime("%Y-%m")] += conv

        # Sparklines from sorted monthly buckets (last 6 points)
        rev_sparkline = [round(v, 2) for _, v in sorted(monthly_rev.items())[-6:]] or [0.0]
        dn_sparkline = [round(v, 2) for _, v in sorted(dn_monthly.items())[-6:]] or [0.0]
        inv_sparkline = [round(v, 2) for _, v in sorted(pending_inv_monthly.items())[-6:]] or [0.0]

        ship_monthly = (
            shipments_qs.exclude(s_inv_date__isnull=True)
            .annotate(m=TruncMonth("s_inv_date"))
            .values("m")
            .annotate(cnt=Count("id"))
            .order_by("m")
        )
        shipment_sparkline = [r["cnt"] for r in ship_monthly][-6:] or [total_shipments_cnt]

        # Top customer & top salesman from live DB
        top_cust_item = max(customer_totals.items(), key=lambda x: x[1]["val"], default=None)
        top_sales_item = max(salesman_totals.items(), key=lambda x: x[1]["val"], default=None)

        top_cust_id = f"CUST-{top_cust_item[0]}" if top_cust_item else None
        top_cust_name = top_cust_item[1]["name"] if top_cust_item else "No Customer Data"
        top_cust_val = top_cust_item[1]["val"] if top_cust_item else 0.0

        top_sales_id = f"EMP-{top_sales_item[0]}" if top_sales_item else None
        top_sales_name = top_sales_item[1]["name"] if top_sales_item else "No Salesman Data"
        top_sales_val = top_sales_item[1]["val"] if top_sales_item else 0.0

        rev_currency_breakdown = cls._build_currency_breakdown(rev_by_curr, total_rev, ctx)
        dn_currency_breakdown = cls._build_currency_breakdown(dn_by_curr, pending_dn_amount, ctx)
        inv_currency_breakdown = cls._build_currency_breakdown(inv_by_curr, pending_inv_val, ctx)
        top_cust_breakdown = (
            cls._build_currency_breakdown(customer_curr_buckets[top_cust_item[0]], top_cust_val, ctx)
            if top_cust_item else []
        )
        top_sales_breakdown = (
            cls._build_currency_breakdown(salesman_curr_buckets[top_sales_item[0]], top_sales_val, ctx)
            if top_sales_item else []
        )

        return {
            "business_type": "agency",
            "currency": code,
            "currency_symbol": sym.strip() or code,
            "currency_breakdown": rev_currency_breakdown,
            "total_revenue": {
                "label": "Agency Commission Revenue",
                "formatted_value": cls._format_compact(total_rev, sym),
                "raw_value": round(total_rev, 2),
                "currency": code,
                "change_vs_ly_pct": rev_change_pct,
                "compare_label": "vs Prior Period",
                "trend_sparkline": rev_sparkline,
                "currency_breakdown": rev_currency_breakdown,
            },
            "pending_debit_notes": {
                "formatted_value": cls._format_compact(pending_dn_amount, sym),
                "raw_value": round(pending_dn_amount, 2),
                "pending_count": pending_dn_count,
                "currency": code,
                "badge_text": f"{pending_dn_count} Pending",
                "trend_sparkline": dn_sparkline,
                "currency_breakdown": dn_currency_breakdown,
            },
            "pending_invoices": {
                "formatted_value": cls._format_compact(pending_inv_val, sym),
                "raw_value": round(pending_inv_val, 2),
                "shipment_count": pending_shipments_cnt,
                "currency": code,
                "badge_text": f"{pending_shipments_cnt} Agency Shipments",
                "trend_sparkline": inv_sparkline,
                "currency_breakdown": inv_currency_breakdown,
            },
            "total_shipments": {
                "formatted_value": f"{total_shipments_cnt:,}",
                "raw_value": total_shipments_cnt,
                "change_vs_ly_pct": shipments_change_pct,
                "compare_label": "vs Prior Period",
                "trend_sparkline": shipment_sparkline,
            },
            "top_customer": {
                "customer_id": top_cust_id,
                "customer_name": top_cust_name,
                "formatted_value": cls._format_compact(top_cust_val, sym),
                "raw_value": round(top_cust_val, 2),
                "currency": code,
                "trend_sparkline": rev_sparkline[-3:],
                "currency_breakdown": top_cust_breakdown,
            },
            "top_salesman": {
                "salesman_id": top_sales_id,
                "salesman_name": top_sales_name,
                "formatted_value": cls._format_compact(top_sales_val, sym),
                "raw_value": round(top_sales_val, 2),
                "currency": code,
                "trend_sparkline": rev_sparkline[-3:],
                "currency_breakdown": top_sales_breakdown,
            },
        }

    # ------------------------------------------------------------------ #
    # 2. Revenue Trend & Breakdown by Currency
    # ------------------------------------------------------------------ #
    @classmethod
    def get_revenue_trend(cls, filters):
        ctx = cls._get_currency_context(filters.get("currency"))
        sym = ctx["target_symbol"]
        target_code = ctx["target_code"]

        comm_rows = list(cls._filtered_commissions(filters))
        shp_curr_map = cls._build_shipment_currency_map([c.cr_shipment_id_id for c in comm_rows if c.cr_shipment_id_id])

        months = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
        monthly_by_curr = defaultdict(lambda: [0.0] * 12)
        monthly_native_by_curr = defaultdict(lambda: [0.0] * 12)
        rev_by_curr = cls._new_currency_buckets()
        total_converted = 0.0

        for c in comm_rows:
            src_curr = shp_curr_map.get(c.cr_shipment_id_id)
            src_code = cls._resolve_code(src_curr, ctx)
            native_amt = float(c.cr_commission_recieved or 0.0)
            conv_amt = cls._convert_amount(native_amt, src_curr, ctx)
            cls._accumulate_currency(rev_by_curr, src_code, native_amt, conv_amt)
            total_converted += conv_amt
            if c.cr_date:
                m_idx = c.cr_date.month - 1
                monthly_by_curr[src_code][m_idx] += conv_amt
                monthly_native_by_curr[src_code][m_idx] += native_amt

        currencies_series = [
            {
                "currency": curr_code,
                "currency_symbol": ctx["symbols"].get(curr_code, f"{curr_code} ").strip() or curr_code,
                "data": [round(v, 2) for v in vals],
                "native_data": [round(v, 2) for v in monthly_native_by_curr[curr_code]],
            }
            for curr_code, vals in sorted(monthly_by_curr.items())
        ]

        full_breakdown = cls._build_currency_breakdown(rev_by_curr, total_converted, ctx)
        breakdown = [
            {
                **item,
                "percentage": item["share_pct"],
                "formatted_value": item["converted_formatted"],
                "raw_value": item["converted_raw"],
            }
            for item in full_breakdown
        ]

        return {
            "business_type": "agency",
            "currency": target_code,
            "currency_symbol": sym.strip() or target_code,
            "currency_breakdown": full_breakdown,
            "revenue_trend_monthly": {
                "months": months,
                "currencies": currencies_series,
            },
            "revenue_by_currency": {
                "total_converted_formatted": cls._format_compact(total_converted, sym),
                "total_converted_raw": round(total_converted, 2),
                "currency": target_code,
                "breakdown": breakdown,
            },
        }

    # ------------------------------------------------------------------ #
    # 3. Department / Category Performance
    # ------------------------------------------------------------------ #
    @classmethod
    def get_department_performance(cls, filters):
        ctx = cls._get_currency_context(filters.get("currency"))
        sym = ctx["target_symbol"]
        code = ctx["target_code"]

        cat_qs = TblProductCategory.objects.filter(cls._deleted_q())
        if filters.get("category_id"):
            cat_qs = cat_qs.filter(id=filters["category_id"])
        cats = list(cat_qs.values("id", "cat_name")[:5])

        categories = []
        actual = []
        target = []
        overall_curr_bucket = cls._new_currency_buckets()
        overall_converted = 0.0
        category_currency_breakdown = []

        if cats:
            active_shp_ids = list(cls._filtered_shipments(filters).values_list("id", flat=True))
            shp_curr_map = cls._build_shipment_currency_map(active_shp_ids)
            for c in cats:
                cat_name = c["cat_name"] or f"Category #{c['id']}"
                categories.append(cat_name)
                ordered_qty = float(
                    TblOrderDetails.objects.filter(
                        category_id_id=c["id"],
                        agen_trad_po_id__deleted=False,
                    ).aggregate(tot=Coalesce(Sum("quantity"), Decimal("0.00")))["tot"]
                )
                sd_rows = list(
                    TblShipmentDetails.objects.filter(
                        sd_type=1,
                        sd_pid__in=active_shp_ids,
                        sd_order_detail_id__category_id_id=c["id"],
                    ).values("sd_pid", "sd_quantity", "sd_order_detail_id__price")
                )
                shipped_qty = sum(float(r["sd_quantity"] or 0.0) for r in sd_rows)
                cat_bucket = cls._new_currency_buckets()
                cat_converted = 0.0
                for r in sd_rows:
                    src_curr = shp_curr_map.get(r["sd_pid"])
                    src_code = cls._resolve_code(src_curr, ctx)
                    native_amt = float(r["sd_quantity"] or 0.0) * float(r["sd_order_detail_id__price"] or 0.0)
                    conv_amt = cls._convert_amount(native_amt, src_curr, ctx)
                    cat_converted += conv_amt
                    overall_converted += conv_amt
                    cls._accumulate_currency(cat_bucket, src_code, native_amt, conv_amt)
                    cls._accumulate_currency(overall_curr_bucket, src_code, native_amt, conv_amt)

                pct = round(min(100.0, (shipped_qty / ordered_qty) * 100), 1) if ordered_qty > 0 else 0.0
                actual.append(pct)
                target.append(100.0)
                category_currency_breakdown.append({
                    "category_id": c["id"],
                    "category": cat_name,
                    "shipped_value_raw": round(cat_converted, 2),
                    "shipped_value_formatted": cls._format_compact(cat_converted, sym),
                    "currency_breakdown": cls._build_currency_breakdown(cat_bucket, cat_converted, ctx),
                })
        else:
            total_tasks = Task.objects.count()
            completed_tasks = Task.objects.filter(status="COMPLETED").count()
            task_rate = round((completed_tasks / total_tasks) * 100, 1) if total_tasks > 0 else 0.0

            total_orders = TblMasterOrder.objects.filter(cls._deleted_q()).count()
            comm_cnt = TblCommissionrecieve.objects.filter(cls._deleted_q()).count()
            order_rate = round(min(100.0, (comm_cnt / total_orders) * 100), 1) if total_orders > 0 else 0.0

            categories = ["Agency Orders", "Task Execution"]
            actual = [order_rate, task_rate]
            target = [100.0, 100.0]

        return {
            "business_type": "agency",
            "currency": code,
            "currency_symbol": sym.strip() or code,
            "categories": categories,
            "series": [
                {"name": "Target", "data": target},
                {"name": "Actual", "data": actual},
            ],
            "currency_breakdown": cls._build_currency_breakdown(overall_curr_bucket, overall_converted, ctx),
            "category_currency_breakdown": category_currency_breakdown,
        }

    # ------------------------------------------------------------------ #
    # 4. Top Performers (Salesmen & Customers)
    # ------------------------------------------------------------------ #
    @classmethod
    def get_top_performers(cls, filters):
        ctx = cls._get_currency_context(filters.get("currency"))
        sym = ctx["target_symbol"]
        code = ctx["target_code"]

        comm_rows = list(cls._filtered_commissions(filters))
        shp_curr_map = cls._build_shipment_currency_map([c.cr_shipment_id_id for c in comm_rows if c.cr_shipment_id_id])

        salesman_map = defaultdict(lambda: {"name": "", "val": 0.0})
        salesman_curr_buckets = defaultdict(cls._new_currency_buckets)
        customer_map = defaultdict(lambda: {"name": "", "val": 0.0})
        customer_curr_buckets = defaultdict(cls._new_currency_buckets)
        overall_curr_bucket = cls._new_currency_buckets()
        total_rev = 0.0

        for c in comm_rows:
            src_curr = shp_curr_map.get(c.cr_shipment_id_id)
            src_code = cls._resolve_code(src_curr, ctx)
            native_amt = float(c.cr_commission_recieved or 0.0)
            amt = cls._convert_amount(native_amt, src_curr, ctx)
            total_rev += amt
            cls._accumulate_currency(overall_curr_bucket, src_code, native_amt, amt)
            shp = c.cr_shipment_id
            if shp:
                if shp.s_sales_person:
                    sp = shp.s_sales_person
                    sp_name = getattr(sp, "display_name", None) or f"{sp.first_name} {sp.last_name}".strip() or sp.username
                    salesman_map[sp.id]["name"] = sp_name
                    salesman_map[sp.id]["val"] += amt
                    cls._accumulate_currency(salesman_curr_buckets[sp.id], src_code, native_amt, amt)
                if shp.s_cust_sup:
                    cust = shp.s_cust_sup
                    customer_map[cust.id]["name"] = cust.com_displayname or cust.com_name or f"Customer #{cust.id}"
                    customer_map[cust.id]["val"] += amt
                    cls._accumulate_currency(customer_curr_buckets[cust.id], src_code, native_amt, amt)

        top_salesmen = []
        for sp_id, info in sorted(salesman_map.items(), key=lambda x: x[1]["val"], reverse=True)[:5]:
            val = info["val"]
            top_salesmen.append({
                "salesman_id": f"EMP-{sp_id}",
                "salesman_name": info["name"],
                "revenue_formatted": cls._format_compact(val, sym),
                "revenue_raw": round(val, 2),
                "currency": code,
                "share_pct": round((val / total_rev) * 100, 1) if total_rev > 0 else 0.0,
                "currency_breakdown": cls._build_currency_breakdown(salesman_curr_buckets[sp_id], val, ctx),
            })

        top_customers = []
        for cust_id, info in sorted(customer_map.items(), key=lambda x: x[1]["val"], reverse=True)[:5]:
            val = info["val"]
            top_customers.append({
                "customer_id": f"CUST-{cust_id}",
                "customer_name": info["name"],
                "revenue_formatted": cls._format_compact(val, sym),
                "revenue_raw": round(val, 2),
                "currency": code,
                "share_pct": round((val / total_rev) * 100, 1) if total_rev > 0 else 0.0,
                "currency_breakdown": cls._build_currency_breakdown(customer_curr_buckets[cust_id], val, ctx),
            })

        return {
            "business_type": "agency",
            "currency": code,
            "currency_symbol": sym.strip() or code,
            "currency_breakdown": cls._build_currency_breakdown(overall_curr_bucket, total_rev, ctx),
            "top_5_salesman": top_salesmen,
            "top_5_customers": top_customers,
        }

    # ------------------------------------------------------------------ #
    # 5. Product & Country Analytics
    # ------------------------------------------------------------------ #
    @classmethod
    def get_product_country_analytics(cls, filters):
        ctx = cls._get_currency_context(filters.get("currency"))
        sym = ctx["target_symbol"]
        code = ctx["target_code"]

        months = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]

        # Product monthly revenue trend from Agency Shipment Details + Order Details
        shipments_map = {s.id: s for s in cls._filtered_shipments(filters)}
        sd_qs = TblShipmentDetails.objects.filter(
            sd_type=1,
            sd_pid__in=list(shipments_map.keys()),
            sd_product_id__isnull=False,
        ).select_related("sd_product_id", "sd_order_detail_id", "sd_order_detail_id__agen_trad_po_id")

        if filters.get("category_id"):
            sd_qs = sd_qs.filter(sd_order_detail_id__category_id_id=filters["category_id"])

        prod_monthly = defaultdict(lambda: [0.0] * 12)
        prod_totals = defaultdict(float)

        for sd in sd_qs:
            p_name = sd.sd_product_id.p_name or sd.sd_product_id.p_code or f"Product #{sd.sd_product_id_id}"
            qty = float(sd.sd_quantity or 0.0)
            unit_price = float(sd.sd_order_detail_id.price or 0.0) if sd.sd_order_detail_id else 0.0
            src_curr = sd.sd_order_detail_id.agen_trad_po_id.so_cus_currency if (sd.sd_order_detail_id and sd.sd_order_detail_id.agen_trad_po_id) else None
            val = cls._convert_amount(qty * unit_price, src_curr, ctx)
            prod_totals[p_name] += val
            shp = shipments_map.get(int(sd.sd_pid)) if sd.sd_pid is not None else None
            dt = (shp.s_inv_date or shp.created_date) if shp else None
            if dt:
                prod_monthly[p_name][dt.month - 1] += val

        top_prod_names = [name for name, _ in sorted(prod_totals.items(), key=lambda x: x[1], reverse=True)[:5]]
        products = [
            {"product_name": name, "data": [round(v, 2) for v in prod_monthly[name]]}
            for name in top_prod_names
        ]

        # Country revenue from Agency Commission Receipts
        comm_rows = list(cls._filtered_commissions(filters))
        shp_curr_map = cls._build_shipment_currency_map([c.cr_shipment_id_id for c in comm_rows if c.cr_shipment_id_id])
        country_totals = defaultdict(float)

        for c in comm_rows:
            amt = cls._convert_amount(c.cr_commission_recieved, shp_curr_map.get(c.cr_shipment_id_id), ctx)
            country = "Others"
            if c.cr_shipment_id and c.cr_shipment_id.s_cust_sup and c.cr_shipment_id.s_cust_sup.com_country:
                country = c.cr_shipment_id.s_cust_sup.com_country.strip()
            country_totals[country] += amt

        revenue_by_country = [
            {
                "country": country,
                "country_code": cls._country_code(country),
                "revenue_formatted": cls._format_compact(val, sym),
                "revenue_raw": round(val, 2),
            }
            for country, val in sorted(country_totals.items(), key=lambda x: x[1], reverse=True)[:7]
        ]

        return {
            "business_type": "agency",
            "currency": code,
            "product_revenue_trend_monthly": {
                "months": months,
                "products": products,
            },
            "revenue_by_country": revenue_by_country,
        }

    # ------------------------------------------------------------------ #
    # 6. Quick Insights
    # ------------------------------------------------------------------ #
    @classmethod
    def get_quick_insights(cls, filters):
        ctx = cls._get_currency_context(filters.get("currency"))
        sym = ctx["target_symbol"]

        dn_qs = TblGeneratedebitnote.objects.filter(cls._deleted_q()).filter(
            Q(dn_shipment_id__s_commission_recieved_status=False) | Q(dn_shipment_id__s_commission_recieved_status__isnull=True)
        )
        pending_dn_count = dn_qs.count()

        comm_rows = list(cls._filtered_commissions(filters))
        shp_curr_map = cls._build_shipment_currency_map([c.cr_shipment_id_id for c in comm_rows if c.cr_shipment_id_id])
        comm_cnt = len(comm_rows)
        comm_rev = sum(cls._convert_amount(c.cr_commission_recieved, shp_curr_map.get(c.cr_shipment_id_id), ctx) for c in comm_rows)

        pending_shipments_cnt = cls._filtered_shipments(filters).filter(
            Q(s_commission_recieved_status=False) | Q(s_commission_recieved_status__isnull=True)
        ).count()

        return [
            {
                "id": 1,
                "type": "critical" if pending_dn_count > 0 else "info",
                "icon": "file-text",
                "text": f"{pending_dn_count} debit notes are pending across agency principal accounts.",
            },
            {
                "id": 2,
                "type": "positive" if comm_rev > 0 else "info",
                "icon": "trending-up",
                "text": (
                    f"Agency processed {comm_cnt} commission receipts worth {cls._format_compact(comm_rev, sym)}."
                    if comm_cnt > 0
                    else "No agency commission receipts recorded for the selected period."
                ),
            },
            {
                "id": 3,
                "type": "warning" if pending_shipments_cnt > 0 else "positive",
                "icon": "truck",
                "text": f"{pending_shipments_cnt} agency shipments awaiting commission settlement.",
            },
        ]
