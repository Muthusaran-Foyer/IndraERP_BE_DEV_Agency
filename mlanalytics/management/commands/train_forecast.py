"""
mlanalytics/management/commands/train_forecast.py
=====================================================
Run on a schedule (celery beat / cron), e.g. nightly or monthly:

    python manage.py train_forecast
    python manage.py train_forecast --model lstm         # force one model
    python manage.py train_forecast --horizon 12         # default is already 12
    python manage.py train_forecast --clear-stale        # wipe old rows first

Builds ONE combined monthly revenue history across trading + store + agency,
fits ARIMA / LSTM / Prophet / XGBoost / Ensemble models, backtests each on
held-out months, and writes ALL model predictions into RevenueForecast so the
AI Forecast Analytics API can serve any one of them.

NOTE: model_accuracy_percent stores MAPE (lower = better).
      Accuracy % = max(0, 100 - MAPE). See mlanalytics/models.py docstring.
"""

from django.core.management.base import BaseCommand

from ...models import RevenueForecast
from ...ml_forecasting import generate_forecast, _monthly_revenue_history


class Command(BaseCommand):
    help = "Fit ARIMA/Random Forest/Prophet/XGBoost/Ensemble on combined revenue and write forecasts into RevenueForecast."

    def add_arguments(self, parser):
        parser.add_argument(
            "--model", type=str, default=None,
            choices=["arima", "random_forest", "prophet", "xgboost", "ensemble"],
            help="Force one model instead of the automatic bake-off (all models).",
        )
        parser.add_argument(
            "--horizon", type=int, default=12,
            help="How many future months to forecast. Default=12 (full year).",
        )
        parser.add_argument(
            "--clear-stale", action="store_true", default=True,
            help="Delete ALL existing RevenueForecast rows before writing (default: True = clean slate).",
        )
        parser.add_argument(
            "--no-clear-stale", dest="clear_stale", action="store_false",
            help="Keep existing rows and only update/add (use when you want to preserve old data).",
        )

    def handle(self, *args, **options):
        force_model = options["model"]
        horizon = options["horizon"]
        clear_stale = options["clear_stale"]

        # ── Load history ──────────────────────────────────────────────────────
        history = _monthly_revenue_history()
        n_months = len(history)
        self.stdout.write(f"Revenue history loaded: {n_months} months of data.")

        if n_months < 6:
            self.stdout.write(self.style.WARNING(
                f"Skipped — only {n_months} months of history (need ≥ 6)."
            ))
            return

        # ── Optional clean slate ──────────────────────────────────────────────
        if clear_stale:
            deleted, _ = RevenueForecast.objects.all().delete()
            self.stdout.write(self.style.WARNING(f"Cleared {deleted} stale forecast row(s)."))

        # ── Fit all models (or forced model) ──────────────────────────────────
        results = generate_forecast(
            history,
            horizon_months=horizon,
            force_model=force_model,
            return_all=True,
        )
        if not results:
            self.stdout.write(self.style.WARNING("No model could be fit — check dependencies (statsmodels, torch, xgboost)."))
            return

        # ── Persist results ───────────────────────────────────────────────────
        total_written = 0
        for result in results:
            # Store both future predictions AND backtest predictions so the
            # "historical vs AI" chart has data for past months too.
            all_preds = list(result.predictions) + list(result.backtest_predictions or [])
            for pred in all_preds:
                RevenueForecast.objects.update_or_create(
                    forecast_month=pred["month"],
                    model_used=result.model_used,
                    defaults={
                        "predicted_revenue": pred["predicted_revenue"],
                        "predicted_growth_percent": result.predicted_growth_percent,
                        # MAPE stored here (lower = better). Accuracy = 100 - this.
                        "model_accuracy_percent": (
                            round(result.mape_percent, 2) if result.mape_percent is not None else None
                        ),
                    },
                )
                total_written += 1

            # Pretty summary line
            if result.mape_percent is not None:
                accuracy = max(0.0, 100.0 - result.mape_percent)
                perf_str = f"MAPE={result.mape_percent:.1f}% -> Accuracy ~ {accuracy:.1f}%"
            else:
                perf_str = "MAPE=N/A (not enough holdout data)"

            self.stdout.write(self.style.SUCCESS(
                f"  [{result.model_used:<10}] "
                f"{len(result.predictions)} future + {len(result.backtest_predictions or [])} backtest months | {perf_str}"
            ))

        self.stdout.write(self.style.SUCCESS(
            f"\nDone. {total_written} row(s) written/updated across {len(results)} model(s)."
        ))


# #train_forecast.py
# from django.core.management.base import BaseCommand

# from ...ml_forecasting import train_and_predict
# from ...models import RevenueForecast

# # ---- ADJUST IMPORT TO YOUR ACTUAL APP LABEL ----
# from configapp.models import TblMasterCompanydetails
# # --------------------------------------------------


# class Command(BaseCommand):
#     help = 'Trains/refreshes the revenue forecast model. Run with --org_id=<id> for one org, or with no args for all orgs + global.'

#     def add_arguments(self, parser):
#         parser.add_argument('--org_id', type=int, default=None, help='Train for a single org (com_key). Omit to train all.')

#     def handle(self, *args, **options):
#         org_id = options.get('org_id')

#         if org_id is not None:
#             self._train_one(org_id)
#             return

#         self.stdout.write('Training global (all-org) forecast...')
#         self._train_one(None)

#         org_ids = (
#             TblMasterCompanydetails.objects.exclude(com_key__isnull=True)
#             .values_list('com_key', flat=True)
#             .distinct()
#         )
#         self.stdout.write(f'Training forecasts for {len(org_ids)} orgs...')
#         for oid in org_ids:
#             self._train_one(int(oid))

#         self.stdout.write(self.style.SUCCESS('Done.'))

#     def _train_one(self, org_id):
#         result = train_and_predict(org_id)
#         if not result:
#             self.stdout.write(self.style.WARNING(f'  org_id={org_id}: skipped (not enough monthly history yet — need 4+ months)'))
#             return

#         RevenueForecast.objects.update_or_create(
#             org_id=org_id,
#             forecast_month=result['forecast_month'],
#             defaults={
#                 'predicted_revenue': result['predicted_revenue'],
#                 'predicted_growth_percent': result['predicted_growth_percent'],
#                 'model_used': result['model_used'],
#             },
#         )
#         self.stdout.write(self.style.SUCCESS(
#             f'  org_id={org_id}: forecast_month={result["forecast_month"]}, '
#             f'predicted_revenue={result["predicted_revenue"]}, '
#             f'growth%={result["predicted_growth_percent"]}'
#         ))


# #----------------   AI FORECAST ANALYTICS   ----------------------
# """
# mlanalytics/management/commands/train_forecast.py
# =====================================================
# Run this on a schedule (celery beat / cron), e.g. nightly or monthly:

#     python manage.py train_forecast
#     python manage.py train_forecast --org-id 3
#     python manage.py train_forecast --model lstm     # force one model instead of the bake-off
#     python manage.py train_forecast --horizon 6

# For each branch (TblSalesOrganization) AND once for the combined company
# total (org_id=None), it:
#     1. Builds a monthly revenue history from closed invoices
#        (TblOnetooneinvoiceTrading + TblOnetomanyinvoiceStore).
#     2. Calls ml_forecasting.generate_forecast(), which fits ARIMA, LSTM, and
#        Prophet, backtests each, and returns whichever had the lowest MAPE.
#     3. Upserts the resulting predictions into RevenueForecast — this is the
#        table ai_forecast_analytics_api.py reads from.

# REQUIRES a schema addition: RevenueForecast currently has no field to store
# the backtested accuracy. Add this migration before running with real data:

#     class Migration(migrations.Migration):
#         dependencies = [('mlanalytics', '<previous_migration>')]
#         operations = [
#             migrations.AddField(
#                 model_name='revenueforecast',
#                 name='model_accuracy_percent',
#                 field=models.DecimalField(max_digits=6, decimal_places=2, null=True, blank=True),
#             ),
#         ]

# Until that field exists, the command still runs and still picks the best
# model correctly — it just can't persist the MAPE, so
# ai_forecast_analytics_api.py's model_accuracy_percent KPI will stay null.
# """

# from collections import defaultdict
# from decimal import Decimal

# from django.core.management.base import BaseCommand
# from django.db.models import Sum
# from django.db.models.functions import TruncMonth, Coalesce

# from configapp.models import TblSalesOrganization
# from tradingapp.models import TblOnetooneinvoiceTrading
# from storeapp.models import TblOnetomanyinvoiceStore
# from mlanalytics.models import RevenueForecast
# from mlanalytics.ml_forecasting import generate_forecast

# ZERO = Decimal("0.00")


# def _get_org_employee_ids(org):
#     raw = getattr(org, "org_employee_ids", "") or ""
#     return [int(e.strip()) for e in raw.split(",") if e.strip().isdigit()]


# def _monthly_revenue_history(salesperson_ids=None):
#     """{date(first-of-month): Decimal} of closed invoice totals, trading+store combined."""
#     trad_qs = TblOnetooneinvoiceTrading.objects.all()
#     store_qs = TblOnetomanyinvoiceStore.objects.all()
#     if salesperson_ids is not None:
#         trad_qs = trad_qs.filter(otoi_sales_person_id__in=salesperson_ids)
#         store_qs = store_qs.filter(otmi_sales_person_id__in=salesperson_ids)

#     monthly = defaultdict(lambda: ZERO)
#     for row in trad_qs.annotate(month=TruncMonth("otoi_invoice_date")).values("month").annotate(
#         v=Coalesce(Sum("otoi_invoice_amount"), ZERO)
#     ):
#         if row["month"]:
#             monthly[row["month"]] += row["v"] or ZERO
#     for row in store_qs.annotate(month=TruncMonth("otmi_invoice_date")).values("month").annotate(
#         v=Coalesce(Sum("otmi_invoice_amount"), ZERO)
#     ):
#         if row["month"]:
#             monthly[row["month"]] += row["v"] or ZERO
#     return dict(monthly)


# class Command(BaseCommand):
#     help = "Fit ARIMA/LSTM/Prophet on historical revenue and write forecasts into RevenueForecast."

#     def add_arguments(self, parser):
#         parser.add_argument("--org-id", type=int, default=None, help="Only train this branch (default: all + combined).")
#         parser.add_argument("--model", type=str, default=None, choices=["arima", "lstm", "prophet"],
#                              help="Force one model instead of the automatic bake-off.")
#         parser.add_argument("--horizon", type=int, default=3, help="How many future months to forecast.")

#     def handle(self, *args, **options):
#         org_id_filter = options["org_id"]
#         force_model = options["model"]
#         horizon = options["horizon"]

#         targets = []  # list of (org_id_or_None, label, salesperson_ids_or_None)
#         if org_id_filter is not None:
#             org = TblSalesOrganization.objects.filter(id=org_id_filter).first()
#             if not org:
#                 self.stderr.write(self.style.ERROR(f"No TblSalesOrganization with id={org_id_filter}"))
#                 return
#             targets.append((org.id, org.org_name, _get_org_employee_ids(org)))
#         else:
#             targets.append((None, "ALL (combined)", None))
#             for org in TblSalesOrganization.objects.all():
#                 targets.append((org.id, org.org_name, _get_org_employee_ids(org)))

#         for org_id, label, salesperson_ids in targets:
#             history = _monthly_revenue_history(salesperson_ids)
#             if len(history) < 6:
#                 self.stdout.write(self.style.WARNING(f"[{label}] skipped — only {len(history)} months of history."))
#                 continue

#             results = generate_forecast(history, horizon_months=horizon, force_model=force_model, return_all=True)
#             if not results:
#                 self.stdout.write(self.style.WARNING(f"[{label}] no model could be fit."))
#                 continue

#             for result in results:
#                 all_preds = list(result.predictions) + list(result.backtest_predictions or [])
#                 for pred in all_preds:
#                     defaults = {
#                         "predicted_revenue": pred["predicted_revenue"],
#                         "predicted_growth_percent": result.predicted_growth_percent,
#                         "model_accuracy_percent": (
#                             Decimal(str(round(result.mape_percent, 2))) if result.mape_percent is not None else None
#                         ),
#                     }
#                     RevenueForecast.objects.update_or_create(
#                         org_id=org_id,
#                         forecast_month=pred["month"],
#                         model_used=result.model_used,
#                         defaults=defaults,
#                     )
                    
#                 self.stdout.write(self.style.SUCCESS(
#                     f"[{label}] wrote {len(result.predictions)} month(s) using '{result.model_used}'"
#                     f"{f' (MAPE {result.mape_percent:.1f}%)' if result.mape_percent is not None else ''}"
#                 ))









