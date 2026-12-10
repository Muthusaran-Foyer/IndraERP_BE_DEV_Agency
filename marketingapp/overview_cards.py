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
    @classmethod
    def get_currency_map(cls):
        rates = {}
        for c in TblCurrencyMaster.objects.filter(deleted=False):
            try:
                rate = float(c.conversion_factor or 1.0)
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


class CustomerOverviewCardsRequestSerializer(serializers.Serializer):
    customer_id = serializers.IntegerField(required=False, allow_null=True)
    customerId = serializers.IntegerField(required=False, allow_null=True)
    industry_type = serializers.CharField(required=False, allow_blank=True, default="all")
    from_date = serializers.DateField(required=False, allow_null=True)
    fromDate = serializers.DateField(required=False, allow_null=True)
    to_date = serializers.DateField(required=False, allow_null=True)
    toDate = serializers.DateField(required=False, allow_null=True)


class SupplierOverviewCardsRequestSerializer(serializers.Serializer):
    supplier_id = serializers.IntegerField(required=False, allow_null=True)
    supplierId = serializers.IntegerField(required=False, allow_null=True)
    industry_type = serializers.CharField(required=False, allow_blank=True, default="all")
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

        rates = CurrencyConverter.get_currency_map()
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
            for o in ag_orders:
                o_d = to_date(o.so_order_date)
                if not o_d:
                    continue
                rate = CurrencyConverter.get_rate(rates, o.so_cus_currency)
                lines = TblOrderDetails.objects.filter(agen_trad_po_id=o)
                line_val = sum(float(l.quantity or 0.0) * float(l.price or 0.0) for l in lines) * rate

                if start_d <= o_d <= end_d:
                    orders_curr_count += 1
                    orders_curr_val += line_val
                    m_k = o_d.strftime("%Y-%m")
                    if m_k in monthly_map:
                        monthly_map[m_k]["orders"]["count"] += 1
                        monthly_map[m_k]["orders"]["amount"] += line_val
                elif prev_start_d <= o_d <= prev_end_d:
                    orders_prev_count += 1
                    orders_prev_val += line_val

            ag_order_codes = list(ag_orders.values_list("so_code", flat=True))
            ag_ships = TblShipmentHeader.objects.filter(
                Q(s_cust_sup=customer) | Q(s_order_code__in=ag_order_codes)
            ).exclude(deleted=True).distinct()

            for s in ag_ships:
                s_d = to_date(s.s_inv_date)
                if not s_d:
                    continue
                ship_val = float(s.s_inv_amt or 0.0)
                is_realized = bool(s.s_commission_recieved_status)

                if start_d <= s_d <= end_d:
                    ships_curr_count += 1
                    ships_curr_val += ship_val
                    m_k = s_d.strftime("%Y-%m")
                    if m_k in monthly_map:
                        monthly_map[m_k]["shipments"]["count"] += 1
                        monthly_map[m_k]["shipments"]["amount"] += ship_val

                    if s.s_inv_no:
                        inv_curr_count += 1
                        inv_curr_val += ship_val
                        if m_k in monthly_map:
                            monthly_map[m_k]["invoices"]["count"] += 1
                            monthly_map[m_k]["invoices"]["amount"] += ship_val

                    if is_realized:
                        pay_curr_val += ship_val
                        if m_k in monthly_map:
                            monthly_map[m_k]["payments"]["count"] += 1
                            monthly_map[m_k]["payments"]["amount"] += ship_val
                    else:
                        outstanding_val += ship_val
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
                "amount_formatted": format_inr(orders_curr_val),
                "trend_percentage": abs(order_trend),
                "trend_is_positive": order_trend >= 0
            },
            {
                "id": "shipments",
                "title": "SHIPMENTS",
                "count": ships_curr_count,
                "amount": round(ships_curr_val, 2),
                "amount_formatted": format_inr(ships_curr_val),
                "trend_percentage": abs(ship_trend),
                "trend_is_positive": ship_trend >= 0
            },
            {
                "id": "invoices",
                "title": "INVOICES",
                "count": inv_curr_count,
                "amount": round(inv_curr_val, 2),
                "amount_formatted": format_inr(inv_curr_val),
                "trend_percentage": abs(inv_trend),
                "trend_is_positive": inv_trend >= 0
            },
            {
                "id": "payments_received",
                "title": "PAYMENTS RECEIVED",
                "amount": round(pay_curr_val, 2),
                "amount_formatted": format_inr(pay_curr_val),
                "subtext": f"{realized_pct}% Realized",
                "realized_percentage": realized_pct,
                "trend_percentage": abs(pay_trend),
                "trend_is_positive": pay_trend >= 0
            },
            {
                "id": "outstanding_balance",
                "title": "OUTSTANDING BALANCE",
                "amount": round(outstanding_val, 2),
                "amount_formatted": format_inr(outstanding_val),
                "subtext": f"Overdue: {format_inr(overdue_val)}",
                "overdue_amount": round(overdue_val, 2),
                "overdue_amount_formatted": format_inr(overdue_val)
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
                    "amount_formatted": format_inr(item["orders"]["amount"])
                },
                "shipments": {
                    "count": item["shipments"]["count"],
                    "amount": round(item["shipments"]["amount"], 2),
                    "amount_formatted": format_inr(item["shipments"]["amount"])
                },
                "invoices": {
                    "count": item["invoices"]["count"],
                    "amount": round(item["invoices"]["amount"], 2),
                    "amount_formatted": format_inr(item["invoices"]["amount"])
                },
                "payments": {
                    "count": item["payments"]["count"],
                    "amount": round(item["payments"]["amount"], 2),
                    "amount_formatted": format_inr(item["payments"]["amount"])
                },
                "outstanding": {
                    "amount": round(item["outstanding"]["amount"], 2),
                    "amount_formatted": format_inr(item["outstanding"]["amount"])
                }
            })

        return Response({
            "success": True,
            "message": "Customer 360 overview cards and monthly breakdown retrieved successfully.",
            "customer_id": customer_id,
            "industry_type": industry_type,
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

        rates = CurrencyConverter.get_currency_map()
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
            for o in ag_pos:
                o_d = to_date(o.so_order_date)
                if not o_d:
                    continue
                rate = CurrencyConverter.get_rate(rates, o.so_cus_currency)
                lines = TblOrderDetails.objects.filter(agen_trad_po_id=o)
                p_val = sum(float(l.quantity or 0.0) * float(l.price or 0.0) for l in lines) * rate

                if start_d <= o_d <= end_d:
                    pos_curr_count += 1
                    pos_curr_val += p_val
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
            ag_ships = TblShipmentHeader.objects.filter(ag_ships_q).exclude(deleted=True).distinct()

            for s in ag_ships:
                s_d = to_date(s.s_inv_date)
                if not s_d:
                    continue
                ship_val = float(s.s_inv_amt or 0.0)
                is_cleared = bool(s.s_commission_recieved_status)

                if start_d <= s_d <= end_d:
                    ships_curr_count += 1
                    ships_curr_val += ship_val
                    m_k = s_d.strftime("%Y-%m")
                    if m_k in monthly_map:
                        monthly_map[m_k]["inward_shipments"]["count"] += 1
                        monthly_map[m_k]["inward_shipments"]["amount"] += ship_val

                    dn_count = TblGeneratedebitnote.objects.filter(dn_shipment_id=s).exclude(deleted=True).count()
                    if s.s_inv_no or dn_count > 0:
                        inv_curr_count += max(1, dn_count)
                        inv_curr_val += ship_val
                        if m_k in monthly_map:
                            monthly_map[m_k]["vendor_invoices"]["count"] += max(1, dn_count)
                            monthly_map[m_k]["vendor_invoices"]["amount"] += ship_val

                    if is_cleared:
                        pay_curr_val += ship_val
                        if m_k in monthly_map:
                            monthly_map[m_k]["payments_made"]["count"] += 1
                            monthly_map[m_k]["payments_made"]["amount"] += ship_val
                    else:
                        outstanding_val += ship_val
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
                "amount_formatted": format_inr(pos_curr_val),
                "trend_percentage": abs(po_trend),
                "trend_is_positive": po_trend >= 0
            },
            {
                "id": "inward_shipments",
                "title": "INWARD SHIPMENTS",
                "count": ships_curr_count,
                "amount": round(ships_curr_val, 2),
                "amount_formatted": format_inr(ships_curr_val),
                "trend_percentage": abs(ship_trend),
                "trend_is_positive": ship_trend >= 0
            },
            {
                "id": "vendor_invoices",
                "title": "VENDOR INVOICES",
                "count": inv_curr_count,
                "amount": round(inv_curr_val, 2),
                "amount_formatted": format_inr(inv_curr_val),
                "trend_percentage": abs(inv_trend),
                "trend_is_positive": inv_trend >= 0
            },
            {
                "id": "payments_made",
                "title": "PAYMENTS MADE",
                "amount": round(pay_curr_val, 2),
                "amount_formatted": format_inr(pay_curr_val),
                "subtext": f"{cleared_pct}% Cleared",
                "cleared_percentage": cleared_pct,
                "trend_percentage": abs(pay_trend),
                "trend_is_positive": pay_trend >= 0
            },
            {
                "id": "payable_outstanding",
                "title": "PAYABLE OUTSTANDING",
                "amount": round(outstanding_val, 2),
                "amount_formatted": format_inr(outstanding_val),
                "subtext": f"Overdue: {format_inr(overdue_val)}",
                "overdue_amount": round(overdue_val, 2),
                "overdue_amount_formatted": format_inr(overdue_val)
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
                    "amount_formatted": format_inr(item["pos"]["amount"])
                },
                "inward_shipments": {
                    "count": item["inward_shipments"]["count"],
                    "amount": round(item["inward_shipments"]["amount"], 2),
                    "amount_formatted": format_inr(item["inward_shipments"]["amount"])
                },
                "vendor_invoices": {
                    "count": item["vendor_invoices"]["count"],
                    "amount": round(item["vendor_invoices"]["amount"], 2),
                    "amount_formatted": format_inr(item["vendor_invoices"]["amount"])
                },
                "payments_made": {
                    "count": item["payments_made"]["count"],
                    "amount": round(item["payments_made"]["amount"], 2),
                    "amount_formatted": format_inr(item["payments_made"]["amount"])
                },
                "payable_outstanding": {
                    "amount": round(item["payable_outstanding"]["amount"], 2),
                    "amount_formatted": format_inr(item["payable_outstanding"]["amount"])
                }
            })

        return Response({
            "success": True,
            "message": "Supplier 360 overview cards and monthly breakdown retrieved successfully.",
            "supplier_id": supplier_id,
            "industry_type": industry_type,
            "cards": cards,
            "monthly_creation_breakdown": monthly_breakdown
        }, status=status.HTTP_200_OK)
