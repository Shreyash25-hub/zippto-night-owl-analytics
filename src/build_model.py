"""Phase 3 & Phase 4: Analytical Star Schema Builder (Parquet + DuckDB).

Constructs the canonical Zippto Night Owl analytical data model from the
verified Phase 2 cleaned tables and raw dimension files:

Tables created in `data/processed/zippto_night_owl.duckdb` (and Parquet):
- raw_orders             : Immutable raw `orders.csv` (string `created_at` for Q10 & Q11)
- dim_customers          : PK customer_id (42,000 rows)
- dim_stores             : PK store_id (28 rows; 16 night-enabled)
- dim_riders             : PK rider_id (240 rows)
- dim_experiment         : PK customer_id (42,000 rows)
- dim_date               : PK order_date_ist (112 calendar dates, Weeks 1-16)
- dim_rider_cost_by_hour : PK hour (0-23)
- store_nights_calendar  : PK (store_id, order_date_ist) — ALL night-enabled
                           stores x ALL post-launch calendar nights (896 rows)
- fact_orders            : PK order_id (316,981 cleaned DELIVERED orders, 16 wks)
- fact_refunds           : PK refund_order_id (10,005 linked negative refunds)
- fact_unit_economics    : PK order_id (173,726 post-launch delivered orders
                           with full financial bridge & store-night cost allocation)

Run from project root:
    python -m src.build_model
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import duckdb
import pandas as pd

from src.clean_data import DATASET_WEEK1_START_IST, IST_TZ, LAUNCH_TIMESTAMP_IST
from src.load_data import (
    PROJECT_ROOT,
    load_cost_sheet,
    load_customers,
    load_experiment_assignment,
    load_raw_orders_as_strings,
    load_rider_cost_by_hour,
    load_riders,
    load_stores,
    resolve_raw_dir,
)

MODEL_DB_NAME = "zippto_night_owl.duckdb"


def build_dim_date() -> pd.DataFrame:
    """Build 112-day IST calendar dimension covering Weeks 1-16."""
    start_date = DATASET_WEEK1_START_IST.normalize()
    dates = pd.date_range(start=start_date, periods=112, freq="D", tz=IST_TZ)
    day_idx = (dates - start_date).days
    launch_date = LAUNCH_TIMESTAMP_IST.normalize()

    return pd.DataFrame(
        {
            "order_date_ist": dates.strftime("%Y-%m-%d"),
            "week": (day_idx // 7 + 1).astype("int16"),
            "week_since_launch": ((dates - launch_date).days // 7 + 1).where(
                dates >= launch_date, other=pd.NA
            ),
            "day_of_week_num": dates.dayofweek.astype("int16"),  # 0=Mon .. 6=Sun
            "day_name": dates.day_name(),
            "is_weekend": dates.dayofweek.isin([5, 6]),
            "is_since_launch": dates >= launch_date,
            "month_label": dates.strftime("%Y-%m"),
        }
    )


def build_store_nights_calendar(
    dim_stores: pd.DataFrame,
    dim_date: pd.DataFrame,
    fact_orders: pd.DataFrame,
    night_store_cost_inr: float,
) -> pd.DataFrame:
    """Cartesian product of ALL night-enabled stores x ALL post-launch nights.

    Guarantees fixed night store costs are NEVER dropped for zero-order
    store-nights (per assignment & cost_sheet.json requirements).
    """
    night_stores = dim_stores.loc[dim_stores["night_enabled"], ["store_id", "city"]].rename(
        columns={"city": "city_clean"}
    )
    post_launch_dates = dim_date.loc[dim_date["is_since_launch"], ["order_date_ist", "week"]]

    # Cross join stores x calendar dates
    calendar = night_stores.assign(_key=1).merge(
        post_launch_dates.assign(_key=1), on="_key"
    ).drop(columns="_key")

    night_counts = (
        fact_orders.loc[fact_orders["is_since_launch"] & (fact_orders["period"] == "night")]
        .groupby(["store_id", "order_date_ist"], as_index=False)
        .agg(order_count=("order_id", "count"))
    )

    calendar = calendar.merge(night_counts, on=["store_id", "order_date_ist"], how="left")
    calendar["order_count"] = calendar["order_count"].fillna(0).astype("int64")
    calendar["night_store_cost_inr"] = float(night_store_cost_inr)
    calendar["allocated_cost_per_order_inr"] = calendar.apply(
        lambda r: r["night_store_cost_inr"] / r["order_count"] if r["order_count"] > 0 else 0.0,
        axis=1,
    )
    calendar["has_orders"] = calendar["order_count"] > 0
    return calendar.sort_values(["order_date_ist", "store_id"]).reset_index(drop=True)


def build_fact_unit_economics(
    fact_orders: pd.DataFrame,
    fact_refunds: pd.DataFrame,
    dim_rider_cost: pd.DataFrame,
    store_nights_cal: pd.DataFrame,
    cost_sheet: dict[str, Any],
) -> pd.DataFrame:
    """Build order-level financial bridge for all delivered orders since launch.

    Reads exact parameters from `cost_sheet.json` and `cost_rider_by_hour.csv`:
        net_goods_value         = gmv - discount
        goods_contribution_inr  = gross_margin * (gmv - discount)
        net_revenue_inr         = goods_contribution_inr + delivery_fee
        refund_impact_inr       = gross_margin * refund_gmv   (refund_gmv <= 0)
        contribution_before_store_inr = net_revenue_inr + refund_impact_inr
                                        - rider_cost_inr - packaging_cost_inr
        full_contribution_inr   = contribution_before_store_inr
                                  - allocated_night_store_cost_inr
    """
    gross_margin = float(cost_sheet["gross_margin_on_goods"])
    packaging_cost = float(cost_sheet["packaging_cost_per_order"])

    sl_orders = fact_orders.loc[fact_orders["is_since_launch"]].copy()

    # Aggregate linked refunds by original_order_id (1:1 verified in Phase 2)
    ref_agg = (
        fact_refunds.loc[fact_refunds["is_since_launch"]]
        .groupby("original_order_id", as_index=False)
        .agg(
            refund_gmv=("refund_gmv", "sum"),
            refund_count=("refund_order_id", "count"),
        )
        .rename(columns={"original_order_id": "order_id"})
    )

    ue = sl_orders.merge(ref_agg, on="order_id", how="left")
    ue["refund_gmv"] = ue["refund_gmv"].fillna(0.0)
    ue["refund_count"] = ue["refund_count"].fillna(0).astype("int16")

    # Join hourly rider cost
    ue = ue.merge(
        dim_rider_cost.rename(
            columns={"hour": "order_hour_ist", "rider_cost_per_order": "rider_cost_inr"}
        ),
        on="order_hour_ist",
        how="left",
    )
    if ue["rider_cost_inr"].isna().any():
        raise AssertionError("Missing hourly rider cost mapping for some orders!")

    # Join per-store-night fixed cost allocation (applies ONLY to night orders)
    cal_lookup = store_nights_cal[
        ["store_id", "order_date_ist", "allocated_cost_per_order_inr"]
    ].rename(columns={"allocated_cost_per_order_inr": "_store_night_unit_cost"})
    ue = ue.merge(cal_lookup, on=["store_id", "order_date_ist"], how="left")
    ue["allocated_night_store_cost_inr"] = ue["_store_night_unit_cost"].where(
        ue["period"] == "night", 0.0
    ).fillna(0.0)
    ue = ue.drop(columns="_store_night_unit_cost")

    # Financial bridge components
    ue["net_goods_value_inr"] = ue["gmv"] - ue["discount"]
    ue["goods_contribution_inr"] = gross_margin * ue["net_goods_value_inr"]
    ue["net_revenue_inr"] = ue["goods_contribution_inr"] + ue["delivery_fee"]
    ue["refund_impact_inr"] = gross_margin * ue["refund_gmv"]  # negative or 0
    ue["packaging_cost_inr"] = packaging_cost
    ue["contribution_before_store_inr"] = (
        ue["net_revenue_inr"]
        + ue["refund_impact_inr"]
        - ue["rider_cost_inr"]
        - ue["packaging_cost_inr"]
    )
    ue["full_contribution_inr"] = (
        ue["contribution_before_store_inr"] - ue["allocated_night_store_cost_inr"]
    )
    # Alternative sensitivity column: full 100% refund GMV loss (for audit transparency)
    ue["refund_full_gmv_sensitivity_inr"] = ue["refund_gmv"]
    return ue


def build_analytical_model(project_root: Path | None = None) -> dict[str, Any]:
    """Assemble and persist all Parquet tables and the DuckDB star schema."""
    root = project_root or PROJECT_ROOT
    raw_dir = resolve_raw_dir(root)
    processed_dir = root / "data" / "processed"
    processed_dir.mkdir(parents=True, exist_ok=True)

    # Load raw dimensions & immutable raw orders (strictly strings for raw_orders)
    raw_orders_str = load_raw_orders_as_strings(raw_dir)
    dim_customers = load_customers(raw_dir)
    dim_stores = load_stores(raw_dir)
    dim_riders = load_riders(raw_dir)
    dim_experiment = load_experiment_assignment(raw_dir)
    dim_rider_cost = load_rider_cost_by_hour(raw_dir)
    cost_sheet = load_cost_sheet(raw_dir)
    dim_date = build_dim_date()

    # Load cleaned Phase 2 fact tables
    delivered = pd.read_parquet(processed_dir / "fact_orders_delivered.parquet")
    fact_refunds = pd.read_parquet(processed_dir / "fact_refunds.parquet")

    # Enrich fact_orders with experiment_group, night_enabled, and on_time flag
    fact_orders = delivered.merge(
        dim_experiment[["customer_id", "experiment_group", "assigned_at"]],
        on="customer_id",
        how="left",
    ).merge(
        dim_stores[["store_id", "night_enabled"]],
        on="store_id",
        how="left",
    )
    fact_orders["on_time"] = fact_orders["delivered_minutes"] <= fact_orders["promised_minutes"]

    # Validate PK & FK integrity in star schema
    assert fact_orders["order_id"].is_unique, "PK violation: fact_orders.order_id"
    assert fact_refunds["refund_order_id"].is_unique, "PK violation: fact_refunds.refund_order_id"
    assert dim_customers["customer_id"].is_unique, "PK violation: dim_customers.customer_id"
    assert dim_stores["store_id"].is_unique, "PK violation: dim_stores.store_id"
    assert dim_riders["rider_id"].is_unique, "PK violation: dim_riders.rider_id"
    assert dim_experiment["customer_id"].is_unique, "PK violation: dim_experiment.customer_id"
    assert dim_date["order_date_ist"].is_unique, "PK violation: dim_date.order_date_ist"
    assert fact_orders["experiment_group"].notna().all(), "Missing experiment_group join!"
    assert fact_orders["night_enabled"].notna().all(), "Missing night_enabled join!"

    # Store-nights calendar & unit economics fact table
    store_nights_cal = build_store_nights_calendar(
        dim_stores=dim_stores,
        dim_date=dim_date,
        fact_orders=fact_orders,
        night_store_cost_inr=float(cost_sheet["night_store_cost_per_store_per_night_inr"]),
    )
    fact_ue = build_fact_unit_economics(
        fact_orders=fact_orders,
        fact_refunds=fact_refunds,
        dim_rider_cost=dim_rider_cost,
        store_nights_cal=store_nights_cal,
        cost_sheet=cost_sheet,
    )

    # Save enriched Parquet tables (do not overwrite raw files!)
    tables = {
        "dim_customers": dim_customers,
        "dim_stores": dim_stores,
        "dim_riders": dim_riders,
        "dim_experiment": dim_experiment,
        "dim_date": dim_date,
        "dim_rider_cost_by_hour": dim_rider_cost,
        "store_nights_calendar": store_nights_cal,
        "fact_orders": fact_orders,
        "fact_refunds": fact_refunds,
        "fact_unit_economics": fact_ue,
    }
    for name, df in tables.items():
        df.to_parquet(processed_dir / f"{name}.parquet", index=False)

    # Build DuckDB database
    db_path = processed_dir / MODEL_DB_NAME
    if db_path.exists():
        db_path.unlink()

    con = duckdb.connect(str(db_path))
    try:
        # Register raw_orders strictly as untouched raw strings for Q10 & Q11
        con.register("_raw_orders_df", raw_orders_str)
        con.execute("CREATE TABLE raw_orders AS SELECT * FROM _raw_orders_df")
        con.unregister("_raw_orders_df")

        for name, df in tables.items():
            # Convert tz-aware timestamps cleanly to UTC/naive IST strings only if needed;
            # DuckDB natively handles pandas tz-aware datetime64[ns, Asia/Kolkata].
            con.register(f"_{name}_df", df)
            con.execute(f"CREATE TABLE {name} AS SELECT * FROM _{name}_df")
            con.unregister(f"_{name}_df")

        # Verify row counts inside DuckDB
        row_counts = {}
        for tname in ["raw_orders", *tables.keys()]:
            row_counts[tname] = con.execute(f"SELECT COUNT(*) FROM {tname}").fetchone()[0]
    finally:
        con.close()

    return {
        "db_path": db_path,
        "row_counts": row_counts,
        "cost_sheet": cost_sheet,
        "tables": tables,
    }


if __name__ == "__main__":
    res = build_analytical_model()
    print("=" * 68)
    print(f"DUCKDB STAR SCHEMA BUILT: {res['db_path']}")
    print("=" * 68)
    for tname, cnt in res["row_counts"].items():
        print(f"  {tname:25s}: {cnt:>10,} rows")
    cal = res["tables"]["store_nights_calendar"]
    print("-" * 68)
    print(f"Store-nights calendar: {len(cal):,} ({int((cal['order_count'] == 0).sum())} zero-order store-nights)")
    print(f"Total calendar night store cost: INR {cal['night_store_cost_inr'].sum():,.2f}")
    print("=" * 68)
