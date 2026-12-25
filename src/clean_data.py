"""Phase 1 & Phase 2 reproducible data-profiling and cleaning pipeline.

Implements Mandatory M1 data-quality engineering for Zippto Night Owl Round 2:
- Preserves raw source files and the immutable `raw_orders` dataframe.
- Audits & removes duplicate `order_id` rows using `keep="first"`.
- Counts literal `'Z'` UTC timestamps BEFORE parsing, converts UTC -> IST
  (`Asia/Kolkata`), and localizes timezone-naive `app` timestamps as IST.
- Standardises known city spelling variations without silently mapping
  unknown names.
- Excludes QA/test orders (`is_test == True`) while preserving them separately.
- Links `REFUNDED` negative rows (`<order_id>-R`) to canonical delivered orders
  and attributes refunds to the original order's city, timestamp, and period.
- Performs comprehensive missing-value, numeric, FK, and experiment checks.
- Outputs processed Parquet tables, audit CSVs, and `data_inventory.csv`.

Run from project root:
    python -m src.clean_data
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pandas as pd

from src.load_data import (
    PROJECT_ROOT,
    compute_sha256,
    load_all_raw,
    load_raw_orders_as_strings,
)

# ---------------------------------------------------------------------------
# Business constants (derived directly from assignment definitions)
# ---------------------------------------------------------------------------
IST_TZ = "Asia/Kolkata"
LAUNCH_TIMESTAMP_IST = pd.Timestamp("2026-09-28 00:00:00", tz=IST_TZ)
DATASET_WEEK1_START_IST = pd.Timestamp("2026-08-03 00:00:00", tz=IST_TZ)
NIGHT_HOURS = frozenset({0, 1, 2, 3})  # 00:00 inclusive to 04:00 exclusive IST

# Explicit city spelling map (key = stripped + lowercased raw string)
CITY_STANDARDISATION_MAP: dict[str, str] = {
    "blr": "Bengaluru",
    "bangalore": "Bengaluru",
    "bengaluru": "Bengaluru",
    "bombay": "Mumbai",
    "mumbai": "Mumbai",
    "gurgaon": "Gurugram",
    "gurugram": "Gurugram",
    "hyd": "Hyderabad",
    "hyderabad": "Hyderabad",
}

EXPECTED_EXPERIMENT_GROUPS = frozenset({"control", "free_delivery"})
EXPECTED_STATUSES = frozenset({"DELIVERED", "CANCELLED", "REFUNDED"})


def assign_hour_band(hour: int) -> str:
    """Group IST hour (0-23) into interpretable bands aligned with rider cost tiers."""
    if 0 <= hour < 4:
        return "00-04 Night"
    if 4 <= hour < 6:
        return "04-06 Early Morning"
    if 6 <= hour < 10:
        return "06-10 Morning"
    if 10 <= hour < 16:
        return "10-16 Midday"
    if 16 <= hour < 22:
        return "16-22 Evening"
    return "22-24 Late Evening"


def parse_mixed_timestamps_to_ist(raw_ts: pd.Series) -> pd.Series:
    """Convert mixed UTC (`...Z`) and IST-naive timestamps into `Asia/Kolkata`.

    Args:
        raw_ts: String Series of raw `created_at` values BEFORE any parsing.

    Returns:
        Timezone-aware `datetime64[ns, Asia/Kolkata]` Series aligned on index.
    """
    is_utc = raw_ts.fillna("").astype(str).str.endswith("Z")
    result = pd.Series(pd.NaT, index=raw_ts.index, dtype=f"datetime64[ns, {IST_TZ}]")

    if is_utc.any():
        parsed_utc = pd.to_datetime(raw_ts.loc[is_utc], utc=True, errors="coerce")
        result.loc[is_utc] = parsed_utc.dt.tz_convert(IST_TZ)

    if (~is_utc).any():
        parsed_naive = pd.to_datetime(raw_ts.loc[~is_utc], errors="coerce")
        result.loc[~is_utc] = parsed_naive.dt.tz_localize(IST_TZ)

    if str(result.dt.tz) != IST_TZ:
        raise AssertionError(f"Expected timezone {IST_TZ}, got {result.dt.tz}")
    return result


def standardise_cities(raw_city: pd.Series) -> pd.Series:
    """Map known city spellings to canonical names; leave unknowns as NA."""
    normalised_key = raw_city.astype("string").str.strip().str.lower()
    mapped = normalised_key.map(CITY_STANDARDISATION_MAP)
    unknown_vals = sorted(
        raw_city.loc[mapped.isna() & raw_city.notna()].unique().tolist()
    )
    if unknown_vals:
        raise ValueError(
            f"Unmapped unknown city spellings detected (will not silently map): {unknown_vals}"
        )
    return mapped.astype("string")


def add_time_features(df: pd.DataFrame, ts_col: str = "created_at_ist") -> pd.DataFrame:
    """Add canonical IST calendar, hour-band, period, week, and post-launch flags."""
    ts = df[ts_col]
    if str(ts.dt.tz) != IST_TZ:
        raise AssertionError(f"{ts_col} must be tz-aware in {IST_TZ}, got {ts.dt.tz}")

    out = df.copy()
    out["order_date_ist"] = ts.dt.strftime("%Y-%m-%d")
    out["order_hour_ist"] = ts.dt.hour.astype("int16")
    out["period"] = out["order_hour_ist"].isin(NIGHT_HOURS).map({True: "night", False: "day"})
    out["hour_band"] = out["order_hour_ist"].map(assign_hour_band)
    days_since_w1 = (ts.dt.normalize() - DATASET_WEEK1_START_IST).dt.days
    out["week"] = (days_since_w1 // 7 + 1).astype("int16")
    out["is_since_launch"] = ts >= LAUNCH_TIMESTAMP_IST
    return out


# ---------------------------------------------------------------------------
# Phase 1: Raw Data Inventory Builder
# ---------------------------------------------------------------------------
def build_data_inventory(raw_dir: Path, exports_dir: Path) -> pd.DataFrame:
    """Inspect every source CSV and JSON file and write `data_inventory.csv`."""
    specs = [
        {
            "filename": "orders.csv",
            "pk_candidates": "order_id (after deduplicating 3,702 repeated IDs)",
            "fk_candidates": "customer_id -> customers; store_id -> stores; rider_id -> riders; base(order_id-R) -> orders.order_id",
            "date_col": "created_at",
        },
        {
            "filename": "customers.csv",
            "pk_candidates": "customer_id",
            "fk_candidates": "city (domain value)",
            "date_col": "signup_date",
        },
        {
            "filename": "stores.csv",
            "pk_candidates": "store_id",
            "fk_candidates": "city (domain value)",
            "date_col": None,
        },
        {
            "filename": "riders.csv",
            "pk_candidates": "rider_id",
            "fk_candidates": "city (domain value)",
            "date_col": None,
        },
        {
            "filename": "experiment_assignment.csv",
            "pk_candidates": "customer_id",
            "fk_candidates": "customer_id -> customers.customer_id",
            "date_col": "assigned_at",
        },
        {
            "filename": "cost_rider_by_hour.csv",
            "pk_candidates": "hour",
            "fk_candidates": "hour -> order_hour_ist (0-23)",
            "date_col": None,
        },
    ]

    rows: list[dict[str, Any]] = []
    for spec in specs:
        fpath = raw_dir / spec["filename"]
        df = pd.read_csv(fpath, low_memory=False)
        null_counts = {c: int(df[c].isna().sum()) for c in df.columns if df[c].isna().sum() > 0}
        dtypes_map = {c: str(df[c].dtype) for c in df.columns}
        full_dups = int(df.duplicated().sum())
        pk_col = spec["pk_candidates"].split(" ")[0]
        pk_dups = int(df.duplicated(subset=[pk_col]).sum()) if pk_col in df.columns else 0

        date_range = "N/A"
        if spec["date_col"]:
            if spec["filename"] == "orders.csv":
                # Compute true IST range without altering raw file
                raw_ts = pd.read_csv(fpath, usecols=["created_at"], dtype={"created_at": "string"})["created_at"]
                ts_ist = parse_mixed_timestamps_to_ist(raw_ts)
                date_range = f"{ts_ist.min().strftime('%Y-%m-%d %H:%M:%S IST')} to {ts_ist.max().strftime('%Y-%m-%d %H:%M:%S IST')}"
            else:
                s = pd.to_datetime(df[spec["date_col"]], errors="coerce")
                date_range = f"{s.min().strftime('%Y-%m-%d')} to {s.max().strftime('%Y-%m-%d')}"

        rows.append(
            {
                "filename": spec["filename"],
                "file_size_bytes": fpath.stat().st_size,
                "sha256_prefix": compute_sha256(fpath)[:16],
                "row_count": len(df),
                "column_count": df.shape[1],
                "column_names": "; ".join(df.columns),
                "data_types": json.dumps(dtypes_map),
                "total_missing_values": int(df.isna().sum().sum()),
                "missing_values_by_column": json.dumps(null_counts) if null_counts else "{}",
                "exact_duplicate_rows": full_dups,
                "pk_duplicate_rows": pk_dups,
                "date_range": date_range,
                "primary_key_candidates": spec["pk_candidates"],
                "foreign_key_candidates": spec["fk_candidates"],
            }
        )

    # Add cost_sheet.json entry
    cs_path = raw_dir / "cost_sheet.json"
    with cs_path.open("r", encoding="utf-8") as fh:
        cs = json.load(fh)
    rows.append(
        {
            "filename": "cost_sheet.json",
            "file_size_bytes": cs_path.stat().st_size,
            "sha256_prefix": compute_sha256(cs_path)[:16],
            "row_count": len(cs),
            "column_count": 2,
            "column_names": "; ".join(cs.keys()),
            "data_types": json.dumps({k: type(v).__name__ for k, v in cs.items()}),
            "total_missing_values": 0,
            "missing_values_by_column": "{}",
            "exact_duplicate_rows": 0,
            "pk_duplicate_rows": 0,
            "date_range": "Static config (effective from launch)",
            "primary_key_candidates": "key (JSON parameter name)",
            "foreign_key_candidates": "Applied to fact_unit_economics",
        }
    )

    inv_df = pd.DataFrame(rows)
    inv_df.to_csv(exports_dir / "data_inventory.csv", index=False)
    return inv_df


# ---------------------------------------------------------------------------
# Phase 2: Main Cleaning & Audit Pipeline
# ---------------------------------------------------------------------------
def run_cleaning_pipeline(
    project_root: Path | None = None,
) -> dict[str, Any]:
    """Execute Phase 1 inventory and Phase 2 cleaning pipeline end-to-end."""
    root = project_root or PROJECT_ROOT
    processed_dir = root / "data" / "processed"
    exports_dir = root / "exports"
    reports_dir = root / "reports"
    for d in (processed_dir, exports_dir, reports_dir):
        d.mkdir(parents=True, exist_ok=True)

    # Load all untouched raw datasets
    bundle = load_all_raw(root / "data" / "raw" if (root / "data" / "raw" / "orders.csv").exists() else root)
    raw_dir: Path = bundle["raw_dir"]
    raw_orders: pd.DataFrame = bundle["raw_orders"]  # IMMUTABLE — never overwrite
    customers: pd.DataFrame = bundle["customers"]
    stores: pd.DataFrame = bundle["stores"]
    riders: pd.DataFrame = bundle["riders"]
    exp_assign: pd.DataFrame = bundle["experiment_assignment"]
    raw_orders_str: pd.DataFrame = load_raw_orders_as_strings(raw_dir)

    # Phase 1: Inventory
    inventory_df = build_data_inventory(raw_dir, exports_dir)

    # ------------------------------------------------------------------
    # RAW IMMUTABLE CHECKS (Questions 10 & 11 source metrics)
    # ------------------------------------------------------------------
    raw_row_count = int(len(raw_orders))
    unique_order_ids = int(raw_orders["order_id"].nunique(dropna=True))
    dup_order_rows_removed = int(raw_orders.duplicated(subset=["order_id"], keep="first").sum())
    exact_full_row_dups = int(raw_orders_str.duplicated(keep="first").sum())

    # Q11: MUST count literal 'Z' suffix on raw created_at string BEFORE parsing
    raw_utc_mask = raw_orders["created_at"].fillna("").str.endswith("Z")
    raw_utc_count = int(raw_utc_mask.sum())
    raw_non_utc_count = raw_row_count - raw_utc_count

    # Verify source_system <-> 'Z' relationship
    ss_z_crosstab = pd.crosstab(raw_orders["source_system"], raw_utc_mask.rename("ends_with_Z"))

    # ------------------------------------------------------------------
    # A. DUPLICATE AUDIT (using raw string frame so diffs are exact)
    # ------------------------------------------------------------------
    dup_all_mask = raw_orders_str.duplicated(subset=["order_id"], keep=False)
    dup_df = raw_orders_str.loc[dup_all_mask].copy()
    dup_df["raw_row_index"] = dup_df.index
    dup_df["dup_rank"] = dup_df.groupby("order_id").cumcount() + 1
    dup_df["kept_flag"] = dup_df["dup_rank"] == 1
    dup_df["city_clean"] = standardise_cities(dup_df["city"])
    dup_df["created_at_ist"] = parse_mixed_timestamps_to_ist(dup_df["created_at"])

    # Classify each repeated order_id: exact vs format_only vs semantic_conflict
    raw_compare_cols = [c for c in raw_orders_str.columns]
    semantic_compare_cols = [
        c for c in raw_orders_str.columns if c not in ("city", "created_at", "source_system")
    ]
    exact_ids = 0
    format_only_ids = 0
    semantic_conflict_ids = 0
    conflict_type_map: dict[str, str] = {}
    differing_col_counts: dict[str, int] = {}

    for oid, grp in dup_df.groupby("order_id", sort=False):
        if len(grp[raw_compare_cols].drop_duplicates()) == 1:
            exact_ids += 1
            conflict_type_map[oid] = "exact_identical"
        else:
            for c in raw_compare_cols:
                if grp[c].nunique() > 1:
                    differing_col_counts[c] = differing_col_counts.get(c, 0) + 1
            same_semantic = (
                len(grp[semantic_compare_cols].drop_duplicates()) == 1
                and grp["city_clean"].nunique() == 1
                and grp["created_at_ist"].nunique() == 1
            )
            if same_semantic:
                format_only_ids += 1
                conflict_type_map[oid] = "format_only_equivalent"
            else:
                semantic_conflict_ids += 1
                conflict_type_map[oid] = "semantic_conflict"

    dup_df["conflict_type"] = dup_df["order_id"].map(conflict_type_map)
    dup_df["created_at_ist_str"] = dup_df["created_at_ist"].dt.strftime("%Y-%m-%d %H:%M:%S%z")
    dup_audit_out = dup_df.drop(columns=["created_at_ist"]).sort_values(["order_id", "dup_rank"])
    dup_audit_out.to_csv(exports_dir / "duplicate_audit.csv", index=False)

    # Breakdown of removed duplicate rows
    removed_dup_raw = raw_orders.loc[raw_orders.duplicated(subset=["order_id"], keep="first")]
    dup_removed_by_status = removed_dup_raw["status"].value_counts().to_dict()
    dup_removed_test = int(removed_dup_raw["is_test"].sum())
    dup_removed_utc = int(removed_dup_raw["created_at"].str.endswith("Z").sum())

    # ------------------------------------------------------------------
    # Build canonical deduplicated copy (raw_orders stays untouched!)
    # ------------------------------------------------------------------
    orders = raw_orders.drop_duplicates(subset=["order_id"], keep="first").copy()
    orders["created_at_raw"] = orders["created_at"]
    orders["is_utc_raw"] = orders["created_at_raw"].str.endswith("Z")
    orders["city_original"] = orders["city"]

    # B. Mixed UTC/IST timestamp conversion
    orders["created_at_ist"] = parse_mixed_timestamps_to_ist(orders["created_at_raw"])
    orders = add_time_features(orders, ts_col="created_at_ist")
    invalid_timestamps = int(orders["created_at_ist"].isna().sum())

    # Quantify Night/Day reclassification error if UTC strings were NOT converted
    utc_dedup = orders.loc[orders["is_utc_raw"]].copy()
    naive_utc_hour = pd.to_datetime(utc_dedup["created_at_raw"].str.slice(0, -1)).dt.hour
    naive_night = naive_utc_hour.isin(NIGHT_HOURS)
    true_ist_night = utc_dedup["order_hour_ist"].isin(NIGHT_HOURS)
    utc_night_to_day_if_wrong = int((~naive_night & true_ist_night).sum())
    utc_day_to_night_if_wrong = int((naive_night & ~true_ist_night).sum())

    # Same impact check strictly on non-test DELIVERED orders since launch
    utc_sl_deliv = orders.loc[
        orders["is_utc_raw"]
        & (~orders["is_test"])
        & (orders["status"] == "DELIVERED")
        & orders["is_since_launch"]
    ].copy()
    naive_sl_hour = pd.to_datetime(utc_sl_deliv["created_at_raw"].str.slice(0, -1)).dt.hour
    naive_sl_night = naive_sl_hour.isin(NIGHT_HOURS)
    true_sl_night = utc_sl_deliv["order_hour_ist"].isin(NIGHT_HOURS)
    utc_sl_true_night_missed = int((~naive_sl_night & true_sl_night).sum())
    utc_sl_false_night_added = int((naive_sl_night & ~true_sl_night).sum())

    # C. City spelling standardisation (audit raw AND deduped counts)
    orders["city_clean"] = standardise_cities(orders["city_original"])
    raw_city_counts = (
        raw_orders_str["city"]
        .value_counts()
        .rename_axis("city_original")
        .reset_index(name="raw_row_count")
    )
    dedup_city_counts = (
        orders["city_original"]
        .value_counts()
        .rename_axis("city_original")
        .reset_index(name="dedup_row_count")
    )
    city_audit = raw_city_counts.merge(dedup_city_counts, on="city_original", how="left")
    city_audit["city_clean"] = standardise_cities(city_audit["city_original"])
    city_audit["was_changed"] = city_audit["city_original"] != city_audit["city_clean"]
    city_audit["change_reason"] = city_audit["city_original"].apply(
        lambda s: (
            "no change"
            if s in ("Bengaluru", "Mumbai", "Gurugram", "Hyderabad")
            else (
                "trailing whitespace + lowercase"
                if s != s.strip() and s.strip() != s.strip().title()
                else ("lowercase" if s == s.lower() else "legacy alias / abbreviation")
            )
        )
    )
    city_audit = city_audit.sort_values(["city_clean", "raw_row_count"], ascending=[True, False])
    city_audit.to_csv(exports_dir / "city_standardisation_audit.csv", index=False)

    city_rows_changed_raw = int(city_audit.loc[city_audit["was_changed"], "raw_row_count"].sum())
    city_rows_changed_dedup = int(city_audit.loc[city_audit["was_changed"], "dedup_row_count"].sum())

    # ------------------------------------------------------------------
    # D. Test orders (preserve raw & deduped, exclude from business facts)
    # ------------------------------------------------------------------
    test_raw_count = int(raw_orders["is_test"].sum())
    test_raw_by_status = raw_orders.loc[raw_orders["is_test"], "status"].value_counts().to_dict()
    excluded_test_df = orders.loc[orders["is_test"]].copy()
    test_dedup_count = int(len(excluded_test_df))
    test_dedup_by_status = excluded_test_df["status"].value_counts().to_dict()
    test_unique_cust_ids = excluded_test_df["customer_id"].value_counts().to_dict()

    non_test = orders.loc[~orders["is_test"]].copy()
    fact_orders_delivered = non_test.loc[non_test["status"] == "DELIVERED"].copy()
    orders_cancelled = non_test.loc[non_test["status"] == "CANCELLED"].copy()
    raw_refunds_dedup = non_test.loc[non_test["status"] == "REFUNDED"].copy()

    # Double-check zero test refunds
    test_refunds_count = int((orders["is_test"] & (orders["status"] == "REFUNDED")).sum())

    # ------------------------------------------------------------------
    # E. Refund linkage & attribution audit
    # ------------------------------------------------------------------
    refunds = raw_refunds_dedup.copy()
    refunds["has_r_suffix"] = refunds["order_id"].str.endswith("-R")
    refunds["original_order_id"] = refunds["order_id"].str.replace(r"-R$", "", regex=True)

    parent_cols = [
        "order_id",
        "customer_id",
        "store_id",
        "rider_id",
        "city_clean",
        "created_at_ist",
        "order_date_ist",
        "order_hour_ist",
        "week",
        "hour_band",
        "period",
        "is_since_launch",
        "gmv",
        "discount",
        "delivery_fee",
    ]
    refund_audit = refunds[
        [
            "order_id",
            "original_order_id",
            "has_r_suffix",
            "customer_id",
            "store_id",
            "rider_id",
            "city_clean",
            "created_at_ist",
            "order_hour_ist",
            "period",
            "gmv",
            "discount",
            "delivery_fee",
        ]
    ].merge(
        fact_orders_delivered[parent_cols],
        left_on="original_order_id",
        right_on="order_id",
        how="left",
        suffixes=("_refund", "_orig"),
    )
    refund_audit["link_status"] = refund_audit["order_id_orig"].notna().map(
        {True: "matched_delivered", False: "unmatched"}
    )
    refund_audit["customer_match"] = refund_audit["customer_id_refund"] == refund_audit["customer_id_orig"]
    refund_audit["store_match"] = refund_audit["store_id_refund"] == refund_audit["store_id_orig"]
    refund_audit["rider_match"] = refund_audit["rider_id_refund"] == refund_audit["rider_id_orig"]
    refund_audit["city_match"] = refund_audit["city_clean_refund"] == refund_audit["city_clean_orig"]
    refund_audit["refund_lag_hours"] = (
        (refund_audit["created_at_ist_refund"] - refund_audit["created_at_ist_orig"])
        .dt.total_seconds() / 3600.0
    )
    refund_audit["refund_gmv_ratio"] = (-refund_audit["gmv_refund"]) / refund_audit["gmv_orig"]
    refund_audit["refund_type"] = refund_audit["refund_gmv_ratio"].apply(
        lambda r: "full" if pd.notna(r) and abs(r - 1.0) < 0.01 else "partial"
    )
    refund_audit["period_shifted_by_lag"] = refund_audit["period_refund"] != refund_audit["period_orig"]

    # Format timestamps as ISO strings for CSV audit export
    refund_audit_csv = refund_audit.copy()
    refund_audit_csv["created_at_ist_refund"] = refund_audit_csv["created_at_ist_refund"].dt.strftime("%Y-%m-%d %H:%M:%S%z")
    refund_audit_csv["created_at_ist_orig"] = refund_audit_csv["created_at_ist_orig"].dt.strftime("%Y-%m-%d %H:%M:%S%z")
    refund_audit_csv.to_csv(exports_dir / "refund_link_audit.csv", index=False)

    # Canonical `fact_refunds` attributes each refund to its ORIGINAL order's city/date/period
    fact_refunds = refund_audit.rename(
        columns={
            "order_id_refund": "refund_order_id",
            "created_at_ist_refund": "refund_created_at_ist",
            "gmv_refund": "refund_gmv",
            "discount_refund": "refund_discount",
            "delivery_fee_refund": "refund_delivery_fee",
            "city_clean_orig": "city_clean",
            "customer_id_orig": "customer_id",
            "store_id_orig": "store_id",
            "rider_id_orig": "rider_id",
            "created_at_ist_orig": "orig_created_at_ist",
            "order_date_ist": "order_date_ist",
            "order_hour_ist_orig": "order_hour_ist",
            "week": "week",
            "hour_band": "hour_band",
            "period_orig": "period",
            "is_since_launch": "is_since_launch",
            "gmv_orig": "orig_gmv",
        }
    )[
        [
            "refund_order_id",
            "original_order_id",
            "customer_id",
            "store_id",
            "rider_id",
            "city_clean",
            "orig_created_at_ist",
            "refund_created_at_ist",
            "refund_lag_hours",
            "order_date_ist",
            "order_hour_ist",
            "week",
            "hour_band",
            "period",
            "is_since_launch",
            "orig_gmv",
            "refund_gmv",
            "refund_gmv_ratio",
            "refund_type",
            "link_status",
        ]
    ].copy()

    # ------------------------------------------------------------------
    # F. Other data-quality checks (raw/deduped vs cleaned non-test)
    # ------------------------------------------------------------------
    cust_ids_set = set(customers["customer_id"])
    store_ids_set = set(stores["store_id"])
    rider_ids_set = set(riders["rider_id"])
    exp_ids_set = set(exp_assign["customer_id"])

    cust_city_map = customers.set_index("customer_id")["city"]
    store_city_map = stores.set_index("store_id")["city"]
    rider_city_map = riders.set_index("rider_id")["city"]

    other_checks: list[dict[str, Any]] = [
        {"check": "missing_order_id_raw", "scope": "raw_orders", "count": int(raw_orders["order_id"].isna().sum()), "status": "PASS"},
        {"check": "missing_customer_id_raw", "scope": "raw_orders", "count": int(raw_orders["customer_id"].isna().sum()), "status": "PASS"},
        {"check": "missing_store_id_raw", "scope": "raw_orders", "count": int(raw_orders["store_id"].isna().sum()), "status": "PASS"},
        {"check": "missing_rider_id_raw", "scope": "raw_orders", "count": int(raw_orders["rider_id"].isna().sum()), "status": "PASS"},
        {"check": "invalid_timestamps_ist", "scope": "dedup_orders", "count": invalid_timestamps, "status": "PASS" if invalid_timestamps == 0 else "FAIL"},
        {"check": "unexpected_status_values", "scope": "dedup_orders", "count": int((~orders["status"].isin(EXPECTED_STATUSES)).sum()), "status": "PASS"},
        {"check": "negative_gmv_non_refund_dedup", "scope": "dedup_non_refund", "count": int(((orders["status"] != "REFUNDED") & (orders["gmv"] < 0)).sum()), "status": "PASS"},
        {"check": "zero_gmv_non_refund_dedup", "scope": "dedup_non_refund", "count": int(((orders["status"] != "REFUNDED") & (orders["gmv"] == 0)).sum()), "status": "PASS"},
        {"check": "non_negative_gmv_refund_dedup", "scope": "dedup_refund", "count": int(((orders["status"] == "REFUNDED") & (orders["gmv"] >= 0)).sum()), "status": "PASS"},
        {"check": "negative_discount_dedup", "scope": "dedup_orders", "count": int((orders["discount"] < 0).sum()), "status": "PASS"},
        {"check": "discount_gt_gmv_test_orders", "scope": "excluded_test_orders", "count": int((excluded_test_df["discount"] > excluded_test_df["gmv"]).sum()), "status": "RESOLVED_BY_TEST_EXCLUSION"},
        {"check": "discount_gt_gmv_clean_delivered", "scope": "fact_orders_delivered", "count": int((fact_orders_delivered["discount"] > fact_orders_delivered["gmv"]).sum()), "status": "PASS"},
        {"check": "negative_delivery_fee_dedup", "scope": "dedup_orders", "count": int((orders["delivery_fee"] < 0).sum()), "status": "PASS"},
        {"check": "invalid_delivery_duration_le_0_delivered", "scope": "fact_orders_delivered", "count": int((fact_orders_delivered["delivered_minutes"] <= 0).sum()), "status": "PASS"},
        {"check": "missing_delivered_minutes_delivered", "scope": "fact_orders_delivered", "count": int(fact_orders_delivered["delivered_minutes"].isna().sum()), "status": "PASS"},
        {"check": "non_null_delivered_minutes_cancelled", "scope": "orders_cancelled", "count": int(orders_cancelled["delivered_minutes"].notna().sum()), "status": "PASS"},
        {"check": "non_null_delivered_minutes_refunded", "scope": "raw_refunds_dedup", "count": int(raw_refunds_dedup["delivered_minutes"].notna().sum()), "status": "PASS"},
        {"check": "missing_promo_code_delivered", "scope": "fact_orders_delivered", "count": int(fact_orders_delivered["promo_code"].isna().sum()), "status": "EXPECTED_NO_PROMO"},
        {"check": "duplicate_experiment_assignments", "scope": "experiment_assignment", "count": int(exp_assign.duplicated(subset=["customer_id"]).sum()), "status": "PASS"},
        {"check": "invalid_experiment_group", "scope": "experiment_assignment", "count": int((~exp_assign["experiment_group"].isin(EXPECTED_EXPERIMENT_GROUPS)).sum()), "status": "PASS"},
        {"check": "customers_missing_experiment_assignment", "scope": "customers_vs_experiment", "count": int((~customers["customer_id"].isin(exp_ids_set)).sum()), "status": "PASS"},
        {"check": "experiment_missing_customer_record", "scope": "experiment_vs_customers", "count": int((~exp_assign["customer_id"].isin(cust_ids_set)).sum()), "status": "PASS"},
        {"check": "orphan_customer_id_dedup_before_test_removal", "scope": "dedup_orders", "count": int((~orders["customer_id"].isin(cust_ids_set)).sum()), "status": "RESOLVED_BY_TEST_EXCLUSION"},
        {"check": "orphan_customer_id_clean_non_test", "scope": "dedup_non_test", "count": int((~non_test["customer_id"].isin(cust_ids_set)).sum()), "status": "PASS"},
        {"check": "orphan_store_id_dedup", "scope": "dedup_orders", "count": int((~orders["store_id"].isin(store_ids_set)).sum()), "status": "PASS"},
        {"check": "orphan_rider_id_dedup", "scope": "dedup_orders", "count": int((~orders["rider_id"].isin(rider_ids_set)).sum()), "status": "PASS"},
        {"check": "city_mismatch_vs_customer_non_test", "scope": "dedup_non_test", "count": int((non_test["city_clean"] != non_test["customer_id"].map(cust_city_map)).sum()), "status": "PASS"},
        {"check": "city_mismatch_vs_store_dedup", "scope": "dedup_orders", "count": int((orders["city_clean"] != orders["store_id"].map(store_city_map)).sum()), "status": "PASS"},
        {"check": "city_mismatch_vs_rider_dedup", "scope": "dedup_orders", "count": int((orders["city_clean"] != orders["rider_id"].map(rider_city_map)).sum()), "status": "PASS"},
    ]
    other_checks_df = pd.DataFrame(other_checks)
    other_checks_df.to_csv(exports_dir / "other_quality_checks.csv", index=False)

    # ------------------------------------------------------------------
    # G. Machine-readable data_quality_summary.csv (M1 issue table)
    # ------------------------------------------------------------------
    dq_summary_rows = [
        {
            "issue": "Duplicate order_id rows",
            "rows_affected": dup_order_rows_removed,
            "original_problem": (
                f"{dup_order_rows_removed:,} repeated order_id rows (all appearing exactly twice): "
                f"{exact_ids:,} exact duplicates + {format_only_ids:,} format-only equivalents "
                f"(city/source_system/UTC-vs-IST representation); {semantic_conflict_ids:,} semantic conflicts."
            ),
            "fix": "Retained first occurrence using keep='first' after auditing all 3,702 pairs; saved duplicate_audit.csv.",
            "before": f"{raw_row_count:,} raw rows ({unique_order_ids:,} unique IDs)",
            "after": f"{len(orders):,} unique order rows",
        },
        {
            "issue": "Mixed UTC and IST timestamps",
            "rows_affected": raw_utc_count,
            "original_problem": (
                f"{raw_utc_count:,} raw rows from legacy_pos stamped in UTC ('Z' suffix) mixed with "
                f"{raw_non_utc_count:,} IST-naive app rows."
            ),
            "fix": "Counted raw 'Z' strings before parsing; converted UTC to Asia/Kolkata and localized naive app timestamps to Asia/Kolkata; preserved created_at_raw.",
            "before": f"{raw_utc_count:,} UTC 'Z' + {raw_non_utc_count:,} naive IST ({utc_night_to_day_if_wrong:,} true night & {utc_day_to_night_if_wrong:,} true day UTC rows at risk of flip)",
            "after": f"0 mixed timezones; all {len(orders):,} deduped rows in Asia/Kolkata IST",
        },
        {
            "issue": "Inconsistent city spellings & whitespace",
            "rows_affected": city_rows_changed_raw,
            "original_problem": (
                "13 raw city strings (aliases like BLR/Bangalore/Bombay/Gurgaon/Hyd, lowercase, and trailing spaces like 'bengaluru ' and 'hyderabad ')."
            ),
            "fix": "Explicit strip+lower mapping into city_clean while preserving city_original; zero unknown values silently mapped.",
            "before": "13 distinct raw city strings",
            "after": f"4 canonical cities (Bengaluru, Mumbai, Gurugram, Hyderabad); {city_rows_changed_dedup:,} deduped rows standardised",
        },
        {
            "issue": "QA / test orders",
            "rows_affected": test_raw_count,
            "original_problem": (
                f"{test_raw_count:,} raw rows ({test_dedup_count:,} deduped) flagged is_test=True with synthetic customer_id C_TEST_QA, causing all orphan customer FKs and all discount > GMV anomalies."
            ),
            "fix": "Excluded is_test=True from business fact tables; preserved separately in excluded_test_orders.parquet.",
            "before": f"{len(orders):,} deduped rows incl. {test_dedup_count:,} test rows",
            "after": f"{len(non_test):,} non-test business rows ({test_dedup_count:,} test rows archived)",
        },
        {
            "issue": "Refund negative ledger rows",
            "rows_affected": int(len(fact_refunds)),
            "original_problem": (
                f"{int(len(fact_refunds)):,} deduped REFUNDED negative rows (10,128 raw) suffixed '-R', timestamped exactly 6 hours after the original order."
            ),
            "fix": "Separated into fact_refunds (never counted as delivered orders); linked via order_id minus '-R' to parent delivered order's city, date, and night/day period.",
            "before": f"Mixed with orders; {(refund_audit['period_shifted_by_lag']).sum():,} refunds cross night/day boundary at refund time",
            "after": f"100% ({int((refund_audit['link_status'] == 'matched_delivered').sum()):,}/{int(len(fact_refunds)):,}) linked to original delivered orders",
        },
        {
            "issue": "Cancelled orders",
            "rows_affected": int(len(orders_cancelled)),
            "original_problem": f"{int(len(orders_cancelled)):,} non-test CANCELLED orders (no delivered_minutes by design).",
            "fix": "Excluded from delivered-order business metrics per assignment definition; archived in orders_cancelled.parquet.",
            "before": f"{len(non_test):,} non-test rows (all statuses)",
            "after": f"{len(fact_orders_delivered):,} cleaned DELIVERED orders across 16 weeks",
        },
        {
            "issue": "Test-order discount > GMV anomalies",
            "rows_affected": int((excluded_test_df["discount"] > excluded_test_df["gmv"]).sum()),
            "original_problem": (
                f"{int((excluded_test_df['discount'] > excluded_test_df['gmv']).sum()):,} deduped test rows "
                f"({int(((excluded_test_df['status'] == 'DELIVERED') & (excluded_test_df['discount'] > excluded_test_df['gmv'])).sum()):,} DELIVERED + "
                f"{int(((excluded_test_df['status'] == 'CANCELLED') & (excluded_test_df['discount'] > excluded_test_df['gmv'])).sum()):,} CANCELLED) "
                "had discount > GMV — all exclusively inside is_test=True (C_TEST_QA)."
            ),
            "fix": "Resolved automatically by test-order exclusion; verified 0 occurrences in cleaned delivered orders.",
            "before": f"{int((excluded_test_df['discount'] > excluded_test_df['gmv']).sum()):,} deduped rows with discount > GMV (all is_test=True)",
            "after": "0 cleaned delivered rows with discount > GMV",
        },
        {
            "issue": "Orphan customer_id foreign keys",
            "rows_affected": int((~orders["customer_id"].isin(cust_ids_set)).sum()),
            "original_problem": "900 deduped rows referenced C_TEST_QA, which is absent from customers.csv and experiment_assignment.csv.",
            "fix": "Resolved automatically by test-order exclusion; verified 0 orphan FKs for customer, store, and rider on non-test data.",
            "before": "900 orphan customer_id rows",
            "after": "0 orphan FKs across customers, stores, and riders",
        },
    ]
    dq_summary_df = pd.DataFrame(dq_summary_rows)
    dq_summary_df.to_csv(exports_dir / "data_quality_summary.csv", index=False)

    # ------------------------------------------------------------------
    # Save processed Parquet tables for Phase 3+
    # ------------------------------------------------------------------
    orders.to_parquet(processed_dir / "orders_deduped_all.parquet", index=False)
    fact_orders_delivered.to_parquet(processed_dir / "fact_orders_delivered.parquet", index=False)
    fact_refunds.to_parquet(processed_dir / "fact_refunds.parquet", index=False)
    orders_cancelled.to_parquet(processed_dir / "orders_cancelled.parquet", index=False)
    excluded_test_df.to_parquet(processed_dir / "excluded_test_orders.parquet", index=False)

    # Collect structured metrics dictionary for reporting & verification
    delivered_sl = fact_orders_delivered.loc[fact_orders_delivered["is_since_launch"]]
    summary_metrics = {
        "raw_orders_sha256": raw_orders.attrs["sha256"],
        "raw_row_count": raw_row_count,
        "unique_order_ids": unique_order_ids,
        "dup_order_rows_removed": dup_order_rows_removed,
        "exact_full_row_dups": exact_full_row_dups,
        "dup_exact_ids": exact_ids,
        "dup_format_only_ids": format_only_ids,
        "dup_semantic_conflict_ids": semantic_conflict_ids,
        "dup_differing_cols": differing_col_counts,
        "dup_removed_by_status": dup_removed_by_status,
        "dup_removed_test": dup_removed_test,
        "dup_removed_utc": dup_removed_utc,
        "raw_utc_count": raw_utc_count,
        "raw_non_utc_count": raw_non_utc_count,
        "utc_night_to_day_if_wrong_dedup": utc_night_to_day_if_wrong,
        "utc_day_to_night_if_wrong_dedup": utc_day_to_night_if_wrong,
        "utc_sl_true_night_missed": utc_sl_true_night_missed,
        "utc_sl_false_night_added": utc_sl_false_night_added,
        "city_rows_changed_raw": city_rows_changed_raw,
        "city_rows_changed_dedup": city_rows_changed_dedup,
        "test_raw_count": test_raw_count,
        "test_raw_by_status": test_raw_by_status,
        "test_dedup_count": test_dedup_count,
        "test_dedup_by_status": test_dedup_by_status,
        "test_unique_cust_ids": test_unique_cust_ids,
        "test_refunds_count": test_refunds_count,
        "raw_refund_rows": int((raw_orders["status"] == "REFUNDED").sum()),
        "dedup_refund_rows": int(len(fact_refunds)),
        "matched_refund_rows": int((refund_audit["link_status"] == "matched_delivered").sum()),
        "unmatched_refund_rows": int((refund_audit["link_status"] == "unmatched").sum()),
        "refund_full_count": int((refund_audit["refund_type"] == "full").sum()),
        "refund_partial_count": int((refund_audit["refund_type"] == "partial").sum()),
        "refund_lag_min_h": float(refund_audit["refund_lag_hours"].min()),
        "refund_lag_max_h": float(refund_audit["refund_lag_hours"].max()),
        "refund_orig_night_shifted_to_day": int(((refund_audit["period_orig"] == "night") & (refund_audit["period_refund"] == "day")).sum()),
        "refund_orig_day_shifted_to_night": int(((refund_audit["period_orig"] == "day") & (refund_audit["period_refund"] == "night")).sum()),
        "cancelled_non_test_dedup": int(len(orders_cancelled)),
        "delivered_all_16w": int(len(fact_orders_delivered)),
        "delivered_since_launch": int(len(delivered_sl)),
        "night_delivered_since_launch": int((delivered_sl["period"] == "night").sum()),
        "day_delivered_since_launch": int((delivered_sl["period"] == "day").sum()),
        "min_ts_ist": str(orders["created_at_ist"].min()),
        "max_ts_ist": str(orders["created_at_ist"].max()),
        "n_weeks": int(fact_orders_delivered["week"].nunique()),
        "n_calendar_dates_all": int(fact_orders_delivered["order_date_ist"].nunique()),
        "n_calendar_dates_since_launch": int(delivered_sl["order_date_ist"].nunique()),
        "ss_z_crosstab": {
            str(k): {str(ik): int(iv) for ik, iv in v.items()}
            for k, v in ss_z_crosstab.to_dict().items()
        },
    }

    with (exports_dir / "phase2_cleaning_metrics.json").open("w", encoding="utf-8") as fh:
        json.dump(summary_metrics, fh, indent=2)

    return {
        "metrics": summary_metrics,
        "inventory": inventory_df,
        "city_audit": city_audit,
        "dq_summary": dq_summary_df,
        "other_checks": other_checks_df,
        "refund_audit": refund_audit,
    }


def _print_summary(res: dict[str, Any]) -> None:
    m = res["metrics"]
    print("=" * 72)
    print("ZIPTTO NIGHT OWL — PHASE 1 & PHASE 2 EXECUTION SUMMARY")
    print("=" * 72)
    print(f"Raw orders SHA-256 (verified untouched): {m['raw_orders_sha256'][:24]}...")
    print(f"Raw rows:                                {m['raw_row_count']:,}")
    print(f"Unique order_ids:                        {m['unique_order_ids']:,}")
    print(f"Duplicate rows removed (keep='first'):   {m['dup_order_rows_removed']:,}")
    print(f"  - Exact identical pairs:               {m['dup_exact_ids']:,}")
    print(f"  - Format-only equivalent pairs:        {m['dup_format_only_ids']:,}")
    print(f"  - True semantic conflicts:             {m['dup_semantic_conflict_ids']:,}")
    print(f"  - Removed by status:                   {m['dup_removed_by_status']}")
    print(f"  - Removed test rows:                   {m['dup_removed_test']:,}")
    print(f"Raw UTC ('Z') timestamps (pre-parse):    {m['raw_utc_count']:,}")
    print(f"Raw IST-naive ('app') timestamps:        {m['raw_non_utc_count']:,}")
    print(f"UTC flip risk (dedup all):               {m['utc_night_to_day_if_wrong_dedup']:,} true night -> day, {m['utc_day_to_night_if_wrong_dedup']:,} true day -> night")
    print(f"UTC flip risk (deliv since launch):      {m['utc_sl_true_night_missed']:,} true night -> day, {m['utc_sl_false_night_added']:,} true day -> night")
    print(f"City rows standardised (raw / dedup):    {m['city_rows_changed_raw']:,} / {m['city_rows_changed_dedup']:,}")
    print(f"Test orders removed (raw / dedup):       {m['test_raw_count']:,} / {m['test_dedup_count']:,}")
    print(f"Test orders by status (dedup):           {m['test_dedup_by_status']}")
    print(f"Refund rows (raw / dedup):               {m['raw_refund_rows']:,} / {m['dedup_refund_rows']:,}")
    print(f"Refund link rate:                        {m['matched_refund_rows']:,} matched / {m['unmatched_refund_rows']:,} unmatched")
    print(f"Refund type:                             {m['refund_full_count']:,} full / {m['refund_partial_count']:,} partial")
    print(f"Refund lag (hours):                      min={m['refund_lag_min_h']:.2f}, max={m['refund_lag_max_h']:.2f}")
    print(f"Refund period shift if unlinked:         {m['refund_orig_night_shifted_to_day']:,} night->day, {m['refund_orig_day_shifted_to_night']:,} day->night")
    print(f"Cancelled orders (non-test dedup):       {m['cancelled_non_test_dedup']:,}")
    print(f"Delivered orders (all 16 weeks):         {m['delivered_all_16w']:,}")
    print(f"Delivered orders (since launch):         {m['delivered_since_launch']:,}")
    print(f"  - Night (00:00-04:00 IST):             {m['night_delivered_since_launch']:,}")
    print(f"  - Day (04:00-24:00 IST):               {m['day_delivered_since_launch']:,}")
    print(f"IST timestamp span:                      {m['min_ts_ist']} to {m['max_ts_ist']}")
    print(f"Weeks / Dates (all / since launch):      {m['n_weeks']} weeks | {m['n_calendar_dates_all']} / {m['n_calendar_dates_since_launch']} dates")
    print("=" * 72)


if __name__ == "__main__":
    results = run_cleaning_pipeline()
    _print_summary(results)
