"""Phase 8 (Bonus A & C):
- Bonus A: Do night users order more during the day? (Observational analysis)
- Bonus C: Safe, read-only "Ask the Data" DuckDB SQL helper.

Run from project root:
    python -m src.bonus_analyses
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import duckdb
import numpy as np
import pandas as pd
from scipy import stats

from src.build_model import MODEL_DB_NAME
from src.load_data import PROJECT_ROOT

FORBIDDEN_SQL_PATTERN = re.compile(
    r"\b(INSERT|UPDATE|DELETE|DROP|ALTER|CREATE|REPLACE|TRUNCATE|ATTACH|COPY|EXPORT|IMPORT|PRAGMA|CALL)\b",
    re.IGNORECASE,
)


def run_bonus_a_day_activity(project_root: Path | None = None) -> dict[str, Any]:
    """Compare daytime ordering of night buyers vs non-night buyers (observational)."""
    root = project_root or PROJECT_ROOT
    processed = root / "data" / "processed"
    exports_dir = root / "exports"
    exports_dir.mkdir(parents=True, exist_ok=True)

    fo = pd.read_parquet(processed / "fact_orders.parquet")
    dim_cust = pd.read_parquet(processed / "dim_customers.parquet")

    sl = fo.loc[fo["is_since_launch"]]
    night_buyers = set(sl.loc[sl["period"] == "night", "customer_id"].unique())
    day_sl = sl.loc[sl["period"] == "day"]

    day_agg = (
        day_sl.groupby("customer_id", as_index=False)
        .agg(day_orders=("order_id", "count"), day_gmv=("gmv", "sum"))
    )
    cust_df = dim_cust[["customer_id", "city"]].merge(day_agg, on="customer_id", how="left")
    cust_df["day_orders"] = cust_df["day_orders"].fillna(0.0)
    cust_df["day_gmv"] = cust_df["day_gmv"].fillna(0.0)
    cust_df["is_night_buyer"] = cust_df["customer_id"].isin(night_buyers)
    cust_df["day_repeat"] = (cust_df["day_orders"] >= 2).astype(float)

    nb = cust_df.loc[cust_df["is_night_buyer"]]
    ob = cust_df.loc[~cust_df["is_night_buyer"]]

    t_ord = stats.ttest_ind(nb["day_orders"], ob["day_orders"], equal_var=False)
    t_gmv = stats.ttest_ind(nb["day_gmv"], ob["day_gmv"], equal_var=False)
    mw_ord = stats.mannwhitneyu(nb["day_orders"], ob["day_orders"], alternative="two-sided")

    summary_df = pd.DataFrame(
        [
            {
                "segment": "Night Customers (>=1 night order since launch)",
                "customers": len(nb),
                "day_orders_per_customer": round(float(nb["day_orders"].mean()), 4),
                "day_gmv_per_customer": round(float(nb["day_gmv"].mean()), 2),
                "day_repeat_rate_pct": round(100.0 * float(nb["day_repeat"].mean()), 2),
                "day_buyer_share_pct": round(100.0 * float((nb["day_orders"] >= 1).mean()), 2),
            },
            {
                "segment": "Other Customers (0 night orders since launch)",
                "customers": len(ob),
                "day_orders_per_customer": round(float(ob["day_orders"].mean()), 4),
                "day_gmv_per_customer": round(float(ob["day_gmv"].mean()), 2),
                "day_repeat_rate_pct": round(100.0 * float(ob["day_repeat"].mean()), 2),
                "day_buyer_share_pct": round(100.0 * float((ob["day_orders"] >= 1).mean()), 2),
            },
        ]
    )
    summary_df.to_csv(exports_dir / "bonus_a_night_vs_day_customers.csv", index=False)

    return {
        "summary": summary_df,
        "diff_day_orders": round(float(nb["day_orders"].mean() - ob["day_orders"].mean()), 4),
        "diff_day_gmv": round(float(nb["day_gmv"].mean() - ob["day_gmv"].mean()), 2),
        "diff_day_repeat_pp": round(100.0 * float(nb["day_repeat"].mean() - ob["day_repeat"].mean()), 2),
        "welch_p_orders": float(t_ord.pvalue),
        "welch_p_gmv": float(t_gmv.pvalue),
        "mw_p_orders": float(mw_ord.pvalue),
    }


def ask_data_sql(sql_query: str, project_root: Path | None = None, max_rows: int = 100) -> pd.DataFrame:
    """Safe, read-only SQL query executor for precomputed DuckDB star schema.

    - Enforces `SELECT` or `WITH ... SELECT` only.
    - Rejects DDL/DML/file-I/O keywords.
    - Opens DuckDB with `read_only=True`.
    """
    cleaned = sql_query.strip().rstrip(";")
    if not cleaned:
        raise ValueError("SQL query cannot be empty.")
    if ";" in cleaned:
        raise ValueError("Multiple SQL statements are not allowed.")
    if FORBIDDEN_SQL_PATTERN.search(cleaned):
        raise ValueError("Forbidden SQL keyword detected; only read-only SELECT queries are permitted.")
    if not re.match(r"^(SELECT|WITH)\b", cleaned, re.IGNORECASE):
        raise ValueError("Query must start with SELECT or WITH.")

    root = project_root or PROJECT_ROOT
    db_path = root / "data" / "processed" / MODEL_DB_NAME
    con = duckdb.connect(str(db_path), read_only=True)
    try:
        df = con.execute(f"SELECT * FROM ({cleaned}) AS _q LIMIT {int(max_rows)}").df()
    finally:
        con.close()
    return df


if __name__ == "__main__":
    res = run_bonus_a_day_activity()
    print("=== BONUS A: DAY ACTIVITY OF NIGHT USERS (OBSERVATIONAL) ===")
    print(res["summary"].to_string(index=False))
    print(
        f"Diffs (Night - Other): {res['diff_day_orders']:+.4f} day orders (p={res['welch_p_orders']:.3e}), "
        f"INR {res['diff_day_gmv']:+.2f} day GMV (p={res['welch_p_gmv']:.3e}), "
        f"{res['diff_day_repeat_pp']:+.2f} pp day repeat"
    )
    print("\n=== BONUS C: SAFE READ-ONLY SQL CHECK ===")
    print(ask_data_sql("SELECT city_clean, COUNT(*) AS orders FROM fact_orders WHERE is_since_launch GROUP BY 1 ORDER BY 2 DESC").to_string(index=False))
