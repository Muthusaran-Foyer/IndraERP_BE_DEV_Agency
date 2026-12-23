"""
Shared engine for the Customer Overview and Supplier Overview APIs.

* No currency conversion: every amount is reported in the document's own currency
  and totals are broken down per currency (``currency_breakdown``).
* Approval status uses exactly the same rule as the transaction forms.
* Invoice paid/unpaid status is derived from real (non deleted) payment records.
"""
import logging
import re
from collections import defaultdict
from datetime import date, datetime, timedelta

from django.db.models import Q
from django.utils import timezone
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.authentication import JWTAuthentication

from agencyapp.models import (
    TblMasterOrder,
    TblOrderDetails,
    TblShipmentHeader,
    TblShipmentDetails,
    TblCommissionrecieve,
)
from configapp.models import TblMasterCompanydetails, TblMasterUom
from .models import AccountNote
from .overview_cards import CurrencyConverter

logger = logging.getLogger(__name__)

BUSINESS_TYPE = "Agency"

ROLE_CFG = {
    "customer": {
        "order_field": "so_cutomer_id",
        "ship_field": "s_cust_sup",
        "counterparty_field": "so_supplier_id",
        "counterparty_label": "Supplier",
    },
    "supplier": {
        "order_field": "so_supplier_id",
        "ship_field": "s_supplier_id",
        "counterparty_field": "so_cutomer_id",
        "counterparty_label": "Customer",
    },
}


# ---------------------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------------------
def not_deleted(qs):
    return qs.filter(Q(deleted=False) | Q(deleted__isnull=True))


def to_d(val):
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


def fmt_date(val):
    d = to_d(val)
    return d.strftime("%Y-%m-%d") if d else ""


def full_name(user):
    """Full user name (never a short initial/code when username holds the full name)."""
    if not user:
        return ""
    first = (getattr(user, "first_name", "") or "").strip()
    last = (getattr(user, "last_name", "") or "").strip()
    username = (getattr(user, "username", "") or "").strip()
    combined = f"{first} {last}".strip()
    if combined and username:
        # Many legacy users store initials like "PP" in first_name and "Prachi Pawar" in username
        if not last and (len(combined) <= 3 or (" " in username and len(username) > len(combined))):
            return username
        return combined
    return combined or username or ""


def company_name(c):
    if not c:
        return ""
    return c.com_name or c.com_displayname or ""


def approval_status(obj):
    """Same logic as the transaction forms."""
    if getattr(obj, "deleted", False):
        return "Cancelled"
    flow = getattr(obj, "approvalflow", None)
    if flow is None or flow is False or flow == 0:
        return "Auto Approved"
    st = str(getattr(obj, "approvalstatus", "") or "").strip()
    return st.capitalize() if st else "Pending"


def money(val, code, ctx):
    sym = ctx["symbols"].get(code, f"{code} ")
    v = float(val or 0.0)
    sign = "-" if v < 0 else ""
    return f"{sign}{sym}{abs(v):,.2f}"


def sym_of(code, ctx):
    return (ctx["symbols"].get(code, f"{code} ") or "").strip() or code


def clean_text(val):
    """Returns text only if it is a non numeric, non empty string (never a numeric mode-of-transport id)."""
    s = str(val).strip() if val is not None else ""
    if not s or re.fullmatch(r"[\d.\s]+", s):
        return ""
    return s


def resolve_carrier(s):
    fwd = getattr(s, "forwarder", None)
    if fwd and clean_text(fwd.forwarder_name):
        return fwd.forwarder_name.strip()
    mv = getattr(s, "s_mother_vessel_id", None)
    if mv and clean_text(mv.forwarder_name):
        return mv.forwarder_name.strip()
    for attr in ("s_mother_vessel", "s_fleeder_vessel", "d_transporter_name"):
        txt = clean_text(getattr(s, attr, None))
        if txt:
            return txt
    return "-"


def parse_period(period):
    """-> (kind, year) where kind in ytd | year | all"""
    p = str(period or "ytd").strip().lower()
    if p in ("all", "all_time", "all time", "alltime"):
        return "all", None
    if p.isdigit() and len(p) == 4:
        return "year", int(p)
    return "ytd", timezone.now().year


# ---------------------------------------------------------------------------
# Data access
# ---------------------------------------------------------------------------
class OverviewEngine:
    def __init__(self, party, role):
        self.party = party
        self.role = role
        self.cfg = ROLE_CFG[role]
        self.ctx = CurrencyConverter.get_currency_context("INR")
        self.credit_days = int(party.com_credit_days or 0)
        self.today = timezone.now().date()
        self.uom_map = {str(u.id): (u.uom_name or "").strip() for u in TblMasterUom.objects.all() if u.uom_name}

    def resolve_uom(self, raw):
        s = str(raw or "").strip()
        return self.uom_map.get(s, s)

    # ---- querysets ----
    def orders_qs(self, include_deleted=True):
        qs = TblMasterOrder.objects.filter(**{self.cfg["order_field"]: self.party}).select_related(
            "so_cutomer_id", "so_supplier_id", "created_by", "so_sales_person_id"
        )
        return qs if include_deleted else qs.exclude(deleted=True)

    def shipments_qs(self, include_deleted=True):
        order_ids = list(self.orders_qs().values_list("id", flat=True))
        codes = list(self.orders_qs().exclude(so_code__isnull=True).exclude(so_code="").values_list("so_code", flat=True))
        qs = TblShipmentHeader.objects.filter(
            Q(**{self.cfg["ship_field"]: self.party})
            | Q(s_order_code__in=codes)
            | Q(s_schedules__sh_order_id_id__in=order_ids)
        ).select_related(
            "forwarder", "s_mother_vessel_id", "created_by", "s_cust_sup", "s_supplier_id"
        ).prefetch_related("s_schedules__sh_order_id").distinct()
        return qs if include_deleted else qs.exclude(deleted=True)

    def invoices_qs(self, include_deleted=True):
        return self.shipments_qs(include_deleted).exclude(Q(s_inv_no="") | Q(s_inv_no__isnull=True))

    # ---- amounts ----
    @staticmethod
    def order_totals(order_ids):
        totals = defaultdict(float)
        for oid, q, p in TblOrderDetails.objects.filter(agen_trad_po_id__in=order_ids).values_list(
            "agen_trad_po_id", "quantity", "price"
        ):
            totals[oid] += float(q or 0.0) * float(p or 0.0)
        return totals

    def order_items(self, order_ids):
        items = defaultdict(list)
        for d in TblOrderDetails.objects.filter(agen_trad_po_id__in=order_ids).select_related("product_id"):
            q, p = float(d.quantity or 0.0), float(d.price or 0.0)
            name = (d.product_id.p_name if d.product_id else "") or d.order_description or d.customer_des or "-"
            items[d.agen_trad_po_id_id].append({"description": name, "qty": q, "uom": self.resolve_uom(d.uom), "price": p, "amount": q * p})
        return items

    def shipment_currency_ids(self, shipments):
        ids = [s.id for s in shipments]
        by_ship = CurrencyConverter.build_shipment_currency_map(ids)
        codes = [s.s_order_code for s in shipments if s.s_order_code]
        by_code = dict(TblMasterOrder.objects.filter(so_code__in=codes, so_cus_currency__isnull=False).values_list("so_code", "so_cus_currency"))
        return {s.id: by_ship.get(s.id) or by_code.get(s.s_order_code) for s in shipments}

    @staticmethod
    def paid_map(shipment_ids):
        paid = defaultdict(float)
        qs = not_deleted(TblCommissionrecieve.objects.filter(cr_shipment_id__in=shipment_ids))
        for sid, amt in qs.values_list("cr_shipment_id", "cr_shipment_amount"):
            paid[sid] += float(amt or 0.0)
        return paid

    def shipment_items(self, shipments):
        out = defaultdict(list)
        ship_ids = [s.id for s in shipments]
        seen = set()

        def add_row(sid, d):
            key = (sid, d.id)
            if key in seen:
                return
            seen.add(key)
            od = d.sd_order_detail_id
            q = float(d.sd_quantity or d.sd_scheduled_quantity or 0.0)
            p = float(od.price or 0.0) if od else 0.0
            name = (d.sd_product_id.p_name if d.sd_product_id else "") or (od.order_description if od else "") or "-"
            out[sid].append({"description": name, "qty": q, "uom": self.resolve_uom(od.uom if od else ""), "price": p, "amount": q * p})

        # Legacy link: sd_pid == shipment.id
        if ship_ids:
            for d in TblShipmentDetails.objects.filter(sd_pid__in=ship_ids).select_related("sd_product_id", "sd_order_detail_id"):
                if d.sd_pid is not None:
                    add_row(int(d.sd_pid), d)

        # M2M link: shipment.s_schedules -> sd_schedule_id
        sched_to_ship = defaultdict(list)
        for s in shipments:
            for sc in s.s_schedules.all():
                sched_to_ship[sc.id].append(s.id)
        if sched_to_ship:
            for d in TblShipmentDetails.objects.filter(sd_schedule_id__in=list(sched_to_ship)).select_related("sd_product_id", "sd_order_detail_id"):
                for sid in sched_to_ship.get(d.sd_schedule_id_id, []):
                    add_row(sid, d)
        return out

    @staticmethod
    def invoice_status(s, invoice_amount, total_paid):
        if s.deleted:
            return "Cancelled"
        if total_paid >= invoice_amount and invoice_amount > 0:
            return "Paid"
        if 0 < total_paid < invoice_amount:
            return "Partially Paid"
        if invoice_amount <= 0 and total_paid > 0:
            return "Paid"
        return "Unpaid"

    # ---- serializers (rows) ----
    def serialize_orders(self, orders):
        ids = [o.id for o in orders]
        totals, items = self.order_totals(ids), self.order_items(ids)
        rows = []
        cp_field = self.cfg["counterparty_field"]
        for o in orders:
            code = CurrencyConverter.resolve_code(o.so_cus_currency, self.ctx)
            amt = totals.get(o.id, 0.0)
            its = items.get(o.id, [])
            for it in its:
                it["price_formatted"] = money(it["price"], code, self.ctx)
                it["amount_formatted"] = money(it["amount"], code, self.ctx)
            summary = f"{its[0]['description']}" + (f" +{len(its) - 1} more" if len(its) > 1 else "") if its else "-"
            rows.append({
                "id": o.id,
                "order_no": o.so_code or "",
                "business_type": BUSINESS_TYPE,
                "order_date": fmt_date(o.so_order_date),
                "customer_po_no": o.so_cus_pono or "",
                "supplier_sc_no": o.so_sup_scno or "",
                "party_name": company_name(getattr(o, cp_field)),
                "customer_name": company_name(o.so_cutomer_id),
                "supplier_name": company_name(o.so_supplier_id),
                "amount": round(amt, 2),
                "amount_formatted": money(amt, code, self.ctx),
                "currency": code,
                "currency_symbol": sym_of(code, self.ctx),
                "status": approval_status(o),
                "processed_by": full_name(o.created_by) or full_name(o.so_sales_person_id),
                "item_summary": summary,
                "remarks": o.so_remarks or "",
                "delivery_terms": o.so_cus_delivery_terms or "",
                "items": its,
            })
        return rows

    def _ship_common(self, shipments):
        cur_ids = self.shipment_currency_ids(shipments)
        paid = self.paid_map([s.id for s in shipments])
        items = self.shipment_items(shipments)
        return cur_ids, paid, items

    @staticmethod
    def ship_order_no(s):
        if s.s_order_code:
            return s.s_order_code
        for sc in s.s_schedules.all():
            if sc.sh_order_id and sc.sh_order_id.so_code:
                return sc.sh_order_id.so_code
        return ""

    def serialize_shipments(self, shipments):
        cur_ids, _paid, items = self._ship_common(shipments)
        rows = []
        for s in shipments:
            code = CurrencyConverter.resolve_code(cur_ids.get(s.id), self.ctx)
            amt = float(s.s_inv_amt or 0.0)
            its = items.get(s.id, [])
            for it in its:
                it["price_formatted"] = money(it["price"], code, self.ctx)
                it["amount_formatted"] = money(it["amount"], code, self.ctx)
            carrier = resolve_carrier(s)
            rows.append({
                "id": s.id,
                "shipment_no": s.s_code or "",
                "business_type": BUSINESS_TYPE,
                "order_no": self.ship_order_no(s),
                "ship_date": fmt_date(s.s_inv_date or s.created_date),
                "carrier": carrier,
                "amount": round(amt, 2),
                "amount_formatted": money(amt, code, self.ctx),
                "currency": code,
                "currency_symbol": sym_of(code, self.ctx),
                "status": approval_status(s),
                "processed_by": full_name(s.created_by),
                "item_summary": (f"{its[0]['description']}" + (f" +{len(its) - 1} more" if len(its) > 1 else "")) if its else "-",
                "details": {
                    "BL No": s.s_bl_no or "-",
                    "Container No": s.s_container_no or "-",
                    "Carrier / Mode": carrier,
                    "Departure Port": s.s_departure_port or "-",
                    "Arrival Port": s.s_arrival_port or "-",
                    "ETD": fmt_date(s.s_etd) or "-",
                    "ETA": fmt_date(s.s_eta) or "-",
                    "Invoice No": s.s_inv_no or "-",
                },
                "items": its,
            })
        return rows

    def serialize_invoices(self, shipments):
        cur_ids, paid, items = self._ship_common(shipments)
        rows = []
        for s in shipments:
            code = CurrencyConverter.resolve_code(cur_ids.get(s.id), self.ctx)
            amt = float(s.s_inv_amt or 0.0)
            total_paid = paid.get(s.id, 0.0)
            its = items.get(s.id, [])
            for it in its:
                it["price_formatted"] = money(it["price"], code, self.ctx)
                it["amount_formatted"] = money(it["amount"], code, self.ctx)
            rows.append({
                "id": s.id,
                "invoice_no": s.s_inv_no or "",
                "business_type": BUSINESS_TYPE,
                "shipment_id": s.s_code or "",
                "order_no": self.ship_order_no(s),
                "invoice_date": fmt_date(s.s_inv_date),
                "amount": round(amt, 2),
                "amount_formatted": money(amt, code, self.ctx),
                "paid_amount": round(total_paid, 2),
                "paid_amount_formatted": money(total_paid, code, self.ctx),
                "balance_amount": round(max(amt - total_paid, 0.0), 2),
                "balance_amount_formatted": money(max(amt - total_paid, 0.0), code, self.ctx),
                "currency": code,
                "currency_symbol": sym_of(code, self.ctx),
                "status": self.invoice_status(s, amt, total_paid),
                "processed_by": full_name(s.created_by),
                "details": {
                    "Shipment ID": s.s_code or "-",
                    "Order No": self.ship_order_no(s) or "-",
                    "Invoice Date": fmt_date(s.s_inv_date) or "-",
                    "Paid Amount": money(total_paid, code, self.ctx),
                    "Balance": money(max(amt - total_paid, 0.0), code, self.ctx),
                    "Carrier / Mode": resolve_carrier(s),
                    "BL No": s.s_bl_no or "-",
                },
                "items": its,
            })
        return rows

    # ---- paginated records ----
    def records(self, record_type, page=1, page_size=10, search=""):
        search = (search or "").strip()
        if record_type == "orders":
            qs = self.orders_qs()
            if search:
                qs = qs.filter(
                    Q(so_code__icontains=search) | Q(so_cus_pono__icontains=search) | Q(so_sup_scno__icontains=search)
                    | Q(so_cutomer_id__com_name__icontains=search) | Q(so_supplier_id__com_name__icontains=search)
                ).distinct()
            qs = qs.order_by("-so_order_date", "-id")
            serializer = self.serialize_orders
        elif record_type == "shipments":
            qs = self.shipments_qs()
            if search:
                qs = qs.filter(
                    Q(s_code__icontains=search) | Q(s_order_code__icontains=search) | Q(s_inv_no__icontains=search)
                    | Q(s_bl_no__icontains=search) | Q(forwarder__forwarder_name__icontains=search)
                    | Q(s_mother_vessel_id__forwarder_name__icontains=search)
                    | Q(s_mother_vessel__icontains=search)
                ).distinct()
            qs = qs.order_by("-s_inv_date", "-id")
            serializer = self.serialize_shipments
        elif record_type == "invoices":
            qs = self.invoices_qs()
            if search:
                qs = qs.filter(Q(s_inv_no__icontains=search) | Q(s_code__icontains=search) | Q(s_order_code__icontains=search)).distinct()
            qs = qs.order_by("-s_inv_date", "-id")
            serializer = self.serialize_invoices
        else:
            raise ValueError("record_type must be one of orders, shipments, invoices")

        page = max(1, int(page or 1))
        page_size = max(1, min(100, int(page_size or 10)))
        total = qs.count()
        start = (page - 1) * page_size
        rows = serializer(list(qs[start:start + page_size]))
        return {
            "record_type": record_type,
            "page": page,
            "page_size": page_size,
            "total_records": total,
            "total_pages": max(1, -(-total // page_size)),
            "data": rows,
        }

    # ---- KPI ----
    def available_years(self):
        max_yr = timezone.now().year + 2
        years = set()
        for d in self.orders_qs(False).values_list("so_order_date", flat=True):
            if d and 1990 <= d.year <= max_yr:
                years.add(d.year)
        for d in self.shipments_qs(False).values_list("s_inv_date", flat=True):
            if d and 1990 <= d.year <= max_yr:
                years.add(d.year)
        return sorted(years, reverse=True)

    def _in_period(self, d, kind, year):
        if d is None:
            return False
        if kind == "all":
            return True
        if kind == "year":
            return d.year == year
        return d.year == year and d <= self.today  # ytd

    def kpis(self, period):
        kind, year = parse_period(period)
        orders = list(self.orders_qs(False))
        order_totals = self.order_totals([o.id for o in orders])
        ships = list(self.shipments_qs(False))
        cur_ids = self.shipment_currency_ids(ships)

        def bucket():
            return defaultdict(lambda: {"raw": 0.0, "count": 0})

        ob, sb, ib = bucket(), bucket(), bucket()
        o_cnt = s_cnt = i_cnt = 0
        prev_o = prev_s = prev_i = 0
        for o in orders:
            d = to_d(o.so_order_date)
            if self._in_period(d, kind, year):
                code = CurrencyConverter.resolve_code(o.so_cus_currency, self.ctx)
                ob[code]["raw"] += order_totals.get(o.id, 0.0)
                ob[code]["count"] += 1
                o_cnt += 1
            elif kind != "all" and d and d.year == year - 1:
                prev_o += 1
        for s in ships:
            d = to_d(s.s_inv_date)
            code = CurrencyConverter.resolve_code(cur_ids.get(s.id), self.ctx)
            amt = float(s.s_inv_amt or 0.0)
            has_inv = bool((s.s_inv_no or "").strip())
            if self._in_period(d, kind, year):
                sb[code]["raw"] += amt
                sb[code]["count"] += 1
                s_cnt += 1
                if has_inv:
                    ib[code]["raw"] += amt
                    ib[code]["count"] += 1
                    i_cnt += 1
            elif kind != "all" and d and d.year == year - 1:
                prev_s += 1
                if has_inv:
                    prev_i += 1

        def breakdown(b):
            out = []
            for code, v in sorted(b.items(), key=lambda x: x[1]["raw"], reverse=True):
                out.append({
                    "currency": code,
                    "currency_symbol": sym_of(code, self.ctx),
                    "raw_value": round(v["raw"], 2),
                    "formatted_value": money(v["raw"], code, self.ctx),
                    "order_count": v["count"],
                })
            return out

        def trend(cur, prev):
            if kind == "all" or not prev:
                return None
            return round((cur - prev) / prev * 100.0, 1)

        last = max(((to_d(o.so_order_date), o.so_code) for o in orders if o.so_order_date), default=None, key=lambda x: x[0])
        return {
            "period": kind if kind != "year" else str(year),
            "total_orders": {"count": o_cnt, "trend": trend(o_cnt, prev_o), "currency_breakdown": breakdown(ob)},
            "shipments": {"count": s_cnt, "trend": trend(s_cnt, prev_s), "currency_breakdown": breakdown(sb)},
            "invoices": {"count": i_cnt, "trend": trend(i_cnt, prev_i), "currency_breakdown": breakdown(ib)},
            "last_order": {
                "date": last[0].strftime("%d %b %Y") if last else "N/A",
                "order_no": (last[1] or "N/A") if last else "N/A",
            },
        }

    # ---- Analytics ----
    def payments_overview(self):
        invs = list(self.invoices_qs(False))
        cur_ids = self.shipment_currency_ids(invs)
        paid = self.paid_map([s.id for s in invs])
        agg = defaultdict(lambda: {"paid": 0.0, "pending": 0.0, "overdue": 0.0})
        for s in invs:
            code = CurrencyConverter.resolve_code(cur_ids.get(s.id), self.ctx)
            amt = float(s.s_inv_amt or 0.0)
            p = min(paid.get(s.id, 0.0), amt) if amt > 0 else paid.get(s.id, 0.0)
            rem = max(amt - paid.get(s.id, 0.0), 0.0)
            agg[code]["paid"] += p
            if rem > 0:
                d = to_d(s.s_inv_date)
                if d and (self.today - d).days > self.credit_days:
                    agg[code]["overdue"] += rem
                else:
                    agg[code]["pending"] += rem
        out = {}
        for code, v in sorted(agg.items()):
            total = v["pending"] + v["overdue"]
            out[code] = {
                "currency": code,
                "currency_symbol": sym_of(code, self.ctx),
                "paid": round(v["paid"], 2),
                "paid_formatted": money(v["paid"], code, self.ctx),
                "pending": round(v["pending"], 2),
                "pending_formatted": money(v["pending"], code, self.ctx),
                "overdue": round(v["overdue"], 2),
                "overdue_formatted": money(v["overdue"], code, self.ctx),
                "total_receivables": round(total, 2),
                "total_receivables_formatted": money(total, code, self.ctx),
            }
        return out

    def business_trend(self):
        today = self.today
        months = []
        y, m = today.year, today.month
        for _ in range(12):
            months.append((y, m))
            m -= 1
            if m == 0:
                y, m = y - 1, 12
        months.reverse()
        first = date(months[0][0], months[0][1], 1)
        idx = {ym: i for i, ym in enumerate(months)}
        labels = [date(yy, mm, 1).strftime("%b %y") for yy, mm in months]
        data = defaultdict(lambda: [{"name": l, "orders": 0.0, "payments": 0.0} for l in labels])

        orders = list(self.orders_qs(False).filter(so_order_date__gte=first))
        totals = self.order_totals([o.id for o in orders])
        for o in orders:
            d = to_d(o.so_order_date)
            if d and (d.year, d.month) in idx:
                code = CurrencyConverter.resolve_code(o.so_cus_currency, self.ctx)
                data[code][idx[(d.year, d.month)]]["orders"] += totals.get(o.id, 0.0)

        ships = list(self.shipments_qs(False))
        cur_ids = self.shipment_currency_ids(ships)
        ship_by_id = {s.id: s for s in ships}
        pays = not_deleted(TblCommissionrecieve.objects.filter(cr_shipment_id__in=list(ship_by_id), cr_date__date__gte=first))
        for sid, amt, cr_date in pays.values_list("cr_shipment_id", "cr_shipment_amount", "cr_date"):
            d = to_d(cr_date)
            if d and (d.year, d.month) in idx:
                code = CurrencyConverter.resolve_code(cur_ids.get(sid), self.ctx)
                data[code][idx[(d.year, d.month)]]["payments"] += float(amt or 0.0)
        return {code: [{"name": r["name"], "orders": round(r["orders"], 2), "payments": round(r["payments"], 2)} for r in rows]
                for code, rows in data.items()}

    def top_products(self, period):
        kind, year = parse_period(period)
        qs = TblOrderDetails.objects.filter(**{f"agen_trad_po_id__{self.cfg['order_field']}": self.party}).exclude(
            agen_trad_po_id__deleted=True
        ).select_related("product_id", "agen_trad_po_id")
        agg = {}
        for d in qs:
            if not d.product_id or not d.agen_trad_po_id:
                continue
            od = to_d(d.agen_trad_po_id.so_order_date)
            if not self._in_period(od, kind, year):
                continue
            code = CurrencyConverter.resolve_code(d.agen_trad_po_id.so_cus_currency, self.ctx)
            row = agg.setdefault((d.product_id.id, code), {"product_name": d.product_id.p_name, "currency": code, "qty_sold": 0.0, "amount": 0.0})
            q, p = float(d.quantity or 0.0), float(d.price or 0.0)
            row["qty_sold"] += q
            row["amount"] += q * p
        per_cur = defaultdict(list)
        for row in agg.values():
            per_cur[row["currency"]].append(row)
        out = []
        for code, rows in per_cur.items():
            rows.sort(key=lambda r: r["amount"], reverse=True)
            for r in rows[:10]:
                out.append({
                    "product_name": r["product_name"],
                    "currency": code,
                    "currency_symbol": sym_of(code, self.ctx),
                    "qty_sold": round(r["qty_sold"], 2),
                    "amount": round(r["amount"], 2),
                    "amount_formatted": money(r["amount"], code, self.ctx),
                })
        return out

    # ---- full financials payload ----
    def financials(self, period="ytd"):
        years = self.available_years()
        cur_year = timezone.now().year
        latest = {
            "latest_orders": self.records("orders", 1, 5)["data"],
            "recent_shipments": self.records("shipments", 1, 5)["data"],
            "recent_invoices": self.records("invoices", 1, 5)["data"],
        }
        kp = self.kpis(period)
        pay_ov = self.payments_overview()
        trend = self.business_trend()
        currencies = sorted({c["currency"] for k in ("total_orders", "shipments", "invoices") for c in kp[k]["currency_breakdown"]})
        kp["payment_breakdown_by_currency"] = pay_ov
        return {
            "kpi_cards": kp,
            "current_year": cur_year,
            "available_years": years,
            "currencies": currencies,
            **latest,
            "payments_overview": pay_ov,
            "payment_breakdown_by_currency": pay_ov,
            "business_trend": {"by_currency": trend},
            "top_products": self.top_products(period),
        }

    # ---- notes ----
    def notes(self):
        out = []
        for n in AccountNote.objects.filter(account=self.party, role=self.role, deleted=False).select_related("created_by"):
            out.append({
                "id": n.id,
                "content": n.content,
                "author": full_name(n.created_by) or "System",
                "date": timezone.localtime(n.created_date).strftime("%d %b %Y, %I:%M %p"),
                "type": "note",
            })
        po = self.payments_overview()
        label = "receivables" if self.role == "customer" else "payable"
        for code, v in po.items():
            if v["total_receivables"] > 0:
                out.append({
                    "content": f"System Alert: Outstanding {label} balance is {money(v['total_receivables'], code, self.ctx)} ({code}).",
                    "author": "Finance System", "date": "Today", "type": "system",
                })
            if v["overdue"] > 0:
                out.append({
                    "content": f"Overdue Alert: Overdue amount is {money(v['overdue'], code, self.ctx)} ({code}), exceeding the {self.credit_days} credit days limit.",
                    "author": "System Alert", "date": "Today", "type": "system",
                })
        return out


# ---------------------------------------------------------------------------
# Generic API views (customer / supplier subclasses only set ROLE)
# ---------------------------------------------------------------------------
class _BaseOverviewView(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]
    ROLE = "customer"

    def get_party(self, request):
        key = f"{self.ROLE}_id"
        pid = request.data.get(key) or request.data.get("account_id")
        try:
            pid = int(pid)
        except (TypeError, ValueError):
            return None, Response({"success": False, "message": f"{key} is required."}, status=status.HTTP_400_BAD_REQUEST)
        party = TblMasterCompanydetails.objects.filter(pk=pid).exclude(deleted=True).first()
        if not party:
            return None, Response({"success": False, "message": f"{self.ROLE.capitalize()} {pid} not found."}, status=status.HTTP_404_NOT_FOUND)
        return party, None


class _BaseFinancialsView(_BaseOverviewView):
    def post(self, request, *args, **kwargs):
        party, err = self.get_party(request)
        if err:
            return err
        engine = OverviewEngine(party, self.ROLE)
        payload = engine.financials(request.data.get("period") or "ytd")
        return Response({"success": True, "message": f"{self.ROLE.capitalize()} financials retrieved successfully.", **payload})


class _BaseRecordsView(_BaseOverviewView):
    def post(self, request, *args, **kwargs):
        party, err = self.get_party(request)
        if err:
            return err
        record_type = str(request.data.get("record_type") or "orders").lower()
        try:
            res = OverviewEngine(party, self.ROLE).records(
                record_type, request.data.get("page", 1), request.data.get("page_size", 10), request.data.get("search", "")
            )
        except ValueError as e:
            return Response({"success": False, "message": str(e)}, status=status.HTTP_400_BAD_REQUEST)
        return Response({"success": True, "data": res})


class _BaseNotesView(_BaseOverviewView):
    def post(self, request, *args, **kwargs):
        party, err = self.get_party(request)
        if err:
            return err
        content = str(request.data.get("content") or "").strip()
        if content:
            AccountNote.objects.create(account=party, role=self.ROLE, content=content, created_by=request.user)
        return Response({"success": True, "message": "Note saved." if content else "Notes retrieved.",
                         "notes": OverviewEngine(party, self.ROLE).notes()})


class CustomerOverviewFinancialsV2APIView(_BaseFinancialsView):
    ROLE = "customer"


class SupplierOverviewFinancialsV2APIView(_BaseFinancialsView):
    ROLE = "supplier"


class CustomerOverviewRecordsAPIView(_BaseRecordsView):
    ROLE = "customer"


class SupplierOverviewRecordsAPIView(_BaseRecordsView):
    ROLE = "supplier"


class CustomerOverviewNotesAPIView(_BaseNotesView):
    ROLE = "customer"


class SupplierOverviewNotesAPIView(_BaseNotesView):
    ROLE = "supplier"
