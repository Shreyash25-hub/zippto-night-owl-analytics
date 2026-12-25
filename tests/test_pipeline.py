"""Phase 12: Comprehensive automated pytest suite for Zippto Night Owl."""

from __future__ import annotations

from datetime import date
from pathlib import Path
import sys

import duckdb
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from dashboard.components.data_loader import HOUR_BAND_ORDER, load_dashboard_data
from dashboard.components.filters import (
    FilterState,
    filter_aggregate_orders,
    filter_store_night_city_daily,
)
from src.bonus_analyses import ask_data_sql
from src.build_public_aggregates import FORBIDDEN_PUBLIC_COLS, MIN_GROUP_SIZE
from src.clean_data import parse_mixed_timestamps_to_ist, standardise_cities
from src.load_data import load_cost_sheet, load_raw_orders, resolve_raw_dir
from src.validate_data import EXPECTED_RAW_SHA256, run_validation


@pytest.fixture(scope="module")
def raw_orders() -> pd.DataFrame:
    return load_raw_orders(resolve_raw_dir(ROOT))


@pytest.fixture(scope="module")
def processed() -> dict[str, pd.DataFrame]:
    p = ROOT / "data" / "processed"
    return {
        "fo": pd.read_parquet(p / "fact_orders.parquet"),
        "fr": pd.read_parquet(p / "fact_refunds.parquet"),
        "ue": pd.read_parquet(p / "fact_unit_economics.parquet"),
        "cal": pd.read_parquet(p / "store_nights_calendar.parquet"),
        "exp": pd.read_parquet(p / "dim_experiment.parquet"),
        "cust": pd.read_parquet(p / "dim_customers.parquet"),
    }


def test_raw_orders_counts_and_q10_q11(raw_orders: pd.DataFrame) -> None:
    assert len(raw_orders) == 340_249
    assert raw_orders["order_id"].nunique() == 336_547
    assert int(raw_orders.duplicated(subset=["order_id"], keep="first").sum()) == 3_702
    assert int(raw_orders["created_at"].fillna("").str.endswith("Z").sum()) == 102_224


def test_timezone_conversion_midnight_boundary() -> None:
    s = pd.Series(
        [
            "2026-09-27T18:30:00Z",  # -> 2026-09-28 00:00:00 IST (night, post-launch!)
            "2026-09-27T22:29:59Z",  # -> 2026-09-28 03:59:59 IST (night)
            "2026-09-27T22:30:00Z",  # -> 2026-09-28 04:00:00 IST (day!)
            "2026-09-28 00:05:00",   # -> 2026-09-28 00:05:00 IST (night)
        ],
        dtype="string",
    )
    out = parse_mixed_timestamps_to_ist(s)
    assert str(out.dt.tz) == "Asia/Kolkata"
    assert out.dt.hour.tolist() == [0, 3, 4, 0]
    assert out.dt.strftime("%Y-%m-%d").tolist() == ["2026-09-28"] * 4


def test_city_standardisation_known_and_unknown() -> None:
    raw = pd.Series(["BLR", "Bangalore", "bengaluru ", "Bombay", "mumbai", "Gurgaon", "gurugram", "Hyd", "hyderabad "])
    cleaned = standardise_cities(raw).tolist()
    assert cleaned == [
        "Bengaluru", "Bengaluru", "Bengaluru",
        "Mumbai", "Mumbai",
        "Gurugram", "Gurugram",
        "Hyderabad", "Hyderabad",
    ]
    with pytest.raises(ValueError, match="Unmapped unknown city"):
        standardise_cities(pd.Series(["Pune"]))


def test_cleaned_fact_orders_and_classification(processed: dict[str, pd.DataFrame]) -> None:
    fo = processed["fo"]
    assert fo["order_id"].is_unique
    assert len(fo) == 316_981
    assert not fo["is_test"].any()
    assert set(fo["status"].unique()) == {"DELIVERED"}
    assert str(fo["created_at_ist"].dt.tz) == "Asia/Kolkata"
    assert set(fo.loc[fo["period"] == "night", "order_hour_ist"].unique()) == {0, 1, 2, 3}
    assert not fo.loc[fo["period"] == "day", "order_hour_ist"].isin({0, 1, 2, 3}).any()
    assert int((fo["discount"] > fo["gmv"]).sum()) == 0

    sl = fo.loc[fo["is_since_launch"]]
    assert len(sl) == 173_726
    assert int((sl["period"] == "night").sum()) == 29_343
    assert int((sl["period"] == "day").sum()) == 144_383


def test_refund_linkage_and_no_double_counting(processed: dict[str, pd.DataFrame]) -> None:
    fr = processed["fr"]
    fo = processed["fo"]
    assert len(fr) == 10_005
    assert fr["refund_order_id"].is_unique
    assert fr["original_order_id"].is_unique
    assert (fr["link_status"] == "matched_delivered").all()
    assert (fr["refund_gmv"] < 0).all()
    assert fr["original_order_id"].isin(set(fo["order_id"])).all()
    assert (fr["refund_lag_hours"] == 6.0).all()


def test_financial_formulas_and_reconciliation(processed: dict[str, pd.DataFrame]) -> None:
    ue = processed["ue"]
    cal = processed["cal"]
    cs = load_cost_sheet(resolve_raw_dir(ROOT))
    gm = float(cs["gross_margin_on_goods"])
    pkg = float(cs["packaging_cost_per_order"])

    # Exact formula check row-by-row (vectorized)
    expected_gc = gm * (ue["gmv"] - ue["discount"])
    expected_ref = gm * ue["refund_gmv"]
    expected_var = expected_gc + ue["delivery_fee"] + expected_ref - ue["rider_cost_inr"] - pkg
    expected_full = expected_var - ue["allocated_night_store_cost_inr"]

    assert (ue["goods_contribution_inr"] - expected_gc).abs().max() < 1e-6
    assert (ue["refund_impact_inr"] - expected_ref).abs().max() < 1e-6
    assert (ue["contribution_before_store_inr"] - expected_var).abs().max() < 1e-6
    assert (ue["full_contribution_inr"] - expected_full).abs().max() < 1e-6

    # Calendar fixed store cost reconciliation
    assert len(cal) == 896
    assert abs(cal["night_store_cost_inr"].sum() - 2_060_800.0) < 1e-6
    assert abs(ue["allocated_night_store_cost_inr"].sum() - 2_060_800.0) < 0.01
    assert ue.loc[ue["period"] == "day", "allocated_night_store_cost_inr"].sum() == 0.0


def test_sql_pandas_parity_and_experiment_denominators(processed: dict[str, pd.DataFrame]) -> None:
    xc = pd.read_csv(ROOT / "exports" / "sql_pandas_crosscheck.csv")
    assert len(xc) == 22
    assert (xc["status"] == "MATCH").all()

    exp = processed["exp"]
    cust = processed["cust"]
    assert len(exp) == 42_000
    assert exp["customer_id"].is_unique
    assert set(exp["customer_id"]) == set(cust["customer_id"])

    # Verify Q12 denominator directly from DuckDB
    con = duckdb.connect(str(ROOT / "data" / "processed" / "zippto_night_owl.duckdb"), read_only=True)
    try:
        q12 = con.execute((ROOT / "sql" / "q12_experiment_lift.sql").read_text(encoding="utf-8")).df()
    finally:
        con.close()
    assert int(q12["assigned_users"].sum()) == 42_000
    assert abs(float(q12.loc[q12["experiment_group"] == "control", "night_orders_per_assigned_user"].iloc[0]) - 0.650129) < 1e-5
    assert abs(float(q12.loc[q12["experiment_group"] == "free_delivery", "night_orders_per_assigned_user"].iloc[0]) - 0.746706) < 1e-5


def test_bonus_c_sql_safety_guards() -> None:
    df = ask_data_sql("SELECT COUNT(*) AS n FROM fact_orders")
    assert int(df.iloc[0, 0]) == 316_981
    for bad in ["DROP TABLE fact_orders", "SELECT 1; DROP TABLE x", "DELETE FROM fact_orders", "ATTACH 'evil.db'"]:
        with pytest.raises(ValueError):
            ask_data_sql(bad)


def test_dashboard_filter_behaviour() -> None:
    data = load_dashboard_data()
    fs_day = FilterState(
        cities=("Bengaluru", "Gurugram", "Hyderabad", "Mumbai"),
        date_start=date(2026, 9, 28),
        date_end=date(2026, 11, 22),
        hour_bands=("06-10 Morning", "10-16 Midday", "16-22 Evening", "22-24 Late Evening"),
        weeks=(9, 10, 11, 12, 13, 14, 15, 16),
        experiment_groups=("control", "free_delivery"),
        periods=("day",),
        scope_label="Day",
    )
    o, grain = filter_aggregate_orders(data, fs_day)
    c = filter_store_night_city_daily(data, fs_day)
    assert grain == "daily_hb"
    assert int(o["orders"].sum()) == 144_383
    assert len(c) == 0
    # Verify exact unsuppressed refund count comes from coarse summary (not summing NA cells!)
    sum_wchb = data["agg_sum_wchb"]
    day_ref = int(
        sum_wchb.loc[
            sum_wchb["is_since_launch"] & (sum_wchb["period"] == "day"),
            "refund_count",
        ].sum()
    )
    assert day_ref == 4_320


def test_public_aggregate_layer_safety_and_parity() -> None:
    pub_dir = ROOT / "data" / "public"
    assert pub_dir.exists()
    for p in pub_dir.glob("*.parquet"):
        df = pd.read_parquet(p)
        assert not FORBIDDEN_PUBLIC_COLS.intersection(df.columns), f"Forbidden col in {p.name}"
        if p.name.startswith("agg_"):
            for col in (
                "orders",
                "night_orders",
                "refund_count",
                "assigned_users",
                "customers",
                "active_customers",
                "wk_unique_customers",
            ):
                if col in df.columns:
                    nz = df[col].dropna()
                    nz = nz.loc[nz > 0]
                    assert nz.empty or int(nz.min()) >= MIN_GROUP_SIZE, f"Cell < {MIN_GROUP_SIZE} in {p.name}.{col}"
            if "refund_suppressed" in df.columns:
                # Verify suppressed rows have NA (not 0) for refund & dependent CM columns
                s_rows = df.loc[df["refund_suppressed"]]
                for scol in ("refund_count", "refund_gmv_inr", "refund_impact_inr", "contribution_before_store_inr", "full_contribution_inr"):
                    if scol in s_rows.columns:
                        assert s_rows[scol].isna().all(), f"Non-NA value in suppressed row {p.name}.{scol}"

    daily = pd.read_parquet(pub_dir / "agg_daily_city_period_exp.parquet")
    assert int(daily["orders"].sum()) == 316_981
    assert int(daily.loc[daily["is_since_launch"], "orders"].sum()) == 173_726
    # Verify exact headline refund & CM totals strictly from COARSE unsuppressed summaries
    wcpe = pd.read_parquet(pub_dir / "agg_summary_window_city_period_exp.parquet")
    assert int(wcpe["refund_count"].sum()) == 10_005
    assert int(wcpe.loc[wcpe["is_since_launch"], "refund_count"].sum()) == 5_677
    assert int(wcpe.loc[wcpe["is_since_launch"] & (wcpe["period"] == "night"), "refund_count"].sum()) == 1_357
    assert int(wcpe.loc[wcpe["is_since_launch"] & (wcpe["period"] == "day"), "refund_count"].sum()) == 4_320
    assert abs(float(wcpe.loc[wcpe["is_since_launch"], "full_contribution_inr"].sum()) - 12_984_588.50) < 0.05
    cal = pd.read_parquet(pub_dir / "agg_store_night_daily_city.parquet")
    assert abs(float(cal["night_store_cost_inr"].sum()) - 2_060_800.0) < 1e-6
    exp_u = pd.read_parquet(pub_dir / "agg_experiment_users_city.parquet")
    assert int(exp_u["assigned_users"].sum()) == 42_000


def test_end_to_end_validate_data() -> None:
    results = run_validation(ROOT)
    failures = [r for r in results if not r[1]]
    assert not failures, f"Validation failures: {failures}"
