"""Cached loader for the aggregate-only public Zippto Night Owl data layer.

Reads EXCLUSIVELY from `data/public/` (zero raw CSVs, zero row-level Parquet
files, zero DuckDB databases). Total public runtime footprint is < 0.5 MB and
every order/customer count cell satisfies k >= 20 minimum group size.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pandas as pd
import streamlit as st

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
PUBLIC_DIR = PROJECT_ROOT / "data" / "public"
SQL_DIR = PROJECT_ROOT / "sql"

HOUR_BAND_ORDER = [
    "00-04 Night",
    "06-10 Morning",
    "10-16 Midday",
    "16-22 Evening",
    "22-24 Late Evening",
]


@st.cache_data(show_spinner=False)
def load_dashboard_data() -> dict[str, Any]:
    """Load strictly aggregate-only public datasets from `data/public/`."""
    data: dict[str, Any] = {
        # Aggregate analytical cubes (zero row-level IDs, all count cells >= 20)
        "agg_daily_cpe": pd.read_parquet(PUBLIC_DIR / "agg_daily_city_period_exp.parquet"),
        "agg_daily_chb": pd.read_parquet(PUBLIC_DIR / "agg_daily_city_hour_band.parquet"),
        "agg_weekly_chbe": pd.read_parquet(PUBLIC_DIR / "agg_weekly_city_hour_band_exp.parquet"),
        "agg_weekly_cust_rep": pd.read_parquet(PUBLIC_DIR / "agg_weekly_customer_repeat.parquet"),
        "agg_window_che": pd.read_parquet(PUBLIC_DIR / "agg_window_city_hour_exp.parquet"),
        "agg_sum_wcpe": pd.read_parquet(PUBLIC_DIR / "agg_summary_window_city_period_exp.parquet"),
        "agg_sum_wkcp": pd.read_parquet(PUBLIC_DIR / "agg_summary_week_city_period.parquet"),
        "agg_sum_wchb": pd.read_parquet(PUBLIC_DIR / "agg_summary_window_city_hb.parquet"),
        "agg_store_night_daily_city": pd.read_parquet(PUBLIC_DIR / "agg_store_night_daily_city.parquet"),
        "agg_store_weekly": pd.read_parquet(PUBLIC_DIR / "agg_store_weekly.parquet"),
        "agg_exp_users_city": pd.read_parquet(PUBLIC_DIR / "agg_experiment_users_city.parquet"),
        "agg_night_freq": pd.read_parquet(PUBLIC_DIR / "agg_night_order_frequency.parquet"),
        "agg_cust_win": pd.read_parquet(PUBLIC_DIR / "agg_customer_window_summary.parquet"),
        "agg_obs_nd_city": pd.read_parquet(PUBLIC_DIR / "agg_obs_night_vs_day_city.parquet"),
        "dim_date": pd.read_parquet(PUBLIC_DIR / "public_dim_date.parquet"),
        "dim_rider_cost": pd.read_csv(PUBLIC_DIR / "public_rider_cost_by_hour.csv"),
        # Sanitized aggregate summaries & statistical outputs
        "dq_summary": pd.read_csv(PUBLIC_DIR / "public_data_quality_summary.csv"),
        "city_audit": pd.read_csv(PUBLIC_DIR / "public_city_standardisation_audit.csv"),
        "other_checks": pd.read_csv(PUBLIC_DIR / "public_other_quality_checks.csv"),
        "refund_crosstab": pd.read_csv(PUBLIC_DIR / "public_refund_period_crosstab.csv"),
        "final_12_answers": pd.read_csv(PUBLIC_DIR / "public_final_12_answers.csv"),
        "sql_crosscheck": pd.read_csv(PUBLIC_DIR / "public_sql_pandas_crosscheck.csv"),
        "exp_summary": pd.read_csv(PUBLIC_DIR / "public_experiment_summary.csv"),
        "exp_balance": pd.read_csv(PUBLIC_DIR / "public_experiment_balance.csv"),
        "exp_weekly": pd.read_csv(PUBLIC_DIR / "public_experiment_weekly_effects.csv"),
        "exp_bridge": pd.read_csv(PUBLIC_DIR / "public_experiment_financial_bridge.csv"),
        "exp_city_het": pd.read_csv(PUBLIC_DIR / "public_experiment_city_heterogeneity.csv"),
        "night_hourly_sens": pd.read_csv(PUBLIC_DIR / "public_night_hourly_cost_sensitivity.csv"),
        "forecast_df": pd.read_csv(PUBLIC_DIR / "public_night_demand_forecast.csv"),
        "forecast_metrics": pd.read_csv(PUBLIC_DIR / "public_forecast_validation_metrics.csv"),
        "bonus_a_df": pd.read_csv(PUBLIC_DIR / "public_bonus_a_night_vs_day.csv"),
    }

    with (PUBLIC_DIR / "public_phase2_metrics.json").open("r", encoding="utf-8") as fh:
        data["phase2_metrics"] = json.load(fh)
    with (PUBLIC_DIR / "public_experiment_novelty_tests.json").open("r", encoding="utf-8") as fh:
        data["exp_novelty"] = json.load(fh)
    with (PUBLIC_DIR / "public_cost_parameters.json").open("r", encoding="utf-8") as fh:
        data["cost_sheet"] = json.load(fh)
    with (PUBLIC_DIR / "public_forecast_summary.json").open("r", encoding="utf-8") as fh:
        data["forecast_summary"] = json.load(fh)

    # Pre-compute date objects once for fast filtering
    data["agg_daily_cpe"]["order_date_obj"] = pd.to_datetime(data["agg_daily_cpe"]["order_date_ist"]).dt.date
    data["agg_daily_chb"]["order_date_obj"] = pd.to_datetime(data["agg_daily_chb"]["order_date_ist"]).dt.date
    data["agg_store_night_daily_city"]["order_date_obj"] = pd.to_datetime(
        data["agg_store_night_daily_city"]["order_date_ist"]
    ).dt.date
    data["dim_date"]["order_date_obj"] = pd.to_datetime(data["dim_date"]["order_date_ist"]).dt.date

    # Load SQL file texts for read-only Page 7 query inspector
    sql_texts = {}
    if SQL_DIR.exists():
        for p in sorted(SQL_DIR.glob("*.sql")):
            sql_texts[p.name] = p.read_text(encoding="utf-8")
    data["sql_texts"] = sql_texts

    return data
