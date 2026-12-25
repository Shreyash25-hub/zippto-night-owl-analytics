# AI Judgment & Verification Report — Mandatory M7 (Phase 11)

This report honestly records how AI assisted this Zippto Night Owl Round 2 build, how outputs were independently verified, **real mistakes actually caught during development**, and which results are deterministic versus assumption-dependent.

---

## 1. Where AI Helped

- **Code scaffolding & architecture:** Rapidly structured modular Python packages (`src/load_data.py`, `src/clean_data.py`, `src/build_model.py`, `src/unit_economics.py`, `src/metrics.py`, `src/experiment.py`, `src/forecasting.py`, `src/bonus_analyses.py`) and the 7-page Streamlit/Plotly dashboard (`dashboard/`).
- **Data-quality investigation:** Wrote exploratory audit scripts that quickly flagged the exact 6.00-hour refund lag, the 1:1 correspondence between `source_system = 'legacy_pos'` and literal `'Z'` UTC strings, the 0 semantic conflicts across all 3,702 duplicate pairs, and that 100% of `discount > gmv` and orphan `customer_id` rows belonged to `C_TEST_QA`.
- **SQL & Pandas dual-implementation:** Generated all 12 DuckDB SQL queries (`sql/q01`–`q12`) alongside independent Pandas calculations for exact reconciliation.
- **Statistical & econometric support:** Implemented closed-form customer-clustered OLS sandwich standard errors (`ols_customer_clustered` in `src/experiment.py`), vectorized percentile bootstrap CIs (`RANDOM_SEED = 42`), customer-cluster bootstrap for order-level AOV, and chronological time-series validation (`src/forecasting.py`).
- **Executive synthesis & visualisation:** Built the vector one-page CFO memo PDF, dark-navy Matplotlib experiment charts, and interactive Plotly dashboard.

---

## 2. How AI-Generated Work Was Verified

1. **Raw-data immutability:** SHA-256 checksum verified on untouched `orders.csv` (`edc4f4fe34450a0651fdc2e34a60a2aca5d440c7de36e5461391f58b191b643a`). Q10 (`3,702`) and Q11 (`102,224`) run strictly on `raw_orders` before cleaning or filtering.
2. **Independent SQL ↔ Pandas cross-check:** All **22 / 22 assertions** in [sql_pandas_crosscheck.csv](../exports/sql_pandas_crosscheck.csv) matched within tight rounding tolerances (exact `0.0` difference on integer counts, city Net GMV, and Q10/Q11).
3. **Cross-grain financial reconciliation:** All **8 / 8 reconciliation checks** in `src/unit_economics.py` (calendar vs allocated store cost, hourly sum, hour-band sum, city overall sum, city × hour-band sum, night + day vs overall, and order counts) equal **`0.00`**.
4. **Covariate-adjusted & accounting sensitivity checks:** Ran HC0 robust OLS controlling for minor pre-launch imbalances (`tenure`, `pre_has_order`, `pre_orders`, `city`) and tested 100% refund loss vs 22% margin loss. Neither changed any strategic conclusion.
5. **Automated smoke & logic tests:** `tests/test_dashboard_smoke.py` executed all 5 `FilterState` tests and rendered all 7 Streamlit pages via `streamlit.testing.v1.AppTest` with zero errors.
6. **Negative security tests (Bonus C):** Tested `ask_data_sql()` against `DROP TABLE`, stacked `; DROP`, `DELETE`, and `ATTACH` — all rejected with `ValueError`.
7. **Visual inspection:** Inspected rendered PNG previews of Matplotlib experiment charts and the one-page CFO memo PDF to verify legibility, no clipping, and exact numbers.

---

## 3. Specific Real Mistakes Encountered & Corrected

All mistakes below actually occurred during this build session (none invented):

### Mistake 1 — Pandas 3.0 `.values` silently stripped `Asia/Kolkata` timezone metadata
- **Where:** Exploratory edge-case script (`inspect_edge_cases.py`, Phase 2 inspection).
- **What went wrong:** Assigning `dedup_num["created_at_ist"] = raw_str...["created_at_ist"].values` dropped the `Asia/Kolkata` timezone in pandas 3.0, turning `created_at_ist` into tz-naive `datetime64[ns]`.
- **Why it mattered:** A naive/aware timestamp comparison crashed (`TypeError: Cannot compare tz-naive and tz-aware datetime-like objects`). Worse, in production pipelines that coerce or drop `tz`, midnight boundaries silently break and misclassify Night (`00:00–04:00 IST`) orders.
- **How detected:** Caught immediately when comparing `deliv["created_at_ist"] >= launch_ts_ist` failed with `TypeError`.
- **Fix & validation:** Replaced `.values` assignment with index-aligned Series assignment in `src/clean_data.py` and added explicit assertions: `if str(result.dt.tz) != "Asia/Kolkata": raise AssertionError(...)`. Verified `0` NaT and exact `29,343` night / `144,383` day post-launch orders.

### Mistake 2 — JSON serialization failed on `numpy.bool_` crosstab keys
- **Where:** `src/clean_data.py` when saving `phase2_cleaning_metrics.json`.
- **What went wrong:** Calling `ss_z_crosstab.to_dict()` produced `bool` / `numpy.bool_` dictionary keys, which Python's `json.dump()` rejects with `TypeError: keys must be str, int, float, bool or None, not bool`.
- **Fix & validation:** Explicitly converted nested crosstab keys to `str` and values to `int` before serialization; re-ran `python -m src.clean_data` cleanly (exit code `0`).

### Mistake 3 — Minor reporting inaccuracies caught during self-audit
- **What happened:** In an early draft of `data_quality_summary.csv`, the `discount > gmv` issue row had `rows_affected = 168` (all `is_test=True`) while the description text hardcoded `"160 deduped DELIVERED rows"`, omitting the 8 `CANCELLED` test rows.
- **Fix & validation:** Replaced the hardcoded wording with dynamic f-strings reporting both counts (`168` total = `160 DELIVERED + 8 CANCELLED`), re-ran `src/clean_data.py`, and confirmed `0` occurrences in cleaned delivered orders.

*(Minor script typos also fixed during execution: a merge-suffix column name `discount_ref` vs `discount` in `inspect_edge_cases.py`, a missing `sys.path.insert` in a scratch check script, and PowerShell quote-stripping in an inline `-c` snippet.)*

---

## 4. Deterministic Outputs vs Modelling Assumptions

| Category | Examples | Nature |
|---|---|---|
| **Deterministic (exact facts)** | `340,249` raw rows; `3,702` duplicates; `102,224` UTC rows; `316,981` delivered orders; `29,343` night orders; `₹475.08` night AOV; `80.31%` on-time %; `85.72%` repeat rate; `2.72%` refund rate; `100%` refund linkage; `0` semantic duplicate conflicts. | Reproducible to the exact decimal from raw files. |
| **Accounting / design assumptions** | 22% goods margin (`cost_sheet.json`); `₹7` packaging; `₹2,300/store-night` fixed cost; 22% refund margin-loss rule (vs 100% goods-loss stress test); order-based vs equal-hour store-cost allocation. | Changing these shifts ₹ CM/order, though Night stays negative and Day positive under both refund rules tested. |
| **Statistical estimates & uncertainty** | `+14.85%` experiment lift (`95% CI [+0.067, +0.126]` orders/user); `−₹12.73/user` var. CM (`95% CI [−₹14.38, −₹11.15]`); `p = 0.377` night conversion (inconclusive, not proven zero); `treatment × week` novelty decay (`p = 5.5e−14`); 28-day forecast (`13,433` orders, `σ = 25.49/day`). | Subject to sampling uncertainty, 8-week observation horizon, and SUTVA (no city-wide equilibrium effects). |
| **Illustrative counterfactuals / judgment** | Control-only counterfactual (`+₹2.69 L/8 wks` from ending free delivery); city store consolidation (`4→2` in HYD/GUR, `4→3` in MUM); Bonus A observational day-activity comparison. | Depend on unverified assumptions (demand retention, SLA impact, rider supply). Must be piloted before permanent rollout. |
