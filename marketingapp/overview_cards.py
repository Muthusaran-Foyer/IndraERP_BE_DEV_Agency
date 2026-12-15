from collections import defaultdict
import logging
from datetime import date, datetime, timedelta
from decimal import Decimal
from dateutil.relativedelta import relativedelta
from django.db.models import Sum, Q, F
from django.utils import timezone
from rest_framework import serializers, status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.authentication import JWTAuthentication
from drf_spectacular.utils import extend_schema, OpenApiParameter, OpenApiTypes

# Model imports
from configapp.models import TblMasterCompanydetails, TblCurrencyMaster
from agencyapp.models import (
    TblMasterOrder,
    TblOrderDetails,
    TblShipmentHeader,
    TblCommissionrecieve,
    TblGeneratedebitnote,
)

logger = logging.getLogger(__name__)


def to_date(val):
    """Safely converts any date/datetime/string into a python date object to prevent timezone mismatch."""
    if not val:
        return None
    if isinstance(val, datetime):
        return val.date()
    if isinstance(val, date):
        return val
    try:
        return datetime.strptime(str(val)[:10], "%Y-%m-%d").date()
    except Exception:
        return None


def format_inr(amount):
    """Formats numeric amount into Indian Currency standard: e.g. 124580000 -> ₹ 12,45,80,000"""
    try:
        val = round(float(amount or 0.0))
        is_neg = val < 0
        val = abs(val)
        s = str(val)
        if len(s) <= 3:
            res = s
        else:
            last3 = s[-3:]
            remaining = s[:-3]
            chunks = []
            while len(remaining) > 2:
                chunks.insert(0, remaining[-2:])
                remaining = remaining[:-2]
            if remaining:
                chunks.insert(0, remaining)
            res = ",".join(chunks) + "," + last3
        return f"-₹ {res}" if is_neg else f"₹ {res}"
    except Exception:
        return f"₹ {amount:,.0f}" if amount is not None else "₹ 0"


class CurrencyConverter:
    DEFAULT_CURRENCY = "INR"
    CURRENCY_SYMBOLS = {
        "INR": "₹ ",
        "USD": "$",
        "EUR": "€",
        "EURO": "€",
        "GBP": "£",
        "AED": "AED ",
        "JPY": "¥",
        "CHF": "CHF ",
        "CAD": "C$",
        "AUD": "A$",
        "SGD": "S$",
        "CNY": "¥",
    }

    @classmethod
    def get_currency_map(cls):
        rates = {}
        for c in TblCurrencyMaster.objects.filter(Q(deleted=False) | Q(deleted__isnull=True)):
            try:
                rate = float(c.conversion_factor or 1.0)
                if rate <= 0:
                    rate = 1.0
                rates[c.id] = rate
                rates[float(c.id)] = rate
            except (TypeError, ValueError):
                pass
        return rates

    @classmethod
    def get_rate(cls, rates, currency_id):
        if currency_id is None:
            return 1.0
        try:
            c_int = int(currency_id)
            if c_int in rates:
                return rates[c_int]
        except (TypeError, ValueError):
            pass
        try:
            c_flt = float(currency_id)
            if c_flt in rates:
                return rates[c_flt]
        except (TypeError, ValueError):
            pass
        return 1.0

    @classmethod
    def get_currency_context(cls, target_currency=None):
        rates = {}
        codes = {}
        symbols = dict(cls.CURRENCY_SYMBOLS)

        for c in TblCurrencyMaster.objects.filter(Q(deleted=False) | Q(deleted__isnull=True)):
            try:
                code = (c.currency_code or "").strip().upper()
                rate = float(c.conversion_factor) if c.conversion_factor is not None else 1.0
                if rate <= 0:
                    rate = 1.0
                rates[c.id] = rate
                rates[str(c.id)] = rate
                rates[float(c.id)] = rate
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
            except (TypeError, ValueError):
                pass

        raw = str(target_currency or cls.DEFAULT_CURRENCY).strip().upper()
        if raw in codes:
            target_code = codes[raw]
        elif raw == "EURO":
            target_code = "EUR"
        else:
            target_code = raw or cls.DEFAULT_CURRENCY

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
    def resolve_code(cls, src_currency, ctx):
        if src_currency is None:
            return ctx["target_code"]
        key_str = str(src_currency).strip().upper()
        if key_str in ctx["codes"]:
            return ctx["codes"][key_str]
        try:
            int_key = int(float(src_currency))
            if int_key in ctx["codes"]:
                return ctx["codes"][int_key]
        except (TypeError, ValueError):
            pass
        if key_str == "EURO":
            return "EUR"
        if key_str in ctx["rates"] and not key_str.replace(".", "", 1).isdigit():
            return key_str
        return ctx["target_code"]

    @classmethod
    def convert_amount(cls, amount, src_currency, ctx):
        val = float(amount or 0.0)
        if val == 0.0 or src_currency is None:
            return val
        key_str = str(src_currency).strip().upper()
        src_rate = ctx["rates"].get(src_currency) or ctx["rates"].get(key_str)
        if not src_rate:
            try:
                src_rate = ctx["rates"].get(int(float(src_currency)))
            except (TypeError, ValueError):
                src_rate = None
        target_rate = ctx["target_rate"] or 1.0
        if not src_rate or src_rate == target_rate:
            return val
        return (val * src_rate) / target_rate

    @classmethod
    def format_amount(cls, amount, symbol, code=None):
        if (code or "").upper() == "INR" or symbol.strip() == "₹":
            return format_inr(amount)
        val = float(amount or 0.0)
        sign = "-" if val < 0 else ""
        return f"{sign}{symbol}{abs(val):,.2f}"

    @staticmethod
    def new_buckets():
        return defaultdict(lambda: {"native": 0.0, "converted": 0.0, "count": 0})

    @staticmethod
    def accumulate(bucket_map, curr_code, native_val, converted_val):
        entry = bucket_map[curr_code]
        entry["native"] += float(native_val or 0.0)
        entry["converted"] += float(converted_val or 0.0)
        entry["count"] += 1

    @classmethod
    def build_breakdown(cls, bucket_map, total_converted, ctx):
        sym_default = ctx["target_symbol"]
        target_code = ctx["target_code"]
        breakdown = []
        for curr_code, stats in sorted(bucket_map.items(), key=lambda x: x[1]["converted"], reverse=True):
            native_val = stats["native"]
            conv_val = stats["converted"]
            curr_sym = ctx["symbols"].get(curr_code, f"{curr_code} " if curr_code != target_code else sym_default)
            pct = round((conv_val / total_converted) * 100, 1) if total_converted > 0 else 0.0
            breakdown.append({
                "currency": curr_code,
                "currency_symbol": curr_sym.strip() or curr_code,
                "native_raw": round(native_val, 2),
                "native_formatted": cls.format_amount(native_val, curr_sym, curr_code),
                "converted_raw": round(conv_val, 2),
                "converted_formatted": cls.format_amount(conv_val, sym_default, target_code),
                "count": stats["count"],
                "share_pct": pct,
            })
        return breakdown

    @staticmethod
    def build_shipment_currency_map(shipment_ids):
        shp_curr = {}
        ids = [sid for sid in shipment_ids if sid]
        if not ids:
            return shp_curr
        for dn_shp_id, dn_curr in (
            TblGeneratedebitnote.objects.filter(dn_shipment_id_id__in=ids, dn_currency__isnull=False)
            .filter(Q(deleted=False) | Q(deleted__isnull=True))
            .values_list("dn_shipment_id_id", "dn_currency")
        ):
            if dn_shp_id not in shp_curr and dn_curr is not None:
                shp_curr[dn_shp_id] = int(dn_curr)
        missing = [sid for sid in ids if sid not in shp_curr]
        if missing:
            for shp_id, ord_curr in (
                TblShipmentHeader.objects.filter(id__in=missing, s_schedules__sh_order_id__so_cus_currency__isnull=False)
                .values_list("id", "s_schedules__sh_order_id__so_cus_currency")
            ):
                if shp_id not in shp_curr and ord_curr is not None:
                    shp_curr[shp_id] = int(ord_curr)
        return shp_curr

    @classmethod
    def get_code_and_symbol(cls, currency_val, ctx=None, default_code="INR"):
        if ctx is None:
            ctx = cls.get_currency_context(default_code)
        if currency_val is None or str(currency_val).strip() == "":
            code = default_code
        else:
            code = cls.resolve_code(currency_val, ctx)
        sym = ctx["symbols"].get(code, f"{code} ").strip() or code
        return code, sym

    @classmethod
    def get_shipment_currency(cls, shipment, fallback_currency=None, ctx=None, default_code="INR"):
        if ctx is None:
            ctx = cls.get_currency_context(default_code)
        curr_val = None
        if shipment is not None:
            dn_curr = (
                TblGeneratedebitnote.objects.filter(dn_shipment_id=shipment, dn_currency__isnull=False)
                .filter(Q(deleted=False) | Q(deleted__isnull=True))
                .values_list("dn_currency", flat=True)
                .first()
            )
            if dn_curr is not None:
                curr_val = dn_curr
            else:
                sch_curr = (
                    shipment.s_schedules.filter(sh_order_id__so_cus_currency__isnull=False)
                    .values_list("sh_order_id__so_cus_currency", flat=True)
                    .first()
                )
                if sch_curr is not None:
                    curr_val = sch_curr
        if curr_val is None:
            curr_val = fallback_currency
        return cls.get_code_and_symbol(curr_val, ctx=ctx, default_code=default_code)


class CustomerOverviewCardsRequestSerializer(serializers.Serializer):
    customer_id = serializers.IntegerField(required=False, allow_null=True)
    customerId = serializers.IntegerField(required=False, allow_null=True)
    industry_type = serializers.CharField(required=False, allow_blank=True, default="all")
    currency = serializers.CharField(required=False, allow_blank=True, default="INR")
    from_date = serializers.DateField(required=False, allow_null=True)
    fromDate = serializers.DateField(required=False, allow_null=True)
    to_date = serializers.DateField(required=False, allow_null=True)
    toDate = serializers.DateField(required=False, allow_null=True)


class SupplierOverviewCardsRequestSerializer(serializers.Serializer):
    supplier_id = serializers.IntegerField(required=False, allow_null=True)
    supplierId = serializers.IntegerField(required=False, allow_null=True)
    industry_type = serializers.CharField(required=False, allow_blank=True, default="all")
    currency = serializers.CharField(required=False, allow_blank=True, default="INR")
    from_date = serializers.DateField(required=False, allow_null=True)
    fromDate = serializers.DateField(required=False, allow_null=True)
    to_date = serializers.DateField(required=False, allow_null=True)
    toDate = serializers.DateField(required=False, allow_null=True)


# =====================================================================
# NEW API 1: Customer Overview 360 Cards & Monthly Creation Breakdown
# =====================================================================
class CustomerOverviewCardsSummaryAPIView(APIView):
    """
    Dedicated new API returning:
    - 5 Visual KPI Cards (TOTAL ORDERS, SHIPMENTS, INVOICES, PAYMENTS RECEIVED, OUTSTANDING BALANCE)
    - Month-wise creation breakdown (Orders, Shipments, Invoices, Payments, Outstanding)
    """
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    @extend_schema(
        request=CustomerOverviewCardsRequestSerializer,
        description="Returns 5 Visual KPI Cards and Month-wise Creation Breakdown for Customer 360 Overview."
    )
    def post(self, request, *args, **kwargs):
        data = request.data or {}
        customer_id = data.get("customer_id") or data.get("customerId")
        if not customer_id:
            return Response(
                {"success": False, "message": "customer_id is required."},
                status=status.HTTP_400_BAD_REQUEST
            )

        customer = TblMasterCompanydetails.objects.filter(pk=customer_id).exclude(deleted=True).first()
        if not customer:
            return Response(
                {"success": False, "message": f"Customer with ID {customer_id} not found."},
                status=status.HTTP_404_NOT_FOUND
            )

        industry_type = str(data.get("industry_type", "all")).lower().strip()
        modules = ["agency"] if industry_type in ("all", "all industries", "all_industries", "", "1", "agency") else [industry_type]

        # Parse date range safely
        today = timezone.now().date()
        from_d = data.get("from_date") or data.get("fromDate")
        to_d = data.get("to_date") or data.get("toDate")

        start_d = to_date(from_d) if from_d else (today - relativedelta(years=1))
        end_d = to_date(to_d) if to_d else today

        if start_d > end_d:
            start_d, end_d = end_d, start_d

        delta_days = (end_d - start_d).days
        prev_end_d = start_d - timedelta(days=1)
        prev_start_d = prev_end_d - timedelta(days=delta_days)

        target_currency = data.get("currency") or data.get("currency_code") or "INR"
        ctx = CurrencyConverter.get_currency_context(target_currency)
        curr_code = ctx["target_code"]
        curr_sym = ctx["target_symbol"]
        fmt = lambda amt: CurrencyConverter.format_amount(amt, curr_sym, curr_code)
        credit_days = int(customer.com_credit_days or 30)

        # Aggregation variables
        orders_curr_count, orders_prev_count = 0, 0
        orders_curr_val, orders_prev_val = 0.0, 0.0

        ships_curr_count, ships_prev_count = 0, 0
        ships_curr_val, ships_prev_val = 0.0, 0.0

        inv_curr_count, inv_prev_count = 0, 0
        inv_curr_val, inv_prev_val = 0.0, 0.0

        pay_curr_val, pay_prev_val = 0.0, 0.0
        outstanding_val = 0.0
        overdue_val = 0.0

        orders_by_curr = CurrencyConverter.new_buckets()
        ships_by_curr = CurrencyConverter.new_buckets()
        inv_by_curr = CurrencyConverter.new_buckets()
        pay_by_curr = CurrencyConverter.new_buckets()
        out_by_curr = CurrencyConverter.new_buckets()
        overall_by_curr = CurrencyConverter.new_buckets()

        # Build monthly interval map for creation breakdown
        monthly_map = {}
        curr_m = start_d.replace(day=1)
        while curr_m <= end_d:
            m_key = curr_m.strftime("%Y-%m")
            m_label = curr_m.strftime("%b %Y")
            monthly_map[m_key] = {
                "month": m_label,
                "month_key": m_key,
                "orders": {"count": 0, "amount": 0.0},
                "shipments": {"count": 0, "amount": 0.0},
                "invoices": {"count": 0, "amount": 0.0},
                "payments": {"count": 0, "amount": 0.0},
                "outstanding": {"amount": 0.0}
            }
            curr_m += relativedelta(months=1)

        # ----------------------------------------------------
        # AGENCY MODULE
        # ----------------------------------------------------
        if "agency" in modules:
            ag_orders = TblMasterOrder.objects.filter(so_cutomer_id=customer).exclude(deleted=True)
            order_curr_by_code = {}
            for o in ag_orders:
                if o.so_code and o.so_cus_currency is not None:
                    order_curr_by_code[o.so_code] = o.so_cus_currency
                o_d = to_date(o.so_order_date)
                if not o_d:
                    continue
                src_curr = o.so_cus_currency
                src_code = CurrencyConverter.resolve_code(src_curr, ctx)
                lines = TblOrderDetails.objects.filter(agen_trad_po_id=o)
                native_val = sum(float(l.quantity or 0.0) * float(l.price or 0.0) for l in lines)
                line_val = CurrencyConverter.convert_amount(native_val, src_curr, ctx)

                if start_d <= o_d <= end_d:
                    orders_curr_count += 1
                    orders_curr_val += line_val
                    CurrencyConverter.accumulate(orders_by_curr, src_code, native_val, line_val)
                    CurrencyConverter.accumulate(overall_by_curr, src_code, native_val, line_val)
                    m_k = o_d.strftime("%Y-%m")
                    if m_k in monthly_map:
                        monthly_map[m_k]["orders"]["count"] += 1
                        monthly_map[m_k]["orders"]["amount"] += line_val
                elif prev_start_d <= o_d <= prev_end_d:
                    orders_prev_count += 1
                    orders_prev_val += line_val

            ag_order_codes = list(ag_orders.values_list("so_code", flat=True))
            ag_ships = list(
                TblShipmentHeader.objects.filter(
                    Q(s_cust_sup=customer) | Q(s_order_code__in=ag_order_codes)
                ).exclude(deleted=True).distinct()
            )
            shp_curr_map = CurrencyConverter.build_shipment_currency_map([s.id for s in ag_ships])

            for s in ag_ships:
                s_d = to_date(s.s_inv_date)
                if not s_d:
                    continue
                src_curr = shp_curr_map.get(s.id) or order_curr_by_code.get(s.s_order_code)
                src_code = CurrencyConverter.resolve_code(src_curr, ctx)
                native_ship_val = float(s.s_inv_amt or 0.0)
                ship_val = CurrencyConverter.convert_amount(native_ship_val, src_curr, ctx)
                is_realized = bool(s.s_commission_recieved_status)

                if start_d <= s_d <= end_d:
                    ships_curr_count += 1
                    ships_curr_val += ship_val
                    CurrencyConverter.accumulate(ships_by_curr, src_code, native_ship_val, ship_val)
                    CurrencyConverter.accumulate(overall_by_curr, src_code, native_ship_val, ship_val)
                    m_k = s_d.strftime("%Y-%m")
                    if m_k in monthly_map:
                        monthly_map[m_k]["shipments"]["count"] += 1
                        monthly_map[m_k]["shipments"]["amount"] += ship_val

                    if s.s_inv_no:
                        inv_curr_count += 1
                        inv_curr_val += ship_val
                        CurrencyConverter.accumulate(inv_by_curr, src_code, native_ship_val, ship_val)
                        if m_k in monthly_map:
                            monthly_map[m_k]["invoices"]["count"] += 1
                            monthly_map[m_k]["invoices"]["amount"] += ship_val

                    if is_realized:
                        pay_curr_val += ship_val
                        CurrencyConverter.accumulate(pay_by_curr, src_code, native_ship_val, ship_val)
                        if m_k in monthly_map:
                            monthly_map[m_k]["payments"]["count"] += 1
                            monthly_map[m_k]["payments"]["amount"] += ship_val
                    else:
                        outstanding_val += ship_val
                        CurrencyConverter.accumulate(out_by_curr, src_code, native_ship_val, ship_val)
                        if (today - s_d).days > credit_days:
                            overdue_val += ship_val
                        if m_k in monthly_map:
                            monthly_map[m_k]["outstanding"]["amount"] += ship_val
                elif prev_start_d <= s_d <= prev_end_d:
                    ships_prev_count += 1
                    ships_prev_val += ship_val
                    if is_realized:
                        pay_prev_val += ship_val

        # Compute growth trends
        order_trend = round(((orders_curr_val - orders_prev_val) / orders_prev_val * 100.0), 1) if orders_prev_val > 0 else 0.0
        ship_trend = round(((ships_curr_val - ships_prev_val) / ships_prev_val * 100.0), 1) if ships_prev_val > 0 else 0.0
        inv_trend = round(((inv_curr_val - inv_prev_val) / inv_prev_val * 100.0), 1) if inv_prev_val > 0 else 0.0
        pay_trend = round(((pay_curr_val - pay_prev_val) / pay_prev_val * 100.0), 1) if pay_prev_val > 0 else 0.0
        realized_pct = round((pay_curr_val / inv_curr_val * 100.0), 1) if inv_curr_val > 0 else 0.0

        # Construct exact 5 cards matching design
        cards = [
            {
                "id": "total_orders",
                "title": "TOTAL ORDERS",
                "count": orders_curr_count,
                "amount": round(orders_curr_val, 2),
                "amount_formatted": fmt(orders_curr_val),
                "currency": curr_code,
                "currency_breakdown": CurrencyConverter.build_breakdown(orders_by_curr, orders_curr_val, ctx),
                "trend_percentage": abs(order_trend),
                "trend_is_positive": order_trend >= 0
            },
            {
                "id": "shipments",
                "title": "SHIPMENTS",
                "count": ships_curr_count,
                "amount": round(ships_curr_val, 2),
                "amount_formatted": fmt(ships_curr_val),
                "currency": curr_code,
                "currency_breakdown": CurrencyConverter.build_breakdown(ships_by_curr, ships_curr_val, ctx),
                "trend_percentage": abs(ship_trend),
                "trend_is_positive": ship_trend >= 0
            },
            {
                "id": "invoices",
                "title": "INVOICES",
                "count": inv_curr_count,
                "amount": round(inv_curr_val, 2),
                "amount_formatted": fmt(inv_curr_val),
                "currency": curr_code,
                "currency_breakdown": CurrencyConverter.build_breakdown(inv_by_curr, inv_curr_val, ctx),
                "trend_percentage": abs(inv_trend),
                "trend_is_positive": inv_trend >= 0
            },
            {
                "id": "payments_received",
                "title": "PAYMENTS RECEIVED",
                "amount": round(pay_curr_val, 2),
                "amount_formatted": fmt(pay_curr_val),
                "currency": curr_code,
                "currency_breakdown": CurrencyConverter.build_breakdown(pay_by_curr, pay_curr_val, ctx),
                "subtext": f"{realized_pct}% Realized",
                "realized_percentage": realized_pct,
                "trend_percentage": abs(pay_trend),
                "trend_is_positive": pay_trend >= 0
            },
            {
                "id": "outstanding_balance",
                "title": "OUTSTANDING BALANCE",
                "amount": round(outstanding_val, 2),
                "amount_formatted": fmt(outstanding_val),
                "currency": curr_code,
                "currency_breakdown": CurrencyConverter.build_breakdown(out_by_curr, outstanding_val, ctx),
                "subtext": f"Overdue: {fmt(overdue_val)}",
                "overdue_amount": round(overdue_val, 2),
                "overdue_amount_formatted": fmt(overdue_val)
            }
        ]

        monthly_breakdown = []
        for k in sorted(monthly_map.keys()):
            item = monthly_map[k]
            monthly_breakdown.append({
                "month": item["month"],
                "month_key": item["month_key"],
                "orders": {
                    "count": item["orders"]["count"],
                    "amount": round(item["orders"]["amount"], 2),
                    "amount_formatted": fmt(item["orders"]["amount"])
                },
                "shipments": {
                    "count": item["shipments"]["count"],
                    "amount": round(item["shipments"]["amount"], 2),
                    "amount_formatted": fmt(item["shipments"]["amount"])
                },
                "invoices": {
                    "count": item["invoices"]["count"],
                    "amount": round(item["invoices"]["amount"], 2),
                    "amount_formatted": fmt(item["invoices"]["amount"])
                },
                "payments": {
                    "count": item["payments"]["count"],
                    "amount": round(item["payments"]["amount"], 2),
                    "amount_formatted": fmt(item["payments"]["amount"])
                },
                "outstanding": {
                    "amount": round(item["outstanding"]["amount"], 2),
                    "amount_formatted": fmt(item["outstanding"]["amount"])
                }
            })

        return Response({
            "success": True,
            "message": "Customer 360 overview cards and monthly breakdown retrieved successfully.",
            "customer_id": customer_id,
            "industry_type": industry_type,
            "currency": curr_code,
            "currency_symbol": curr_sym.strip() or curr_code,
            "currency_breakdown": CurrencyConverter.build_breakdown(overall_by_curr, orders_curr_val + ships_curr_val, ctx),
            "cards": cards,
            "monthly_creation_breakdown": monthly_breakdown
        }, status=status.HTTP_200_OK)


# =====================================================================
# NEW API 2: Supplier Overview 360 Cards & Monthly Creation Breakdown
# =====================================================================
class SupplierOverviewCardsSummaryAPIView(APIView):
    """
    Dedicated new API returning:
    - 5 Visual KPI Cards (TOTAL POS (YTD), INWARD SHIPMENTS, VENDOR INVOICES, PAYMENTS MADE, PAYABLE OUTSTANDING)
    - Month-wise creation breakdown (POs, Inward Shipments, Vendor Invoices, Payments Made, Payable Outstanding)
    """
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    @extend_schema(
        request=SupplierOverviewCardsRequestSerializer,
        description="Returns 5 Visual KPI Cards and Month-wise Creation Breakdown for Supplier 360 Overview."
    )
    def post(self, request, *args, **kwargs):
        data = request.data or {}
        supplier_id = data.get("supplier_id") or data.get("supplierId")
        if not supplier_id:
            return Response(
                {"success": False, "message": "supplier_id is required."},
                status=status.HTTP_400_BAD_REQUEST
            )

        supplier = TblMasterCompanydetails.objects.filter(pk=supplier_id).exclude(deleted=True).first()
        if not supplier:
            return Response(
                {"success": False, "message": f"Supplier with ID {supplier_id} not found."},
                status=status.HTTP_404_NOT_FOUND
            )

        industry_type = str(data.get("industry_type", "all")).lower().strip()
        modules = ["agency"] if industry_type in ("all", "all industries", "all_industries", "", "1", "agency") else [industry_type]

        # Parse date range safely
        today = timezone.now().date()
        from_d = data.get("from_date") or data.get("fromDate")
        to_d = data.get("to_date") or data.get("toDate")

        start_d = to_date(from_d) if from_d else (today - relativedelta(years=1))
        end_d = to_date(to_d) if to_d else today

        if start_d > end_d:
            start_d, end_d = end_d, start_d

        delta_days = (end_d - start_d).days
        prev_end_d = start_d - timedelta(days=1)
        prev_start_d = prev_end_d - timedelta(days=delta_days)

        target_currency = data.get("currency") or data.get("currency_code") or "INR"
        ctx = CurrencyConverter.get_currency_context(target_currency)
        curr_code = ctx["target_code"]
        curr_sym = ctx["target_symbol"]
        fmt = lambda amt: CurrencyConverter.format_amount(amt, curr_sym, curr_code)
        credit_days = int(supplier.com_credit_days or 30)

        pos_curr_count, pos_prev_count = 0, 0
        pos_curr_val, pos_prev_val = 0.0, 0.0

        ships_curr_count, ships_prev_count = 0, 0
        ships_curr_val, ships_prev_val = 0.0, 0.0

        inv_curr_count, inv_prev_count = 0, 0
        inv_curr_val, inv_prev_val = 0.0, 0.0

        pay_curr_val, pay_prev_val = 0.0, 0.0
        outstanding_val = 0.0
        overdue_val = 0.0

        pos_by_curr = CurrencyConverter.new_buckets()
        ships_by_curr = CurrencyConverter.new_buckets()
        inv_by_curr = CurrencyConverter.new_buckets()
        pay_by_curr = CurrencyConverter.new_buckets()
        out_by_curr = CurrencyConverter.new_buckets()
        overall_by_curr = CurrencyConverter.new_buckets()

        monthly_map = {}
        curr_m = start_d.replace(day=1)
        while curr_m <= end_d:
            m_key = curr_m.strftime("%Y-%m")
            m_label = curr_m.strftime("%b %Y")
            monthly_map[m_key] = {
                "month": m_label,
                "month_key": m_key,
                "pos": {"count": 0, "amount": 0.0},
                "inward_shipments": {"count": 0, "amount": 0.0},
                "vendor_invoices": {"count": 0, "amount": 0.0},
                "payments_made": {"count": 0, "amount": 0.0},
                "payable_outstanding": {"amount": 0.0}
            }
            curr_m += relativedelta(months=1)

        # ----------------------------------------------------
        # AGENCY MODULE
        # ----------------------------------------------------
        if "agency" in modules:
            ag_pos = TblMasterOrder.objects.filter(so_supplier_id=supplier).exclude(deleted=True)
            po_curr_by_code = {}
            for o in ag_pos:
                if o.so_code and o.so_cus_currency is not None:
                    po_curr_by_code[o.so_code] = o.so_cus_currency
                o_d = to_date(o.so_order_date)
                if not o_d:
                    continue
                src_curr = o.so_cus_currency
                src_code = CurrencyConverter.resolve_code(src_curr, ctx)
                lines = TblOrderDetails.objects.filter(agen_trad_po_id=o)
                native_val = sum(float(l.quantity or 0.0) * float(l.price or 0.0) for l in lines)
                p_val = CurrencyConverter.convert_amount(native_val, src_curr, ctx)

                if start_d <= o_d <= end_d:
                    pos_curr_count += 1
                    pos_curr_val += p_val
                    CurrencyConverter.accumulate(pos_by_curr, src_code, native_val, p_val)
                    CurrencyConverter.accumulate(overall_by_curr, src_code, native_val, p_val)
                    m_k = o_d.strftime("%Y-%m")
                    if m_k in monthly_map:
                        monthly_map[m_k]["pos"]["count"] += 1
                        monthly_map[m_k]["pos"]["amount"] += p_val
                elif prev_start_d <= o_d <= prev_end_d:
                    pos_prev_count += 1
                    pos_prev_val += p_val

            ag_po_codes = [c for c in ag_pos.values_list("so_code", flat=True) if c]
            ag_po_ids = [str(x) for x in ag_pos.values_list("id", flat=True)]
            ag_ships_q = Q(s_supplier_id=supplier)
            if ag_po_codes:
                ag_ships_q |= Q(s_order_code__in=ag_po_codes) | Q(s_order_code__in=ag_po_ids) | Q(s_schedules__sh_order_id__in=ag_pos)
            ag_ships = list(TblShipmentHeader.objects.filter(ag_ships_q).exclude(deleted=True).distinct())
            shp_curr_map = CurrencyConverter.build_shipment_currency_map([s.id for s in ag_ships])

            for s in ag_ships:
                s_d = to_date(s.s_inv_date)
                if not s_d:
                    continue
                src_curr = shp_curr_map.get(s.id) or po_curr_by_code.get(s.s_order_code)
                src_code = CurrencyConverter.resolve_code(src_curr, ctx)
                native_ship_val = float(s.s_inv_amt or 0.0)
                ship_val = CurrencyConverter.convert_amount(native_ship_val, src_curr, ctx)
                is_cleared = bool(s.s_commission_recieved_status)

                if start_d <= s_d <= end_d:
                    ships_curr_count += 1
                    ships_curr_val += ship_val
                    CurrencyConverter.accumulate(ships_by_curr, src_code, native_ship_val, ship_val)
                    CurrencyConverter.accumulate(overall_by_curr, src_code, native_ship_val, ship_val)
                    m_k = s_d.strftime("%Y-%m")
                    if m_k in monthly_map:
                        monthly_map[m_k]["inward_shipments"]["count"] += 1
                        monthly_map[m_k]["inward_shipments"]["amount"] += ship_val

                    dn_count = TblGeneratedebitnote.objects.filter(dn_shipment_id=s).exclude(deleted=True).count()
                    if s.s_inv_no or dn_count > 0:
                        inv_curr_count += max(1, dn_count)
                        inv_curr_val += ship_val
                        CurrencyConverter.accumulate(inv_by_curr, src_code, native_ship_val, ship_val)
                        if m_k in monthly_map:
                            monthly_map[m_k]["vendor_invoices"]["count"] += max(1, dn_count)
                            monthly_map[m_k]["vendor_invoices"]["amount"] += ship_val

                    if is_cleared:
                        pay_curr_val += ship_val
                        CurrencyConverter.accumulate(pay_by_curr, src_code, native_ship_val, ship_val)
                        if m_k in monthly_map:
                            monthly_map[m_k]["payments_made"]["count"] += 1
                            monthly_map[m_k]["payments_made"]["amount"] += ship_val
                    else:
                        outstanding_val += ship_val
                        CurrencyConverter.accumulate(out_by_curr, src_code, native_ship_val, ship_val)
                        if (today - s_d).days > credit_days:
                            overdue_val += ship_val
                        if m_k in monthly_map:
                            monthly_map[m_k]["payable_outstanding"]["amount"] += ship_val
                elif prev_start_d <= s_d <= prev_end_d:
                    ships_prev_count += 1
                    ships_prev_val += ship_val
                    if is_cleared:
                        pay_prev_val += ship_val

        # Compute growth trends
        po_trend = round(((pos_curr_val - pos_prev_val) / pos_prev_val * 100.0), 1) if pos_prev_val > 0 else 0.0
        ship_trend = round(((ships_curr_val - ships_prev_val) / ships_prev_val * 100.0), 1) if ships_prev_val > 0 else 0.0
        inv_trend = round(((inv_curr_val - inv_prev_val) / inv_prev_val * 100.0), 1) if inv_prev_val > 0 else 0.0
        pay_trend = round(((pay_curr_val - pay_prev_val) / pay_prev_val * 100.0), 1) if pay_prev_val > 0 else 0.0
        cleared_pct = round((pay_curr_val / inv_curr_val * 100.0), 1) if inv_curr_val > 0 else 0.0

        # Construct exact 5 cards matching design
        cards = [
            {
                "id": "total_pos",
                "title": "TOTAL POS (YTD)",
                "count": pos_curr_count,
                "amount": round(pos_curr_val, 2),
                "amount_formatted": fmt(pos_curr_val),
                "currency": curr_code,
                "currency_breakdown": CurrencyConverter.build_breakdown(pos_by_curr, pos_curr_val, ctx),
                "trend_percentage": abs(po_trend),
                "trend_is_positive": po_trend >= 0
            },
            {
                "id": "inward_shipments",
                "title": "INWARD SHIPMENTS",
                "count": ships_curr_count,
                "amount": round(ships_curr_val, 2),
                "amount_formatted": fmt(ships_curr_val),
                "currency": curr_code,
                "currency_breakdown": CurrencyConverter.build_breakdown(ships_by_curr, ships_curr_val, ctx),
                "trend_percentage": abs(ship_trend),
                "trend_is_positive": ship_trend >= 0
            },
            {
                "id": "vendor_invoices",
                "title": "VENDOR INVOICES",
                "count": inv_curr_count,
                "amount": round(inv_curr_val, 2),
                "amount_formatted": fmt(inv_curr_val),
                "currency": curr_code,
                "currency_breakdown": CurrencyConverter.build_breakdown(inv_by_curr, inv_curr_val, ctx),
                "trend_percentage": abs(inv_trend),
                "trend_is_positive": inv_trend >= 0
            },
            {
                "id": "payments_made",
                "title": "PAYMENTS MADE",
                "amount": round(pay_curr_val, 2),
                "amount_formatted": fmt(pay_curr_val),
                "currency": curr_code,
                "currency_breakdown": CurrencyConverter.build_breakdown(pay_by_curr, pay_curr_val, ctx),
                "subtext": f"{cleared_pct}% Cleared",
                "cleared_percentage": cleared_pct,
                "trend_percentage": abs(pay_trend),
                "trend_is_positive": pay_trend >= 0
            },
            {
                "id": "payable_outstanding",
                "title": "PAYABLE OUTSTANDING",
                "amount": round(outstanding_val, 2),
                "amount_formatted": fmt(outstanding_val),
                "currency": curr_code,
                "currency_breakdown": CurrencyConverter.build_breakdown(out_by_curr, outstanding_val, ctx),
                "subtext": f"Overdue: {fmt(overdue_val)}",
                "overdue_amount": round(overdue_val, 2),
                "overdue_amount_formatted": fmt(overdue_val)
            }
        ]

        monthly_breakdown = []
        for k in sorted(monthly_map.keys()):
            item = monthly_map[k]
            monthly_breakdown.append({
                "month": item["month"],
                "month_key": item["month_key"],
                "pos": {
                    "count": item["pos"]["count"],
                    "amount": round(item["pos"]["amount"], 2),
                    "amount_formatted": fmt(item["pos"]["amount"])
                },
                "inward_shipments": {
                    "count": item["inward_shipments"]["count"],
                    "amount": round(item["inward_shipments"]["amount"], 2),
                    "amount_formatted": fmt(item["inward_shipments"]["amount"])
                },
                "vendor_invoices": {
                    "count": item["vendor_invoices"]["count"],
                    "amount": round(item["vendor_invoices"]["amount"], 2),
                    "amount_formatted": fmt(item["vendor_invoices"]["amount"])
                },
                "payments_made": {
                    "count": item["payments_made"]["count"],
                    "amount": round(item["payments_made"]["amount"], 2),
                    "amount_formatted": fmt(item["payments_made"]["amount"])
                },
                "payable_outstanding": {
                    "amount": round(item["payable_outstanding"]["amount"], 2),
                    "amount_formatted": fmt(item["payable_outstanding"]["amount"])
                }
            })

        return Response({
            "success": True,
            "message": "Supplier 360 overview cards and monthly breakdown retrieved successfully.",
            "supplier_id": supplier_id,
            "industry_type": industry_type,
            "currency": curr_code,
            "currency_symbol": curr_sym.strip() or curr_code,
            "currency_breakdown": CurrencyConverter.build_breakdown(overall_by_curr, pos_curr_val + ships_curr_val, ctx),
            "cards": cards,
            "monthly_creation_breakdown": monthly_breakdown
        }, status=status.HTTP_200_OK)
