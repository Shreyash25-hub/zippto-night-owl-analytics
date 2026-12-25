"""Phase 8 (Bonus B): 4-Week (28-Day) Night Demand Forecast.

Uses chronological train/validation splitting (NEVER random splitting) on the
56-day post-launch daily night order series (2026-09-28 to 2026-11-22):
- Train:      First 42 days (Weeks 9-14)
- Validation: Last 14 days  (Weeks 15-16)
Compares a 7-day seasonal naive baseline against an interpretable
Day-of-Week + Linear Trend OLS model, then refits on all 56 days to forecast
the next 28 days (2026-11-23 to 2026-12-20) with 80% and 95% prediction intervals.

Run from project root:
    python -m src.forecasting
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from scipy import stats

from src.load_data import PROJECT_ROOT


def _build_design_matrix(dates: pd.Series, t_idx: np.ndarray) -> np.ndarray:
    """Intercept + linear trend + 6 day-of-week dummies (Mon=0 baseline)."""
    dow = pd.to_datetime(dates).dt.dayofweek.to_numpy()
    dummies = np.column_stack([(dow == d).astype(float) for d in range(1, 7)])
    return np.column_stack([np.ones(len(t_idx)), t_idx.astype(float), dummies])


def _fit_ols_predict(
    train_dates: pd.Series,
    train_y: np.ndarray,
    train_t: np.ndarray,
    test_dates: pd.Series,
    test_t: np.ndarray,
) -> tuple[np.ndarray, np.ndarray, float]:
    """Fit OLS and return point predictions + prediction SEs for test rows."""
    X_tr = _build_design_matrix(train_dates, train_t)
    X_te = _build_design_matrix(test_dates, test_t)
    xtx_inv = np.linalg.inv(X_tr.T @ X_tr)
    beta = xtx_inv @ (X_tr.T @ train_y)
    resid = train_y - X_tr @ beta
    dof = len(train_y) - X_tr.shape[1]
    sigma = float(np.sqrt(np.sum(resid**2) / dof))
    pred = X_te @ beta
    # Exact OLS prediction standard error: sigma * sqrt(1 + x' (X'X)^-1 x)
    lev = np.einsum("ij,jk,ik->i", X_te, xtx_inv, X_te)
    pred_se = sigma * np.sqrt(1.0 + lev)
    return pred, pred_se, sigma


def _metrics(y_true: np.ndarray, y_pred: np.ndarray) -> dict[str, float]:
    err = y_true - y_pred
    mae = float(np.mean(np.abs(err)))
    rmse = float(np.sqrt(np.mean(err**2)))
    mape = float(np.mean(np.abs(err) / y_true) * 100.0)
    return {"mae": round(mae, 2), "rmse": round(rmse, 2), "mape_pct": round(mape, 2)}


def run_night_demand_forecast(project_root: Path | None = None) -> dict[str, Any]:
    """Execute chronological validation and 28-day forward night demand forecast."""
    root = project_root or PROJECT_ROOT
    processed = root / "data" / "processed"
    exports_dir = root / "exports"
    exports_dir.mkdir(parents=True, exist_ok=True)

    fo = pd.read_parquet(processed / "fact_orders.parquet")
    night = fo.loc[fo["is_since_launch"] & (fo["period"] == "night")]

    daily = (
        night.groupby("order_date_ist", as_index=False)
        .agg(night_orders=("order_id", "count"))
        .sort_values("order_date_ist")
        .reset_index(drop=True)
    )
    daily["t_idx"] = np.arange(len(daily), dtype=int)
    daily["day_name"] = pd.to_datetime(daily["order_date_ist"]).dt.day_name()

    # Chronological split: 42 train / 14 validation
    train = daily.iloc[:42].copy()
    val = daily.iloc[42:].copy()

    # Baseline 1: 7-day seasonal naive (same day-of-week last week -> repeat last 7 days twice)
    last7 = train["night_orders"].iloc[-7:].to_numpy(dtype=float)
    baseline_pred = np.tile(last7, 2)

    # Baseline 2: Day-of-week historical mean
    dow_means = train.groupby("day_name")["night_orders"].mean()
    dow_mean_pred = val["day_name"].map(dow_means).to_numpy(dtype=float)

    # Model: OLS (Day-of-Week + Linear Trend)
    ols_pred, ols_se, _ = _fit_ols_predict(
        train["order_date_ist"],
        train["night_orders"].to_numpy(dtype=float),
        train["t_idx"].to_numpy(),
        val["order_date_ist"],
        val["t_idx"].to_numpy(),
    )

    y_val = val["night_orders"].to_numpy(dtype=float)
    val_metrics = [
        {"model": "Seasonal Naive (7-day lag)", **_metrics(y_val, baseline_pred)},
        {"model": "Day-of-Week Mean", **_metrics(y_val, dow_mean_pred)},
        {"model": "OLS (Day-of-Week + Linear Trend)", **_metrics(y_val, ols_pred)},
    ]
    val_metrics_df = pd.DataFrame(val_metrics)
    val_metrics_df.to_csv(exports_dir / "forecast_validation_metrics.csv", index=False)

    # Refit on all 56 days and forecast next 28 days (2026-11-23 to 2026-12-20)
    last_date = pd.to_datetime(daily["order_date_ist"].iloc[-1])
    future_dates = pd.date_range(last_date + pd.Timedelta(days=1), periods=28, freq="D")
    future_t = np.arange(len(daily), len(daily) + 28, dtype=int)

    f_pred, f_se, sigma_full = _fit_ols_predict(
        daily["order_date_ist"],
        daily["night_orders"].to_numpy(dtype=float),
        daily["t_idx"].to_numpy(),
        pd.Series(future_dates.strftime("%Y-%m-%d")),
        future_t,
    )
    dof_full = len(daily) - 8
    t_80 = float(stats.t.ppf(0.90, df=dof_full))
    t_95 = float(stats.t.ppf(0.975, df=dof_full))

    forecast_df = pd.DataFrame(
        {
            "forecast_date_ist": future_dates.strftime("%Y-%m-%d"),
            "day_name": future_dates.day_name(),
            "forecast_week": [17 + i // 7 for i in range(28)],
            "forecast_night_orders": np.round(f_pred, 1),
            "pi_80_lo": np.round(np.maximum(0.0, f_pred - t_80 * f_se), 1),
            "pi_80_hi": np.round(f_pred + t_80 * f_se, 1),
            "pi_95_lo": np.round(np.maximum(0.0, f_pred - t_95 * f_se), 1),
            "pi_95_hi": np.round(f_pred + t_95 * f_se, 1),
        }
    )
    forecast_df.to_csv(exports_dir / "night_demand_forecast.csv", index=False)

    summary = {
        "history_days": int(len(daily)),
        "train_days": int(len(train)),
        "val_days": int(len(val)),
        "forecast_days": 28,
        "residual_sigma_orders_per_day": round(sigma_full, 2),
        "total_28d_forecast_orders": round(float(f_pred.sum()), 0),
        "avg_daily_forecast_orders": round(float(f_pred.mean()), 1),
        "validation_metrics": val_metrics,
    }
    with (exports_dir / "forecast_summary.json").open("w", encoding="utf-8") as fh:
        json.dump(summary, fh, indent=2)

    return {
        "daily_history": daily,
        "val_metrics": val_metrics_df,
        "forecast": forecast_df,
        "summary": summary,
    }


if __name__ == "__main__":
    res = run_night_demand_forecast()
    print("=== CHRONOLOGICAL VALIDATION (Train 42d -> Val 14d) ===")
    print(res["val_metrics"].to_string(index=False))
    print("\n=== 28-DAY NIGHT DEMAND FORECAST SUMMARY ===")
    print(json.dumps(res["summary"], indent=2))
    print("\nFirst 7 forecast days:")
    print(res["forecast"].head(7).to_string(index=False))
