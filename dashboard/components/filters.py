"""Shared sidebar filters & aggregate-only cube selectors (no row-level data)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Any

import pandas as pd
import streamlit as st

from dashboard.components.data_loader import HOUR_BAND_ORDER


@dataclass(frozen=True)
class FilterState:
    cities: tuple[str, ...]
    date_start: date
    date_end: date
    hour_bands: tuple[str, ...]
    weeks: tuple[int, ...]
    experiment_groups: tuple[str, ...]
    periods: tuple[str, ...]
    scope_label: str


def _matches_all_bands(fs: FilterState) -> bool:
    return set(fs.hour_bands) >= set(HOUR_BAND_ORDER)


def _matches_all_groups(fs: FilterState) -> bool:
    return set(fs.experiment_groups) >= {"control", "free_delivery"}


def filter_aggregate_orders(data: dict[str, Any], fs: FilterState) -> tuple[pd.DataFrame, str]:
    """Return the exact privacy-safe aggregate cube matching active filters.

    All returned cubes satisfy k >= 20 minimum group size.
    Returns `(filtered_df, grain_note)`.
    """
    if _matches_all_bands(fs):
        df = data["agg_daily_cpe"]
        mask = (
            df["city_clean"].isin(fs.cities)
            & (df["order_date_obj"] >= fs.date_start)
            & (df["order_date_obj"] <= fs.date_end)
            & df["week"].isin(fs.weeks)
            & df["period"].isin(fs.periods)
            & df["experiment_group"].isin(fs.experiment_groups)
        )
        return df.loc[mask].copy(), "daily"

    if _matches_all_groups(fs):
        df = data["agg_daily_chb"]
        mask = (
            df["city_clean"].isin(fs.cities)
            & (df["order_date_obj"] >= fs.date_start)
            & (df["order_date_obj"] <= fs.date_end)
            & df["week"].isin(fs.weeks)
            & df["period"].isin(fs.periods)
            & df["hour_band"].isin(fs.hour_bands)
        )
        return df.loc[mask].copy(), "daily_hb"

    # Subset of hour_bands AND single experiment group -> weekly grain (k >= 131)
    df = data["agg_weekly_chbe"]
    dim_d = data["dim_date"]
    active_weeks_from_dates = set(
        int(w)
        for w in dim_d.loc[
            (dim_d["order_date_obj"] >= fs.date_start) & (dim_d["order_date_obj"] <= fs.date_end),
            "week",
        ].unique()
    )
    valid_weeks = set(fs.weeks).intersection(active_weeks_from_dates)
    mask = (
        df["city_clean"].isin(fs.cities)
        & df["week"].isin(valid_weeks)
        & df["period"].isin(fs.periods)
        & df["hour_band"].isin(fs.hour_bands)
        & df["experiment_group"].isin(fs.experiment_groups)
    )
    return df.loc[mask].copy(), "weekly_privacy_rollup"


def filter_weekly_hb_cube(data: dict[str, Any], fs: FilterState) -> pd.DataFrame:
    """Filter `agg_weekly_city_hour_band_exp` (always supports hour_band + exp)."""
    df = data["agg_weekly_chbe"]
    dim_d = data["dim_date"]
    date_weeks = set(
        int(w)
        for w in dim_d.loc[
            (dim_d["order_date_obj"] >= fs.date_start) & (dim_d["order_date_obj"] <= fs.date_end),
            "week",
        ].unique()
    )
    valid_weeks = set(fs.weeks).intersection(date_weeks)
    mask = (
        df["city_clean"].isin(fs.cities)
        & df["week"].isin(valid_weeks)
        & df["period"].isin(fs.periods)
        & df["hour_band"].isin(fs.hour_bands)
        & df["experiment_group"].isin(fs.experiment_groups)
    )
    return df.loc[mask].copy()


def filter_hourly_window_cube(data: dict[str, Any], fs: FilterState) -> tuple[pd.DataFrame, str]:
    """Filter `agg_window_city_hour_exp` (pre/post launch window grain, k >= 101)."""
    df = data["agg_window_che"]
    has_pre = any(w < 9 for w in fs.weeks) and fs.date_start < date(2026, 9, 28)
    has_post = any(w >= 9 for w in fs.weeks) and fs.date_end >= date(2026, 9, 28)
    if has_post and not has_pre:
        win_vals = [True]
        note = "Since Launch (Wks 9–16)"
    elif has_pre and not has_post:
        win_vals = [False]
        note = "Pre-Launch (Wks 1–8)"
    else:
        win_vals = [True, False]
        note = "All 16 Weeks"

    mask = (
        df["is_since_launch"].isin(win_vals)
        & df["city_clean"].isin(fs.cities)
        & df["period"].isin(fs.periods)
        & df["hour_band"].isin(fs.hour_bands)
        & df["experiment_group"].isin(fs.experiment_groups)
    )
    return df.loc[mask].copy(), note


def filter_store_night_city_daily(data: dict[str, Any], fs: FilterState) -> pd.DataFrame:
    """Filter aggregated daily city-level night store fixed costs (4 stores/city)."""
    if "night" not in fs.periods or "00-04 Night" not in fs.hour_bands:
        return data["agg_store_night_daily_city"].iloc[0:0].copy()
    cal = data["agg_store_night_daily_city"]
    mask = (
        cal["city_clean"].isin(fs.cities)
        & (cal["order_date_obj"] >= fs.date_start)
        & (cal["order_date_obj"] <= fs.date_end)
        & cal["week"].isin(fs.weeks)
    )
    return cal.loc[mask].copy()


def filter_store_weekly(data: dict[str, Any], fs: FilterState) -> pd.DataFrame:
    """Filter post-launch weekly store-level aggregate table (k >= 128 orders; low refunds NA)."""
    df = data["agg_store_weekly"]
    dim_d = data["dim_date"]
    date_weeks = set(
        int(w)
        for w in dim_d.loc[
            (dim_d["order_date_obj"] >= fs.date_start) & (dim_d["order_date_obj"] <= fs.date_end),
            "week",
        ].unique()
    )
    valid_weeks = set(fs.weeks).intersection(date_weeks)
    mask = (
        df["city_clean"].isin(fs.cities)
        & df["week"].isin(valid_weeks)
        & df["period"].isin(fs.periods)
    )
    return df.loc[mask].copy()


def filter_exact_summary(data: dict[str, Any], fs: FilterState) -> tuple[pd.DataFrame, str]:
    """Select an UNSUPPRESSED exact coarse summary table matching active filters.

    Guarantees headline Refund Count, Refund GMV, Net GMV, Refund Rate, and Full CM
    are NEVER calculated by summing partially suppressed fine-grained cells.
    Returns `(exact_df, scope_note)`. Returns empty DF if no exact unsuppressed
    table matches (caller must display 'Not disclosed').
    """
    dim_d = data["dim_date"]
    date_weeks = set(
        int(w)
        for w in dim_d.loc[
            (dim_d["order_date_obj"] >= fs.date_start) & (dim_d["order_date_obj"] <= fs.date_end),
            "week",
        ].unique()
    )
    active_weeks = set(fs.weeks).intersection(date_weeks)
    all_post = set(range(9, 17))
    all_pre = set(range(1, 9))

    is_full_post = active_weeks == all_post
    is_full_pre = active_weeks == all_pre
    is_full_all = active_weeks == (all_post | all_pre)
    all_bands = _matches_all_bands(fs)
    all_groups = _matches_all_groups(fs)

    if (is_full_post or is_full_pre or is_full_all) and all_bands:
        wins = [True] if is_full_post else ([False] if is_full_pre else [True, False])
        df = data["agg_sum_wcpe"]
        m = (
            df["is_since_launch"].isin(wins)
            & df["city_clean"].isin(fs.cities)
            & df["period"].isin(fs.periods)
            & df["experiment_group"].isin(fs.experiment_groups)
        )
        return df.loc[m].copy(), "exact_window_city_period_exp"

    if (is_full_post or is_full_pre or is_full_all) and all_groups:
        wins = [True] if is_full_post else ([False] if is_full_pre else [True, False])
        df = data["agg_sum_wchb"]
        m = (
            df["is_since_launch"].isin(wins)
            & df["city_clean"].isin(fs.cities)
            & df["period"].isin(fs.periods)
            & df["hour_band"].isin(fs.hour_bands)
        )
        return df.loc[m].copy(), "exact_window_city_hb"

    if all_bands and all_groups:
        df = data["agg_sum_wkcp"]
        m = (
            df["week"].isin(active_weeks)
            & df["city_clean"].isin(fs.cities)
            & df["period"].isin(fs.periods)
        )
        return df.loc[m].copy(), "exact_week_city_period"

    return data["agg_sum_wcpe"].iloc[0:0].copy(), "not_disclosed_for_slice"


def render_sidebar_filters(data: dict[str, Any]) -> FilterState:
    """Render all mandatory dashboard filters in the Streamlit sidebar."""
    dim_d = data["dim_date"]
    all_cities = sorted(data["agg_exp_users_city"]["city_clean"].unique().tolist())
    all_weeks = sorted(int(w) for w in dim_d["week"].unique())
    all_groups = sorted(data["agg_exp_users_city"]["experiment_group"].unique().tolist())
    all_bands = list(HOUR_BAND_ORDER)

    min_date: date = dim_d["order_date_obj"].min()
    max_date: date = dim_d["order_date_obj"].max()
    launch_date = date(2026, 9, 28)

    st.sidebar.markdown("### Filters")

    window_mode = st.sidebar.radio(
        "Time Window Preset",
        ["Since Launch (Wks 9–16)", "All 16 Weeks", "Custom Range"],
        index=0,
        help="Default matches Q2–Q9 & Q12 assignment definitions (on/after 28 Sep 2026 IST).",
    )
    if window_mode == "Since Launch (Wks 9–16)":
        d_start, d_end = launch_date, max_date
        default_weeks = [w for w in all_weeks if w >= 9]
        scope_label = "Since Launch (Wks 9–16)"
    elif window_mode == "All 16 Weeks":
        d_start, d_end = min_date, max_date
        default_weeks = all_weeks
        scope_label = "All 16 Weeks"
    else:
        picked = st.sidebar.date_input(
            "Date Range (IST)",
            value=(launch_date, max_date),
            min_value=min_date,
            max_value=max_date,
        )
        if isinstance(picked, tuple) and len(picked) == 2:
            d_start, d_end = picked[0], picked[1]
        elif isinstance(picked, tuple) and len(picked) == 1:
            d_start = d_end = picked[0]
        else:
            d_start = d_end = picked
        default_weeks = all_weeks
        scope_label = f"{d_start} to {d_end}"

    cities = st.sidebar.multiselect("City", options=all_cities, default=all_cities)
    period_choice = st.sidebar.radio(
        "Period (Night / Day)",
        ["All (Night + Day)", "Night Only (00–04 IST)", "Day Only (04–24 IST)"],
        index=0,
    )
    if period_choice == "Night Only (00–04 IST)":
        periods = ("night",)
    elif period_choice == "Day Only (04–24 IST)":
        periods = ("day",)
    else:
        periods = ("night", "day")

    hour_bands = st.sidebar.multiselect("Hour Band (IST)", options=all_bands, default=all_bands)
    weeks = st.sidebar.multiselect("Week (1–16)", options=all_weeks, default=default_weeks)
    exp_groups = st.sidebar.multiselect("Experiment Group", options=all_groups, default=all_groups)

    if len(exp_groups) == 1:
        st.sidebar.caption(
            "Note: Single experiment arm selected. Shared dark-store fixed costs apply to the store, not individual arms."
        )

    return FilterState(
        cities=tuple(cities),
        date_start=d_start,
        date_end=d_end,
        hour_bands=tuple(hour_bands),
        weeks=tuple(int(w) for w in weeks),
        experiment_groups=tuple(exp_groups),
        periods=periods,
        scope_label=scope_label,
    )
