
from celery import shared_task

from .models import RevenueForecast
from .ml_forecasting import generate_forecast, _monthly_revenue_history


@shared_task
def retrain_revenue_forecast(horizon_months=12, force_model=None, clear_stale=True):
    """
    Retrains ALL models (ARIMA, Random Forest, Prophet, XGBoost, Ensemble) on the combined
    trading + store + agency monthly revenue and stores the results in RevenueForecast.

    Runs nightly at 2 AM via Celery Beat (see CELERY_BEAT_SCHEDULE in settings.py).
    Can also be triggered manually:
        from mlanalytics.tasks import retrain_revenue_forecast
        retrain_revenue_forecast.delay()

    Args:
        horizon_months: How many future months to predict (default 12 = full year).
        force_model:    'arima'|'random_forest'|'prophet'|'xgboost'|'ensemble' or None (all).
        clear_stale:    If True (default), wipe all existing rows before writing.
                        Prevents old short-horizon predictions mixing with new ones.
    """
    history = _monthly_revenue_history()
    if len(history) < 6:
        return f'Skipped: only {len(history)} months of history (need 6+)'

    # ── Wipe stale data so fresh predictions are always consistent ────────────
    if clear_stale:
        deleted, _ = RevenueForecast.objects.all().delete()

    results = generate_forecast(
        history,
        horizon_months=horizon_months,
        force_model=force_model,
        return_all=True,
    )
    if not results:
        return 'Skipped: no model could be fit (check statsmodels/torch/xgboost install)'

    written = 0
    summary = []
    for result in results:
        all_preds = list(result.predictions) + list(result.backtest_predictions or [])
        for pred in all_preds:
            RevenueForecast.objects.update_or_create(
                forecast_month=pred['month'],
                model_used=result.model_used,
                defaults={
                    'predicted_revenue': pred['predicted_revenue'],
                    'predicted_growth_percent': result.predicted_growth_percent,
                    # Stores MAPE (lower = better). API converts: accuracy = max(0, 100 - MAPE)
                    'model_accuracy_percent': (
                        round(result.mape_percent, 2) if result.mape_percent is not None else None
                    ),
                },
            )
            written += 1

        if result.mape_percent is not None:
            acc = max(0.0, 100.0 - result.mape_percent)
            summary.append(f'{result.model_used}: MAPE={result.mape_percent:.1f}% -> Accuracy ~ {acc:.1f}%')
        else:
            summary.append(f'{result.model_used}: MAPE=N/A')

    return f'Updated {written} row(s) | ' + ', '.join(summary)



    

# from celery import shared_task

# from .models import RevenueForecast
# from .ml_forecasting import train_and_predict

# # ---- ADJUST IMPORT TO YOUR ACTUAL APP LABEL ----
# from configapp.models import TblMasterCompanydetails
# # --------------------------------------------------


# @shared_task
# def retrain_revenue_forecast(org_id=None):
#     """Retrains and stores the forecast for a single org (or org_id=None for all-org combined)."""
#     result = train_and_predict(org_id)
#     if not result:
#         return f'Skipped org_id={org_id}: not enough monthly history yet'

#     RevenueForecast.objects.update_or_create(
#         org_id=org_id,
#         forecast_month=result['forecast_month'],
#         defaults={
#             'predicted_revenue': result['predicted_revenue'],
#             'predicted_growth_percent': result['predicted_growth_percent'],
#             'model_used': result['model_used'],
#         },
#     )
#     return f'Updated forecast for org_id={org_id}'


# @shared_task
# def retrain_all_forecasts():
#     """Loops over every org (com_key) plus the global (org_id=None) forecast."""
#     retrain_revenue_forecast.delay(None)  # combined/global forecast

#     org_ids = (
#         TblMasterCompanydetails.objects.exclude(com_key__isnull=True)
#         .values_list('com_key', flat=True)
#         .distinct()
#     )
#     for org_id in org_ids:
#         retrain_revenue_forecast.delay(int(org_id))
