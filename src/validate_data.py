"""End-to-end M1–M7 data & model validation harness.

Verifies raw immutability, cleaning invariants, DuckDB/Pandas parity,
cross-grain unit-economics reconciliation, experiment denominators/SRM,
and required deliverable presence without mutating any file.

Run from project root:
    python -m src.validate_data
"""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from src.load_data import PROJECT_ROOT, compute_sha256, load_raw_orders, resolve_raw_dir

EXPECTED_RAW_SHA256 = "edc4f4fe34450a0651fdc2e34a60a2aca5d440c7de36e5461391f58b191b643a"


def run_validation(project_root: Path | None = None) -> list[tuple[str, bool, str]]:
    """Run all automated validation checks and return (name, passed, detail)."""
    root = project_root or PROJECT_ROOT
    raw_dir = resolve_raw_dir(root)
    processed = root / "data" / "processed"
    exports = root / "exports"
    reports = root / "reports"
    sql_dir = root / "sql"

    checks: list[tuple[str, bool, str]] = []

    def rec(name: str, ok: bool, detail: str) -> None:
        checks.append((name, bool(ok), detail))

    # 1. Raw file immutability
    raw_sha = compute_sha256(raw_dir / "orders.csv")
    rec("RAW_SHA256_UNCHANGED", raw_sha == EXPECTED_RAW_SHA256, raw_sha[:24] + "...")

    raw_orders = load_raw_orders(raw_dir)
    raw_rows = len(raw_orders)
    uniq_ids = int(raw_orders["order_id"].nunique())
    dups = int(raw_orders.duplicated(subset=["order_id"], keep="first").sum())
    utc_cnt = int(raw_orders["created_at"].fillna("").str.endswith("Z").sum())

    rec("RAW_ROW_COUNT", raw_rows == 340_249, f"{raw_rows:,}")
    rec("RAW_UNIQUE_ORDER_IDS", uniq_ids == 336_547, f"{uniq_ids:,}")
    rec("RAW_DUPLICATES_Q10", dups == 3_702, f"{dups:,}")
    rec("RAW_UTC_COUNT_Q11", utc_cnt == 102_224, f"{utc_cnt:,}")

    # 2. M1 cleaned fact invariants
    fo = pd.read_parquet(processed / "fact_orders.parquet")
    fr = pd.read_parquet(processed / "fact_refunds.parquet")
    ue = pd.read_parquet(processed / "fact_unit_economics.parquet")
    cal = pd.read_parquet(processed / "store_nights_calendar.parquet")
    dim_exp = pd.read_parquet(processed / "dim_experiment.parquet")

    rec("FACT_ORDERS_UNIQUE_PK", fo["order_id"].is_unique, f"{len(fo):,} rows")
    rec("FACT_ORDERS_NO_TEST", not fo["is_test"].any(), "0 test rows")
    rec("FACT_ORDERS_ONLY_DELIVERED", set(fo["status"].unique()) == {"DELIVERED"}, str(fo["status"].unique().tolist()))
    rec("FACT_ORDERS_IST_TZ", str(fo["created_at_ist"].dt.tz) == "Asia/Kolkata", str(fo["created_at_ist"].dt.tz))
    rec("FACT_ORDERS_4_CITIES", set(fo["city_clean"].unique()) == {"Bengaluru", "Gurugram", "Hyderabad", "Mumbai"}, str(sorted(fo["city_clean"].unique())))
    rec("FACT_ORDERS_DISC_LE_GMV", int((fo["discount"] > fo["gmv"]).sum()) == 0, "0 discount > gmv")
    rec("FACT_ORDERS_ALL_16W", len(fo) == 316_981, f"{len(fo):,}")
    rec("FACT_ORDERS_SINCE_LAUNCH", int(fo["is_since_launch"].sum()) == 173_726, f"{int(fo['is_since_launch'].sum()):,}")
    rec("FACT_REFUNDS_100PCT_MATCHED", bool((fr["link_status"] == "matched_delivered").all()), f"{len(fr):,}/{len(fr):,}")
    rec("FACT_REFUNDS_ALL_NEGATIVE", bool((fr["refund_gmv"] < 0).all()), f"max={fr['refund_gmv'].max():.2f}")

    # 3. M2 unit economics & calendar store-night reconciliation
    expected_cal_cost = 16 * 56 * 2300.0
    actual_cal_cost = float(cal["night_store_cost_inr"].sum())
    alloc_cost = float(ue["allocated_night_store_cost_inr"].sum())
    rec("STORE_NIGHTS_CALENDAR_896", len(cal) == 896 and abs(actual_cal_cost - expected_cal_cost) < 1e-6, f"{len(cal)} nights, ₹{actual_cal_cost:,.2f}")
    rec("STORE_COST_EXACT_ALLOC", abs(actual_cal_cost - alloc_cost) < 0.01, f"diff=₹{actual_cal_cost - alloc_cost:.6f}")
    rec("DAY_ZERO_NIGHT_STORE_COST", float(ue.loc[ue["period"] == "day", "allocated_night_store_cost_inr"].sum()) == 0.0, "₹0.00")

    # 4. M3 SQL vs Pandas cross-check
    xc = pd.read_csv(exports / "sql_pandas_crosscheck.csv")
    sql_files = list(sql_dir.glob("q*.sql"))
    rec("SQL_FILES_COUNT_12", len(sql_files) == 12, f"{len(sql_files)} SQL files")
    rec("SQL_PANDAS_ALL_MATCH", bool((xc["status"] == "MATCH").all()), f"{(xc['status'] == 'MATCH').sum()}/{len(xc)} MATCH")

    # 5. M4 Experiment integrity
    rec("EXP_42K_UNIQUE_USERS", len(dim_exp) == 42_000 and dim_exp["customer_id"].is_unique, f"{len(dim_exp):,} users")
    nov = json.loads((exports / "experiment_novelty_tests.json").read_text(encoding="utf-8"))
    rec("EXP_SRM_PASS", bool(nov["integrity"]["srm_pass"]), f"p={nov['integrity']['srm_p_value']}")

    # 6. M1–M7 deliverable files exist
    required_deliverables = [
        exports / "data_inventory.csv",
        exports / "data_quality_summary.csv",
        exports / "duplicate_audit.csv",
        exports / "city_standardisation_audit.csv",
        exports / "refund_link_audit.csv",
        exports / "final_12_answers.csv",
        exports / "hourly_unit_economics.csv",
        exports / "hour_band_unit_economics.csv",
        exports / "city_unit_economics.csv",
        exports / "financial_reconciliation.csv",
        exports / "experiment_summary.csv",
        exports / "experiment_weekly_effects.csv",
        exports / "experiment_balance.csv",
        exports / "night_demand_forecast.csv",
        reports / "data_quality_report.md",
        reports / "12_business_questions.md",
        reports / "unit_economics_report.md",
        reports / "experiment_analysis.md",
        reports / "CFO_memo.md",
        reports / "CFO_memo.pdf",
        reports / "AI_judgment.md",
        reports / "bonus_analyses.md",
    ]
    missing = [str(p.relative_to(root)) for p in required_deliverables if not p.exists()]
    rec("REQUIRED_DELIVERABLES_PRESENT", len(missing) == 0, f"{len(required_deliverables) - len(missing)}/{len(required_deliverables)} present" if not missing else f"MISSING: {missing}")

    return checks


if __name__ == "__main__":
    results = run_validation()
    print("=" * 78)
    print("ZIPTTO NIGHT OWL — END-TO-END SUBMISSION VALIDATION AUDIT")
    print("=" * 78)
    failed = 0
    for name, ok, detail in results:
        tag = "PASS" if ok else "FAIL"
        if not ok:
            failed += 1
        print(f"  [{tag}] {name:34s} | {detail}")
    print("=" * 78)
    print(f"RESULT: {len(results) - failed} / {len(results)} CHECKS PASSED")
    if failed:
        raise SystemExit(1)
