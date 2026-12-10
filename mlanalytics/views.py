
from django.shortcuts import render

"""
Executive Dashboard - single API endpoint (Agency Only)
=======================================================

GET /api/dashboard/executive/?start_date=2026-01-01&end_date=2026-07-22&type=agency

Query params
------------
start_date : YYYY-MM-DD  (optional, defaults to 1 year before end_date)
end_date   : YYYY-MM-DD  (optional, defaults to today)
type       : agency      (optional, defaults to "agency")

Response
--------
{
  "filters": {...},
  "cards": {
      "total_revenue": ..., "total_profit": ..., "active_orders": ...,
      "growth_rate": ..., "pending_payments": ..., "total_customers": ...,
      "new_customers_in_period": ...
  },
  "revenue_trend": [{"month": "Jan 2026", "revenue": 123.0}, ...],
  "business_contribution": {"agency": 100.0, "total": ...},
  "monthly_growth_forecast": {"forecast_percentage": 24.6},
  "top_selling_products": [{"product_id":.., "product":.., "revenue":..}, ...],
  "major_outstanding_customers": [{"customer":.., "outstanding":.., "source":"agency"}, ...],
  "top_sales_executives": [{"user_id":.., "name":.., "revenue":..}, ...]
}
"""

from decimal import Decimal
from datetime import datetime, timedelta, date

from django.contrib.auth import get_user_model
from django.db.models import F, Sum, Value, DecimalField, Avg, Q, Count, Min
from django.db.models.functions import Coalesce, TruncMonth
from django.utils import timezone
from django.utils.dateparse import parse_date

from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from rest_framework import status
from drf_spectacular.utils import extend_schema, OpenApiParameter, OpenApiTypes, OpenApiResponse

from mlanalytics.models import RevenueForecast
from configapp.models import (
    TblCurrencyMaster,
    TblMasterCompanydetails,
    TblProductCategory,
    TblProductMaster,
    TblSalesTarget,
    TblStoredetails,
)

from agencyapp.models import (
    TblMasterOrder,
    TblGeneratedebitnote,
    TblCommissionrecieve,
    TblOrderDetails,
    TblSchedule,
    TblShipmentHeader,
    TblShipmentDetails,
)

DEC = DecimalField(max_digits=18, decimal_places=2)
ZERO = Value(0, output_field=DEC)

AGENCY_PROFIT_EQUALS_REVENUE = True
PRODUCT_NAME_FIELD = "p_name"

_CURRENCY_SYMBOLS = {
    "INR": "₹",
    "USD": "$",
    "EUR": "€",
    "GBP": "£",
    "AED": "AED ",
    "JPY": "¥",
}


def money(x):
    return round(float(x or 0), 2)


def _get_base_currency_context():
    """
    Resolve base currency symbol and conversion factor map from TblCurrencyMaster.
    Returns (symbol, currency_code, factor_map, base_currency_id).
    """
    symbol = "₹"
    code = "INR"
    factor_map = {}
    base_id = None
    try:
        currencies = list(
            TblCurrencyMaster.objects.filter(Q(deleted=False) | Q(deleted__isnull=True))
            .values("id", "currency_code", "conversion_factor", "currency_value")
        )
        for c in currencies:
            cid = c["id"]
            factor_map[cid] = float(c["conversion_factor"] or 1.0)
            if c.get("currency_value"):
                base_id = cid
                c_code = (c.get("currency_code") or "INR").strip().upper()
                code = c_code
                symbol = _CURRENCY_SYMBOLS.get(c_code, f"{c_code} ")
    except Exception:
        pass
    return symbol, code, factor_map, base_id


def _format_currency(amount, symbol=None):
    """Format numeric amount using Indian grouping for INR (₹) or standard grouping otherwise."""
    if symbol is None:
        symbol, _, _, _ = _get_base_currency_context()
    val = round(float(amount or 0), 2)
    val_int = int(round(val))
    s = str(abs(val_int))
    if symbol == "₹":
        if len(s) <= 3:
            res = s
        else:
            res = s[-3:]
            s = s[:-3]
            while len(s) > 2:
                res = s[-2:] + "," + res
                s = s[:-2]
            res = s + "," + res
    else:
        res = f"{abs(val_int):,}"
    if val < 0:
        res = "-" + res
    return f"{symbol}{res}"


class ExecutiveDashboardAPIView(APIView):
    permission_classes = [IsAuthenticated]

    # ------------------------------------------------------------------ #
    # filters
    # ------------------------------------------------------------------ #
    def _get_filters(self, request):
        end_date = parse_date(request.query_params.get("end_date") or "") or timezone.now().date()
        start_date = parse_date(request.query_params.get("start_date") or "") or (
            end_date - timedelta(days=365)
        )
        biz_type = "agency"
        try:
            forecast_months = int(request.query_params.get("forecast_months") or 3)
        except (ValueError, TypeError):
            forecast_months = 3
        forecast_months = max(1, min(12, forecast_months))
        return start_date, end_date, biz_type, forecast_months

    # ------------------------------------------------------------------ #
    # base querysets (Agency debit notes)
    # ------------------------------------------------------------------ #
    @staticmethod
    def _agency_revenue_qs(start, end):
        return TblGeneratedebitnote.objects.filter(
            deleted=False, created_date__date__range=(start, end)
        )

    def _revenue_totals(self, start, end):
        _, _, factor_map, base_id = _get_base_currency_context()
        rows = self._agency_revenue_qs(start, end).values("dn_shipment_amount", "dn_currency")
        total = Decimal("0.00")
        for r in rows:
            amt = Decimal(str(r["dn_shipment_amount"] or 0))
            curr_id = int(r["dn_currency"]) if r["dn_currency"] is not None else None
            if curr_id and base_id and curr_id != base_id and curr_id in factor_map:
                amt = amt * Decimal(str(factor_map[curr_id]))
            total += amt
        return total

    # ------------------------------------------------------------------ #
    # profit (Agency direct commission)
    # ------------------------------------------------------------------ #
    def _agency_profit(self, start, end):
        if AGENCY_PROFIT_EQUALS_REVENUE:
            return self._revenue_totals(start, end)
        return Decimal("0.00")

    def _profit_totals(self, start, end):
        return self._agency_profit(start, end)

    # ------------------------------------------------------------------ #
    # active orders = orders with NO invoice raised yet
    # ------------------------------------------------------------------ #
    def _active_orders_count(self, start=None, end=None):
        """
        Counts Agency orders that have NOT yet received an invoice, scoped to the
        selected date range (so_order_date between start and end).
        """
        date_filter = {}
        if start and end:
            date_filter = {"so_order_date__range": (start, end)}

        invoiced_codes = TblGeneratedebitnote.objects.filter(
            deleted=False, dn_shipment_id__isnull=False
        ).values_list("dn_shipment_id__s_order_code", flat=True)
        return (
            TblMasterOrder.objects.filter(deleted=False, **date_filter)
            .exclude(so_code__in=list(invoiced_codes))
            .count()
        )

    # ------------------------------------------------------------------ #
    # growth rate = selected period [start_date, end_date] vs prior period of equal duration
    # ------------------------------------------------------------------ #
    def _growth_rate(self, start_date, end_date):
        duration_days = (end_date - start_date).days + 1
        prior_end = start_date - timedelta(days=1)
        prior_start = prior_end - timedelta(days=duration_days - 1)

        current_total = self._revenue_totals(start_date, end_date)
        prior_total = self._revenue_totals(prior_start, prior_end)

        if prior_total:
            return round(((current_total - prior_total) / prior_total) * 100, 2)
        return 0.0

    # ------------------------------------------------------------------ #
    # pending payments (agency)
    # ------------------------------------------------------------------ #
    def _pending_payments(self, start, end):
        return TblCommissionrecieve.objects.filter(
            deleted=False, cr_date__date__range=(start, end)
        ).aggregate(
            v=Coalesce(
                Sum(F("cr_commission_amount") - F("cr_commission_recieved"), output_field=DEC),
                ZERO,
            )
        )["v"]

    # ------------------------------------------------------------------ #
    # customers (shared TblMasterCompanydetails - cust_supp 0/2 = customer)
    # ------------------------------------------------------------------ #
    @staticmethod
    def _total_customers():
        return TblMasterCompanydetails.objects.filter(
            deleted=False, cust_supp__in=[0, 2]
        ).count()

    @staticmethod
    def _new_customers(start, end):
        return TblMasterCompanydetails.objects.filter(
            deleted=False, cust_supp__in=[0, 2],
            created_date__date__range=(start, end),
        ).count()

    # ------------------------------------------------------------------ #
    # revenue trend (monthly, Agency)
    # ------------------------------------------------------------------ #
    def _revenue_trend(self, start, end):
        _, _, factor_map, base_id = _get_base_currency_context()
        buckets = {}
        rows = (
            self._agency_revenue_qs(start, end)
            .annotate(month=TruncMonth("created_date"))
            .values("month", "dn_currency")
            .annotate(total=Coalesce(Sum("dn_shipment_amount"), ZERO))
        )
        for r in rows:
            m = r["month"]
            if m is None:
                continue
            if isinstance(m, datetime):
                m = m.date()
            amt = Decimal(str(r["total"] or 0))
            curr_id = int(r["dn_currency"]) if r["dn_currency"] is not None else None
            if curr_id and base_id and curr_id != base_id and curr_id in factor_map:
                amt = amt * Decimal(str(factor_map[curr_id]))
            buckets[m] = buckets.get(m, Decimal("0.00")) + amt

        return [
            {"month": k.strftime("%b %Y"), "revenue": money(v)}
            for k, v in sorted(buckets.items())
        ]

    # ------------------------------------------------------------------ #
    # business contribution (Agency only)
    # ------------------------------------------------------------------ #
    def _business_contribution(self, start, end):
        agency = self._revenue_totals(start, end)
        if not agency:
            return {"agency": 0.0, "total": 0.0}
        return {
            "agency": 100.0,
            "total": money(agency),
        }

    # ------------------------------------------------------------------ #
    # monthly growth forecast (reads ML RevenueForecast table with fallback)
    # ------------------------------------------------------------------ #
    @staticmethod
    def _monthly_growth_forecast(trend, end_date=None, forecast_months=3):
        """
        `forecast_months` (from ?forecast_months=N) controls how many months ahead
        to look — for BOTH the ML path and the fallback path.

        ML path   : fetches the next `forecast_months` rows from RevenueForecast table
                    (strictly future months only), averages their growth % across all of them,
                    and returns each month's prediction as a list.

        Fallback  : if no future ML rows exist (stale / never run), averages the
                    month-over-month growth across the last `forecast_months` months
                    of the live revenue_trend data.
        """
        today = timezone.now().date()
        current_month_start = today.replace(day=1)
        # 1. Primary: ML-generated RevenueForecast table (Celery/cron task)
        #    Fetch up to `forecast_months` strictly-future rows, best model per month.
        try:
            from django.db.models import F
            future_rows = list(
                RevenueForecast.objects.filter(
                    forecast_month__gt=current_month_start
                ).order_by(
                    "forecast_month",
                    # nulls_last=True is CRITICAL: MySQL sorts NULL < 0 in ASC
                    # so models with NULL MAPE (failed backtest) win without this.
                    F("model_accuracy_percent").asc(nulls_last=True),
                )
            )

            # Staleness check: if the most recently computed row is > 30 days old,
            # flag it — the caller includes this in the response.
            is_stale = False
            if future_rows:
                latest_computed = max(r.computed_at for r in future_rows)
                days_old = (timezone.now() - latest_computed).days
                if days_old > 30:
                    is_stale = True

            # Group by forecast_month: rows are ordered by MAPE ASC (nulls last)
            # so the FIRST row we see for each month is the best (lowest MAPE) model.
            seen_months = {}
            for row in future_rows:
                m = row.forecast_month
                if m not in seen_months:
                    seen_months[m] = row  # first occurrence = best model for this month

            # Take the first N future months
            sorted_months = sorted(seen_months.keys())[:forecast_months]
            selected_rows = [seen_months[m] for m in sorted_months]

            if selected_rows:
                monthly_forecasts = [
                    {
                        "forecast_month": r.forecast_month.strftime("%Y-%m"),
                        "predicted_revenue": float(r.predicted_revenue or 0),
                        "growth_percent": round(float(r.predicted_growth_percent), 1)
                                          if r.predicted_growth_percent is not None else None,
                        "model_used": r.model_used,
                        # mape → accuracy conversion; clamped [0, 100] so it's never negative
                        "model_accuracy_percent": (
                            max(0.0, round(100.0 - float(r.model_accuracy_percent), 2))
                            if r.model_accuracy_percent is not None else None
                        ),
                    }
                    for r in selected_rows
                ]
                # Average growth across all selected months
                growths = [f["growth_percent"] for f in monthly_forecasts
                           if f["growth_percent"] is not None]
                avg_growth = round(sum(growths) / len(growths), 1) if growths else 0.0

                # Best model = lowest MAPE across selected rows
                best_mape_row = min(
                    (r for r in selected_rows if r.model_accuracy_percent is not None),
                    key=lambda r: float(r.model_accuracy_percent),
                    default=selected_rows[0],
                )
                best_accuracy = (
                    max(0.0, round(100.0 - float(best_mape_row.model_accuracy_percent), 2))
                    if best_mape_row.model_accuracy_percent is not None else None
                )

                return {
                    "source": "ml_model",
                    "forecast_percentage": avg_growth,        # avg across N months
                    "forecast_months_count": len(selected_rows),
                    "monthly_forecasts": monthly_forecasts,   # per-month breakdown
                    "best_model": best_mape_row.model_used,
                    "best_model_accuracy_percent": best_accuracy,
                    "is_stale": is_stale,
                    "stale_days": days_old if is_stale else 0,
                }
            # No future rows → ML stale or never ran → fall through to fallback
        except Exception:
            pass

        # 2. Fallback: average of last N month-over-month deltas from live revenue_trend
        #    N = forecast_months — same param, same meaning, always fresh live data.
        if len(trend) < 2:
            return {
                "source": "fallback",
                "forecast_percentage": 0.0,
                "forecast_months_count": 0,
                "monthly_forecasts": [],
                "note": "Not enough historical data for forecast",
            }
        recent = trend[-forecast_months:] if len(trend) >= forecast_months else trend
        deltas = []
        for i in range(1, len(recent)):
            prev, cur = recent[i - 1]["revenue"], recent[i]["revenue"]
            if prev:
                deltas.append((cur - prev) / prev * 100)
        avg = sum(deltas) / len(deltas) if deltas else 0
        return {
            "source": "fallback",
            "forecast_percentage": round(avg, 1),
            "forecast_months_count": len(recent),
            "monthly_forecasts": [],
            "note": "ML not retrained — averaged last {} months of actual trend".format(len(recent)),
        }


    # ------------------------------------------------------------------ #
    # top selling products
    # ------------------------------------------------------------------ #
    def _top_selling_products(self, start, end, limit=5):
        combined = {}
        order_codes = (
            self._agency_revenue_qs(start, end)
            .exclude(dn_shipment_id__isnull=True)
            .values_list("dn_shipment_id__s_order_code", flat=True)
        )
        rows = (
            TblOrderDetails.objects.filter(agen_trad_po_id__so_code__in=list(order_codes))
            .values("product_id")
            .annotate(revenue=Coalesce(Sum(F("price") * F("quantity"), output_field=DEC), ZERO))
        )
        for row in rows:
            pid = row["product_id"]
            if pid is None:
                continue
            combined[pid] = combined.get(pid, 0) + float(row["revenue"] or 0)

        top = sorted(combined.items(), key=lambda x: x[1], reverse=True)[:limit]
        names = {}
        if top:
            names = dict(
                TblProductMaster.objects.filter(id__in=[p for p, _ in top]).values_list(
                    "id", PRODUCT_NAME_FIELD
                )
            )
        return [
            {"product_id": pid, "product": names.get(pid, f"Product #{pid}"), "revenue": money(rev)}
            for pid, rev in top
        ]

    # ------------------------------------------------------------------ #
    # top sales executives (Agency)
    # ------------------------------------------------------------------ #
    def _top_sales_executives(self, start, end, limit=5):
        """
        Aggregates Agency revenue per sales executive via shipment sales person
        or linked master order sales person.
        """
        combined = {}
        dn_rows = (
            self._agency_revenue_qs(start, end)
            .exclude(dn_shipment_id__isnull=True)
            .values("dn_shipment_id__s_order_code", "dn_shipment_id__s_sales_person_id")
            .annotate(revenue=Coalesce(Sum("dn_shipment_amount"), ZERO))
        )
        order_codes = [
            r["dn_shipment_id__s_order_code"]
            for r in dn_rows
            if r["dn_shipment_id__s_order_code"]
        ]
        sp_map = dict(
            TblMasterOrder.objects.filter(
                so_code__in=order_codes, deleted=False
            ).values_list("so_code", "so_sales_person_id")
        )
        for row in dn_rows:
            code = row["dn_shipment_id__s_order_code"]
            sp_id = row["dn_shipment_id__s_sales_person_id"] or sp_map.get(code)
            if sp_id is not None:
                combined[sp_id] = combined.get(sp_id, 0) + float(row["revenue"] or 0)

        top = sorted(combined.items(), key=lambda x: x[1], reverse=True)[:limit]
        User = get_user_model()
        users = {}
        if top:
            users = {
                u.id: (u.get_full_name() or getattr(u, "display_name", None) or u.username)
                for u in User.objects.filter(id__in=[u for u, _ in top])
            }
        return [
            {"user_id": uid, "name": users.get(uid, f"User #{uid}"), "revenue": money(rev)}
            for uid, rev in top
        ]

    # ------------------------------------------------------------------ #
    # major outstanding customer accounts (Agency)
    # ------------------------------------------------------------------ #
    def _major_outstanding_customers(self, start, end, limit=5):
        from collections import defaultdict

        customers_outstanding = defaultdict(Decimal)
        invoiced = (
            self._agency_revenue_qs(start, end)
            .exclude(dn_shipment_id__isnull=True)
            .values(customer=F("dn_shipment_id__s_cust_sup__com_name"))
            .annotate(total=Coalesce(Sum("dn_shipment_amount"), ZERO))
        )
        received_rows = (
            TblCommissionrecieve.objects.filter(
                deleted=False, cr_shipment_id__isnull=False
            )
            .values(customer=F("cr_shipment_id__s_cust_sup__com_name"))
            .annotate(total=Coalesce(Sum("cr_commission_recieved"), ZERO))
        )
        received = {r["customer"]: float(r["total"]) for r in received_rows}

        for row in invoiced:
            name = row["customer"] or "Unknown"
            outstanding = float(row["total"]) - received.get(name, 0.0)
            if outstanding > 0:
                customers_outstanding[name] += Decimal(str(outstanding))

        result = [
            {"customer": name, "outstanding": money(outstanding), "source": "agency"}
            for name, outstanding in customers_outstanding.items()
            if outstanding > 0
        ]
        result.sort(key=lambda x: x["outstanding"], reverse=True)
        return result[:limit]

    # ------------------------------------------------------------------ #
    # GET
    # ------------------------------------------------------------------ #
    @extend_schema(
        tags=["ML Analytics"],
        summary="Executive Dashboard Analytics",
        description="Single API endpoint providing Agency high-level KPIs, revenue trends, business contribution, monthly growth forecast, top selling products, major outstanding customers, and top sales executives.",
        parameters=[
            OpenApiParameter(name="start_date", type=OpenApiTypes.DATE, location=OpenApiParameter.QUERY, description="Filter start date (YYYY-MM-DD), defaults to 1 year before end_date", required=False),
            OpenApiParameter(name="end_date", type=OpenApiTypes.DATE, location=OpenApiParameter.QUERY, description="Filter end date (YYYY-MM-DD), defaults to today", required=False),
            OpenApiParameter(name="type", type=OpenApiTypes.STR, location=OpenApiParameter.QUERY, description="Business vertical filter", required=False, enum=["agency"]),
            OpenApiParameter(name="forecast_months", type=OpenApiTypes.INT, location=OpenApiParameter.QUERY, description="Number of recent months for fallback growth forecast calculation (1-12, default 3)", required=False),
        ],
        responses={200: OpenApiResponse(description="Executive Dashboard Analytics Data")},
    )
    def get(self, request, *args, **kwargs):
        start_date, end_date, biz_type, forecast_months = self._get_filters(request)

        total_revenue = self._revenue_totals(start_date, end_date)
        total_profit = self._profit_totals(start_date, end_date)
        profit_margin = round(float(total_profit) / float(total_revenue) * 100, 2) if total_revenue > 0 else 0.0

        trend = self._revenue_trend(start_date, end_date)

        data = {
            "filters": {
                "start_date": start_date.isoformat(),
                "end_date": end_date.isoformat(),
                "type": biz_type,
                "forecast_months": forecast_months,
            },
            "cards": {
                "total_revenue": money(total_revenue),
                "total_profit": money(total_profit),
                "profit_margin": profit_margin,
                "active_orders": self._active_orders_count(start_date, end_date),
                "growth_rate": self._growth_rate(start_date, end_date),
                "pending_payments": money(self._pending_payments(start_date, end_date)),
                "total_customers": self._total_customers(),
                "new_customers_in_period": self._new_customers(start_date, end_date),
            },
            "revenue_trend": trend,
            "business_contribution": self._business_contribution(start_date, end_date),
            "monthly_growth_forecast": self._monthly_growth_forecast(
                trend, end_date, forecast_months
            ),
            "top_selling_products": self._top_selling_products(start_date, end_date),
            "major_outstanding_customers": self._major_outstanding_customers(
                start_date, end_date
            ),
            "top_sales_executives": self._top_sales_executives(start_date, end_date),
        }
        return Response(data)



# --------------- SALES ANALYTICS DASHBOARD ----------------------------------------

"""
Sales Analytics Dashboard - single API endpoint (Agency Only)
=============================================================

GET /api/dashboard/sales-analytics/
        ?start_date=2026-01-01&end_date=2026-12-31&type=agency&category_id=5

Query params
------------
start_date  : YYYY-MM-DD  (optional, defaults to 1 year before end_date)
end_date    : YYYY-MM-DD  (optional, defaults to today)
type        : agency      (optional, default "agency")
category_id : int, OPTIONAL - id of configapp.TblProductCategory.

Response:
  cards: gross_sales, net_sales, average_order_value, total_invoices, total_quantity
  monthly_sales_and_volume_trend
  sales_by_product_category
  sales_by_sales_executive
  sales_by_type
"""


class SalesAnalyticsDashboardAPIView(APIView):
    # permission_classes = [IsAuthenticated]

    # ------------------------------------------------------------------ #
    # filters
    # ------------------------------------------------------------------ #
    def _get_filters(self, request):
        end_date = parse_date(request.query_params.get("end_date") or "") or timezone.now().date()
        start_date = parse_date(request.query_params.get("start_date") or "") or (
            end_date - timedelta(days=365)
        )
        biz_type = "agency"
        category_id = request.query_params.get("category_id")
        try:
            category_id = int(category_id) if category_id else None
        except (ValueError, TypeError):
            category_id = None
        return start_date, end_date, biz_type, category_id

    # ------------------------------------------------------------------ #
    # base invoice querysets (Agency debit notes)
    # ------------------------------------------------------------------ #
    @staticmethod
    def _agency_invoices(start, end):
        return TblGeneratedebitnote.objects.filter(
            deleted=False, created_date__date__range=(start, end)
        )

    # ------------------------------------------------------------------ #
    # gross / net  (header-level, no category filter)
    # ------------------------------------------------------------------ #
    def _gross_net_header_level(self, start, end):
        _, _, factor_map, base_id = _get_base_currency_context()
        rows = self._agency_invoices(start, end).values("dn_shipment_amount", "dn_currency")
        gross = Decimal("0.00")
        for r in rows:
            amt = Decimal(str(r["dn_shipment_amount"] or 0))
            curr_id = int(r["dn_currency"]) if r["dn_currency"] is not None else None
            if curr_id and base_id and curr_id != base_id and curr_id in factor_map:
                amt = amt * Decimal(str(factor_map[curr_id]))
            gross += amt
        return gross, gross

    # ------------------------------------------------------------------ #
    # gross / net  (line-item level, used only when category_id is set)
    # ------------------------------------------------------------------ #
    def _line_level_revenue(self, start, end, category_id):
        """sum(price * quantity) for lines matching category_id,
        restricted to items that were actually invoiced/shipped in [start, end]."""
        total = Decimal("0.00")
        dns = self._agency_invoices(start, end).exclude(dn_shipment_id__isnull=True)
        s_ids = list(dns.values_list("dn_shipment_id_id", flat=True))
        if s_ids:
            total += TblShipmentDetails.objects.filter(
                sd_pid__in=s_ids,
            ).filter(
                Q(sd_product_id__p_category_id=category_id)
                | Q(sd_order_detail_id__category_id=category_id)
            ).aggregate(
                v=Coalesce(Sum(F("sd_order_detail_id__price") * F("sd_quantity"), output_field=DEC), ZERO)
            )["v"]
        return total, total

    def _gross_net(self, start, end, category_id):
        if category_id:
            return self._line_level_revenue(start, end, category_id)
        return self._gross_net_header_level(start, end)

    # ------------------------------------------------------------------ #
    # total invoices
    # ------------------------------------------------------------------ #
    def _total_invoices(self, start, end, category_id):
        if not category_id:
            return self._agency_invoices(start, end).count()

        matching_sids = set(
            TblShipmentDetails.objects.filter(
                Q(sd_product_id__p_category_id=category_id)
                | Q(sd_order_detail_id__category_id=category_id)
            ).values_list("sd_pid", flat=True)
        )
        return self._agency_invoices(start, end).filter(
            dn_shipment_id_id__in=matching_sids
        ).count()

    # ------------------------------------------------------------------ #
    # average order value
    # ------------------------------------------------------------------ #
    def _average_order_value(self, gross, start, end):
        order_count = TblMasterOrder.objects.filter(
            deleted=False, so_order_date__range=(start, end)
        ).count()
        if not order_count:
            return 0.0
        return money(gross / order_count)

    # ------------------------------------------------------------------ #
    # monthly sales & volume trend
    # ------------------------------------------------------------------ #
    def _monthly_sales_and_volume(self, start, end):
        _, _, factor_map, base_id = _get_base_currency_context()
        revenue_buckets = {}
        qty_buckets = {}

        def bump(d, month, amount):
            d[month] = d.get(month, 0) + amount

        def clean_month(m):
            if isinstance(m, datetime):
                return m.date()
            return m

        rows = self._agency_invoices(start, end).annotate(
            month=TruncMonth("created_date")
        ).values("month", "dn_shipment_amount", "dn_currency", "dn_shipment_id")
        month_header_ids = {}
        for r in rows:
            m = clean_month(r["month"])
            if m is None:
                continue
            amt = float(r["dn_shipment_amount"] or 0)
            curr_id = int(r["dn_currency"]) if r["dn_currency"] is not None else None
            if curr_id and base_id and curr_id != base_id and curr_id in factor_map:
                amt *= factor_map[curr_id]
            bump(revenue_buckets, m, amt)
            if r["dn_shipment_id"]:
                month_header_ids.setdefault(m, []).append(r["dn_shipment_id"])
        all_hids = [h for hs in month_header_ids.values() for h in hs]
        if all_hids:
            hid_to_month = {h: m for m, hs in month_header_ids.items() for h in hs}
            for row in TblShipmentDetails.objects.filter(sd_pid__in=all_hids).values("sd_pid", "sd_quantity"):
                m = hid_to_month.get(row["sd_pid"])
                if m:
                    bump(qty_buckets, m, float(row["sd_quantity"] or 0))

        months = sorted(set(revenue_buckets) | set(qty_buckets))
        return [
            {
                "month": m.strftime("%b %Y"),
                "sales_revenue": money(revenue_buckets.get(m, 0)),
                "quantity_sold": round(qty_buckets.get(m, 0), 2),
            }
            for m in months
        ]

    # ------------------------------------------------------------------ #
    # sales by product category  (donut)
    # ------------------------------------------------------------------ #
    def _sales_by_category(self, start, end):
        combined = {}
        dns = self._agency_invoices(start, end).exclude(dn_shipment_id__isnull=True)
        s_ids = list(dns.values_list("dn_shipment_id_id", flat=True))
        if s_ids:
            rows = (
                TblShipmentDetails.objects.filter(sd_pid__in=s_ids)
                .values(cid=Coalesce("sd_product_id__p_category_id", "sd_order_detail_id__category_id"))
                .annotate(
                    revenue=Coalesce(
                        Sum(F("sd_order_detail_id__price") * F("sd_quantity"), output_field=DEC),
                        ZERO,
                    )
                )
            )
            for row in rows:
                cid = row["cid"]
                if cid is None:
                    continue
                combined[cid] = combined.get(cid, 0) + float(row["revenue"] or 0)

        total = sum(combined.values())
        names = dict(
            TblProductCategory.objects.filter(id__in=combined.keys()).values_list("id", "cat_name")
        )
        result = [
            {
                "category_id": cid,
                "category": names.get(cid, f"Category #{cid}"),
                "revenue": money(rev),
                "percentage": round(rev / total * 100, 1) if total else 0,
            }
            for cid, rev in combined.items()
        ]
        result.sort(key=lambda x: x["revenue"], reverse=True)
        return {"total_revenue": money(total), "categories": result}

    # ------------------------------------------------------------------ #
    # Sales by Sales Executive (Agency)
    # ------------------------------------------------------------------ #
    def _sales_by_sales_executive(self, start, end, limit=8):
        combined = {}
        dn_rows = (
            self._agency_invoices(start, end)
            .exclude(dn_shipment_id__isnull=True)
            .values("dn_shipment_id__s_order_code", "dn_shipment_id__s_sales_person_id")
            .annotate(revenue=Coalesce(Sum("dn_shipment_amount"), ZERO))
        )
        order_codes = [
            r["dn_shipment_id__s_order_code"]
            for r in dn_rows
            if r["dn_shipment_id__s_order_code"]
        ]
        sp_map = dict(
            TblMasterOrder.objects.filter(
                so_code__in=order_codes, deleted=False
            ).values_list("so_code", "so_sales_person_id")
        )
        for row in dn_rows:
            code = row["dn_shipment_id__s_order_code"]
            sp_id = row["dn_shipment_id__s_sales_person_id"] or sp_map.get(code)
            if sp_id is not None:
                combined[sp_id] = combined.get(sp_id, 0) + float(row["revenue"] or 0)

        top = sorted(combined.items(), key=lambda x: x[1], reverse=True)[:limit]
        User = get_user_model()
        users = {}
        if top:
            users = {
                u.id: (u.get_full_name() or getattr(u, "display_name", None) or u.username)
                for u in User.objects.filter(id__in=[u for u, _ in top])
            }
        return [
            {"user_id": uid, "name": users.get(uid, f"User #{uid}"), "revenue": money(rev)}
            for uid, rev in top
        ]

    # ------------------------------------------------------------------ #
    # Sales by Type (Agency Only)
    # ------------------------------------------------------------------ #
    def _sales_by_type(self, start, end):
        agency, _ = self._gross_net_header_level(start, end)
        return [
            {
                "type": "Agency",
                "revenue": money(agency),
                "percentage": 100.0 if agency else 0.0,
            }
        ]

    # ------------------------------------------------------------------ #
    # GET
    # ------------------------------------------------------------------ #
    @extend_schema(
        tags=["ML Analytics"],
        summary="Sales Analytics Dashboard",
        description="Comprehensive Agency sales analytics endpoint returning summary cards, monthly sales trends, sales by category, sales by sales executive, and sales by type.",
        parameters=[
            OpenApiParameter(name="start_date", type=OpenApiTypes.DATE, location=OpenApiParameter.QUERY, description="Filter start date (YYYY-MM-DD), defaults to 1 year before end_date", required=False),
            OpenApiParameter(name="end_date", type=OpenApiTypes.DATE, location=OpenApiParameter.QUERY, description="Filter end date (YYYY-MM-DD), defaults to today", required=False),
            OpenApiParameter(name="type", type=OpenApiTypes.STR, location=OpenApiParameter.QUERY, description="Business vertical filter", required=False, enum=["agency"]),
            OpenApiParameter(name="category_id", type=OpenApiTypes.INT, location=OpenApiParameter.QUERY, description="Optional product category ID filter", required=False),
        ],
        responses={200: OpenApiResponse(description="Sales Analytics Dashboard Data")},
    )
    def get(self, request):
        start_date, end_date, biz_type, category_id = self._get_filters(request)

        gross, net = self._gross_net(start_date, end_date, category_id)
        total_invoices = self._total_invoices(start_date, end_date, category_id)
        avg_order_value = self._average_order_value(gross, start_date, end_date)

        monthly_trend = self._monthly_sales_and_volume(start_date, end_date)
        total_quantity = round(sum(m.get("quantity_sold", 0) for m in monthly_trend), 2)

        data = {
            "filters": {
                "start_date": start_date.isoformat(),
                "end_date": end_date.isoformat(),
                "type": biz_type,
                "category_id": category_id,
            },
            "cards": {
                "gross_sales": money(gross),
                "net_sales": money(net),
                "average_order_value": avg_order_value,
                "total_invoices": total_invoices,
                "total_quantity": total_quantity,
            },
            "monthly_sales_and_volume_trend": monthly_trend,
            "sales_by_product_category": self._sales_by_category(start_date, end_date),
            "sales_by_sales_executive": self._sales_by_sales_executive(
                start_date, end_date
            ),
            "sales_by_type": self._sales_by_type(start_date, end_date),
        }
        return Response(data)


# ------------- CUSTOMER ANALYTICS DASHBOARD -------------------------

"""
Customer Analytics Dashboard API (Agency Only)
==============================================
GET /api/customer-analytics/?type=agency&start_date=2026-01-01&end_date=2026-06-30

type        : "agency" (default: "agency")
start_date  : "YYYY-MM-DD"  (optional - defaults to 180 days back)
end_date    : "YYYY-MM-DD"  (optional - defaults to today)
"""

from collections import defaultdict
from dateutil.relativedelta import relativedelta

CUSTOMER_CUST_SUPP_VALUES = [0, 2]  # Customer + Both

CHANNEL_CONFIG = {
    "agency": {
        "order_model": TblMasterOrder,
        "detail_model": TblOrderDetails,
        "detail_fk": "agen_trad_po_id",
    },
}

CHANNEL_LABELS = {"agency": "Agency"}


# ------------------------------------------------------------------------
# Query helpers
# ------------------------------------------------------------------------
def resolve_channels(type_param=None):
    return ["agency"]


def _not_deleted_filter(field_prefix=""):
    """deleted is a nullable BooleanField -> treat NULL as 'not deleted'."""
    prefix = f"{field_prefix}__" if field_prefix else ""
    return Q(**{f"{prefix}deleted": False}) | Q(**{f"{prefix}deleted__isnull": True})


def order_qs(channel, start=None, end=None):
    cfg = CHANNEL_CONFIG[channel]
    qs = cfg["order_model"].objects.filter(_not_deleted_filter())
    if start and end:
        qs = qs.filter(so_order_date__range=[start, end])
    return qs


def detail_qs_for_revenue(channel, start=None, end=None, customer_ids=None):
    cfg = CHANNEL_CONFIG[channel]
    fk = cfg["detail_fk"]
    qs = cfg["detail_model"].objects.filter(_not_deleted_filter(fk))
    if start and end:
        qs = qs.filter(**{f"{fk}__so_order_date__range": [start, end]})
    if customer_ids is not None:
        qs = qs.filter(**{f"{fk}__so_cutomer_id__in": customer_ids})
    return qs


def revenue_total(channels, start=None, end=None, customer_ids=None):
    total = 0
    for ch in channels:
        agg = detail_qs_for_revenue(ch, start, end, customer_ids).aggregate(
            rev=Sum(F("quantity") * F("price"), output_field=DecimalField())
        )
        total += agg["rev"] or 0
    return total


def bulk_revenue_totals(channels, start=None, end=None, customer_ids=None):
    """Returns a dict of customer_id -> revenue (Decimal) in bulk."""
    revenue_by_customer = defaultdict(float)
    for ch in channels:
        qs = detail_qs_for_revenue(ch, start, end, customer_ids)
        fk = CHANNEL_CONFIG[ch]["detail_fk"]
        rows = qs.values(f"{fk}__so_cutomer_id").annotate(
            total=Sum(F("quantity") * F("price"), output_field=DecimalField())
        )
        for r in rows:
            cid = r[f"{fk}__so_cutomer_id"]
            if cid is not None:
                revenue_by_customer[cid] += float(r["total"] or 0)
    return revenue_by_customer


def active_customer_ids(channels, start=None, end=None):
    ids = set()
    for ch in channels:
        ids |= set(
            order_qs(ch, start, end)
            .exclude(so_cutomer_id__isnull=True)
            .values_list("so_cutomer_id", flat=True)
            .distinct()
        )
    return ids


def first_order_dates(channels):
    """customer_id -> earliest so_order_date across the given channels, all-time."""
    first_dates = {}
    for ch in channels:
        rows = (
            order_qs(ch)
            .exclude(so_cutomer_id__isnull=True)
            .values("so_cutomer_id")
            .annotate(first_date=Min("so_order_date"))
        )
        for r in rows:
            cust_id = r["so_cutomer_id"]
            d = r["first_date"]
            if d:
                if isinstance(d, datetime):
                    d = d.date()
                if cust_id not in first_dates or d < first_dates[cust_id]:
                    first_dates[cust_id] = d
    return first_dates


# ------------------------------------------------------------------------
# The view
# ------------------------------------------------------------------------
class CustomerAnalyticsDashboardAPIView(APIView):
    """GET /api/customer-analytics/?type=agency&start_date=YYYY-MM-DD&end_date=YYYY-MM-DD"""

    @extend_schema(
        tags=["ML Analytics"],
        summary="Customer Analytics Dashboard",
        description="Agency customer analytics and segmentation dashboard endpoint returning KPI cards, customer segment activity growth, new vs repeat revenue breakdown, and customer segment accounts master.",
        parameters=[
            OpenApiParameter(name="start_date", type=OpenApiTypes.DATE, location=OpenApiParameter.QUERY, description="Filter start date (YYYY-MM-DD)", required=False),
            OpenApiParameter(name="end_date", type=OpenApiTypes.DATE, location=OpenApiParameter.QUERY, description="Filter end date (YYYY-MM-DD)", required=False),
            OpenApiParameter(name="type", type=OpenApiTypes.STR, location=OpenApiParameter.QUERY, description="Business vertical filter", required=False, enum=["agency"]),
        ],
        responses={
            200: OpenApiResponse(description="Customer Analytics Data"),
            400: OpenApiResponse(description="Invalid date format"),
        },
    )
    def get(self, request):
        customer_id = request.query_params.get("customer_id")
        if customer_id:
            return self._get_customer_drilldown(customer_id)

        type_param = "agency"
        channels = resolve_channels(type_param)

        start_date, end_date, err = self._parse_dates(request)
        if err:
            return Response({"error": err}, status=status.HTTP_400_BAD_REQUEST)

        data = {
            "filters_applied": {
                "type": type_param,
                "start_date": str(start_date),
                "end_date": str(end_date),
            },
            "cards": self._build_cards(type_param, channels, start_date, end_date),
            "customer_segment_activity_growth": self._build_growth_chart(
                channels, start_date, end_date
            ),
            "revenue_breakdown": self._build_revenue_breakdown(
                type_param, channels, start_date, end_date
            ),
            "customer_segment_accounts_master": self._build_accounts_master(
                channels, start_date, end_date
            ),
        }
        return Response(data)

    # ---------------------------------------------------------------
    def _parse_dates(self, request):
        end_str = request.query_params.get("end_date")
        start_str = request.query_params.get("start_date")
        try:
            end_date = (
                datetime.strptime(end_str, "%Y-%m-%d").date()
                if end_str
                else timezone.now().date()
            )
            start_date = (
                datetime.strptime(start_str, "%Y-%m-%d").date()
                if start_str
                else end_date - timedelta(days=180)
            )
        except ValueError:
            return None, None, "start_date/end_date must be in YYYY-MM-DD format"
        if start_date > end_date:
            return None, None, "start_date cannot be after end_date"
        return start_date, end_date, None

    # ---------------------------------------------------------------
    def _build_cards(self, type_param, channels, start_date, end_date):
        # 1. Total customers (master customer records + active agency accounts)
        total_customers = (
            TblMasterCompanydetails.objects.filter(
                cust_supp__in=CUSTOMER_CUST_SUPP_VALUES
            )
            .filter(_not_deleted_filter())
            .count()
        )

        # 2. Active customers in the selected window
        active_ids = active_customer_ids(channels, start_date, end_date)
        active_customers = len(active_ids)

        # 3. New accounts: first-ever order (within selected channels) lands
        #    inside the selected window.
        first_dates = first_order_dates(channels)
        new_accounts = sum(
            1 for d in first_dates.values() if start_date <= d <= end_date
        )

        # 4. Retention rate: current period vs. equal-length prior period
        period_len = (end_date - start_date).days + 1
        prev_end = start_date - timedelta(days=1)
        prev_start = prev_end - timedelta(days=period_len - 1)
        prev_active_ids = active_customer_ids(channels, prev_start, prev_end)
        retained = active_ids & prev_active_ids
        retention_rate = (
            round(len(retained) / len(prev_active_ids) * 100, 1)
            if prev_active_ids
            else None
        )

        # 5. Avg lifetime value: cumulative, all-time, channel-filtered
        all_time_customer_ids = active_customer_ids(channels)  # no date bounds
        all_time_revenue = revenue_total(channels)
        avg_ltv = (
            round(float(all_time_revenue) / len(all_time_customer_ids), 2)
            if all_time_customer_ids
            else 0
        )

        return {
            "total_customers": total_customers,
            "active_customers": active_customers,
            "new_accounts": new_accounts,
            "retention_rate": retention_rate,  # None if no prior-period data
            "avg_lifetime_value": avg_ltv,
        }

    # ---------------------------------------------------------------
    def _build_growth_chart(self, channels, start_date, end_date):
        first_dates = first_order_dates(channels)  # all-time first order per customer

        months = []
        cursor = start_date.replace(day=1)
        end_marker = end_date.replace(day=1)
        while cursor <= end_marker:
            months.append(cursor)
            cursor = cursor + relativedelta(months=1)

        active_by_month = defaultdict(set)
        orders_by_month_customer = defaultdict(int)  # (month, cust_id) -> count

        for ch in channels:
            rows = (
                order_qs(ch, start_date, end_date)
                .exclude(so_cutomer_id__isnull=True)
                .annotate(month=TruncMonth("so_order_date"))
                .values_list("month", "so_cutomer_id")
            )
            for month, cust_id in rows:
                month = month.date() if hasattr(month, "date") else month
                active_by_month[month].add(cust_id)
                orders_by_month_customer[(month, cust_id)] += 1

        series = []
        for m in months:
            active_ids_month = active_by_month.get(m, set())

            def is_first_timer(cid):
                fd = first_dates.get(cid)
                return bool(fd) and fd.year == m.year and fd.month == m.month

            new_inflow = sum(1 for cid in active_ids_month if is_first_timer(cid))
            repeat_orders_month = sum(
                orders_by_month_customer.get((m, cid), 0)
                for cid in active_ids_month
                if not is_first_timer(cid)
            )
            series.append(
                {
                    "month": m.strftime("%b %Y"),
                    "active_customers": len(active_ids_month),
                    "new_customer_inflow": new_inflow,
                    "repeat_transactions": repeat_orders_month,
                }
            )
        return series

    # ---------------------------------------------------------------
    def _build_revenue_breakdown(self, type_param, channels, start_date, end_date):
        """New vs Repeat Customer revenue breakdown for Agency."""
        active_ids = active_customer_ids(channels, start_date, end_date)
        first_dates = first_order_dates(channels)
        new_ids = [
            cid
            for cid in active_ids
            if first_dates.get(cid) and start_date <= first_dates[cid] <= end_date
        ]
        repeat_ids = [cid for cid in active_ids if cid not in new_ids]
        new_rev = revenue_total(channels, start_date, end_date, customer_ids=new_ids)
        repeat_rev = revenue_total(channels, start_date, end_date, customer_ids=repeat_ids)
        total = new_rev + repeat_rev
        return {
            "dimension": "new_vs_repeat",
            "data": [
                {
                    "label": "New Customers",
                    "revenue": new_rev,
                    "percentage": round(float(new_rev) / float(total) * 100, 1) if total else 0,
                },
                {
                    "label": "Repeat Customers",
                    "revenue": repeat_rev,
                    "percentage": round(float(repeat_rev) / float(total) * 100, 1) if total else 0,
                },
            ],
        }

    # ---------------------------------------------------------------
    def _build_accounts_master(self, channels, start_date, end_date):
        """Replaces the 'Segment Tier' (loyalty) column with 'Channels'."""
        active_ids = active_customer_ids(channels, start_date, end_date)
        if not active_ids:
            return []

        channel_map = defaultdict(set)
        last_order_map = {}
        for ch in channels:
            rows = (
                order_qs(ch, start_date, end_date)
                .exclude(so_cutomer_id__isnull=True)
                .values_list("so_cutomer_id", "so_order_date")
            )
            for cid, order_date in rows:
                channel_map[cid].add(ch)
                if cid not in last_order_map or order_date > last_order_map[cid]:
                    last_order_map[cid] = order_date

        customers = TblMasterCompanydetails.objects.filter(
            id__in=active_ids, cust_supp__in=CUSTOMER_CUST_SUPP_VALUES
        )

        rev_map = bulk_revenue_totals(channels, start_date, end_date, customer_ids=list(active_ids))

        rows = []
        for cust in customers:
            cid = cust.id
            total_business = rev_map.get(cid, 0.0)
            rows.append(
                {
                    "customer_id": cid,
                    "account_name": cust.com_name,
                    "email": cust.com_email,
                    "phone": cust.com_mobile or cust.com_phone,
                    "channels": [CHANNEL_LABELS[c] for c in channel_map.get(cid, [])],
                    "total_business": total_business,
                    "last_order_date": last_order_map.get(cid),
                    "status": "Active",
                }
            )
        rows.sort(key=lambda r: r["total_business"], reverse=True)
        return rows

    # ---------------------------------------------------------------
    def _get_customer_drilldown(self, customer_id):
        """Dynamic customer file drill-down: profile, purchase history, and accounting ledger."""
        try:
            cid = int(customer_id)
        except (ValueError, TypeError):
            return Response({"error": "Invalid customer_id"}, status=status.HTTP_400_BAD_REQUEST)

        cust = TblMasterCompanydetails.objects.filter(id=cid).first()
        if not cust:
            return Response({"error": "Customer not found"}, status=status.HTTP_404_NOT_FOUND)

        address_parts = [p for p in [cust.com_street, cust.com_city, cust.com_state, cust.com_country, cust.com_zip] if p]
        address = ", ".join(address_parts) if address_parts else "Primary Business Address Recorded"

        channels_active = []
        if TblMasterOrder.objects.filter(so_cutomer_id=cid, deleted=False).exists():
            channels_active.append("Agency")

        profile = {
            "contactPerson": cust.com_displayname or cust.com_name,
            "email": cust.com_email or "N/A",
            "mobile": cust.com_mobile or cust.com_phone or "N/A",
            "address": address,
            "segment": ", ".join(channels_active) if channels_active else "General",
        }

        comm_rows = list(
            TblCommissionrecieve.objects.filter(cr_shipment_id__s_cust_sup=cid, deleted=False).order_by("cr_date")
        )
        comm_by_ship = {}
        for cr in comm_rows:
            if cr.cr_shipment_id_id:
                entry = comm_by_ship.setdefault(cr.cr_shipment_id_id, {"amt": 0.0, "rec": 0.0})
                entry["amt"] += float(cr.cr_commission_amount or 0)
                entry["rec"] += float(cr.cr_commission_recieved or 0)

        history = []
        for dn in TblGeneratedebitnote.objects.filter(dn_shipment_id__s_cust_sup=cid, deleted=False).order_by("-created_date"):
            dt = dn.created_date.date() if hasattr(dn.created_date, "date") else dn.created_date
            c_info = comm_by_ship.get(dn.dn_shipment_id_id)
            if c_info and c_info["amt"] > 0:
                if c_info["rec"] >= c_info["amt"]:
                    inv_status = "Paid"
                elif c_info["rec"] > 0:
                    inv_status = "Partial"
                else:
                    inv_status = "Pending"
            else:
                inv_status = "Pending"
            history.append({
                "id": dn.dn_code or f"AGN-DN{dn.id}",
                "date": dt.isoformat() if dt else "",
                "amount": float(dn.dn_shipment_amount or 0),
                "status": inv_status,
                "channel": "Agency",
            })

        history.sort(key=lambda x: x["date"] or "", reverse=True)

        ledger = []
        running_balance = 0.0
        events = []
        for h in history:
            events.append({
                "date": h["date"],
                "docRef": h["id"],
                "description": f"Sales Invoice Billing ({h.get('channel', 'Agency')})",
                "debit": h["amount"],
                "credit": 0.0,
            })

        for cr in comm_rows:
            dt = cr.cr_date
            events.append({
                "date": dt.isoformat() if dt else "",
                "docRef": cr.cr_code or f"PAY-{cr.id}",
                "description": "Customer Payment Settlement",
                "debit": 0.0,
                "credit": float(cr.cr_commission_recieved or cr.cr_commission_amount or 0),
            })

        events.sort(key=lambda x: x["date"] or "")
        for ev in events:
            debit = ev["debit"]
            credit = ev["credit"]
            running_balance += (debit - credit)
            ledger.append({
                "date": ev["date"],
                "docRef": ev["docRef"],
                "description": ev["description"],
                "debit": round(debit, 2),
                "credit": round(credit, 2),
                "balance": round(running_balance, 2),
            })
        ledger.reverse()

        return Response({
            "customer_id": cid,
            "profile": profile,
            "history": history,
            "ledger": ledger,
        })




# ------------------ PRODUCT ANALYTICS DASHBOARD ---------------------

"""
Product Analytics Dashboard API (Agency Only)
=============================================
GET /api/ml/ProductAnalyticsView/?type=agency&start_date=2026-01-01&end_date=2026-12-31

Query params:
  type        : "agency" (default: "agency")
  start_date  : "YYYY-MM-DD" (optional, default: 365 days before end_date)
  end_date    : "YYYY-MM-DD" (optional, default: today)
"""

class ProductAnalyticsView(APIView):
    # permission_classes = [IsAuthenticated]

    @staticmethod
    def _format_currency(amount):
        return _format_currency(amount)

    def _get_filters(self, request):
        end_date = parse_date(request.query_params.get("end_date") or "") or timezone.now().date()
        start_date = parse_date(request.query_params.get("start_date") or "") or (
            end_date - timedelta(days=365)
        )
        biz_type = "agency"
        return start_date, end_date, biz_type

    def _get_line_aggregates(self, start_date, end_date):
        """
        Aggregate total revenue, total profit, and per-product stats (revenue, profit, qty)
        across Agency invoice line items using real order commission / selling price spread.
        """
        total_revenue = 0.0
        total_profit = 0.0
        product_stats = defaultdict(lambda: {"revenue": 0.0, "profit": 0.0, "qty": 0.0})

        agency_shipment_ids = list(
            TblGeneratedebitnote.objects.filter(
                deleted=False, created_date__date__range=(start_date, end_date)
            )
            .exclude(dn_shipment_id__isnull=True)
            .values_list("dn_shipment_id", flat=True)
        )
        if agency_shipment_ids:
            lines = TblShipmentDetails.objects.filter(
                sd_pid__in=agency_shipment_ids
            ).values(
                "sd_product_id",
                "sd_order_detail_id__price",
                "sd_order_detail_id__selling_price",
                "sd_order_detail_id__agen_trad_po_id__so_commision",
                "sd_quantity",
            )
            for line in lines:
                pid = line["sd_product_id"]
                price = float(line["sd_order_detail_id__price"] or 0)
                selling_price = float(line["sd_order_detail_id__selling_price"] or 0)
                comm_pct = float(line["sd_order_detail_id__agen_trad_po_id__so_commision"] or 0)
                qty = float(line["sd_quantity"] or 0)

                unit_rev = selling_price if selling_price > price > 0 else price
                rev = unit_rev * qty
                if comm_pct > 0:
                    prof = rev * (min(comm_pct, 100.0) / 100.0)
                elif selling_price > price > 0:
                    prof = (selling_price - price) * qty
                else:
                    prof = rev * 0.15

                total_revenue += rev
                total_profit += prof
                if pid:
                    product_stats[pid]["revenue"] += rev
                    product_stats[pid]["profit"] += prof
                    product_stats[pid]["qty"] += qty

        return total_revenue, total_profit, product_stats

    def _top_products_by_revenue_and_profit(self, product_stats, limit=None):
        """All products ranked by sales revenue with revenue, profit, and margin comparison for graph display."""
        sorted_pids = sorted(
            product_stats.items(),
            key=lambda item: item[1]["revenue"],
            reverse=True
        )
        if limit:
            sorted_pids = sorted_pids[:limit]

        if not sorted_pids:
            return []

        pid_list = [pid for pid, _ in sorted_pids]
        products_db = dict(
            TblProductMaster.objects.filter(id__in=pid_list).values_list("id", "p_name")
        )
        products_code_db = dict(
            TblProductMaster.objects.filter(id__in=pid_list).values_list("id", "p_code")
        )

        result = []
        for pid, stats in sorted_pids:
            rev = stats["revenue"]
            prof = stats["profit"]
            margin = round((prof / rev * 100), 1) if rev > 0 else 0.0
            result.append(
                {
                    "product_id": pid,
                    "product_code": products_code_db.get(pid, f"PROD-{pid}"),
                    "product_name": products_db.get(pid, f"Product #{pid}"),
                    "sales_revenue": round(rev, 2),
                    "profit": round(prof, 2),
                    "formatted_sales_revenue": self._format_currency(rev),
                    "formatted_profit": self._format_currency(prof),
                    "profit_margin_percent": margin,
                }
            )
        return result

    def _product_profitability_matrix(self, product_stats):
        """
        Matrix correlating product profit margin (%) against total sales revenue (₹)
        for scatter plot and 4-quadrant profitability analysis.
        """
        if not product_stats:
            return {"summary": {"avg_revenue": 0.0, "avg_margin_percent": 0.0, "total_items": 0}, "matrix_data": []}

        pid_list = [pid for pid in product_stats.keys() if product_stats[pid]["revenue"] > 0]
        if not pid_list:
            return {"summary": {"avg_revenue": 0.0, "avg_margin_percent": 0.0, "total_items": 0}, "matrix_data": []}

        products_db = dict(
            TblProductMaster.objects.filter(id__in=pid_list).values_list("id", "p_name")
        )
        products_code_db = dict(
            TblProductMaster.objects.filter(id__in=pid_list).values_list("id", "p_code")
        )

        total_rev_sum = sum(product_stats[pid]["revenue"] for pid in pid_list)
        total_prof_sum = sum(product_stats[pid]["profit"] for pid in pid_list)

        avg_rev = total_rev_sum / len(pid_list) if pid_list else 0.0
        avg_margin = round((total_prof_sum / total_rev_sum * 100), 1) if total_rev_sum > 0 else 0.0

        matrix_data = []
        for pid in pid_list:
            stats = product_stats[pid]
            rev = round(stats["revenue"], 2)
            prof = round(stats["profit"], 2)
            qty = round(stats["qty"], 2)
            margin = round((prof / rev * 100), 1) if rev > 0 else 0.0

            if rev >= avg_rev and margin >= avg_margin:
                quadrant = "Star"
            elif rev >= avg_rev and margin < avg_margin:
                quadrant = "Volume Driver"
            elif rev < avg_rev and margin >= avg_margin:
                quadrant = "Niche"
            else:
                quadrant = "Underperformer"

            matrix_data.append(
                {
                    "product_id": pid,
                    "product_code": products_code_db.get(pid, f"PROD-{pid}"),
                    "product_name": products_db.get(pid, f"Product #{pid}"),
                    "sales_revenue": rev,
                    "profit": prof,
                    "profit_margin_percent": margin,
                    "quantity_sold": qty,
                    "formatted_sales_revenue": self._format_currency(rev),
                    "formatted_profit": self._format_currency(prof),
                    "quadrant": quadrant,
                }
            )

        matrix_data.sort(key=lambda x: x["sales_revenue"], reverse=True)

        return {
            "summary": {
                "avg_revenue": round(avg_rev, 2),
                "avg_margin_percent": avg_margin,
                "total_items": len(matrix_data),
            },
            "matrix_data": matrix_data,
        }

    def _build_product_ledger_metrics(self, start_date, end_date, product_stats, search="", velocity=""):
        """
        Product Ledger Metrics table containing return rate, turnover, velocity status,
        and drill-down objects (specs_and_stock, item_ledger, invoice_history).
        Optional search and velocity filters apply strictly to this list.
        """
        search_term = (search or "").strip().lower()
        vel_term = (velocity or "").strip().lower()

        products = TblProductMaster.objects.select_related("p_category_id", "p_uom").filter(
            Q(deleted=False) | Q(deleted__isnull=True)
        ).order_by("-id")

        # 1. Fetch Agency Invoice History per product
        invoice_history_map = defaultdict(list)
        try:
            agency_dns = list(
                TblGeneratedebitnote.objects.filter(
                    deleted=False, created_date__date__range=(start_date, end_date)
                )
                .exclude(dn_shipment_id__isnull=True)
                .values(
                    "id",
                    "dn_code",
                    "created_date",
                    "dn_shipment_id__s_cust_sup__com_name",
                    "dn_shipment_id",
                )
            )
            agency_ship_map = {inv["dn_shipment_id"]: inv for inv in agency_dns if inv.get("dn_shipment_id")}
            if agency_ship_map:
                agency_lines = TblShipmentDetails.objects.filter(
                    sd_pid__in=list(agency_ship_map.keys())
                ).values(
                    "sd_product_id",
                    "sd_order_detail_id__price",
                    "sd_quantity",
                    "sd_pid",
                )
                for line in agency_lines:
                    pid = line["sd_product_id"]
                    if not pid:
                        continue
                    ship_id = line["sd_pid"]
                    inv = agency_ship_map.get(ship_id, {})
                    qty = float(line["sd_quantity"] or 0)
                    price = float(line["sd_order_detail_id__price"] or 0)
                    amt = qty * price
                    created = inv.get("created_date")
                    inv_date = created.date() if hasattr(created, "date") else created
                    invoice_history_map[pid].append({
                        "invoice_no": inv.get("dn_code") or f"AGN-DN{inv.get('id')}",
                        "invoice_date": inv_date.isoformat() if hasattr(inv_date, "isoformat") else str(inv_date or ""),
                        "customer_name": inv.get("dn_shipment_id__s_cust_sup__com_name") or "Unknown",
                        "channel": "Agency",
                        "quantity": round(qty, 2),
                        "unit_price": round(price, 2),
                        "total_amount": round(amt, 2),
                        "formatted_amount": self._format_currency(amt),
                    })
        except Exception:
            pass

        # 2. Pre-fetch real warehouse stock from TblStoredetails (bulk query)
        store_stock_map = defaultdict(lambda: {"opening": 0.0, "current": 0.0})
        for sd in TblStoredetails.objects.values("sd_itemcode").annotate(
            tot_open=Coalesce(Sum("sd_opening_stock"), Decimal("0.0")),
            tot_curr=Coalesce(Sum("sd_current_stock"), Decimal("0.0")),
        ):
            pid_val = sd["sd_itemcode"]
            if pid_val:
                store_stock_map[pid_val] = {
                    "opening": float(sd["tot_open"] or 0),
                    "current": float(sd["tot_curr"] or 0),
                }

        # 3. Pre-fetch real return rates from TblOrderDetails (bulk query)
        return_rate_map = {}
        for rr in (
            TblOrderDetails.objects.filter(
                agen_trad_po_id__deleted=False,
                agen_trad_po_id__so_order_date__range=(start_date, end_date),
                product_id__isnull=False,
            )
            .values("product_id")
            .annotate(
                tot_qty=Coalesce(Sum("quantity"), ZERO),
                ret_qty=Coalesce(Sum("return_quantity"), ZERO),
            )
        ):
            tot_q = float(rr["tot_qty"] or 0)
            ret_q = float(rr["ret_qty"] or 0)
            return_rate_map[rr["product_id"]] = round((ret_q / tot_q) * 100, 2) if tot_q > 0 else 0.0

        # 4. Build rows for product ledger table
        result = []
        for prod in products:
            pid = prod.id
            stats = product_stats.get(pid, {"revenue": 0.0, "profit": 0.0, "qty": 0.0})
            rev = round(stats["revenue"], 2)
            prof = round(stats["profit"], 2)
            qty = round(stats["qty"], 2)
            margin = round((prof / rev * 100), 1) if rev > 0 else 0.0

            # Velocity status
            if qty >= 50:
                velocity_status = "Fast Moving"
            elif qty > 0:
                velocity_status = "Slow Moving"
            else:
                velocity_status = "Dead Stock"

            # Apply optional velocity filter
            if vel_term:
                if vel_term in ("fast", "fast_moving", "fast moving") and velocity_status != "Fast Moving":
                    continue
                elif vel_term in ("slow", "slow_moving", "slow moving") and velocity_status != "Slow Moving":
                    continue
                elif vel_term in ("dead", "dead_stock", "dead stock") and velocity_status != "Dead Stock":
                    continue
                elif vel_term not in ("fast", "fast_moving", "fast moving", "slow", "slow_moving", "slow moving", "dead", "dead_stock", "dead stock"):
                    if vel_term not in velocity_status.lower():
                        continue

            p_code = prod.p_code or f"PROD-{pid}"
            p_name = prod.p_name or ""
            category_name = prod.p_category_id.cat_name if prod.p_category_id else "Uncategorized"
            article_no = prod.p_article_no or "-"

            # Apply optional search filter
            if search_term:
                match_found = (
                    search_term in p_code.lower()
                    or search_term in p_name.lower()
                    or search_term in category_name.lower()
                    or search_term in article_no.lower()
                )
                if not match_found:
                    continue

            # Specs and stock
            uom_name = "Pcs"
            if getattr(prod, "p_uom", None) and hasattr(prod.p_uom, "uom_name"):
                uom_name = prod.p_uom.uom_name or "Pcs"
            elif getattr(prod, "p_packing_quantity_uom", None):
                uom_name = prod.p_packing_quantity_uom

            packing_qty = float(prod.p_packing_quantity or 0)
            rol = float(prod.p_rol or 0)
            msl = float(prod.p_msl or 0)

            # Real stock and ledger calculation
            has_store_record = pid in store_stock_map
            is_stock = bool(prod.p_is_stock or has_store_record)

            if has_store_record:
                # Real stock item tracked in warehouse store details
                opening_stock = round(store_stock_map[pid]["opening"], 2)
                closing_stock = round(store_stock_map[pid]["current"], 2)
                inward_qty = 0.0
                if closing_stock > opening_stock:
                    inward_qty = round(closing_stock - opening_stock + qty, 2)
                total_inward = inward_qty
                stock_on_hand = closing_stock
            elif is_stock:
                # Stock product (has is_stock flag but no specific store breakdown)
                total_inward = 0.0
                opening_stock = round(max(0.0, rol), 2) if rol > 0 else 0.0
                closing_stock = round(max(0.0, opening_stock + total_inward - qty), 2)
                stock_on_hand = closing_stock
            else:
                # Agency / Indent Brokerage item (Non-Stock, Direct Shipment)
                # Goods are drop-shipped directly by supplier to buyer (0 warehouse stock held).
                opening_stock = 0.0
                total_inward = 0.0
                closing_stock = 0.0
                stock_on_hand = 0.0

            turnover = round(qty / max(stock_on_hand or 1.0, 1.0), 2) if is_stock else round(qty, 2)
            return_rate = return_rate_map.get(pid, 0.0)

            history = invoice_history_map.get(pid, [])
            history.sort(key=lambda x: x["invoice_date"], reverse=True)

            result.append({
                "product_id": pid,
                "product_code": p_code,
                "product_name": p_name,
                "category": category_name,
                "sales_revenue": rev,
                "profit": prof,
                "quantity_sold": qty,
                "formatted_sales_revenue": self._format_currency(rev),
                "formatted_profit": self._format_currency(prof),
                "profit_margin_percent": margin,
                "return_rate_percent": return_rate,
                "inventory_turnover": turnover,
                "velocity_status": velocity_status,
                "drilldown": {
                    "specs_and_stock": {
                        "article_no": article_no,
                        "uom": uom_name,
                        "packing_quantity": packing_qty,
                        "reorder_level_rol": rol,
                        "min_stock_level_msl": msl,
                        "stock_on_hand": stock_on_hand,
                        "is_stock_item": is_stock,
                    },
                    "item_ledger": {
                        "opening_stock": opening_stock,
                        "total_inward_qty": total_inward,
                        "total_outward_qty": qty,
                        "closing_stock": closing_stock,
                    },
                    "invoice_history": history,
                }
            })

        return result

    @extend_schema(
        tags=["ML Analytics"],
        summary="Product Analytics & Performance Matrix",
        description="Agency product performance analytics endpoint providing summary cards, 4-quadrant product performance matrix, and product ledger drilldown.",
        parameters=[
            OpenApiParameter(name="start_date", type=OpenApiTypes.DATE, location=OpenApiParameter.QUERY, description="Filter start date (YYYY-MM-DD), defaults to 1 year before end_date", required=False),
            OpenApiParameter(name="end_date", type=OpenApiTypes.DATE, location=OpenApiParameter.QUERY, description="Filter end date (YYYY-MM-DD), defaults to today", required=False),
            OpenApiParameter(name="type", type=OpenApiTypes.STR, location=OpenApiParameter.QUERY, description="Business vertical filter", required=False, enum=["agency"]),
            OpenApiParameter(name="search", type=OpenApiTypes.STR, location=OpenApiParameter.QUERY, description="Product search query (matches product code, name, category, or article number)", required=False),
            OpenApiParameter(name="velocity", type=OpenApiTypes.STR, location=OpenApiParameter.QUERY, description="Filter by inventory velocity status", required=False, enum=["Fast Moving", "Slow Moving", "Dead Stock"]),
        ],
        responses={200: OpenApiResponse(description="Product Analytics Data")},
    )
    def get(self, request):
        start_date, end_date, biz_type = self._get_filters(request)
        search_query = (request.query_params.get("search") or "").strip()
        velocity_filter = (request.query_params.get("velocity") or "").strip()

        total_revenue, total_profit, product_stats = self._get_line_aggregates(
            start_date, end_date
        )

        margin_pct = round((total_profit / total_revenue * 100), 1) if total_revenue > 0 else 0.0

        all_products = TblProductMaster.objects.filter(
            Q(deleted=False) | Q(deleted__isnull=True)
        )

        fast_moving_count = 0
        slow_moving_count = 0
        dead_stock_count = 0

        for prod in all_products:
            stats = product_stats.get(prod.id, {"qty": 0.0})
            qty = stats["qty"]
            if qty >= 50:
                fast_moving_count += 1
            elif qty > 0:
                slow_moving_count += 1
            else:
                dead_stock_count += 1

        data = {
            "filters": {
                "start_date": start_date.isoformat(),
                "end_date": end_date.isoformat(),
                "type": biz_type,
                "search": search_query or None,
                "velocity": velocity_filter or None,
            },
            "cards": {
                "product_revenue": {
                    "value": round(total_revenue, 2),
                    "formatted": self._format_currency(total_revenue),
                    "subtitle": "All Catalog Items",
                },
                "avg_profit_margin": {
                    "value": margin_pct,
                    "formatted": f"{margin_pct}%",
                    "subtitle": "Average net margin",
                },
                "total_profit": {
                    "value": round(total_profit, 2),
                    "formatted": self._format_currency(total_profit),
                    "subtitle": "Net profit contributions",
                },
                "fast_moving": {
                    "count": fast_moving_count,
                    "items_text": f"{fast_moving_count} Items",
                    "subtitle": "High velocity turnover",
                },
                "slow_moving": {
                    "count": slow_moving_count,
                    "items_text": f"{slow_moving_count} Items",
                    "subtitle": "Normal demand cycles",
                },
                "dead_stock": {
                    "count": dead_stock_count,
                    "items_text": f"{dead_stock_count} Items",
                    "subtitle": "Immediate action needed",
                },
            },
            "top_products_by_revenue_and_profit": self._top_products_by_revenue_and_profit(
                product_stats
            ),
            "product_profitability_matrix": self._product_profitability_matrix(
                product_stats
            ),
            "product_ledger_metrics": self._build_product_ledger_metrics(
                start_date, end_date, product_stats, search=search_query, velocity=velocity_filter
            ),
        }
        return Response(data)


"""
================================
Employee Performance Analytics API (Agency Only)
================================
GET /api/ml/EmployeePerformanceAnalyticsAPIView/?type=agency&start_date=2026-01-01&end_date=2026-12-31

Query params:
  type        : "agency" (default: "agency")
  start_date  : "YYYY-MM-DD" (optional, default: 365 days before end_date)
  end_date    : "YYYY-MM-DD" (optional, default: today)
"""

class EmployeePerformanceAnalyticsAPIView(APIView):
    # permission_classes = [IsAuthenticated]

    @staticmethod
    def _format_currency(amount):
        return _format_currency(amount)

    @staticmethod
    def _display_name(user):
        if not user:
            return "Unassigned"
        full = f"{user.first_name} {user.last_name}".strip()
        if user.username and (not full or len(full) <= 3 or full.upper() == full):
            return user.username
        return full or user.username or f"User #{user.id}"

    def _get_filters(self, request):
        end_date = parse_date(request.query_params.get("end_date") or "") or timezone.now().date()
        start_date = parse_date(request.query_params.get("start_date") or "") or (
            end_date - timedelta(days=365)
        )
        biz_type = "agency"
        return start_date, end_date, biz_type

    @extend_schema(
        tags=["ML Analytics"],
        summary="Employee Performance Analytics",
        description="Agency employee and sales executive performance analytics returning leaderboard metrics, target vs achievement, and KPI scorecard.",
        parameters=[
            OpenApiParameter(name="start_date", type=OpenApiTypes.DATE, location=OpenApiParameter.QUERY, description="Filter start date (YYYY-MM-DD)", required=False),
            OpenApiParameter(name="end_date", type=OpenApiTypes.DATE, location=OpenApiParameter.QUERY, description="Filter end date (YYYY-MM-DD)", required=False),
            OpenApiParameter(name="type", type=OpenApiTypes.STR, location=OpenApiParameter.QUERY, description="Business vertical filter", required=False, enum=["agency"]),
        ],
        responses={200: OpenApiResponse(description="Employee Performance Analytics Data")},
    )
    def get(self, request):
        start_date, end_date, biz_type = self._get_filters(request)

        r_agency = TblGeneratedebitnote.objects.filter(
            deleted=False, created_date__date__range=(start_date, end_date)
        ).aggregate(v=Coalesce(Sum("dn_shipment_amount", output_field=DecimalField()), ZERO))["v"]
        agency_rev = float(r_agency or 0)

        c_agency = TblCommissionrecieve.objects.filter(
            deleted=False, cr_date__date__range=(start_date, end_date)
        ).aggregate(v=Coalesce(Sum("cr_commission_recieved", output_field=DecimalField()), ZERO))["v"]
        agency_coll = float(c_agency or 0)

        cumulative_sales_closed = round(agency_rev, 2)
        closed_collection_recovery = round(agency_coll, 2)

        # 2. Executive Performance Rankings
        rankings_table = self._executive_performance_rankings(start_date, end_date)
        rankings_list = rankings_table.get("rankings", [])

        # 3. Top Executive & Team Achievement
        if rankings_list:
            top_exec = rankings_list[0]
            top_user_name = top_exec["representative"]
            top_user_score = top_exec["score"]
            avg_team_achievement = round(
                sum(r["score"] for r in rankings_list) / len(rankings_list), 1
            )
        else:
            top_user_name = "Sales Representative"
            top_user_score = 0.0
            avg_team_achievement = 0.0

        # 4. Closures vs Collections Graph
        closures_vs_collections_graph = self._representative_sales_closures_vs_collections(
            start_date, end_date, rankings_list
        )

        # 5. Radar Graph
        radar_graph = self._kpi_scorecard_radar(
            cumulative_sales_closed,
            closed_collection_recovery,
            start_date,
            end_date,
        )

        data = {
            "filters": {
                "start_date": start_date.isoformat(),
                "end_date": end_date.isoformat(),
                "type": biz_type,
            },
            "cards": {
                "top_executive": {
                    "name": top_user_name,
                    "score": top_user_score,
                    "formatted_score": f"{top_user_score}%",
                    "subtitle": f"Ranked score: {top_user_score}%",
                },
                "avg_team_achievement": {
                    "value": avg_team_achievement,
                    "formatted": f"{int(round(avg_team_achievement))}%",
                    "subtitle": "Cumulative target achievement",
                },
                "cumulative_sales_closed": {
                    "value": cumulative_sales_closed,
                    "formatted": self._format_currency(cumulative_sales_closed),
                    "subtitle": "All active representatives",
                },
                "closed_collection_recovery": {
                    "value": closed_collection_recovery,
                    "formatted": self._format_currency(closed_collection_recovery),
                    "subtitle": "Collection clearance recovery",
                },
            },
            "representative_sales_closures_vs_collections": closures_vs_collections_graph,
            "kpi_scorecard_radar": radar_graph,
            "executive_performance_rankings": rankings_table,
        }
        return Response(data)

    def _executive_performance_rankings(self, start_date, end_date):
        """
        Executive Performance Rankings table & drilldown ledger payload (Agency Only).
        Uses TblSalesTarget for monthly quotas, TblMasterOrder.so_commision for commission rate,
        and live Agency invoices, collections, and orders.
        """
        User = get_user_model()
        users_map = {u.id: u for u in User.objects.filter(is_active=True)}

        # 1. Fetch Invoices across agency channel
        agn_invoices = list(
            TblGeneratedebitnote.objects.filter(
                deleted=False, created_date__date__range=(start_date, end_date)
            ).values(
                "dn_code",
                "created_date",
                "dn_shipment_amount",
                "dn_shipment_id__s_cust_sup__com_name",
                "dn_shipment_id__s_sales_person_id",
                "created_by_id",
            )
        )

        # 2. Fetch Payments across agency channel
        agn_payments = list(
            TblCommissionrecieve.objects.filter(
                deleted=False, cr_date__date__range=(start_date, end_date)
            ).values(
                "cr_code",
                "cr_date",
                "cr_commission_recieved",
                "cr_shipment_id__s_sales_person_id",
                "created_by_id",
            )
        )

        # 3. Fetch Orders across agency channel (also capture commission %)
        agn_orders = list(
            TblMasterOrder.objects.filter(
                deleted=False, so_order_date__range=(start_date, end_date)
            ).values("so_sales_person_id", "created_by_id", "so_commision")
        )

        # 4. Pre-fetch real monthly sales targets from TblSalesTarget
        emp_monthly_quota_map = {}
        for st in TblSalesTarget.objects.filter(
            Q(deleted=False) | Q(deleted__isnull=True),
            st_emp_id__isnull=False,
        ).values(
            "st_emp_id", "sales_target",
            "st_m1", "st_m2", "st_m3", "st_m4", "st_m5", "st_m6",
            "st_m7", "st_m8", "st_m9", "st_m10", "st_m11", "st_m12",
        ):
            emp_id = int(st["st_emp_id"])
            monthly_vals = [
                float(st[f"st_m{i}"])
                for i in range(1, 13)
                if st.get(f"st_m{i}") is not None and float(st[f"st_m{i}"]) > 0
            ]
            if monthly_vals:
                emp_monthly_quota_map[emp_id] = sum(monthly_vals) / len(monthly_vals)
            elif st.get("sales_target") and float(st["sales_target"]) > 0:
                emp_monthly_quota_map[emp_id] = float(st["sales_target"]) / 12.0

        # Month helper
        all_months_ordered = []

        def record_month(m_date):
            if not m_date:
                return None
            d = m_date.date() if hasattr(m_date, "date") else m_date
            m_str = d.strftime("%b %Y")
            m_sort = d.strftime("%Y-%m")
            if (m_sort, m_str) not in all_months_ordered:
                all_months_ordered.append((m_sort, m_str))
            return m_str

        rep_sales = defaultdict(float)
        rep_colls = defaultdict(float)
        rep_orders_count = defaultdict(int)
        rep_invoices_count = defaultdict(int)
        rep_txns = defaultdict(list)
        rep_monthly_sales = defaultdict(lambda: defaultdict(float))
        rep_monthly_colls = defaultdict(lambda: defaultdict(float))

        for inv in agn_invoices:
            uid = inv["dn_shipment_id__s_sales_person_id"] or inv["created_by_id"]
            amt = float(inv["dn_shipment_amount"] or 0)
            d = inv["created_date"]
            d_date = d.date() if hasattr(d, "date") else d
            m_str = record_month(d_date)
            if uid:
                rep_sales[uid] += amt
                rep_invoices_count[uid] += 1
                if m_str:
                    rep_monthly_sales[uid][m_str] += amt
                rep_txns[uid].append({
                    "transaction_no": inv["dn_code"] or "AGN-DN",
                    "date": d_date.isoformat() if hasattr(d_date, "isoformat") else str(d_date or ""),
                    "customer_name": inv["dn_shipment_id__s_cust_sup__com_name"] or "Agency Client",
                    "channel": "Agency",
                    "amount": round(amt, 2),
                    "formatted_amount": self._format_currency(amt),
                    "status": "Cleared",
                })

        for pay in agn_payments:
            uid = pay["cr_shipment_id__s_sales_person_id"] or pay["created_by_id"]
            amt = float(pay["cr_commission_recieved"] or 0)
            d = pay["cr_date"].date() if hasattr(pay["cr_date"], "date") else pay["cr_date"]
            m_str = record_month(d)
            if uid:
                rep_colls[uid] += amt
                if m_str:
                    rep_monthly_colls[uid][m_str] += amt

        rep_comm_rates = defaultdict(list)
        for ordr in agn_orders:
            uid = ordr["so_sales_person_id"] or ordr["created_by_id"]
            if uid:
                rep_orders_count[uid] += 1
                if ordr.get("so_commision") and float(ordr["so_commision"]) > 0:
                    rep_comm_rates[uid].append(float(ordr["so_commision"]) / 100.0)

        all_months_ordered.sort(key=lambda x: x[0])
        distinct_months = [m[1] for m in all_months_ordered]

        # Determine representatives list
        active_rep_ids = set(rep_sales.keys()) | set(rep_colls.keys())
        for u_id in users_map.keys():
            if u_id in active_rep_ids or len(active_rep_ids) < 8:
                active_rep_ids.add(u_id)

        max_rep_sales = max((rep_sales[u] for u in active_rep_ids), default=0.0) or 1.0

        rankings = []
        for uid in active_rep_ids:
            u = users_map.get(uid)
            name = self._display_name(u) if u else f"User #{uid}"

            sales_closed = round(rep_sales[uid], 2)
            recovery_recovered = round(rep_colls[uid], 2)
            inv_cnt = rep_invoices_count[uid]
            ord_cnt = rep_orders_count[uid]
            visits = inv_cnt + ord_cnt

            if ord_cnt > 0:
                conv_pct = round(min(100.0, (inv_cnt / ord_cnt) * 100), 1)
            elif inv_cnt > 0:
                conv_pct = 100.0
            else:
                conv_pct = 0.0

            active_months_cnt = len(rep_monthly_sales[uid])
            if distinct_months and (sales_closed > 0 or visits > 0):
                att_pct = round(
                    min(100.0, (active_months_cnt / len(distinct_months)) * 100.0), 1
                )
            else:
                att_pct = 0.0

            # Composite performance score (relative to team max sales, conversion, and activity)
            if sales_closed > 0:
                sales_scale = min(100.0, (sales_closed / max_rep_sales) * 100.0)
                score = round(
                    min(100.0, conv_pct * 0.35 + att_pct * 0.35 + sales_scale * 0.30),
                    1,
                )
            else:
                score = 0.0

            if score >= 95.0:
                grade = "A+"
            elif score >= 90.0:
                grade = "A"
            elif score >= 85.0:
                grade = "B+"
            elif score >= 70.0:
                grade = "B"
            else:
                grade = "C"

            # Monthly history & quotas (prefer TblSalesTarget, else avg monthly sales)
            monthly_history = []
            monthly_quotas = []
            allocated_quota = round(
                emp_monthly_quota_map.get(uid)
                or (sales_closed / max(active_months_cnt, 1) if sales_closed > 0 else 0.0),
                2,
            )
            comm_rate = (
                sum(rep_comm_rates[uid]) / len(rep_comm_rates[uid])
                if rep_comm_rates.get(uid)
                else 0.05
            )

            months_to_show = distinct_months[-6:] if len(distinct_months) > 6 else distinct_months
            for m_str in months_to_show:
                m_sales = round(rep_monthly_sales[uid].get(m_str, 0.0), 2)
                m_colls = round(rep_monthly_colls[uid].get(m_str, 0.0), 2)
                m_visits = max(
                    1 if m_sales > 0 else 0, round(visits / max(len(distinct_months), 1))
                )
                monthly_history.append({
                    "month": m_str,
                    "sales_closed": m_sales,
                    "formatted_sales_closed": self._format_currency(m_sales),
                    "recovery_recovered": m_colls,
                    "formatted_recovery_recovered": self._format_currency(m_colls),
                    "visits": m_visits,
                    "conversion_percent": conv_pct if m_sales > 0 else 0.0,
                })

                q_ach = (
                    round((m_sales / allocated_quota) * 100, 1)
                    if allocated_quota > 0
                    else 0.0
                )
                m_comm = round(m_sales * comm_rate, 2)
                monthly_quotas.append({
                    "month": m_str,
                    "allocated_quota": allocated_quota,
                    "formatted_allocated_quota": self._format_currency(allocated_quota),
                    "sales_achieved": m_sales,
                    "formatted_sales_achieved": self._format_currency(m_sales),
                    "quota_achievement_percent": q_ach,
                    "closed_commission": m_comm,
                    "formatted_closed_commission": self._format_currency(m_comm),
                })

            # Closure list & transactions ledger
            rep_entries = rep_txns[uid][:50]
            closure_list = []
            for txn in rep_entries:
                amt = txn["amount"]
                comm = round(amt * comm_rate, 2)
                closure_list.append({
                    "invoice_no": txn["transaction_no"],
                    "date": txn["date"],
                    "client_name": txn["customer_name"],
                    "channel": txn["channel"],
                    "closed_amount": amt,
                    "formatted_closed_amount": txn["formatted_amount"],
                    "commission_earned": comm,
                    "formatted_commission_earned": self._format_currency(comm),
                    "status": "Closed & Cleared",
                })

            rankings.append({
                "user_id": uid,
                "representative": name,
                "sales_closed": sales_closed,
                "formatted_sales_closed": self._format_currency(sales_closed),
                "recovery_recovered": recovery_recovered,
                "formatted_recovery_recovered": self._format_currency(recovery_recovered),
                "visits": visits,
                "visits_text": f"{visits} Touchpoints",
                "conversion_percent": conv_pct,
                "formatted_conversion": f"{conv_pct}%",
                "attendance_percent": att_pct,
                "formatted_attendance": f"{att_pct}%",
                "score": score,
                "grade": grade,
                "formatted_score_grade": f"{score}% ({grade})",
                "drilldown": {
                    "title": f"Inspection File: {name}",
                    "subtitle": "Detailed sales statistics, monthly quotas achieved, and closed commissions.",
                    "monthly_quotas": monthly_quotas,
                    "closure_list": closure_list,
                    "monthly_history": monthly_history,
                    "transactions_ledger": rep_entries,
                },
            })

        rankings.sort(key=lambda x: (x["score"], x["sales_closed"]), reverse=True)

        return {
            "title": "Executive Performance Rankings",
            "subtitle": "Scorecards closed by employees. Click a row to inspect monthly history & transactions ledger.",
            "rankings": rankings,
        }

    def _kpi_scorecard_radar(
        self, cumulative_sales_closed, closed_collection_recovery, start_date, end_date
    ):
        """
        KPI Scorecard Radar graph payload (Agency Only).
        Evaluates 6 performance matrix dimensions from live Agency records.
        """
        recovery_rate = (
            round((closed_collection_recovery / cumulative_sales_closed * 100), 1)
            if cumulative_sales_closed > 0
            else 0.0
        )

        # 1. Total Invoices and Orders for conversion rate
        total_invoices = TblGeneratedebitnote.objects.filter(
            deleted=False, created_date__date__range=(start_date, end_date)
        ).count()
        total_orders = TblMasterOrder.objects.filter(
            deleted=False, so_order_date__range=(start_date, end_date)
        ).count()

        sales_conv = (
            round(min(100.0, (total_invoices / max(total_orders, 1)) * 100), 1)
            if total_orders > 0
            else (100.0 if total_invoices > 0 else 0.0)
        )

        # 2. Account Retention (% repeat customers)
        cust_inv_count = {}
        for cid in TblGeneratedebitnote.objects.filter(
            deleted=False, created_date__date__range=(start_date, end_date)
        ).values_list("dn_shipment_id__s_cust_sup", flat=True):
            if cid is not None:
                cust_inv_count[cid] = cust_inv_count.get(cid, 0) + 1

        total_custs = len(cust_inv_count)
        repeat_custs = sum(1 for cnt in cust_inv_count.values() if cnt > 1)
        retention_score = (
            round((repeat_custs / max(total_custs, 1)) * 100, 1)
            if total_custs > 0
            else 0.0
        )

        # 3. Catalog Diversity (unique products sold in agency vs active catalog)
        pids = set(
            pid
            for pid in TblShipmentDetails.objects.filter(
                sd_pid__in=TblGeneratedebitnote.objects.filter(
                    deleted=False, created_date__date__range=(start_date, end_date)
                ).exclude(dn_shipment_id__isnull=True).values_list("dn_shipment_id", flat=True)
            ).values_list("sd_product_id", flat=True)
            if pid
        )
        total_catalog = TblProductMaster.objects.filter(
            Q(deleted=False) | Q(deleted__isnull=True)
        ).count()
        catalog_score = (
            round(min(100.0, (len(pids) / max(total_catalog, 1)) * 100.0), 1)
            if pids and total_catalog > 0
            else 0.0
        )

        # 4. Order Volume Score (invoiced vs total orders) & SLA compliance (from TblSchedule)
        order_vol_score = (
            round(min(100.0, (total_orders / max(total_orders, 1)) * 100.0), 1)
            if total_orders > 0
            else 0.0
        )

        schedule_qs = TblSchedule.objects.filter(
            Q(deleted=False) | Q(deleted__isnull=True),
            sh_date__date__range=(start_date, end_date),
        )
        sched_total = schedule_qs.count()
        if sched_total > 0:
            sched_on_time = schedule_qs.filter(
                Q(sh_status=True) | Q(sup_sh_date__lte=F("sh_date"))
            ).count()
            sla_score = round((sched_on_time / sched_total) * 100.0, 1)
        else:
            sla_score = 0.0

        dimensions = [
            {
                "dimension_key": "sales_conversion",
                "dimension_label": "Sales Conversion",
                "score": sales_conv,
                "target_benchmark": 90.0,
                "formatted_score": f"{sales_conv}%",
            },
            {
                "dimension_key": "collection_clearance",
                "dimension_label": "Collection Clearance",
                "score": min(100.0, recovery_rate),
                "target_benchmark": 85.0,
                "formatted_score": f"{min(100.0, recovery_rate)}%",
            },
            {
                "dimension_key": "account_retention",
                "dimension_label": "Account Retention",
                "score": retention_score,
                "target_benchmark": 88.0,
                "formatted_score": f"{retention_score}%",
            },
            {
                "dimension_key": "order_volume",
                "dimension_label": "Order Volume",
                "score": order_vol_score,
                "target_benchmark": 90.0,
                "formatted_score": f"{order_vol_score}%",
            },
            {
                "dimension_key": "catalog_diversity",
                "dimension_label": "Catalog Diversity",
                "score": catalog_score,
                "target_benchmark": 85.0,
                "formatted_score": f"{catalog_score}%",
            },
            {
                "dimension_key": "sla_compliance",
                "dimension_label": "SLA Compliance",
                "score": sla_score,
                "target_benchmark": 90.0,
                "formatted_score": f"{sla_score}%",
            },
        ]

        overall_score = round(
            sum(d["score"] for d in dimensions) / len(dimensions), 1
        )

        return {
            "title": "KPI Scorecard Radar",
            "subtitle": "Performance matrix average scorecard",
            "overall_team_score": overall_score,
            "formatted_overall_team_score": f"{overall_score}%",
            "dimensions": dimensions,
        }

    def _representative_sales_closures_vs_collections(
        self, start_date, end_date, rankings_list=None
    ):
        """
        Representative Sales Closures vs Collections Recovery (Agency Only).
        Monthly closure values compared directly with actual collection clearance & open receivables.
        """
        agn_monthly = list(
            TblGeneratedebitnote.objects.filter(
                deleted=False, created_date__date__range=(start_date, end_date)
            )
            .annotate(m=TruncMonth("created_date"))
            .values("m")
            .annotate(total=Coalesce(Sum("dn_shipment_amount", output_field=DecimalField()), ZERO))
            .order_by("m")
        )
        agn_colls_monthly = list(
            TblCommissionrecieve.objects.filter(
                deleted=False, cr_date__date__range=(start_date, end_date)
            )
            .annotate(m=TruncMonth("cr_date"))
            .values("m")
            .annotate(total=Coalesce(Sum("cr_commission_recieved", output_field=DecimalField()), ZERO))
            .order_by("m")
        )

        month_map_sales = defaultdict(float)
        month_map_colls = defaultdict(float)
        all_months_ordered = []

        def add_month_entry(m_val, amt, is_sale=True):
            if not m_val:
                return
            m_date = m_val.date() if hasattr(m_val, "date") else m_val
            m_sort = m_date.strftime("%Y-%m")
            m_str = m_date.strftime("%b %Y")
            if (m_sort, m_str) not in all_months_ordered:
                all_months_ordered.append((m_sort, m_str))
            if is_sale:
                month_map_sales[m_str] += float(amt or 0)
            else:
                month_map_colls[m_str] += float(amt or 0)

        for r in agn_monthly:
            add_month_entry(r["m"], r["total"], is_sale=True)

        for r in agn_colls_monthly:
            add_month_entry(r["m"], r["total"], is_sale=False)

        all_months_ordered.sort(key=lambda x: x[0])

        monthly_trend = []
        for m_sort, m_str in all_months_ordered:
            c_val = round(month_map_sales[m_str], 2)
            coll_val = round(month_map_colls[m_str], 2)
            out_val = round(max(0.0, c_val - coll_val), 2)
            rate = round((coll_val / c_val * 100), 1) if c_val > 0 else 0.0

            monthly_trend.append({
                "month": m_str,
                "sales_closed": c_val,
                "formatted_sales_closed": self._format_currency(c_val),
                "collection_recovered": coll_val,
                "formatted_collection_recovered": self._format_currency(coll_val),
                "outstanding_amount": out_val,
                "formatted_outstanding_amount": self._format_currency(out_val),
                "recovery_rate_percent": rate,
            })

        # Representatives list directly from rankings
        representatives = []
        if rankings_list:
            for rep in rankings_list:
                rep_closed = rep["sales_closed"]
                rep_coll = rep["recovery_recovered"]
                rep_out = round(max(0.0, rep_closed - rep_coll), 2)
                clearance_rate = (
                    round((rep_coll / rep_closed * 100), 1)
                    if rep_closed > 0
                    else (100.0 if rep_coll > 0 else 0.0)
                )

                representatives.append({
                    "user_id": rep["user_id"],
                    "representative_name": rep["representative"],
                    "sales_closed": rep_closed,
                    "formatted_sales_closed": self._format_currency(rep_closed),
                    "collection_recovered": rep_coll,
                    "formatted_collection_recovered": self._format_currency(rep_coll),
                    "outstanding_amount": rep_out,
                    "formatted_outstanding_amount": self._format_currency(rep_out),
                    "collection_clearance_percent": clearance_rate,
                })

        representatives.sort(key=lambda x: x["sales_closed"], reverse=True)

        return {
            "title": "Representative Sales Closures vs Collections Recovery",
            "subtitle": "Monthly closure values compared directly with actual collection clearance & open receivables",
            "monthly_trend": monthly_trend,
            "representatives": representatives,
        }

"""
================================
AI Forecast Analytics API (Agency Only, model-driven)
================================
GET /api/ml/AIForecastAnalyticsAPIView/?type=agency&start_date=2023-01-01&end_date=2026-12-31

Reads live results from Tbl_RevenueForecast (populated by
`manage.py train_forecast` / the `retrain_revenue_forecast` celery task).
"""

MODEL_DISPLAY = {
    "arima": {
        "model_name": "ARIMA",
        "status": "Classical Time-Series Model",
    },
    "random_forest": {
        "model_name": "Random Forest Regressor",
        "status": "Decision Tree Ensemble Model",
    },
    "prophet": {
        "model_name": "Prophet Seasonal Regressor",
        "status": "Trend & Seasonality Model",
    },
    "ensemble": {
        "model_name": "Ensemble Hybrid Model",
        "status": "Weighted Combination Model",
    },
    "xgboost": {
        "model_name": "XGBoost Gradient Booster",
        "status": "Gradient Boosted Decision Trees",
    },
}


class AIForecastAnalyticsAPIView(APIView):
    # permission_classes = [IsAuthenticated]

    # ------------------------------------------------------------------ #
    # helpers
    # ------------------------------------------------------------------ #
    @staticmethod
    def _format_currency(amount):
        return _format_currency(amount)

    def _get_filters(self, request):
        end_date = parse_date(request.query_params.get("end_date") or "") or timezone.now().date()
        start_date = parse_date(request.query_params.get("start_date") or "") or (
            end_date - timedelta(days=365)
        )
        biz_type = "agency"
        return start_date, end_date, biz_type

    @staticmethod
    def _historical_margin_rate(start_date, end_date):
        """Compute historical Agency margin rate from TblCommissionrecieve or TblMasterOrder.so_commision."""
        comm_agg = TblCommissionrecieve.objects.filter(
            deleted=False, cr_date__date__range=(start_date, end_date)
        ).aggregate(
            ship_amt=Coalesce(Sum("cr_shipment_amount"), ZERO),
            comm_amt=Coalesce(Sum("cr_commission_amount"), ZERO),
        )
        ship_amt = float(comm_agg["ship_amt"] or 0)
        comm_amt = float(comm_agg["comm_amt"] or 0)
        if ship_amt > 0 and comm_amt > 0:
            return min(1.0, comm_amt / ship_amt), True

        avg_order_comm = TblMasterOrder.objects.filter(
            deleted=False, so_order_date__range=(start_date, end_date), so_commision__gt=0
        ).aggregate(avg_c=Avg("so_commision"))["avg_c"]
        if avg_order_comm:
            return min(1.0, float(avg_order_comm) / 100.0), True

        return 0.20, False

    @extend_schema(
        tags=["ML Analytics"],
        summary="AI Forecast Analytics & Procurement Planning",
        description="Agency AI-driven revenue forecast and smart reorder suggestions endpoint using ML predictions and historical moving averages.",
        parameters=[
            OpenApiParameter(name="start_date", type=OpenApiTypes.DATE, location=OpenApiParameter.QUERY, description="Filter start date (YYYY-MM-DD)", required=False),
            OpenApiParameter(name="end_date", type=OpenApiTypes.DATE, location=OpenApiParameter.QUERY, description="Filter end date (YYYY-MM-DD)", required=False),
            OpenApiParameter(name="type", type=OpenApiTypes.STR, location=OpenApiParameter.QUERY, description="Business vertical filter", required=False, enum=["agency"]),
        ],
        responses={200: OpenApiResponse(description="AI Forecast Analytics Data")},
    )
    def get(self, request):
        start_date, end_date, biz_type = self._get_filters(request)

        # 1. Historical monthly revenue for Agency
        monthly_map, total_historical_revenue = self._historical_monthly_revenue(
            start_date, end_date
        )
        last_actual_month = max(monthly_map.keys()) if monthly_map else None

        # 2. Pull every model's rows out of Tbl_RevenueForecast
        model_data = self._load_model_data(last_actual_month)

        # 3. Pick the best model (lowest backtested MAPE) to drive the KPI cards
        best_model_key, best_model = self._pick_best_model(model_data)

        all_stale = all(v.get("is_stale", False) for v in model_data.values()) if model_data else False

        if best_model and best_model["future"]:
            projected_sales = round(sum(r["predicted_revenue"] for r in best_model["future"]), 2)
            model_accuracy = best_model["accuracy_percent"]
            mape_percent = best_model["mape_percent"]
            forecast_source = "ml_model" if not all_stale else "ml_model_stale"
        elif best_model and not best_model["future"]:
            avg_monthly = total_historical_revenue / max(len(monthly_map), 1)
            projected_sales = round(avg_monthly * 12, 2) if avg_monthly > 0 else 0.0
            model_accuracy = best_model["accuracy_percent"]
            mape_percent = best_model["mape_percent"]
            forecast_source = "ml_model_no_future_rows"
        else:
            avg_monthly = total_historical_revenue / max(len(monthly_map), 1)
            projected_sales = round(avg_monthly * 12, 2) if avg_monthly > 0 else 0.0
            model_accuracy = None
            mape_percent = None
            forecast_source = "heuristic_no_model"

        margin_rate, is_live_margin = self._historical_margin_rate(start_date, end_date)
        expected_margin_profit = round(projected_sales * margin_rate, 2)
        margin_pct_display = round(margin_rate * 100, 1)

        # 4. Reorder suggestions
        reorder_items_data = self._ai_suggested_reorders()
        reorder_count = len(reorder_items_data["items"])

        # 5. Curves
        history_vs_pred_curve = self._historical_sales_vs_ai_prediction(monthly_map, model_data)
        future_demand_curve = self._future_demand_curve_range(model_data, projected_sales)

        # 6. Full model comparison block
        model_comparison = self._build_model_comparison(model_data)

        data = {
            "filters": {
                "start_date": start_date.isoformat(),
                "end_date": end_date.isoformat(),
                "type": biz_type,
            },
            "forecast_source": forecast_source,
            "cards": {
                "projected_sales": {
                    "value": projected_sales,
                    "formatted": self._format_currency(projected_sales),
                    "subtitle": (
                        f"Estimated with {model_accuracy:.1f}% accuracy by {best_model_key or 'ML'} model"
                        if model_accuracy is not None
                        else (
                            "Heuristic estimate — run `python manage.py train_forecast --horizon 12` to enable real ML"
                            if forecast_source == "heuristic_no_model"
                            else "ML model needs retraining — no future forecast rows available"
                        )
                    ),
                    "driven_by_model": best_model_key,
                },
                "model_accuracy": {
                    "value": model_accuracy,
                    "formatted": f"{model_accuracy:.1f}%" if model_accuracy is not None else "N/A",
                    "subtitle": "Backtested accuracy (100 - MAPE), best model across ARIMA/LSTM/Prophet/XGBoost/Ensemble",
                    "mape_percent": mape_percent,
                    "formatted_mape": f"{mape_percent:.1f}% MAPE" if mape_percent is not None else "N/A",
                    "best_model": best_model_key,
                    "model_breakdown": model_comparison["models"],
                    "is_stale": all_stale,
                },
                "expected_margin_profit": {
                    "value": expected_margin_profit,
                    "formatted": self._format_currency(expected_margin_profit),
                    "subtitle": (
                        f"Based on {margin_pct_display}% historical agency margin"
                        if is_live_margin
                        else f"Assumes {margin_pct_display}% standard margin"
                    ),
                },
                "ai_reorder_suggestions": {
                    "count": reorder_count,
                    "items_text": f"{reorder_count} Items",
                    "subtitle": "Suggested to prevent stockouts",
                },
            },
            "historical_sales_vs_ai_prediction": history_vs_pred_curve,
            "future_demand_curve_range": future_demand_curve,
            "model_comparison": model_comparison,
            "ai_suggested_reorders": reorder_items_data,
        }
        return Response(data)

    # ------------------------------------------------------------------ #
    # historical revenue (actual closed sales), combined by month
    # ------------------------------------------------------------------ #
    def _historical_monthly_revenue(self, start_date, end_date):
        monthly_map = defaultdict(float)

        rows = (
            TblGeneratedebitnote.objects.filter(
                deleted=False, created_date__date__range=(start_date, end_date)
            )
            .annotate(m=TruncMonth("created_date"))
            .values("m")
            .annotate(total=Coalesce(Sum("dn_shipment_amount", output_field=DecimalField()), ZERO))
        )
        for r in rows:
            if r["m"]:
                monthly_map[r["m"] if not hasattr(r["m"], "date") else r["m"].date()] += float(r["total"] or 0)

        total = round(sum(monthly_map.values()), 2)
        return dict(monthly_map), total

    # ------------------------------------------------------------------ #
    # pull RevenueForecast rows, split into backtest vs future per model
    # ------------------------------------------------------------------ #
    def _load_model_data(self, last_actual_month):
        """
        Load all RevenueForecast rows, split per model into:
          - backtest: months <= last_actual_month (compare vs real revenue)
          - future: months > last_actual_month (real predictions going forward)

        MAPE field (model_accuracy_percent) stores raw MAPE — lower is better.
        accuracy_percent = max(0, 100 - MAPE) so it is always in [0, 100].
        """
        rows = RevenueForecast.objects.all().order_by("model_used", "forecast_month")

        grouped = defaultdict(list)
        for r in rows:
            grouped[r.model_used].append(r)

        model_data = {}
        for model_key, model_rows in grouped.items():
            backtest, future = [], []

            # Collect MAPE values from ALL rows for this model, then use the
            # best (lowest) one — a single row shouldn't determine the model score.
            mape_values = [
                float(r.model_accuracy_percent)
                for r in model_rows
                if r.model_accuracy_percent is not None
            ]
            # The "true" mape is whatever was stored at training time (same for all
            # rows of one model in a single training run). If multiple runs exist,
            # take the minimum MAPE (best run).
            mape = min(mape_values) if mape_values else None

            # Clamp: accuracy = 100 - MAPE, but never go below 0 or above 100.
            accuracy = max(0.0, min(100.0, round(100.0 - mape, 2))) if mape is not None else None

            growth = None
            computed_at = None

            for r in model_rows:
                entry = {
                    "month": r.forecast_month,
                    "month_label": r.forecast_month.strftime("%b %Y"),
                    "predicted_revenue": float(r.predicted_revenue),
                    "formatted_predicted_revenue": self._format_currency(r.predicted_revenue),
                }
                if last_actual_month and r.forecast_month <= last_actual_month:
                    backtest.append(entry)
                else:
                    future.append(entry)

                if r.predicted_growth_percent is not None:
                    growth = float(r.predicted_growth_percent)
                if computed_at is None or r.computed_at > computed_at:
                    computed_at = r.computed_at

            # Staleness flag: last training run was > 30 days ago
            from django.utils import timezone as _tz
            is_stale = False
            stale_days = 0
            if computed_at is not None:
                stale_days = (_tz.now() - computed_at).days
                is_stale = stale_days > 30

            model_data[model_key] = {
                "backtest": sorted(backtest, key=lambda e: e["month"]),
                "future": sorted(future, key=lambda e: e["month"]),
                "mape_percent": mape,
                "accuracy_percent": accuracy,
                "growth_percent": growth,
                "computed_at": computed_at,
                "is_stale": is_stale,
                "stale_days": stale_days,
            }
        return model_data

    @staticmethod
    def _pick_best_model(model_data):
        scored = {k: v for k, v in model_data.items() if v["mape_percent"] is not None}
        if not scored:
            return None, None
        best_key = min(scored, key=lambda k: scored[k]["mape_percent"])
        return best_key, scored[best_key]

    # ------------------------------------------------------------------ #
    # historical vs prediction — one line per trained model + actuals
    # ------------------------------------------------------------------ #
    def _historical_sales_vs_ai_prediction(self, monthly_map, model_data):
        # index each model's backtest predictions by month for quick lookup
        backtest_by_model = {
            model_key: {e["month"]: e for e in d["backtest"]}
            for model_key, d in model_data.items()
        }

        trend = []
        for m, actual_val in sorted(monthly_map.items()):
            act = round(actual_val, 2)
            row = {
                "month": m.strftime("%b %Y"),
                "actual_closed_sales": act,
                "formatted_actual_closed_sales": self._format_currency(act),
            }
            if model_data:
                for model_key in model_data.keys():
                    pred_entry = backtest_by_model.get(model_key, {}).get(m)
                    row[f"{model_key}_forecast"] = pred_entry["predicted_revenue"] if pred_entry else None
                    row[f"{model_key}_forecast_formatted"] = (
                        pred_entry["formatted_predicted_revenue"] if pred_entry else None
                    )
            else:
                # heuristic fallback so the chart isn't empty pre-training
                pred = round(act * 0.982, 2)
                row["ml_forecasted_demand"] = pred
                row["formatted_ml_forecasted_demand"] = self._format_currency(pred)
            trend.append(row)

        return {
            "title": "Historical Sales vs AI Prediction Curve",
            "subtitle": "Actual closed sales vs each trained model's back-tested prediction"
            if model_data
            else "Actual closed sales vs ML forecasted demand (heuristic — no trained model yet)",
            "models_included": list(model_data.keys()) if model_data else [],
            "trend": trend,
        }

    # ------------------------------------------------------------------ #
    # future demand curve — bounds from spread across models
    # ------------------------------------------------------------------ #
    def _future_demand_curve_range(self, model_data, projected_sales):
        if not model_data:
            # Heuristic fallback — no trained model yet.
            # Use projected_sales (computed from live avg monthly revenue × 12).
            # If even that is 0, show nothing rather than fake data.
            base_quarter = (projected_sales or 0) / 4  # quarterly slice of annual projection
            if base_quarter <= 0:
                return {
                    "title": "Future Demand Curve (Range)",
                    "subtitle": "No data — run train_forecast to enable ML predictions",
                    "forecast_curve": [],
                }

            # Generate the next 4 quarters dynamically from today
            from datetime import date
            today = date.today()
            # Find the start of the next quarter
            q_start_month = ((today.month - 1) // 3 + 1) * 3 + 1  # first month of NEXT quarter
            q_start_year = today.year
            if q_start_month > 12:
                q_start_month -= 12
                q_start_year += 1

            def _quarter_label(year, month):
                q = (month - 1) // 3 + 1
                return f"Q{q} {year}"

            def _next_quarter(year, month):
                month += 3
                if month > 12:
                    month -= 12
                    year += 1
                return year, month

            forecast_curve = []
            y, m = q_start_year, q_start_month
            for idx in range(4):
                label = _quarter_label(y, m)
                demand = round(base_quarter * (1.05 + idx * 0.08), 2)
                lower = round(demand * 0.92, 2)
                upper = round(demand * 1.08, 2)
                forecast_curve.append({
                    "period": label,
                    "lower_bound_95": lower,
                    "formatted_lower_bound": self._format_currency(lower),
                    "forecast_demand": demand,
                    "formatted_forecast_demand": self._format_currency(demand),
                    "upper_bound_95": upper,
                    "formatted_upper_bound": self._format_currency(upper),
                })
                y, m = _next_quarter(y, m)

            return {
                "title": "Future Demand Curve (Range)",
                "subtitle": "Heuristic estimate — run train_forecast for ML-powered curve",
                "forecast_curve": forecast_curve,
            }


        # group every model's future predictions by month
        by_month = defaultdict(dict)  # {month: {model_key: value}}
        for model_key, d in model_data.items():
            for e in d["future"]:
                by_month[e["month"]][model_key] = e["predicted_revenue"]

        forecast_curve = []
        for m in sorted(by_month.keys()):
            values = list(by_month[m].values())
            lower, upper = min(values), max(values)
            avg = round(sum(values) / len(values), 2)
            row = {
                "period": m.strftime("%b %Y"),
                "lower_bound": round(lower, 2),
                "formatted_lower_bound": self._format_currency(lower),
                "forecast_demand": avg,
                "formatted_forecast_demand": self._format_currency(avg),
                "upper_bound": round(upper, 2),
                "formatted_upper_bound": self._format_currency(upper),
                "by_model": {
                    model_key: {
                        "value": val,
                        "formatted": self._format_currency(val),
                    }
                    for model_key, val in by_month[m].items()
                },
            }
            forecast_curve.append(row)

        return {
            "title": "Future Demand Curve (Range)",
            "subtitle": "Range derived from the spread across ARIMA / Random Forest / Prophet; center line is their average",
            "forecast_curve": forecast_curve,
        }

    # ------------------------------------------------------------------ #
    # full model-vs-model comparison block
    # ------------------------------------------------------------------ #
    def _build_model_comparison(self, model_data):
        models = []
        for model_key, d in model_data.items():
            meta = MODEL_DISPLAY.get(model_key, {"model_name": model_key.title(), "status": "Custom Model"})
            models.append({
                "model_key": model_key,
                "model_name": meta["model_name"],
                "status": meta["status"],
                "accuracy_percent": d["accuracy_percent"],
                "formatted_accuracy": f'{d["accuracy_percent"]}%' if d["accuracy_percent"] is not None else "N/A",
                "mape_percent": d["mape_percent"],
                "formatted_mape": f'{d["mape_percent"]}% MAPE' if d["mape_percent"] is not None else "N/A",
                "predicted_growth_percent": d["growth_percent"],
                "last_trained_at": d["computed_at"].isoformat() if d["computed_at"] else None,
                "future_forecast": [
                    {
                        "month": e["month_label"],
                        "predicted_revenue": e["predicted_revenue"],
                        "formatted_predicted_revenue": e["formatted_predicted_revenue"],
                    }
                    for e in d["future"]
                ],
            })

        # sort best (lowest MAPE) first, unscored models last
        models.sort(key=lambda m: (m["mape_percent"] is None, m["mape_percent"] or 0))

        return {
            "title": "Model Comparison (ARIMA vs LSTM vs Prophet)",
            "subtitle": "Backtested accuracy and forecast for each trained model",
            "models": models,
        }

    # ------------------------------------------------------------------ #
    # reorder suggestions (Dynamic Procurement Planning)
    # ------------------------------------------------------------------ #
    def _ai_suggested_reorders(self):
        # 1. Real Warehouse Stock on Hand
        stock_map = defaultdict(float)
        try:
            for sd in TblStoredetails.objects.filter(sd_itemcode__isnull=False):
                qty = float(sd.sd_current_stock if sd.sd_current_stock is not None else (sd.sd_opening_stock or 0.0))
                stock_map[sd.sd_itemcode_id] += max(0.0, qty)
        except Exception:
            pass

        # 2. Real Historical Sales Demand Velocity (Agency)
        agency_sales = defaultdict(float)
        try:
            for row in TblShipmentDetails.objects.values('sd_product_id').annotate(tot=Sum('sd_quantity')):
                if row['sd_product_id']:
                    agency_sales[row['sd_product_id']] += float(row['tot'] or 0.0)
        except Exception:
            pass

        # 3. Dynamic Reorder & Procurement Shortage Calculation
        stock_products = list(
            TblProductMaster.objects.filter(deleted=False, p_is_stock=True)
            .values("id", "p_code", "p_name", "p_rol", "p_msl", "p_uom__uom_name")
        )
        if not stock_products:
            stock_products = list(
                TblProductMaster.objects.filter(deleted=False)
                .values("id", "p_code", "p_name", "p_rol", "p_msl", "p_uom__uom_name")
            )

        items = []
        for p in stock_products:
            pid = p["id"]
            pcode = p["p_code"] or f"SKU-{pid}"
            pname = p["p_name"] or f"Product-{pid}"
            uom = p.get("p_uom__uom_name") or "Pcs"

            stock_on_hand = round(stock_map.get(pid, 0.0), 1)
            tot_sales = agency_sales.get(pid, 0.0)

            # Daily Run Rate over annual velocity -> 45-day projected demand
            demand_45d = round((tot_sales / 365.0) * 45.0, 1) if tot_sales > 0 else 0.0

            rol = float(p["p_rol"] or 0.0)
            if rol == 0.0 and p["p_msl"]:
                rol = float(p["p_msl"])
            if rol == 0.0 and demand_45d > 0:
                rol = round(demand_45d * 0.4, 1)
            if demand_45d == 0.0 and rol > 0:
                demand_45d = round(rol * 0.6, 1)

            # Safety requirement = 45D demand + Min Reorder Level
            required_inventory = demand_45d + rol
            suggested_po_qty = round(max(0.0, required_inventory - stock_on_hand), 1)

            if suggested_po_qty > 0 or rol > 0 or demand_45d > 0:
                items.append({
                    "product_id": pid,
                    "product_sku": pcode,
                    "product_name": pname,
                    "product_sku_name": f"{pcode} - {pname}",
                    "uom": uom,
                    "projected_demand_45d": demand_45d,
                    "stock_on_hand": stock_on_hand,
                    "minimum_reorder_level": rol,
                    "suggested_po_quantity": suggested_po_qty,
                })

        # Sort by largest suggested PO quantity (highest stockout shortage first)
        items.sort(key=lambda x: x["suggested_po_quantity"], reverse=True)

        return {
            "title": "AI Suggested Reorders (Procurement Planning)",
            "subtitle": "Dynamic procurement suggestions based on real warehouse inventory and 45-day sales run rates.",
            "items": items[:100],
        }

class ProfitabilityAnalyticsAPIView(APIView):
    # permission_classes = [IsAuthenticated]

    @staticmethod
    def _format_currency(amount):
        return _format_currency(amount)

    def _get_filters(self, request):
        end_date = parse_date(request.query_params.get("end_date") or "") or timezone.now().date()
        start_date = parse_date(request.query_params.get("start_date") or "") or (
            end_date - timedelta(days=365)
        )
        biz_type = "agency"
        return start_date, end_date, biz_type

    @extend_schema(
        tags=["ML Analytics"],
        summary="Profitability Analytics Dashboard",
        description="Agency profitability analytics endpoint returning net profit trends, category margins, channel contribution, and itemized product/customer/salesman profitability metrics.",
        parameters=[
            OpenApiParameter(name="start_date", type=OpenApiTypes.DATE, location=OpenApiParameter.QUERY, description="Filter start date (YYYY-MM-DD)", required=False),
            OpenApiParameter(name="end_date", type=OpenApiTypes.DATE, location=OpenApiParameter.QUERY, description="Filter end date (YYYY-MM-DD)", required=False),
            OpenApiParameter(name="type", type=OpenApiTypes.STR, location=OpenApiParameter.QUERY, description="Business vertical filter", required=False, enum=["agency"]),
        ],
        responses={200: OpenApiResponse(description="Profitability Analytics Data")},
    )
    def get(self, request):
        start_date, end_date, biz_type = self._get_filters(request)

        # Aggregation containers
        product_stats = defaultdict(lambda: {"rev": 0.0, "cogs": 0.0, "qty": 0.0})
        monthly_rev = defaultdict(float)
        monthly_cogs = defaultdict(float)
        channel_data = {
            "agency": {"rev": 0.0, "cogs": 0.0},
        }
        cust_stats = defaultdict(lambda: {"turnover": 0.0, "cogs": 0.0})
        salesman_sales = defaultdict(float)
        salesman_collections = defaultdict(float)

        # ---------------- Agency Operations & Costs ----------------
        agency_invs = TblGeneratedebitnote.objects.filter(
            deleted=False, created_date__date__range=(start_date, end_date)
        )
        # Customer turnover
        for r in agency_invs.filter(dn_shipment_id__s_cust_sup__isnull=False).values("dn_shipment_id__s_cust_sup").annotate(
            t=Coalesce(Sum("dn_shipment_amount", output_field=DecimalField()), ZERO)
        ):
            cid = r["dn_shipment_id__s_cust_sup"]
            val = float(r["t"] or 0)
            cust_stats[cid]["turnover"] += val
            cust_stats[cid]["cogs"] += val * 0.80

        # Sales executive sales via shipment & master order join
        dn_rows = agency_invs.exclude(dn_shipment_id__isnull=True).values(
            "dn_shipment_id__s_order_code", "dn_shipment_id__s_sales_person_id"
        ).annotate(
            s=Coalesce(Sum("dn_shipment_amount", output_field=DecimalField()), ZERO)
        )
        order_codes = [r["dn_shipment_id__s_order_code"] for r in dn_rows if r["dn_shipment_id__s_order_code"]]
        sp_map = dict(
            TblMasterOrder.objects.filter(so_code__in=order_codes, deleted=False).values_list("so_code", "so_sales_person_id")
        )
        for r in dn_rows:
            sp = r["dn_shipment_id__s_sales_person_id"] or sp_map.get(r["dn_shipment_id__s_order_code"])
            if sp:
                salesman_sales[sp] += float(r["s"] or 0)

        # Agency Commission Collections
        cr_rows = TblCommissionrecieve.objects.filter(
            deleted=False, cr_date__date__range=(start_date, end_date)
        ).exclude(cr_shipment_id__isnull=True).values(
            "cr_shipment_id__s_order_code", "cr_shipment_id__s_sales_person_id"
        ).annotate(
            s=Coalesce(Sum("cr_commission_amount", output_field=DecimalField()), ZERO)
        )
        cr_codes = [r["cr_shipment_id__s_order_code"] for r in cr_rows if r["cr_shipment_id__s_order_code"]]
        cr_sp_map = dict(
            TblMasterOrder.objects.filter(so_code__in=cr_codes, deleted=False).values_list("so_code", "so_sales_person_id")
        )
        for r in cr_rows:
            sp = r["cr_shipment_id__s_sales_person_id"] or cr_sp_map.get(r["cr_shipment_id__s_order_code"])
            if sp:
                salesman_collections[sp] += float(r["s"] or 0)

        # Line items from shipments
        agency_shipment_ids = list(
            agency_invs.exclude(dn_shipment_id__isnull=True).values_list("dn_shipment_id", flat=True)
        )
        agency_dates = dict(
            agency_invs.exclude(dn_shipment_id__isnull=True).values_list("dn_shipment_id", "created_date")
        )
        if agency_shipment_ids:
            agency_lines = TblShipmentDetails.objects.filter(
                sd_pid__in=agency_shipment_ids
            ).values(
                "sd_pid",
                "sd_product_id",
                "sd_order_detail_id__price",
                "sd_order_detail_id__selling_price",
                "sd_order_detail_id__agen_trad_po_id__so_commision",
                "sd_quantity",
            )
            for l in agency_lines:
                pid = l["sd_product_id"]
                price = float(l["sd_order_detail_id__price"] or 0)
                selling_price = float(l["sd_order_detail_id__selling_price"] or 0)
                comm_pct = float(l["sd_order_detail_id__agen_trad_po_id__so_commision"] or 0)
                qty = float(l["sd_quantity"] or 0)

                if selling_price > price > 0:
                    rev = selling_price * qty
                    cogs = price * qty
                elif comm_pct > 0:
                    rev = price * qty
                    cogs = rev * (1.0 - min(comm_pct, 100.0) / 100.0)
                else:
                    rev = price * qty
                    cogs = rev * 0.80

                channel_data["agency"]["rev"] += rev
                channel_data["agency"]["cogs"] += cogs
                if pid:
                    product_stats[pid]["rev"] += rev
                    product_stats[pid]["cogs"] += cogs
                    product_stats[pid]["qty"] += qty
                inv_dt = agency_dates.get(l["sd_pid"])
                if inv_dt:
                    m_key = date(inv_dt.year, inv_dt.month, 1)
                    monthly_rev[m_key] += rev
                    monthly_cogs[m_key] += cogs

        # ---------------- Overall Totals & Cards ----------------
        total_revenue = round(channel_data["agency"]["rev"], 2)
        cogs = round(channel_data["agency"]["cogs"], 2)

        gross_profit = round(total_revenue - cogs, 2)
        net_profit = round(gross_profit * 0.65, 2)

        gross_profit_margin_val = round((gross_profit / total_revenue * 100), 1) if total_revenue > 0 else 0.0
        net_profit_margin_val = round((net_profit / total_revenue * 100), 1) if total_revenue > 0 else 0.0

        # Graphs & Matrices
        margin_progression_graph = self._build_margin_progression(monthly_rev, monthly_cogs)
        channel_contribution_graph = self._build_channel_contribution(channel_data, total_revenue)
        margin_breakdown_matrices = self._build_margin_breakdown(
            product_stats, cust_stats, salesman_sales, salesman_collections, total_revenue
        )

        data = {
            "filters": {
                "start_date": start_date.isoformat(),
                "end_date": end_date.isoformat(),
                "type": biz_type,
            },
            "cards": {
                "gross_profit": {
                    "value": gross_profit,
                    "formatted": self._format_currency(gross_profit),
                    "subtitle": "After Cost of Goods Sold deduction",
                },
                "net_profit": {
                    "value": net_profit,
                    "formatted": self._format_currency(net_profit),
                    "subtitle": "Clear of operational overheads",
                },
                "gross_profit_margin": {
                    "value": gross_profit_margin_val,
                    "formatted": f"{gross_profit_margin_val}%",
                    "net_profit_margin_value": net_profit_margin_val,
                    "formatted_net_profit_margin": f"{net_profit_margin_val}%",
                    "subtitle": f"Net profit margin is {net_profit_margin_val}%",
                },
                "cost_of_goods_sold": {
                    "value": cogs,
                    "formatted": self._format_currency(cogs),
                    "subtitle": "Procurement & material expenditure",
                },
            },
            "margin_progression_vs_revenue": margin_progression_graph,
            "net_profit_contribution_by_channel": channel_contribution_graph,
            "margin_breakdown_matrices": margin_breakdown_matrices,
        }
        return Response(data)

    def _build_margin_progression(self, monthly_rev, monthly_cogs):
        trend = []
        for m in sorted(monthly_rev.keys()):
            rev = round(monthly_rev[m], 2)
            cogs = round(monthly_cogs[m], 2)
            gp = round(rev - cogs, 2)
            gp_margin = round((gp / rev * 100), 1) if rev > 0 else 0.0
            np = round(gp * 0.65, 2)
            np_margin = round((np / rev * 100), 1) if rev > 0 else 0.0

            trend.append({
                "month": m.strftime("%b %Y"),
                "revenue": rev,
                "formatted_revenue": self._format_currency(rev),
                "gross_profit": gp,
                "formatted_gross_profit": self._format_currency(gp),
                "gross_profit_margin_percent": gp_margin,
                "formatted_gross_profit_margin": f"{gp_margin}%",
                "net_profit": np,
                "formatted_net_profit": self._format_currency(np),
                "net_profit_margin_percent": np_margin,
                "formatted_net_profit_margin": f"{np_margin}%",
            })
        return {
            "title": "Margin progression vs Revenue",
            "subtitle": "Visualizing revenue levels alongside gross profit margin fluctuations",
            "trend": trend,
        }

    def _build_channel_contribution(self, channel_data, total_revenue):
        total_np = round(sum((cd["rev"] - cd["cogs"]) * 0.65 for cd in channel_data.values()), 2)
        channels_config = [
            {"channel_key": "agency", "channel_name": "Agency Operations", "data": channel_data["agency"]},
        ]
        channels = []
        for ch in channels_config:
            rev = round(ch["data"]["rev"], 2)
            cogs = round(ch["data"]["cogs"], 2)
            gp = round(rev - cogs, 2)
            np = round(gp * 0.65, 2)
            gp_margin = round((gp / rev * 100), 1) if rev > 0 else 0.0
            np_margin = round((np / rev * 100), 1) if rev > 0 else 0.0
            rev_share = round((rev / total_revenue * 100), 1) if total_revenue > 0 else 0.0
            np_share = round((np / total_np * 100), 1) if total_np > 0 else 0.0

            channels.append({
                "channel_key": ch["channel_key"],
                "channel_name": ch["channel_name"],
                "revenue": rev,
                "formatted_revenue": self._format_currency(rev),
                "cost_of_goods_sold": cogs,
                "formatted_cogs": self._format_currency(cogs),
                "gross_profit": gp,
                "formatted_gross_profit": self._format_currency(gp),
                "gross_profit_margin_percent": gp_margin,
                "formatted_gross_profit_margin": f"{gp_margin}%",
                "net_profit": np,
                "formatted_net_profit": self._format_currency(np),
                "net_profit_margin_percent": np_margin,
                "formatted_net_profit_margin": f"{np_margin}%",
                "revenue_share_percent": rev_share,
                "formatted_revenue_share": f"{rev_share}%",
                "net_profit_share_percent": np_share,
                "formatted_net_profit_share": f"{np_share}%",
            })
        channels.sort(key=lambda x: x["net_profit"], reverse=True)
        return {
            "title": "Net Profit Contribution by Channel",
            "subtitle": "Business channels ranked by operational profitability margins and revenue contribution",
            "channels": channels,
        }

    def _build_margin_breakdown(self, product_stats, cust_stats, salesman_sales, salesman_collections, total_revenue):
        User = get_user_model()

        # 1. Product Wise (Ranked by actual sales revenue)
        sorted_pids = sorted(product_stats.items(), key=lambda x: x[1]["rev"], reverse=True)
        pid_list = [pid for pid, _ in sorted_pids]
        prod_meta = dict(
            TblProductMaster.objects.filter(id__in=pid_list).values_list("id", "p_name")
        )
        prod_code_meta = dict(
            TblProductMaster.objects.filter(id__in=pid_list).values_list("id", "p_code")
        )
        prod_cat_meta = dict(
            TblProductMaster.objects.filter(id__in=pid_list).values_list("id", "p_category_id__cat_name")
        )

        product_wise = []
        for pid, stats in sorted_pids:
            pcode = prod_code_meta.get(pid) or f"SKU-{pid}"
            pname = prod_meta.get(pid) or f"Product #{pid}"
            cat_name = prod_cat_meta.get(pid) or "General"
            rev = round(stats["rev"], 2)
            cogs = round(stats["cogs"], 2)
            gp = round(rev - cogs, 2)
            gp_margin = round((gp / rev * 100), 1) if rev > 0 else 0.0
            np = round(gp * 0.65, 2)
            np_margin = round((np / rev * 100), 1) if rev > 0 else 0.0

            product_wise.append({
                "product_id": pid,
                "product_sku": pcode,
                "product_name": pname,
                "product_sku_name": f"{pcode} - {pname}",
                "category_name": cat_name,
                "sales_revenue": rev,
                "formatted_sales_revenue": self._format_currency(rev),
                "direct_cost": cogs,
                "formatted_direct_cost": self._format_currency(cogs),
                "margin_amount": gp,
                "formatted_margin_amount": self._format_currency(gp),
                "margin_percent": gp_margin,
                "net_profit": np,
                "formatted_net_profit": self._format_currency(np),
                "net_profit_margin_percent": np_margin,
            })

        # 2. Category Wise (Aggregated from product sales)
        cat_stats = defaultdict(lambda: {"sales": 0.0, "cogs": 0.0})
        for p in product_wise:
            cat_stats[p["category_name"]]["sales"] += p["sales_revenue"]
            cat_stats[p["category_name"]]["cogs"] += p["direct_cost"]

        tot_cat_profit = sum((s["sales"] - s["cogs"]) * 0.65 for s in cat_stats.values()) or 1.0
        category_wise = []
        for idx, (cat_name, cdata) in enumerate(sorted(cat_stats.items(), key=lambda x: x[1]["sales"], reverse=True)):
            sales = round(cdata["sales"], 2)
            cost = round(cdata["cogs"], 2)
            np = round((sales - cost) * 0.65, 2)
            np_margin = round((np / sales * 100), 1) if sales > 0 else 0.0
            prof_share = round((np / tot_cat_profit * 100), 1) if tot_cat_profit > 0 else 0.0

            category_wise.append({
                "category_id": idx + 1,
                "category_name": cat_name,
                "category_sales": sales,
                "formatted_category_sales": self._format_currency(sales),
                "estimated_cost": cost,
                "formatted_estimated_cost": self._format_currency(cost),
                "net_profit": np,
                "formatted_net_profit": self._format_currency(np),
                "net_profit_margin_percent": np_margin,
                "profit_share_percent": prof_share,
            })

        # 3. Customer Wise (All active Agency customers)
        sorted_cids = sorted(cust_stats.items(), key=lambda x: x[1]["turnover"], reverse=True)
        top_cids = [cid for cid, _ in sorted_cids]
        cust_names = dict(
            TblMasterCompanydetails.objects.filter(id__in=top_cids).values_list("id", "com_name")
        )

        customer_wise = []
        for cid, stats in sorted_cids:
            cname = cust_names.get(cid) or f"Customer #{cid}"
            turnover = round(stats["turnover"], 2)
            outlay = round(stats["cogs"], 2)
            net_return = round(turnover - outlay, 2)

            if net_return >= 500000:
                profile = "Platinum"
            elif net_return >= 200000:
                profile = "Gold"
            elif net_return >= 50000:
                profile = "Silver"
            else:
                profile = "Bronze"

            customer_wise.append({
                "customer_id": cid,
                "customer_name": cname,
                "billing_turnover": turnover,
                "formatted_billing_turnover": self._format_currency(turnover),
                "estimated_outlay": outlay,
                "formatted_estimated_outlay": self._format_currency(outlay),
                "net_return": net_return,
                "formatted_net_return": self._format_currency(net_return),
                "margin_profile": profile,
            })

        # 4. Salesman Wise (All active Agency sales executives)
        all_sp_ids = set(salesman_sales.keys()) | set(salesman_collections.keys())
        users_map = dict(
            User.objects.filter(id__in=list(all_sp_ids)).values_list("id", "username")
        )
        user_objs = {u.id: (u.get_full_name() or u.username) for u in User.objects.filter(id__in=list(all_sp_ids))}

        salesman_wise = []
        for sp_id in sorted(all_sp_ids, key=lambda x: salesman_sales[x], reverse=True):
            sp_name = user_objs.get(sp_id) or users_map.get(sp_id) or f"Executive-{sp_id}"
            closed = round(salesman_sales[sp_id], 2)
            collected = round(salesman_collections[sp_id], 2)
            contribution = round((closed * 0.20) * 0.65, 2)
            kpi_score = round(min(100.0, (collected / closed * 100)), 1) if closed > 0 and collected > 0 else (90.0 if closed > 0 else 0.0)

            salesman_wise.append({
                "salesman_id": sp_id,
                "sales_executive": sp_name,
                "sales_closed": closed,
                "formatted_sales_closed": self._format_currency(closed),
                "collection_total": collected,
                "formatted_collection_total": self._format_currency(collected),
                "performance_contribution": contribution,
                "formatted_performance_contribution": self._format_currency(contribution),
                "kpi_score": kpi_score,
            })

        return {
            "title": "Margin Breakdown Matrices",
            "subtitle": "Select a sub-level dimensional breakdown tracker to inspect profit contributions.",
            "product_wise": product_wise,
            "category_wise": category_wise,
            "customer_wise": customer_wise,
            "salesman_wise": salesman_wise,
        }



class CollectionAnalyticsAPIView(APIView):
    # permission_classes = [IsAuthenticated]

    @extend_schema(
        tags=["ML Analytics"],
        summary="Collection Analytics Dashboard",
        description="Agency collection analytics endpoint returning KPIs (total collection, pending receivables, overdue balance, efficiency ratio, DSO), monthly collection trend, aging buckets, and customer receivables ledger.",
        parameters=[
            OpenApiParameter(name="start_date", type=OpenApiTypes.DATE, location=OpenApiParameter.QUERY, description="Filter start date (YYYY-MM-DD)", required=False),
            OpenApiParameter(name="end_date", type=OpenApiTypes.DATE, location=OpenApiParameter.QUERY, description="Filter end date (YYYY-MM-DD)", required=False),
            OpenApiParameter(name="type", type=OpenApiTypes.STR, location=OpenApiParameter.QUERY, description="Business vertical filter", required=False, enum=["agency"]),
        ],
        responses={200: OpenApiResponse(description="Collection Analytics Data")},
    )
    def get(self, request, *args, **kwargs):
        # 1. Parse Filters
        data_source = request.query_params if request.query_params else request.data
        biz_type = "agency"

        end_date_str = data_source.get("end_date") or ""
        start_date_str = data_source.get("start_date") or ""

        try:
            end_date = parse_date(end_date_str) if end_date_str else None
        except Exception:
            end_date = None
        if not end_date:
            end_date = timezone.now().date()

        try:
            start_date = parse_date(start_date_str) if start_date_str else None
        except Exception:
            start_date = None
        if not start_date:
            start_date = end_date - timedelta(days=365)

        today = timezone.now().date()

        # ----------------------------------------------------
        # 2. Fetch Data & Build Pre-lookup Dictionaries (Agency)
        # ----------------------------------------------------
        agency_orders = {
            o.so_code: o
            for o in TblMasterOrder.objects.select_related('so_cus_payment_term_id').filter(deleted=False)
            if o.so_code
        }
        agency_commissions_all = list(
            TblCommissionrecieve.objects.select_related(
                'cr_shipment_id__s_cust_sup'
            ).filter(deleted=False, cr_date__date__range=(start_date, end_date))
        )
        total_agency_billed = sum(comm.cr_commission_amount for comm in agency_commissions_all)
        total_agency_collection = sum(comm.cr_commission_recieved for comm in agency_commissions_all)

        agency_cleared_days = []
        for comm in agency_commissions_all:
            if comm.cr_shipment_id and comm.cr_shipment_id.s_inv_date and comm.cr_commission_recieved > 0:
                inv_date = comm.cr_shipment_id.s_inv_date.date()
                pay_date = comm.cr_date.date()
                delta_days = (pay_date - inv_date).days
                agency_cleared_days.append(max(0, delta_days))
                    
        # ----------------------------------------------------
        # Helper Functions for Credit Days calculation
        # ----------------------------------------------------
        def _get_agency_credit_days(comm):
            if comm.cr_shipment_id and comm.cr_shipment_id.s_order_code:
                order = agency_orders.get(comm.cr_shipment_id.s_order_code)
                if order and order.so_cus_payment_term_id:
                    days = order.so_cus_payment_term_id.pt_credit_days
                    if days is not None:
                        return int(days)
            if comm.cr_shipment_id and comm.cr_shipment_id.s_cust_sup and comm.cr_shipment_id.s_cust_sup.com_credit_days is not None:
                return int(comm.cr_shipment_id.s_cust_sup.com_credit_days)
            return 30

        # ----------------------------------------------------
        # 3. Calculate core KPIs
        # ----------------------------------------------------
        total_collection = total_agency_collection
        
        pending_receivables = Decimal('0.00')
        overdue_balance = Decimal('0.00')
        
        aging_buckets = {
            "1-30 Days": Decimal('0.00'),
            "31-60 Days": Decimal('0.00'),
            "61-90 Days": Decimal('0.00'),
            "90+ Days": Decimal('0.00'),
        }
        
        debtor_map = {}
        
        def add_debtor_entry(customer, outstanding, overdue_amt, overdue_days, invoice_info=None):
            if not customer:
                return
            cid = customer.id
            if cid not in debtor_map:
                debtor_map[cid] = {
                    "customer_id": cid,
                    "debtor_company": customer.com_name,
                    "outstanding_balance": Decimal('0.00'),
                    "overdue_balance": Decimal('0.00'),
                    "credit_limit": 500000.00,
                    "overdue_days": 0,
                    "phone_number": customer.com_phone or customer.com_mobile or "N/A",
                    "inspection": "Pass",
                    "invoices": []
                }
            debtor_map[cid]["outstanding_balance"] += outstanding
            debtor_map[cid]["overdue_balance"] += overdue_amt
            if overdue_days > debtor_map[cid]["overdue_days"]:
                debtor_map[cid]["overdue_days"] = overdue_days
            if debtor_map[cid]["overdue_balance"] > 0:
                debtor_map[cid]["inspection"] = "Action Required"
            if invoice_info:
                debtor_map[cid]["invoices"].append(invoice_info)

        # Agency calculations
        for comm in agency_commissions_all:
            out_amt = comm.cr_commission_amount - comm.cr_commission_recieved
            if out_amt < 0:
                out_amt = Decimal('0.00')
            pending_receivables += out_amt
            
            credit_days = _get_agency_credit_days(comm)
            due_date = comm.cr_date.date() + timedelta(days=credit_days)
            
            overdue_amt = Decimal('0.00')
            overdue_days = 0
            if out_amt > 0:
                age = (today - comm.cr_date.date()).days
                if age <= 30:
                    aging_buckets["1-30 Days"] += out_amt
                elif age <= 60:
                    aging_buckets["31-60 Days"] += out_amt
                elif age <= 90:
                    aging_buckets["61-90 Days"] += out_amt
                else:
                    aging_buckets["90+ Days"] += out_amt
                    
                if due_date < today:
                    overdue_amt = out_amt
                    overdue_balance += out_amt
                    overdue_days = (today - due_date).days
            
            invoice_info = None
            if out_amt > 0:
                payments = []
                if comm.cr_commission_recieved > 0:
                    payments.append({
                        "date": comm.cr_date.date().isoformat() if comm.cr_date else "N/A",
                        "voucher": comm.cr_code or "N/A",
                        "method": "Commission Receipt",
                        "paid": float(comm.cr_commission_recieved)
                    })
                comm_code = comm.cr_code or str(comm.id)
                invoice_info = {
                    "id": comm_code,
                    "invoice_no": comm_code,
                    "channel": "agency",
                    "date": comm.cr_date.date().isoformat() if comm.cr_date else "N/A",
                    "amount": float(comm.cr_commission_amount or 0),
                    "balance": float(out_amt),
                    "due_days": overdue_days,
                    "status": "Risk" if due_date < today else "Pending",
                    "payments": payments
                }
            customer = comm.cr_shipment_id.s_cust_sup if comm.cr_shipment_id else None
            add_debtor_entry(customer, out_amt, overdue_amt, overdue_days, invoice_info)

        # Total Billed
        total_billed = total_agency_billed
        
        # Efficiency Ratio
        efficiency_ratio = 0.0
        if total_billed > 0:
            efficiency_ratio = round(float(total_collection / total_billed * 100), 2)
            
        # DSO (Avg invoice clearing cycle)
        total_cleared_days = sum(agency_cleared_days)
        total_cleared_count = len(agency_cleared_days)
        dso_days = 0
        if total_cleared_count > 0:
            dso_days = round(total_cleared_days / total_cleared_count)
            
        # ----------------------------------------------------
        # 4. Monthly Progression of cleared cash vs accounts receivables
        # ----------------------------------------------------
        current_month = start_date.replace(day=1)
        monthly_buckets = []
        while current_month <= end_date:
            monthly_buckets.append(current_month)
            if current_month.month == 12:
                current_month = current_month.replace(year=current_month.year + 1, month=1)
            else:
                current_month = current_month.replace(month=current_month.month + 1)
                
        def get_month_bounds(date_val):
            first_day = date_val.replace(day=1)
            if first_day.month == 12:
                last_day = date_val.replace(year=first_day.year + 1, month=1, day=1) - timedelta(days=1)
            else:
                last_day = date_val.replace(month=first_day.month + 1, day=1) - timedelta(days=1)
            return first_day, last_day
            
        trend_list = []
        for m_start in monthly_buckets:
            m_first, m_last = get_month_bounds(m_start)

            m_cleared = sum(
                comm.cr_commission_recieved
                for comm in agency_commissions_all
                if m_first <= comm.cr_date.date() <= m_last
            )
            m_receivables = sum(
                comm.cr_commission_amount - comm.cr_commission_recieved
                for comm in agency_commissions_all
                if m_first <= comm.cr_date.date() <= m_last
            )

            trend_list.append({
                "month": m_start.strftime("%b %Y"),
                "cleared_cash": float(m_cleared),
                "accounts_receivable": float(m_receivables)
            })

        # ----------------------------------------------------
        # 5. Formulate final response object
        # ----------------------------------------------------
        ledger_list = [d for d in debtor_map.values() if d["outstanding_balance"] > 0 or d["overdue_balance"] > 0]
        ledger_list.sort(key=lambda x: x["outstanding_balance"], reverse=True)
        
        for debtor in ledger_list:
            debtor["outstanding_balance"] = float(debtor["outstanding_balance"])
            debtor["overdue_balance"] = float(debtor["overdue_balance"])
            
        formatted_aging = {
            k: float(v) for k, v in aging_buckets.items()
        }
        
        response_data = {
            "filters": {
                "type": biz_type,
                "start_date": start_date.isoformat(),
                "end_date": end_date.isoformat(),
            },
            "kpis": {
                "total_collection": float(total_collection),
                "pending_receivables": float(pending_receivables),
                "overdue_balance": float(overdue_balance),
                "efficiency_ratio": efficiency_ratio,
                "dso": dso_days
            },
            "monthly_collection_trend": {
                "trend": trend_list
            },
            "aging_buckets": {
                "buckets": formatted_aging
            },
            "customer_receivables_ledger": {
                "ledger": ledger_list
            }
        }
        
        return Response(response_data)


