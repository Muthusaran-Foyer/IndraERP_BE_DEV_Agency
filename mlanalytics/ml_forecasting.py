"""
mlanalytics/ml_forecasting.py
================================
Fits ARIMA / LSTM / Prophet(-style) models on a single COMBINED monthly
revenue time series (trading + store + agency — no org/branch split),
backtests each one on held-out months to get a real MAPE, and returns the
best performer (or a specific one if you force it).

Install requirements (add to requirements.txt):
    pip install statsmodels torch pandas numpy --break-system-packages

If a library isn't installed, that model is skipped gracefully rather than
crashing the whole training run — see the try/except ImportError guards.
"""

from decimal import Decimal
from collections import defaultdict
from dataclasses import dataclass
from datetime import date
from typing import List, Optional
import logging

import numpy as np
import pandas as pd
from django.db.models import Sum
from django.db.models.functions import TruncMonth, Coalesce

logger = logging.getLogger(__name__)

ZERO = Decimal('0.00')

MIN_MONTHS_FOR_TRAINING = 6   # below this, forecasting is unreliable — caller should skip
BACKTEST_HOLDOUT_MONTHS = 3   # months held out to compute real MAPE per model
FORECAST_HORIZON_MONTHS = 12  # store 12 future months so API can serve any forecast_months=1..12



# ----------------------------------------------------------------------------
# Revenue history (combined trading + store + agency — no org split)
# ----------------------------------------------------------------------------
def _monthly_revenue_history():
    """
    {date(first-of-month): Decimal} — single combined revenue series across
    trading + store + agency. No org/branch split.

    Agency uses TblGeneratedebitnote.dn_shipment_amount, dated by created_date,
    same proxy the executive dashboard uses (the model has no explicit
    invoice-date column on debit notes).
    """
    from agencyapp.models import TblGeneratedebitnote

    monthly = defaultdict(lambda: ZERO)

    agency_rows = (
        TblGeneratedebitnote.objects.filter(deleted=False)
        .annotate(month=TruncMonth("created_date"))
        .values("month")
        .annotate(v=Coalesce(Sum("dn_shipment_amount"), ZERO))
    )

    from django.utils import timezone
    current_month_start = timezone.now().date().replace(day=1)

    for rows in (agency_rows,):
        for row in rows:
            month = row["month"]
            if month is None:
                continue
            if hasattr(month, "date"):
                month = month.date()
            # Only include fully completed past months — current ongoing month is incomplete
            if month < current_month_start:
                monthly[month] += row["v"] or ZERO

    return dict(monthly)



@dataclass
class ForecastResult:
    model_used: str                    # 'arima' | 'random_forest' | 'prophet'
    predictions: List[dict]            # [{'month': date, 'predicted_revenue': Decimal}, ...]
    mape_percent: Optional[float]      # backtested accuracy; None if backtest wasn't possible
    predicted_growth_percent: Optional[float]
    backtest_predictions: List[dict] = None   # past-month "predicted" values for the historical overlay


def _series_to_frame(monthly_revenue: dict) -> pd.DataFrame:
    """monthly_revenue: {date(first-of-month): Decimal} -> sorted DataFrame['ds','y']

    Resamples to monthly-start ('MS') to fill any missing-month gaps.
    Gap strategy: forward-fill then back-fill the real values so the model
    trains on interpolated actuals — NOT artificial zeros.
    Zeros from fillna(0) only fire if the entire series was empty.
    """
    rows = sorted(monthly_revenue.items())
    df = pd.DataFrame(rows, columns=["ds", "y"])
    df["ds"] = pd.to_datetime(df["ds"])
    df["y"] = df["y"].astype(float)
    # ffill+bfill keeps realistic revenue magnitudes in gap months
    # instead of forcing the model to learn from fake zeros.
    df = (
        df.set_index("ds")
        .resample("MS")
        .asfreq()
        .ffill()
        .bfill()
        .fillna(0.0)    # safety net: only fires if the whole series is empty
        .reset_index()
    )
    return df


def _mape(actual: np.ndarray, predicted: np.ndarray) -> Optional[float]:
    """
    Computes WAPE (Weighted Absolute Percentage Error), lower = better.
    Formula: sum(|actual - predicted|) / sum(actual) * 100
    - Industry standard for revenue & sales demand forecasting.
    - Avoids division by zero / exploding percentages when individual months have low sales.
    - Accurately weights large months proportionally to their revenue share.
    - Capped at 100% so accuracy = max(0, 100 - WAPE) is always in [0, 100].
    """
    actual = np.asarray(actual, dtype=float)
    predicted = np.asarray(predicted, dtype=float)
    
    total_actual = float(np.sum(np.maximum(actual, 0.0)))
    if total_actual <= 0:
        return None

    abs_errors = np.abs(actual - predicted)
    wape = (float(np.sum(abs_errors)) / total_actual) * 100.0
    return float(min(wape, 100.0))



def _future_months(last_month: date, n: int) -> List[date]:
    months = []
    cursor = last_month
    for _ in range(n):
        cursor = date(cursor.year + (cursor.month // 12), (cursor.month % 12) + 1, 1)
        months.append(cursor)
    return months


def _growth_percent(predictions: List[dict], last_actual_value: float) -> Optional[float]:
    """
    Growth % = first predicted month vs last actual month.
    Clamped to [-100%, +200%] so a single anomalous month (partial data, late entry)
    can't produce astronomical figures like +1400%.
    """
    if not predictions or not last_actual_value:
        return None
    first_pred = float(predictions[0]["predicted_revenue"])
    raw = (first_pred - last_actual_value) / last_actual_value * 100
    # Clamp: losing more than 100% is impossible; gaining more than 200% in one month is unrealistic
    return round(max(-100.0, min(200.0, raw)), 2)


# ----------------------------------------------------------------------------
# ARIMA  —  NO log transform (log amplifies prediction errors via expm1)
# Uses min-max bounds to prevent divergence on short series.
# ----------------------------------------------------------------------------
def _fit_arima(df: pd.DataFrame, horizon: int):
    series = df.set_index("ds")["y"].astype(float)
    n = len(series)
    last_val = float(series.iloc[-1]) or float(series.mean()) or 1.0

    try:
        from pmdarima import auto_arima
        # Only use seasonal when we have at least 2 full seasonal cycles (24+ months)
        use_seasonal = n >= 24
        model = auto_arima(
            series,
            seasonal=use_seasonal, m=12 if use_seasonal else 1,
            suppress_warnings=True, error_action="ignore",
            max_p=2, max_q=2, max_d=1,  # limit complexity on short series
            stepwise=True,
        )
        forecast_vals = model.predict(n_periods=horizon)
    except Exception:
        from statsmodels.tsa.arima.model import ARIMA
        try:
            model = ARIMA(series, order=(1, 1, 0)).fit()  # random walk with drift
        except Exception:
            # Final fallback: naive forecast (last value repeated)
            return [max(0.0, last_val)] * horizon
        forecast_vals = model.forecast(steps=horizon)

    # Use rolling median of last 6 months as clamp baseline (not single last month)
    # This prevents one anomalous low month from capping all predictions unrealistically.
    series_vals = df["y"].astype(float).values
    median_val = float(np.median(series_vals[-6:])) if len(series_vals) >= 6 else float(np.median(series_vals))
    base = max(median_val, last_val * 0.1, 1.0)  # never clamp below 10% of last actual
    lo, hi = base * 0.1, base * 5.0
    return [float(np.clip(v, lo, hi)) for v in forecast_vals]


# ----------------------------------------------------------------------------
# Prophet / Holt-Winters  —  NO log transform (same reason as ARIMA above)
# ----------------------------------------------------------------------------
def _fit_prophet(df: pd.DataFrame, horizon: int):
    from statsmodels.tsa.holtwinters import ExponentialSmoothing

    series = df.set_index("ds")["y"].astype(float)
    last_val = float(series.iloc[-1]) or float(series.mean()) or 1.0
    seasonal_periods = 12 if len(series) >= 24 else None

    try:
        model = ExponentialSmoothing(
            series,
            trend="add",
            damped_trend=True,
            seasonal="add" if seasonal_periods else None,
            seasonal_periods=seasonal_periods,
            initialization_method="estimated",
        ).fit(optimized=True)
        forecast = model.forecast(horizon)
    except Exception:
        # Fallback: simple exponential smoothing (no trend/seasonal)
        try:
            from statsmodels.tsa.holtwinters import SimpleExpSmoothing
            model = SimpleExpSmoothing(series, initialization_method="estimated").fit()
            forecast = model.forecast(horizon)
        except Exception:
            return [max(0.0, last_val)] * horizon

    series_vals = df["y"].astype(float).values
    median_val = float(np.median(series_vals[-6:])) if len(series_vals) >= 6 else float(np.median(series_vals))
    base = max(median_val, last_val * 0.1, 1.0)
    lo, hi = base * 0.1, base * 5.0
    return [float(np.clip(v, lo, hi)) for v in forecast]


# ----------------------------------------------------------------------------
# Random Forest  —  NO log transform on features/target
# ----------------------------------------------------------------------------
def _fit_random_forest(df: pd.DataFrame, horizon: int):
    from sklearn.ensemble import RandomForestRegressor

    series = df.set_index("ds")["y"].astype(float)
    last_val = float(series.iloc[-1]) or float(series.mean()) or 1.0

    # Feature engineering (Lags & Month of year)
    feat_df = pd.DataFrame({"y": series})
    feat_df["month"] = feat_df.index.month
    feat_df["quarter"] = feat_df.index.quarter
    feat_df["lag_1"] = feat_df["y"].shift(1)
    feat_df["lag_2"] = feat_df["y"].shift(2)
    feat_df["lag_3"] = feat_df["y"].shift(3)
    feat_df["rolling_mean_3"] = feat_df["y"].shift(1).rolling(3).mean()

    train_data = feat_df.dropna()
    if len(train_data) < 3:
        return [last_val] * horizon

    X_train = train_data[["month", "quarter", "lag_1", "lag_2", "lag_3", "rolling_mean_3"]]
    y_train = train_data["y"]

    model = RandomForestRegressor(n_estimators=100, max_depth=4, random_state=42)
    model.fit(X_train, y_train)

    # Autoregressive forecasting for future months
    curr_series = list(series.values)
    curr_dates = list(feat_df.index)

    preds = []
    for i in range(horizon):
        next_date = curr_dates[-1] + pd.DateOffset(months=1)
        curr_dates.append(next_date)

        m = next_date.month
        q = next_date.quarter
        l1 = curr_series[-1]
        l2 = curr_series[-2]
        l3 = curr_series[-3]
        rm3 = np.mean(curr_series[-3:])

        X_next = pd.DataFrame([[m, q, l1, l2, l3, rm3]], columns=["month", "quarter", "lag_1", "lag_2", "lag_3", "rolling_mean_3"])
        pred_val = float(model.predict(X_next)[0])
        curr_series.append(pred_val)
        preds.append(max(0.0, pred_val))

    series_vals = df["y"].astype(float).values
    median_val = float(np.median(series_vals[-6:])) if len(series_vals) >= 6 else float(np.median(series_vals))
    base = max(median_val, last_val * 0.1, 1.0)
    lo, hi = base * 0.1, base * 5.0
    return [float(np.clip(v, lo, hi)) for v in preds]


# ----------------------------------------------------------------------------
# XGBoost  —  NO log transform on features/target
# ----------------------------------------------------------------------------
def _fit_xgboost(df: pd.DataFrame, horizon: int):
    from xgboost import XGBRegressor

    series = df.set_index("ds")["y"].astype(float)
    last_val = float(series.iloc[-1]) or float(series.mean()) or 1.0

    # Feature engineering (Lags & Month of year) — on raw values, not log
    feat_df = pd.DataFrame({"y": series})
    feat_df["month"] = feat_df.index.month
    feat_df["quarter"] = feat_df.index.quarter
    feat_df["lag_1"] = feat_df["y"].shift(1)
    feat_df["lag_2"] = feat_df["y"].shift(2)
    feat_df["lag_3"] = feat_df["y"].shift(3)
    feat_df["rolling_mean_3"] = feat_df["y"].shift(1).rolling(3).mean()

    train_data = feat_df.dropna()
    if len(train_data) < 3:
        return [last_val] * horizon

    X_train = train_data[["month", "quarter", "lag_1", "lag_2", "lag_3", "rolling_mean_3"]]
    y_train = train_data["y"]

    model = XGBRegressor(n_estimators=100, max_depth=3, learning_rate=0.05, random_state=42)
    model.fit(X_train, y_train)

    # Autoregressive forecasting for future months
    curr_series = list(series.values)
    curr_dates = list(feat_df.index)

    preds = []
    for i in range(horizon):
        next_date = curr_dates[-1] + pd.DateOffset(months=1)
        curr_dates.append(next_date)

        m = next_date.month
        q = next_date.quarter
        l1 = curr_series[-1]
        l2 = curr_series[-2]
        l3 = curr_series[-3]
        rm3 = np.mean(curr_series[-3:])

        X_next = pd.DataFrame([[m, q, l1, l2, l3, rm3]], columns=["month", "quarter", "lag_1", "lag_2", "lag_3", "rolling_mean_3"])
        pred_val = float(model.predict(X_next)[0])
        curr_series.append(pred_val)
        preds.append(max(0.0, pred_val))

    series_vals = df["y"].astype(float).values
    median_val = float(np.median(series_vals[-6:])) if len(series_vals) >= 6 else float(np.median(series_vals))
    base = max(median_val, last_val * 0.1, 1.0)
    lo, hi = base * 0.1, base * 5.0
    return [float(np.clip(v, lo, hi)) for v in preds]


# ----------------------------------------------------------------------------
# Ensemble  —  Accuracy-weighted average (bad models contribute almost nothing)
# Models with MAPE > 80% get near-zero weight; best models dominate.
# ----------------------------------------------------------------------------
def _fit_ensemble(df: pd.DataFrame, horizon: int):
    component_fitters = {
        "arima": _fit_arima,
        "prophet": _fit_prophet,
        "random_forest": _fit_random_forest,
        "xgboost": _fit_xgboost,
    }

    # First: get predictions from each component
    preds_dict = {}
    for name, fitter in component_fitters.items():
        try:
            preds_dict[name] = fitter(df, horizon)
        except Exception:
            pass

    if not preds_dict:
        last_val = float(df["y"].iloc[-1])
        return [last_val] * horizon

    # Second: backtest each to get its MAPE (used as weight)
    # Weight = 1 / (MAPE + epsilon) so lower MAPE = higher weight
    weights = {}
    for name in list(preds_dict.keys()):
        try:
            mape, _ = _backtest(df, name)
            if mape is not None and mape < 200:
                weights[name] = 1.0 / (mape + 1.0)  # +1 to avoid division by zero
            else:
                weights[name] = 0.01  # near-zero weight for terrible models
        except Exception:
            weights[name] = 0.01

    total_weight = sum(weights.values()) or 1.0

    # Weighted average across all horizons
    combined = [0.0] * horizon
    for name, p_list in preds_dict.items():
        w = weights[name] / total_weight
        for i in range(min(horizon, len(p_list))):
            combined[i] += p_list[i] * w

    return [max(0.0, float(v)) for v in combined]


MODEL_FITTERS = {
    "arima": _fit_arima,
    "random_forest": _fit_random_forest,
    "prophet": _fit_prophet,
    "xgboost": _fit_xgboost,
    "ensemble": _fit_ensemble,
}


# ----------------------------------------------------------------------------
# Public entrypoint
# ----------------------------------------------------------------------------
def generate_forecast(
    monthly_revenue: dict,
    horizon_months: int = FORECAST_HORIZON_MONTHS,
    force_model: Optional[str] = None,
    return_all: bool = False,
) -> Optional[ForecastResult]:
    """
    monthly_revenue: {date(first-of-month): Decimal actual revenue}, sorted or not.
    force_model: 'arima'|'lstm'|'prophet'|'xgboost'|'ensemble' — skips bake-off.
    return_all: if True returns a list of ForecastResult for every model; otherwise
                returns just the best (lowest MAPE) result.

    Returns None when there isn't enough history or nothing fit successfully.
    """
    df = _series_to_frame(monthly_revenue)
    if len(df) < MIN_MONTHS_FOR_TRAINING:
        logger.warning("Only %d months of history — need at least %d to forecast.", len(df), MIN_MONTHS_FOR_TRAINING)
        return None

    # ── Zero-density guard ────────────────────────────────────────────────────
    # If the majority of months are zero (gap-filled by _series_to_frame), the
    # models will learn to predict near-zero and give misleadingly bad MAPE.
    zero_fraction = float((df["y"] == 0).sum()) / len(df)
    if zero_fraction > 0.60:
        logger.warning(
            "%.0f%% of training months are zero — data may have large gaps. "
            "Forecasts may be unreliable. Consider running train_forecast only "
            "after at least 6 months of continuous real revenue data.",
            zero_fraction * 100,
        )

    last_month = df["ds"].max().date()
    last_actual_value = float(df["y"].iloc[-1])
    future_months = _future_months(last_month, horizon_months)

    candidates = [force_model] if force_model else list(MODEL_FITTERS.keys())
    results = []

    for name in candidates:
        fitter = MODEL_FITTERS.get(name)
        if fitter is None:
            continue
        try:
            mape, backtest_preds = _backtest(df, name)
        except ImportError:
            logger.info("Skipping '%s' — dependency not installed.", name)
            continue
        except Exception as exc:
            logger.warning("Backtest failed for '%s': %s", name, exc)
            mape, backtest_preds = None, []

        try:
            raw_preds = fitter(df, horizon_months)
        except ImportError:
            logger.info("Skipping '%s' — dependency not installed.", name)
            continue
        except Exception as exc:
            logger.warning("Fit/forecast failed for '%s': %s", name, exc)
            continue

        predictions = [
            {"month": m, "predicted_revenue": Decimal(str(round(max(v, 0), 2)))}
            for m, v in zip(future_months, raw_preds)
        ]
        results.append(ForecastResult(
            model_used=name,
            predictions=predictions,
            mape_percent=mape,
            predicted_growth_percent=_growth_percent(predictions, last_actual_value),
            backtest_predictions=backtest_preds,
        ))

    if not results:
        return None if not return_all else []
    if return_all:
        return results
    if force_model:
        return results[0]

    scored = [r for r in results if r.mape_percent is not None]
    return min(scored, key=lambda r: r.mape_percent) if scored else results[0]


def _backtest(df: pd.DataFrame, model_name: str):
    """
    Fit on all-but-last-N months, predict those N months, compare to actuals -> (MAPE, predictions).
    Holdout is dynamic: 1 month for very short series, 2 for medium, 3 for long.
    This gives the model more training data on short series and makes MAPE more reliable.
    """
    n = len(df)
    # Dynamic holdout: shorter holdout when data is limited so model has more to train on
    if n < 9:
        holdout = 1
    elif n < 15:
        holdout = 2
    else:
        holdout = BACKTEST_HOLDOUT_MONTHS  # default = 3

    if n <= holdout + 2:
        return None, []

    train_df = df.iloc[:-holdout]
    holdout_actual = df["y"].iloc[-holdout:].values
    holdout_months = df["ds"].iloc[-holdout:].dt.date.tolist()

    fitter = MODEL_FITTERS[model_name]
    holdout_pred = fitter(train_df, holdout)
    mape = _mape(holdout_actual, holdout_pred)
    predictions = [{"month": m, "predicted_revenue": Decimal(str(round(max(v, 0), 2)))}
                   for m, v in zip(holdout_months, holdout_pred)]
    return mape, predictions


# # from collections import defaultdict
# # from django.db.models import Sum
# # from django.db.models.functions import TruncMonth, Coalesce

# # ZERO = Decimal('0.00')
# from decimal import Decimal
# from collections import defaultdict
# from django.db.models import Sum
# from django.db.models.functions import TruncMonth, Coalesce

# ZERO = Decimal('0.00')

# def _monthly_revenue_history():
#     """
#     {date(first-of-month): Decimal} — single combined revenue series across
#     trading + store + agency. No org/branch split (there's no org concept here).

#     Agency uses TblGeneratedebitnote.dn_shipment_amount, dated by created_date,
#     same proxy the executive dashboard uses (NOTE 4 in that file — the model
#     has no explicit invoice-date column on debit notes).
#     """
#     from tradingapp.models import TblOnetooneinvoiceTrading
#     from storeapp.models import TblOnetomanyinvoiceStore
#     from agencyapp.models import TblGeneratedebitnote

#     monthly = defaultdict(lambda: ZERO)

#     trad_rows = (
#         TblOnetooneinvoiceTrading.objects.filter(deleted=False)
#         .annotate(month=TruncMonth("otoi_invoice_date"))
#         .values("month")
#         .annotate(v=Coalesce(Sum("otoi_invoice_amount"), ZERO))
#     )
#     store_rows = (
#         TblOnetomanyinvoiceStore.objects.filter(deleted=False)
#         .annotate(month=TruncMonth("otmi_invoice_date"))
#         .values("month")
#         .annotate(v=Coalesce(Sum("otmi_invoice_amount"), ZERO))
#     )
#     agency_rows = (
#         TblGeneratedebitnote.objects.filter(deleted=False)
#         .annotate(month=TruncMonth("created_date"))
#         .values("month")
#         .annotate(v=Coalesce(Sum("dn_shipment_amount"), ZERO))
#     )

#     for rows in (trad_rows, store_rows, agency_rows):
#         for row in rows:
#             month = row["month"]
#             if month is None:
#                 continue
#             if hasattr(month, "date"):
#                 month = month.date()
#             monthly[month] += row["v"] or ZERO

#     return dict(monthly)

# # #ml_forecasting.py:

# # from datetime import date
# # from decimal import Decimal

# # import numpy as np
# # from sklearn.linear_model import LinearRegression

# # from django.db.models import Sum, Q
# # from django.db.models.functions import TruncMonth

# # # ---- ADJUST THESE IMPORTS TO YOUR ACTUAL APP LABELS ----
# # from tradingapp.models import TblOnetooneinvoiceTrading
# # from storeapp.models import TblOnetomanyinvoiceStore
# # from agencyapp.models import TblCommissionrecieve
# # # ---------------------------------------------------------

# # ZERO = Decimal('0')
# # MIN_MONTHS_REQUIRED = 4  # need at least this many months of history to fit a model


# # def _add_month(d):
# #     if d.month == 12:
# #         return date(d.year + 1, 1, 1)
# #     return date(d.year, d.month + 1, 1)


# # def get_monthly_revenue_series(org_id=None, months_back=24):
# #     """
# #     Returns [(month_date, total_revenue), ...] sorted ascending, merged across
# #     Trading + Store + Agency, filtered by org_id if given, over the last `months_back` months.
# #     """
# #     trading_q = Q()
# #     store_q = Q()
# #     agency_q = Q()
# #     if org_id:
# #         trading_q &= Q(com_key=org_id)
# #         store_q &= Q(com_key=org_id)
# #         agency_q &= Q(com_key=org_id)

# #     trading = (
# #         TblOnetooneinvoiceTrading.objects.filter(trading_q)
# #         .annotate(month=TruncMonth('otoi_invoice_date'))
# #         .values('month')
# #         .annotate(total=Sum('otoi_invoice_amount'))
# #     )
# #     store = (
# #         TblOnetomanyinvoiceStore.objects.filter(store_q)
# #         .annotate(month=TruncMonth('otmi_invoice_date'))
# #         .values('month')
# #         .annotate(total=Sum('otmi_invoice_amount'))
# #     )
# #     agency = (
# #         TblCommissionrecieve.objects.filter(agency_q)
# #         .annotate(month=TruncMonth('cr_date'))
# #         .values('month')
# #         .annotate(total=Sum('cr_commission_recieved'))
# #     )

# #     merged = {}
# #     for row in list(trading) + list(store) + list(agency):
# #         month = row['month']
# #         if month is None:
# #             continue
# #         # Normalize to date — TruncMonth may return datetime or date depending on the DB backend
# #         if hasattr(month, 'date'):
# #             month = month.date()
# #         merged[month] = merged.get(month, ZERO) + (row['total'] or ZERO)

# #     series = sorted(merged.items(), key=lambda x: x[0])
# #     return series[-months_back:]


# # def train_and_predict(org_id=None):
# #     """
# #     Fits a linear regression (revenue ~ month_index) on historical monthly revenue
# #     and predicts next month's revenue. Returns None if not enough history.
# #     """
# #     series = get_monthly_revenue_series(org_id)
# #     if len(series) < MIN_MONTHS_REQUIRED:
# #         return None

# #     months, values = zip(*series)
# #     x = np.arange(len(values)).reshape(-1, 1)
# #     y = np.array([float(v) for v in values])

# #     model = LinearRegression()
# #     model.fit(x, y)

# #     next_index = np.array([[len(values)]])
# #     predicted_revenue = float(model.predict(next_index)[0])
# #     predicted_revenue = max(predicted_revenue, 0.0)  # revenue can't go negative

# #     last_actual = y[-1]
# #     growth_percent = None
# #     if last_actual:
# #         growth_percent = round((predicted_revenue - last_actual) / last_actual * 100, 2)

# #     next_month = _add_month(months[-1])

# #     return {
# #         'forecast_month': next_month,
# #         'predicted_revenue': Decimal(str(round(predicted_revenue, 2))),
# #         'predicted_growth_percent': growth_percent,
# #         'model_used': 'linear_regression',
# #     }


# # # -------------------------- AI FORECAST ANALYTICS ------------------------


# # """
# # mlanalytics/ml_forecasting.py
# # ================================
# # This is the piece that was missing: the actual model code behind the
# # "Active ML Model: LSTM / ARIMA / Meta Prophet AI" toggle in the dashboard.

# # Nothing in the serving API (ai_forecast_analytics_api.py) trains anything —
# # it only reads RevenueForecast rows. THIS file is what populates those rows:
# # it fits all three model types on a monthly revenue time series, backtests
# # each one on held-out months to get a real MAPE, and returns the best
# # performer (or a specific one if you force it).

# # Install requirements (add to requirements.txt):
# #     pip install statsmodels prophet tensorflow pandas numpy --break-system-packages

# # If a library isn't installed, that model is skipped gracefully rather than
# # crashing the whole training run — see the try/except ImportError guards.
# # """

# # import logging
# # from dataclasses import dataclass
# # from datetime import date
# # from decimal import Decimal
# # from typing import List, Optional

# # import numpy as np
# # import pandas as pd

# # logger = logging.getLogger(__name__)

# # MIN_MONTHS_FOR_TRAINING = 6   # below this, forecasting is unreliable — caller should skip
# # BACKTEST_HOLDOUT_MONTHS = 3   # months held out to compute real MAPE per model
# # FORECAST_HORIZON_MONTHS = 3   # how many future months each fit() call predicts


# # @dataclass
# # class ForecastResult:
# #     model_used: str                    # 'arima' | 'lstm' | 'prophet'
# #     predictions: List[dict]            # [{'month': date, 'predicted_revenue': Decimal}, ...]
# #     mape_percent: Optional[float]      # backtested accuracy; None if backtest wasn't possible
# #     predicted_growth_percent: Optional[float]
# #     backtest_predictions: List[dict] = None   # NEW — past-month "predicted" values for the historical overlay



# # def _series_to_frame(monthly_revenue: dict) -> pd.DataFrame:
# #     """monthly_revenue: {date(first-of-month): Decimal} -> sorted DataFrame['ds','y']"""
# #     rows = sorted(monthly_revenue.items())
# #     df = pd.DataFrame(rows, columns=["ds", "y"])
# #     df["ds"] = pd.to_datetime(df["ds"])
# #     df["y"] = df["y"].astype(float)
# #     return df


# # def _mape(actual: np.ndarray, predicted: np.ndarray) -> Optional[float]:
# #     actual = np.asarray(actual, dtype=float)
# #     predicted = np.asarray(predicted, dtype=float)
# #     mask = actual != 0
# #     if not mask.any():
# #         return None
# #     return float(np.mean(np.abs((actual[mask] - predicted[mask]) / actual[mask])) * 100)


# # def _future_months(last_month: date, n: int) -> List[date]:
# #     months = []
# #     cursor = last_month
# #     for _ in range(n):
# #         cursor = date(cursor.year + (cursor.month // 12), (cursor.month % 12) + 1, 1)
# #         months.append(cursor)
# #     return months


# # def _growth_percent(predictions: List[dict], last_actual_value: float) -> Optional[float]:
# #     if not predictions or not last_actual_value:
# #         return None
# #     first_pred = float(predictions[0]["predicted_revenue"])
# #     return round((first_pred - last_actual_value) / last_actual_value * 100, 2)


# # # ----------------------------------------------------------------------------
# # # ARIMA
# # # ----------------------------------------------------------------------------
# # def _fit_arima(df: pd.DataFrame, horizon: int):
# #     from statsmodels.tsa.arima.model import ARIMA  # noqa: import here so missing lib doesn't break module import

# #     series = df.set_index("ds")["y"]
# #     # (p,d,q) = (1,1,1) is a reasonable generic default for short monthly business series;
# #     # swap for auto_arima (pmdarima) if you want automatic order selection.
# #     model = ARIMA(series, order=(1, 1, 1)).fit()
# #     forecast = model.forecast(steps=horizon)
# #     return [float(v) for v in forecast]


# # # ----------------------------------------------------------------------------
# # # Prophet
# # # ----------------------------------------------------------------------------
# # def _fit_prophet(df: pd.DataFrame, horizon: int):
# #     """
# #     Lightweight stand-in for Prophet — trend + seasonality via statsmodels'
# #     Holt-Winters, since installing real Prophet requires compiling cmdstan
# #     (needs a C++ toolchain not present on this machine). Same shape of output.
# #     """
# #     from statsmodels.tsa.holtwinters import ExponentialSmoothing

# #     series = df.set_index("ds")["y"]
# #     seasonal_periods = 12 if len(series) >= 24 else None  # need 2+ full cycles to detect yearly seasonality

# #     model = ExponentialSmoothing(
# #         series,
# #         trend="add",
# #         seasonal="add" if seasonal_periods else None,
# #         seasonal_periods=seasonal_periods,
# #     ).fit()

# #     forecast = model.forecast(horizon)
# #     return [float(v) for v in forecast]
# # # def _fit_prophet(df: pd.DataFrame, horizon: int):
# # #     from prophet import Prophet  # noqa

# # #     model = Prophet(yearly_seasonality=False, weekly_seasonality=False, daily_seasonality=False)
# # #     model.fit(df[["ds", "y"]])
# # #     future = model.make_future_dataframe(periods=horizon, freq="MS")
# # #     forecast = model.predict(future)
# # #     return forecast["yhat"].tail(horizon).tolist()


# # # # ----------------------------------------------------------------------------
# # # # LSTM
# # # # ----------------------------------------------------------------------------
# # def _fit_lstm(df: pd.DataFrame, horizon: int, lookback: int = 3):
# #     import torch
# #     import torch.nn as nn

# #     values = df["y"].values.astype(float)
# #     if len(values) <= lookback:
# #         raise ValueError("Not enough history for the given lookback window")

# #     scale = values.max() or 1.0
# #     scaled = values / scale

# #     X, y = [], []
# #     for i in range(len(scaled) - lookback):
# #         X.append(scaled[i:i + lookback])
# #         y.append(scaled[i + lookback])
# #     X = torch.tensor(X, dtype=torch.float32).unsqueeze(-1)   # (N, lookback, 1)
# #     y = torch.tensor(y, dtype=torch.float32).unsqueeze(-1)   # (N, 1)

# #     torch.manual_seed(42)

# #     class LSTMNet(nn.Module):
# #         def __init__(self, hidden=16):
# #             super().__init__()
# #             self.lstm = nn.LSTM(input_size=1, hidden_size=hidden, batch_first=True)
# #             self.fc = nn.Linear(hidden, 1)

# #         def forward(self, x):
# #             out, _ = self.lstm(x)
# #             return self.fc(out[:, -1, :])

# #     model = LSTMNet()
# #     optimizer = torch.optim.Adam(model.parameters(), lr=0.01)
# #     loss_fn = nn.MSELoss()

# #     model.train()
# #     for _ in range(200):
# #         optimizer.zero_grad()
# #         pred = model(X)
# #         loss = loss_fn(pred, y)
# #         loss.backward()
# #         optimizer.step()

# #     model.eval()
# #     window = list(scaled[-lookback:])
# #     preds = []
# #     with torch.no_grad():
# #         for _ in range(horizon):
# #             x_input = torch.tensor(window[-lookback:], dtype=torch.float32).reshape(1, lookback, 1)
# #             next_val = model(x_input).item()
# #             preds.append(next_val * scale)
# #             window.append(next_val)

# #     return preds

# # # def _fit_lstm(df: pd.DataFrame, horizon: int, lookback: int = 3):
# # #     import tensorflow as tf
# # #     from tensorflow.keras.models import Sequential
# # #     from tensorflow.keras.layers import LSTM, Dense

# # #     values = df["y"].values.astype(float)
# # #     if len(values) <= lookback:
# # #         raise ValueError("Not enough history for the given lookback window")

# # #     scale = values.max() or 1.0
# # #     scaled = values / scale

# # #     X, y = [], []
# # #     for i in range(len(scaled) - lookback):
# # #         X.append(scaled[i:i + lookback])
# # #         y.append(scaled[i + lookback])
# # #     X = np.array(X).reshape(-1, lookback, 1)
# # #     y = np.array(y)

# # #     tf.random.set_seed(42)
# # #     model = Sequential([
# # #         LSTM(16, activation="tanh", input_shape=(lookback, 1)),
# # #         Dense(1),
# # #     ])
# # #     model.compile(optimizer="adam", loss="mse")
# # #     model.fit(X, y, epochs=200, verbose=0)

# # #     window = list(scaled[-lookback:])
# # #     preds = []
# # #     for _ in range(horizon):
# # #         x_input = np.array(window[-lookback:]).reshape(1, lookback, 1)
# # #         next_val = float(model.predict(x_input, verbose=0)[0][0])
# # #         preds.append(next_val * scale)
# # #         window.append(next_val)

# # #     return preds


# # MODEL_FITTERS = {"arima": _fit_arima, "lstm": _fit_lstm, "prophet": _fit_prophet}


# # # ----------------------------------------------------------------------------
# # # Public entrypoint
# # # ----------------------------------------------------------------------------
# # # def generate_forecast(
# # #     monthly_revenue: dict,
# # #     horizon_months: int = FORECAST_HORIZON_MONTHS,
# # #     force_model: Optional[str] = None,
# # # ) -> Optional[ForecastResult]:
# # def generate_forecast(
# #     monthly_revenue: dict,
# #     horizon_months: int = FORECAST_HORIZON_MONTHS,
# #     force_model: Optional[str] = None,
# #     return_all: bool = False,   # NEW
# # ) -> Optional[ForecastResult]:
# #     """
# #     monthly_revenue: {date(first-of-month): Decimal actual revenue}, sorted or not.
# #     force_model: 'arima' | 'lstm' | 'prophet' -> skip the bake-off and use this one.

# #     Returns the best-performing ForecastResult (lowest backtest MAPE), or the
# #     forced one, or None if there isn't enough history / nothing fit successfully.
# #     """
# #     df = _series_to_frame(monthly_revenue)
# #     if len(df) < MIN_MONTHS_FOR_TRAINING:
# #         logger.warning("Only %d months of history — need at least %d to forecast.", len(df), MIN_MONTHS_FOR_TRAINING)
# #         return None

# #     last_month = df["ds"].max().date()
# #     last_actual_value = float(df["y"].iloc[-1])
# #     future_months = _future_months(last_month, horizon_months)

# #     candidates = [force_model] if force_model else list(MODEL_FITTERS.keys())
# #     results = []

# #     for name in candidates:
# #         fitter = MODEL_FITTERS.get(name)
# #         if fitter is None:
# #             continue
# #         try:
# #             mape, backtest_preds = _backtest(df, name)
# #         except ImportError:
# #             logger.info("Skipping '%s' — dependency not installed.", name)
# #             continue
# #         except Exception as exc:
# #             logger.warning("Backtest failed for '%s': %s", name, exc)
# #             mape, backtest_preds = None, []

# #         try:
# #             raw_preds = fitter(df, horizon_months)
# #         except ImportError:
# #             logger.info("Skipping '%s' — dependency not installed.", name)
# #             continue
# #         except Exception as exc:
# #             logger.warning("Fit/forecast failed for '%s': %s", name, exc)
# #             continue

# #         predictions = [
# #             {"month": m, "predicted_revenue": Decimal(str(round(max(v, 0), 2)))}
# #             for m, v in zip(future_months, raw_preds)
# #         ]
# #         results.append(ForecastResult(
# #             model_used=name,
# #             predictions=predictions,
# #             mape_percent=mape,
# #             predicted_growth_percent=_growth_percent(predictions, last_actual_value),
# #             backtest_predictions=backtest_preds,
# #         ))

# #     if not results:
# #         return None if not return_all else []
# #     if return_all:
# #         return results
# #     if force_model:
# #         return results[0]

# #     scored = [r for r in results if r.mape_percent is not None]
# #     return min(scored, key=lambda r: r.mape_percent) if scored else results[0]


# # def _backtest(df: pd.DataFrame, model_name: str):
# #     """Fit on all-but-last-N months, predict those N months, compare to actuals -> (MAPE, predictions)."""
# #     if len(df) <= BACKTEST_HOLDOUT_MONTHS + 2:
# #         return None, []
# #     train_df = df.iloc[:-BACKTEST_HOLDOUT_MONTHS]
# #     holdout_actual = df["y"].iloc[-BACKTEST_HOLDOUT_MONTHS:].values
# #     holdout_months = df["ds"].iloc[-BACKTEST_HOLDOUT_MONTHS:].dt.date.tolist()

# #     fitter = MODEL_FITTERS[model_name]
# #     holdout_pred = fitter(train_df, BACKTEST_HOLDOUT_MONTHS)
# #     mape = _mape(holdout_actual, holdout_pred)
# #     predictions = [{"month": m, "predicted_revenue": Decimal(str(round(max(v, 0), 2)))}
# #                    for m, v in zip(holdout_months, holdout_pred)]
# #     return mape, predictions

# # # def _backtest(df: pd.DataFrame, model_name: str) -> Optional[float]:
# # #     """Fit on all-but-last-N months, predict those N months, compare to actuals -> MAPE."""
# # #     if len(df) <= BACKTEST_HOLDOUT_MONTHS + 2:
# # #         return None
# # #     train_df = df.iloc[:-BACKTEST_HOLDOUT_MONTHS]
# # #     holdout_actual = df["y"].iloc[-BACKTEST_HOLDOUT_MONTHS:].values

# # #     fitter = MODEL_FITTERS[model_name]
# # #     holdout_pred = fitter(train_df, BACKTEST_HOLDOUT_MONTHS)
# # #     return _mape(holdout_actual, holdout_pred)



