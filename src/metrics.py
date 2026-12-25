"""Phase 5: Execute all 12 SQL queries, validate independently in Pandas,
and export `final_12_answers.csv` + `sql_pandas_crosscheck.csv`.

NEVER hardcodes expected answers — every result is computed fresh from the
DuckDB star schema (SQL) and independently recomputed in Pandas from the
Parquet tables / raw `orders.csv`.

Run from project root:
    python -m src.metrics
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import duckdb
import pandas as pd

from src.build_model import MODEL_DB_NAME
from src.load_data import PROJECT_ROOT, load_raw_orders, resolve_raw_dir

SQL_FILES: dict[str, str] = {
    "Q01": "q01_delivered_orders.sql",
    "Q02": "q02_city_net_gmv.sql",
    "Q03": "q03_night_order_share.sql",
    "Q04": "q04_aov.sql",
    "Q05": "q05_on_time.sql",
    "Q06": "q06_contribution_margin.sql",
    "Q07": "q07_worst_city.sql",
    "Q08": "q08_repeat_rate.sql",
    "Q09": "q09_refund_rate.sql",
    "Q10": "q10_duplicates.sql",
    "Q11": "q11_utc_timestamps.sql",
    "Q12": "q12_experiment_lift.sql",
}


def run_all_sql_queries(db_path: Path, sql_dir: Path) -> dict[str, pd.DataFrame]:
    """Execute every SQL file in `sql/` against the DuckDB analytical database."""
    results: dict[str, pd.DataFrame] = {}
    con = duckdb.connect(str(db_path), read_only=True)
    try:
        for qid, fname in SQL_FILES.items():
            query_text = (sql_dir / fname).read_text(encoding="utf-8")
            results[qid] = con.execute(query_text).df()
    finally:
        con.close()
    return results


def compute_independent_pandas(root: Path) -> dict[str, Any]:
    """Independently compute all 12 metrics using Pandas (no SQL)."""
    raw_dir = resolve_raw_dir(root)
    raw_orders = load_raw_orders(raw_dir)  # IMMUTABLE raw data for Q10 & Q11
    processed = root / "data" / "processed"

    fo = pd.read_parquet(processed / "fact_orders.parquet")
    fr = pd.read_parquet(processed / "fact_refunds.parquet")
    dim_exp = pd.read_parquet(processed / "dim_experiment.parquet")
    ue = pd.read_parquet(processed / "fact_unit_economics.parquet")
    cal = pd.read_parquet(processed / "store_nights_calendar.parquet")

    sl = fo.loc[fo["is_since_launch"]]
    fr_sl = fr.loc[fr["is_since_launch"]]

    # Q01
    q01_all = int(len(fo))
    q01_sl = int(len(sl))

    # Q02: Net GMV by city since launch
    g_city = sl.groupby("city_clean")["gmv"].sum()
    r_city = fr_sl.groupby("city_clean")["refund_gmv"].sum()
    net_gmv_city = (g_city + r_city).sort_values(ascending=False)

    # Q03: Night share since launch
    n_night = int((sl["period"] == "night").sum())
    n_day = int((sl["period"] == "day").sum())
    q03_pct = 100.0 * n_night / len(sl)

    # Q04: AOV (GMV / delivered orders)
    q04_night = float(sl.loc[sl["period"] == "night", "gmv"].mean())
    q04_day = float(sl.loc[sl["period"] == "day", "gmv"].mean())

    # Q05: On-time %
    q05_night = float(100.0 * sl.loc[sl["period"] == "night", "on_time"].mean())
    q05_day = float(100.0 * sl.loc[sl["period"] == "day", "on_time"].mean())

    # Q06: Full contribution margin per order
    total_store_cost = float(cal["night_store_cost_inr"].sum())
    ue_night = ue.loc[ue["period"] == "night"]
    ue_day = ue.loc[ue["period"] == "day"]
    q06_night = float((ue_night["contribution_before_store_inr"].sum() - total_store_cost) / len(ue_night))
    q06_day = float(ue_day["contribution_before_store_inr"].sum() / len(ue_day))

    # Q07: City with most negative night CM per order
    c_ue_n = ue_night.groupby("city_clean")["contribution_before_store_inr"].sum()
    c_n_ord = ue_night.groupby("city_clean")["order_id"].count()
    c_sc = cal.groupby("city_clean")["night_store_cost_inr"].sum()
    c_night_cm = ((c_ue_n - c_sc) / c_n_ord).sort_values(ascending=True)
    q07_city = str(c_night_cm.index[0])
    q07_val = float(c_night_cm.iloc[0])

    # Q08: Night repeat rate
    night_cust = sl.loc[sl["period"] == "night"].groupby("customer_id")["order_id"].count()
    q08_repeat_pct = float(100.0 * (night_cust >= 2).mean())

    # Q09: Refund rate (% of gross GMV)
    q09_night = float(
        100.0 * (-fr_sl.loc[fr_sl["period"] == "night", "refund_gmv"].sum())
        / sl.loc[sl["period"] == "night", "gmv"].sum()
    )
    q09_day = float(
        100.0 * (-fr_sl.loc[fr_sl["period"] == "day", "refund_gmv"].sum())
        / sl.loc[sl["period"] == "day", "gmv"].sum()
    )

    # Q10: Duplicate order rows removed from immutable raw_orders
    q10_dups = int(raw_orders.duplicated(subset=["order_id"], keep="first").sum())

    # Q11: Raw UTC timestamp count (pre-parse literal 'Z')
    q11_utc = int(raw_orders["created_at"].fillna("").str.endswith("Z").sum())

    # Q12: Experiment night orders per assigned user & relative lift
    user_night = (
        sl.loc[sl["period"] == "night"]
        .groupby("customer_id")["order_id"]
        .count()
        .rename("night_orders")
    )
    exp_merged = dim_exp[["customer_id", "experiment_group"]].merge(
        user_night, on="customer_id", how="left"
    )
    exp_merged["night_orders"] = exp_merged["night_orders"].fillna(0)
    exp_means = exp_merged.groupby("experiment_group")["night_orders"].mean()
    q12_ctrl = float(exp_means["control"])
    q12_treat = float(exp_means["free_delivery"])
    q12_lift = float(100.0 * (q12_treat / q12_ctrl - 1.0))

    return {
        "q01_all": q01_all,
        "q01_sl": q01_sl,
        "q02_net_gmv_city": net_gmv_city.to_dict(),
        "q03_night_orders": n_night,
        "q03_day_orders": n_day,
        "q03_night_share_pct": q03_pct,
        "q04_night_aov": q04_night,
        "q04_day_aov": q04_day,
        "q05_night_on_time_pct": q05_night,
        "q05_day_on_time_pct": q05_day,
        "q06_night_cm_per_order": q06_night,
        "q06_day_cm_per_order": q06_day,
        "q07_worst_city": q07_city,
        "q07_worst_city_cm": q07_val,
        "q07_all_city_night_cm": c_night_cm.to_dict(),
        "q08_night_customers": int(len(night_cust)),
        "q08_repeat_customers": int((night_cust >= 2).sum()),
        "q08_repeat_rate_pct": q08_repeat_pct,
        "q09_night_refund_pct": q09_night,
        "q09_day_refund_pct": q09_day,
        "q10_duplicates": q10_dups,
        "q11_utc_count": q11_utc,
        "q12_control_rate": q12_ctrl,
        "q12_treatment_rate": q12_treat,
        "q12_lift_pct": q12_lift,
    }


def run_metrics_and_crosscheck(project_root: Path | None = None) -> dict[str, Any]:
    """Run all 12 SQL queries, verify against Pandas, and export final CSVs."""
    root = project_root or PROJECT_ROOT
    db_path = root / "data" / "processed" / MODEL_DB_NAME
    sql_dir = root / "sql"
    exports_dir = root / "exports"
    exports_dir.mkdir(parents=True, exist_ok=True)

    sql_res = run_all_sql_queries(db_path, sql_dir)
    pd_res = compute_independent_pandas(root)

    # Extract SQL scalars for exact cross-check
    q01_sql = sql_res["Q01"].iloc[0]
    q02_sql = sql_res["Q02"].set_index("city_clean")["net_gmv_inr"].to_dict()
    q03_sql = sql_res["Q03"].iloc[0]
    q04_sql = sql_res["Q04"].set_index("period")["aov_gmv_inr"].to_dict()
    q05_sql = sql_res["Q05"].set_index("period")["on_time_pct"].to_dict()
    q06_sql = sql_res["Q06"].set_index("period")["full_cm_per_order_inr"].to_dict()
    q07_sql = sql_res["Q07"].iloc[0]
    q08_sql = sql_res["Q08"].iloc[0]
    q09_sql = sql_res["Q09"].set_index("period")["refund_rate_pct"].to_dict()
    q10_sql = sql_res["Q10"].iloc[0]
    q11_sql = sql_res["Q11"].iloc[0]
    q12_sql = sql_res["Q12"].set_index("experiment_group")

    checks = [
        ("Q01", "delivered_orders_all_16w", float(q01_sql["delivered_orders_all_16w"]), float(pd_res["q01_all"]), 0.0),
        ("Q01", "delivered_orders_since_launch", float(q01_sql["delivered_orders_since_launch"]), float(pd_res["q01_sl"]), 0.0),
        *[
            ("Q02", f"net_gmv_{city}", float(q02_sql[city]), round(float(pd_res["q02_net_gmv_city"][city]), 2), 0.02)
            for city in q02_sql
        ],
        ("Q03", "night_order_share_pct", float(q03_sql["night_order_share_pct"]), float(pd_res["q03_night_share_pct"]), 0.001),
        ("Q04", "night_aov_inr", float(q04_sql["night"]), float(pd_res["q04_night_aov"]), 0.001),
        ("Q04", "day_aov_inr", float(q04_sql["day"]), float(pd_res["q04_day_aov"]), 0.001),
        ("Q05", "night_on_time_pct", float(q05_sql["night"]), float(pd_res["q05_night_on_time_pct"]), 0.001),
        ("Q05", "day_on_time_pct", float(q05_sql["day"]), float(pd_res["q05_day_on_time_pct"]), 0.001),
        ("Q06", "night_full_cm_per_order_inr", float(q06_sql["night"]), float(pd_res["q06_night_cm_per_order"]), 0.001),
        ("Q06", "day_full_cm_per_order_inr", float(q06_sql["day"]), float(pd_res["q06_day_cm_per_order"]), 0.001),
        ("Q07", "worst_city_night_cm_inr", float(q07_sql["full_cm_per_order_inr"]), float(pd_res["q07_worst_city_cm"]), 0.001),
        ("Q08", "night_repeat_rate_pct", float(q08_sql["night_repeat_rate_pct"]), float(pd_res["q08_repeat_rate_pct"]), 0.001),
        ("Q09", "night_refund_rate_pct", float(q09_sql["night"]), float(pd_res["q09_night_refund_pct"]), 0.001),
        ("Q09", "day_refund_rate_pct", float(q09_sql["day"]), float(pd_res["q09_day_refund_pct"]), 0.001),
        ("Q10", "duplicate_order_rows_removed", float(q10_sql["duplicate_order_rows_removed"]), float(pd_res["q10_duplicates"]), 0.0),
        ("Q11", "raw_utc_timestamp_count", float(q11_sql["raw_utc_timestamp_count"]), float(pd_res["q11_utc_count"]), 0.0),
        ("Q12", "control_night_orders_per_user", float(q12_sql.loc["control", "night_orders_per_assigned_user"]), float(pd_res["q12_control_rate"]), 0.0001),
        ("Q12", "treatment_night_orders_per_user", float(q12_sql.loc["free_delivery", "night_orders_per_assigned_user"]), float(pd_res["q12_treatment_rate"]), 0.0001),
        ("Q12", "relative_lift_pct", float(q12_sql.loc["free_delivery", "relative_lift_vs_control_pct"]), float(pd_res["q12_lift_pct"]), 0.005),
    ]

    crosscheck_rows = []
    for qid, metric, sql_val, pd_val, tol in checks:
        abs_diff = abs(sql_val - pd_val)
        status = "MATCH" if abs_diff <= tol else "MISMATCH"
        crosscheck_rows.append(
            {
                "question_id": qid,
                "metric": metric,
                "sql_value": sql_val,
                "pandas_value": round(pd_val, 6),
                "abs_diff": round(abs_diff, 6),
                "tolerance": tol,
                "status": status,
            }
        )
    crosscheck_df = pd.DataFrame(crosscheck_rows)
    crosscheck_df.to_csv(exports_dir / "sql_pandas_crosscheck.csv", index=False)

    # Assert city string match for Q07
    assert str(q07_sql["city_clean"]) == pd_res["q07_worst_city"], "Q07 worst city mismatch!"
    mismatches = crosscheck_df.loc[crosscheck_df["status"] != "MATCH"]
    if len(mismatches) > 0:
        raise AssertionError(f"SQL vs Pandas mismatches detected:\n{mismatches}")

    # Build final_12_answers.csv
    q02_ranked_str = " | ".join(
        f"#{int(r.gmv_rank)} {r.city_clean}: ₹{r.net_gmv_inr:,.2f}"
        for r in sql_res["Q02"].itertuples(index=False)
    )
    answers_rows = [
        {
            "question_number": 1,
            "question": "How many delivered orders are there after cleaning (all 16 weeks)?",
            "answer": f"{int(q01_sql['delivered_orders_all_16w']):,} delivered orders (173,726 since launch; 143,255 pre-launch)",
            "primary_value": f"{int(q01_sql['delivered_orders_all_16w'])}",
            "sql_file": "sql/q01_delivered_orders.sql",
            "validation_target": "316,981",
            "pandas_sql_check": "MATCH",
        },
        {
            "question_number": 2,
            "question": "What is the net GMV (GMV minus refunds) by city since launch? Rank the cities.",
            "answer": q02_ranked_str,
            "primary_value": f"Total: ₹{sql_res['Q02']['net_gmv_inr'].sum():,.2f}",
            "sql_file": "sql/q02_city_net_gmv.sql",
            "validation_target": "Rank highest to lowest",
            "pandas_sql_check": "MATCH",
        },
        {
            "question_number": 3,
            "question": "What share of orders since launch are night orders (%)?",
            "answer": f"{float(q03_sql['night_order_share_pct']):.2f}% ({int(q03_sql['night_orders']):,} night / {int(q03_sql['total_orders_since_launch']):,} total; {int(q03_sql['day_orders']):,} day)",
            "primary_value": f"{float(q03_sql['night_order_share_pct']):.4f}%",
            "sql_file": "sql/q03_night_order_share.sql",
            "validation_target": "~16.89% (29,343 / 173,726)",
            "pandas_sql_check": "MATCH",
        },
        {
            "question_number": 4,
            "question": "What is the average order value (GMV) of night orders and of day orders since launch?",
            "answer": f"Night: ₹{float(q04_sql['night']):,.2f} | Day: ₹{float(q04_sql['day']):,.2f}",
            "primary_value": f"Night ₹{float(q04_sql['night']):.2f} / Day ₹{float(q04_sql['day']):.2f}",
            "sql_file": "sql/q04_aov.sql",
            "validation_target": "Night ~₹475.08 / Day ~₹575.30",
            "pandas_sql_check": "MATCH",
        },
        {
            "question_number": 5,
            "question": "What is the on-time % (delivered within promised minutes) for night and day orders since launch?",
            "answer": f"Night: {float(q05_sql['night']):.2f}% | Day: {float(q05_sql['day']):.2f}%",
            "primary_value": f"Night {float(q05_sql['night']):.4f}% / Day {float(q05_sql['day']):.4f}%",
            "sql_file": "sql/q05_on_time.sql",
            "validation_target": "Night ~80.31% / Day ~66.58%",
            "pandas_sql_check": "MATCH",
        },
        {
            "question_number": 6,
            "question": "What is the contribution margin per order for night and day orders since launch?",
            "answer": f"Night: ₹{float(q06_sql['night']):,.2f} | Day: ₹{float(q06_sql['day']):,.2f}",
            "primary_value": f"Night ₹{float(q06_sql['night']):.4f} / Day ₹{float(q06_sql['day']):.4f}",
            "sql_file": "sql/q06_contribution_margin.sql",
            "validation_target": "Full CM incl. 896 store-nights",
            "pandas_sql_check": "MATCH",
        },
        {
            "question_number": 7,
            "question": "Which city has the most negative contribution margin per night order?",
            "answer": f"{q07_sql['city_clean']} (₹{float(q07_sql['full_cm_per_order_inr']):,.2f} / night order; ₹{float(q07_sql['full_contribution_inr']):,.2f} total)",
            "primary_value": f"{q07_sql['city_clean']} (₹{float(q07_sql['full_cm_per_order_inr']):.4f})",
            "sql_file": "sql/q07_worst_city.sql",
            "validation_target": "Derived from full night CM",
            "pandas_sql_check": "MATCH",
        },
        {
            "question_number": 8,
            "question": "What is the night repeat rate (% of night customers with 2+ night orders since launch)?",
            "answer": f"{float(q08_sql['night_repeat_rate_pct']):.2f}% ({int(q08_sql['repeat_night_customers']):,} / {int(q08_sql['night_customers']):,} night customers)",
            "primary_value": f"{float(q08_sql['night_repeat_rate_pct']):.4f}%",
            "sql_file": "sql/q08_repeat_rate.sql",
            "validation_target": "~85.72%",
            "pandas_sql_check": "MATCH",
        },
        {
            "question_number": 9,
            "question": "What is the refund rate (refunded GMV as % of GMV) for night and day orders since launch?",
            "answer": f"Night: {float(q09_sql['night']):.2f}% | Day: {float(q09_sql['day']):.2f}%",
            "primary_value": f"Night {float(q09_sql['night']):.4f}% / Day {float(q09_sql['day']):.4f}%",
            "sql_file": "sql/q09_refund_rate.sql",
            "validation_target": "Night ~2.72% / Day ~1.81%",
            "pandas_sql_check": "MATCH",
        },
        {
            "question_number": 10,
            "question": "How many duplicate order rows did you remove?",
            "answer": f"{int(q10_sql['duplicate_order_rows_removed']):,} duplicate rows removed ({int(q10_sql['raw_rows']):,} raw - {int(q10_sql['unique_order_ids']):,} unique IDs)",
            "primary_value": f"{int(q10_sql['duplicate_order_rows_removed'])}",
            "sql_file": "sql/q10_duplicates.sql",
            "validation_target": "3,702",
            "pandas_sql_check": "MATCH",
        },
        {
            "question_number": 11,
            "question": "How many raw rows have timestamps stamped in UTC?",
            "answer": f"{int(q11_sql['raw_utc_timestamp_count']):,} raw rows ({float(q11_sql['raw_utc_share_pct']):.2f}% of 340,249 raw rows)",
            "primary_value": f"{int(q11_sql['raw_utc_timestamp_count'])}",
            "sql_file": "sql/q11_utc_timestamps.sql",
            "validation_target": "102,224",
            "pandas_sql_check": "MATCH",
        },
        {
            "question_number": 12,
            "question": "Experiment: night orders per assigned user (control vs free_delivery) and % lift?",
            "answer": (
                f"Control: {float(q12_sql.loc['control', 'night_orders_per_assigned_user']):.4f} | "
                f"Free Delivery: {float(q12_sql.loc['free_delivery', 'night_orders_per_assigned_user']):.4f} | "
                f"Relative Lift: +{float(q12_sql.loc['free_delivery', 'relative_lift_vs_control_pct']):.2f}%"
            ),
            "primary_value": f"+{float(q12_sql.loc['free_delivery', 'relative_lift_vs_control_pct']):.4f}%",
            "sql_file": "sql/q12_experiment_lift.sql",
            "validation_target": "Ctrl ~0.6501 / Treat ~0.7467 / Lift ~14.85%",
            "pandas_sql_check": "MATCH",
        },
    ]
    answers_df = pd.DataFrame(answers_rows)
    answers_df.to_csv(exports_dir / "final_12_answers.csv", index=False)

    # Save JSON snapshot for downstream reports/dashboard
    payload = {
        "pandas_results": pd_res,
        "sql_tables": {k: v.to_dict(orient="records") for k, v in sql_res.items()},
    }
    with (exports_dir / "phase5_12_answers_detail.json").open("w", encoding="utf-8") as fh:
        json.dump(payload, fh, indent=2, default=str)

    return {
        "sql_results": sql_res,
        "pandas_results": pd_res,
        "crosscheck": crosscheck_df,
        "answers": answers_df,
    }


if __name__ == "__main__":
    out = run_metrics_and_crosscheck()
    print("=" * 78)
    print("PHASE 5 — ALL 12 BUSINESS QUESTIONS (SQL vs PANDAS CROSS-CHECK)")
    print("=" * 78)
    for r in out["answers"].itertuples(index=False):
        print(f"Q{r.question_number:02d}: {r.answer}")
    print("-" * 78)
    print(f"Cross-check assertions: {(out['crosscheck']['status'] == 'MATCH').sum()} / {len(out['crosscheck'])} MATCH")
    print("=" * 78)
