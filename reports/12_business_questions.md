# The 12 Business Questions — Mandatory M3 (Phases 3–5)

Every answer below was computed independently in **DuckDB SQL** (`sql/q01_delivered_orders.sql` through `sql/q12_experiment_lift.sql`) and **Pandas** ([metrics.py](../src/metrics.py)). All **22 / 22** cross-check assertions matched within rounding tolerance (see [sql_pandas_crosscheck.csv](../exports/sql_pandas_crosscheck.csv) and [final_12_answers.csv](../exports/final_12_answers.csv)).

**Consistent definitions applied to every question:**
- **Night** = `00:00` inclusive to `04:00` exclusive IST (`order_hour_ist IN (0, 1, 2, 3)`). **Day** = hours `04–23` (note: stores operate `06:00–24:00` during day; `04–06` has 0 orders).
- **Since launch** = `created_at_ist >= 2026-09-28 00:00:00+05:30` (Weeks 9–16, 56 IST calendar dates).
- **Week** = Monday-anchored 1-indexed week starting `2026-08-03` (Weeks 1–16).
- **Cleaned base** = non-test `DELIVERED` orders, deduplicated (`keep="first"`), city-standardised, IST-converted. Refunds are negative rows attributed 1:1 to their original delivered order.
- **Q10 & Q11 exception**: computed strictly from immutable `raw_orders` (`340,249` rows).

---

## Summary Table

| # | Metric | Result | SQL File | Target Comparison | Check |
|---:|---|---|---|---|---|
| 1 | Delivered orders (all 16 weeks) | **316,981** (173,726 since launch) | [q01_delivered_orders.sql](../sql/q01_delivered_orders.sql) | 316,981 (exact) | MATCH |
| 2 | Net GMV by city since launch (ranked) | #1 Bengaluru **₹32,123,771.74** \| #2 Mumbai **₹29,164,027.49** \| #3 Gurugram **₹17,017,372.66** \| #4 Hyderabad **₹16,815,852.52** | [q02_city_net_gmv.sql](../sql/q02_city_net_gmv.sql) | Total ₹95,121,024.41 | MATCH |
| 3 | Night order share since launch | **16.89%** (29,343 / 173,726) | [q03_night_order_share.sql](../sql/q03_night_order_share.sql) | ~16.89% (exact) | MATCH |
| 4 | AOV (Night vs Day, since launch) | Night **₹475.08** \| Day **₹575.30** | [q04_aov.sql](../sql/q04_aov.sql) | ~₹475.08 / ~₹575.30 (exact) | MATCH |
| 5 | On-time % (Night vs Day, since launch) | Night **80.31%** \| Day **66.58%** | [q05_on_time.sql](../sql/q05_on_time.sql) | ~80.31% / ~66.58% (exact) | MATCH |
| 6 | Full CM / order (Night vs Day, since launch) | Night **−₹24.36** \| Day **₹94.88** | [q06_contribution_margin.sql](../sql/q06_contribution_margin.sql) | Incl. 896 store-nights | MATCH |
| 7 | Worst city (Night CM / order) | **Hyderabad** (**−₹54.67 / night order**; −₹276,700.42 total) | [q07_worst_city.sql](../sql/q07_worst_city.sql) | Full night CM | MATCH |
| 8 | Night repeat rate (since launch) | **85.72%** (7,687 / 8,968 night customers) | [q08_repeat_rate.sql](../sql/q08_repeat_rate.sql) | ~85.72% (exact) | MATCH |
| 9 | Refund rate (Night vs Day, since launch) | Night **2.72%** \| Day **1.81%** | [q09_refund_rate.sql](../sql/q09_refund_rate.sql) | ~2.72% / ~1.81% (exact) | MATCH |
| 10 | Duplicate order rows removed (raw) | **3,702** | [q10_duplicates.sql](../sql/q10_duplicates.sql) | 3,702 (exact) | MATCH |
| 11 | Raw UTC timestamp count | **102,224** (30.04% of raw rows) | [q11_utc_timestamps.sql](../sql/q11_utc_timestamps.sql) | 102,224 (exact) | MATCH |
| 12 | Free-delivery experiment lift (night orders / assigned user) | Control **0.6501** \| Treatment **0.7467** \| Lift **+14.85%** (exact unrounded `14.854998%`; `ROUND(..., 4)` = `14.8550%`) | [q12_experiment_lift.sql](../sql/q12_experiment_lift.sql) | Ctrl ~0.6501 / Treat ~0.7467 / ~14.85% | MATCH |

---

## Detailed Question-by-Question Analysis

### Q1. Delivered Orders After Cleaning (All 16 Weeks)
- **Metric definition:** Count of non-test, deduplicated orders with `status = 'DELIVERED'` across all 16 weeks (`2026-08-03` to `2026-11-22`).
- **Formula:** `COUNT(order_id)` on `fact_orders`.
- **SQL query:** `sql/q01_delivered_orders.sql`
- **SQL / Pandas validation:** `316,981` vs `316,981` (`abs_diff = 0.0`).
- **Result:** **316,981** delivered orders overall (**143,255** pre-launch in Weeks 1–8; **173,726** since launch in Weeks 9–16).
- **Business interpretation:** Post-launch volume accounts for **54.81%** of total 16-week orders, reflecting the addition of Night Owl hours (`00:00–04:00 IST`) starting Week 9.

### Q2. Net GMV by City Since Launch (Ranked)
- **Metric definition:** Gross GMV minus linked negative refund GMV (attributed to the original order's city and post-launch period).
- **Formula:** `Net GMV = SUM(gmv) + SUM(refund_gmv)` where `refund_gmv <= 0`.
- **SQL query:** `sql/q02_city_net_gmv.sql`
- **SQL / Pandas validation:** All 4 cities match to `₹0.00`.
- **Result:**
  1. **Bengaluru:** ₹32,123,771.74 (33.77% share; 58,749 orders)
  2. **Mumbai:** ₹29,164,027.49 (30.66% share; 53,326 orders)
  3. **Gurugram:** ₹17,017,372.66 (17.89% share; 31,009 orders)
  4. **Hyderabad:** ₹16,815,852.52 (17.68% share; 30,642 orders)
  - Total post-launch Net GMV: **₹95,121,024.41** (gross ₹97,003,805.44 − refunds ₹1,882,781.03).
- **Business interpretation:** Bengaluru and Mumbai generate **64.4%** of post-launch Net GMV — nearly double Gurugram and Hyderabad each — creating a major store-density advantage when absorbing identical fixed night-store costs across 4 night-enabled stores per city.

### Q3. Night Order Share Since Launch (%)
- **Metric definition:** Night delivered orders (`00:00–04:00 IST`) as a percentage of all delivered orders since launch.
- **Formula:** `100 × (night_orders / total_orders_since_launch)`.
- **SQL query:** `sql/q03_night_order_share.sql`
- **SQL / Pandas validation:** `16.8904%` vs `16.890391%`.
- **Result:** **16.89%** (**29,343** night orders out of **173,726** total; **144,383** day orders).
- **Business interpretation:** Night Owl drives roughly 1 in 6 orders since launch, demonstrating meaningful consumer demand for late-night quick commerce.

### Q4. Night vs Day Average Order Value (Since Launch)
- **Metric definition:** Gross GMV per delivered order.
- **Formula:** `AOV = SUM(gmv) / COUNT(order_id)`.
- **SQL query:** `sql/q04_aov.sql`
- **SQL / Pandas validation:** Night `475.0760` vs `475.075972`; Day `575.3008` vs `575.300771`.
- **Result:** Night AOV = **₹475.08** | Day AOV = **₹575.30** (**−₹100.22** or **−17.4%** lower at night).
  - *Context:* Net goods after discount per order: Night ₹464.24 vs Day ₹563.57. Net GMV after refund per order: Night ₹462.16 vs Day ₹564.88.
- **Business interpretation:** Smaller late-night baskets (snacks, impulse items) yield **₹21.85 less gross-margin goods contribution per order** than daytime orders (`₹102.13` vs `₹123.99`) before delivery fees and costs.

### Q5. Night vs Day On-Time Delivery % (Since Launch)
- **Metric definition:** Share of delivered orders arriving at or before promised delivery minutes.
- **Formula:** `100 × COUNT(delivered_minutes <= promised_minutes) / COUNT(order_id)`.
- **SQL query:** `sql/q05_on_time.sql`
- **SQL / Pandas validation:** Night `80.3122%` vs `80.312170%`; Day `66.5840%` vs `66.584016%`.
- **Result:** Night **80.31%** (23,566 / 29,343; avg 15-min SLA) | Day **66.58%** (96,136 / 144,383; avg 10-min SLA).
- **Business interpretation:** Night Owl beats daytime on-time performance by **+13.73 pp**, driven by lighter late-night traffic and a **longer promised SLA** (15 min at night vs 10 min during the day). Do not interpret this solely as faster rider speed without accounting for the 5-minute SLA buffer.

### Q6. Full Contribution Margin per Order (Night vs Day, Since Launch)
- **Metric definition:** Full economic contribution including 22% margin on `(GMV − discount)`, delivery fee, 22% margin loss on negative refund GMV, hourly rider cost, ₹7 packaging, and **all 896 calendar night-enabled store-nights** (`16 × 56 × ₹2,300 = ₹2,060,800`).
- **Formula:** `[22% × (GMV − discount) + delivery_fee + 22% × refund_gmv − rider_cost − packaging − night_store_cost] / delivered_orders`.
- **SQL query:** `sql/q06_contribution_margin.sql`
- **SQL / Pandas validation:** Night `−24.3633` vs `−24.363325`; Day `94.8829` vs `94.882926`.
- **Result:**
  - **Night:** **−₹24.36 / order** (`+₹45.87` before fixed store cost, minus `₹70.23` fixed store cost; total **−₹714,893.05**).
  - **Day:** **₹94.88 / order** (no fixed night store cost; total **+₹13,699,481.55**).
  - **Overall blended:** **₹74.74 / order** (total **+₹12,984,588.50**).
- **Business interpretation:** Night Owl is **unit-contribution positive BEFORE fixed dark-store overhead**, proving the variable model works even with ₹58 rider payouts. The loss comes from **under-amortised fixed store-night costs (`₹70.23/order`)**.

### Q7. City with Most Negative Contribution Margin per Night Order
- **Metric definition:** Lowest full contribution margin per night order among the 4 cities (each city has 4 night-enabled stores × 56 nights = 224 store-nights = `₹515,200` fixed cost).
- **Formula:** `(city_night_cm_before_store − ₹515,200) / city_night_orders`.
- **SQL query:** `sql/q07_worst_city.sql`
- **SQL / Pandas validation:** Worst city `Hyderabad`, `−54.6731` vs `−54.673072`.
- **Result:** **Hyderabad** (**−₹54.67 / night order**; 5,061 orders; total loss **−₹276,700.42**).
  - Full ranking (worst → best per order): **Hyderabad (−₹54.67)**, **Gurugram (−₹53.49; largest rupee loss at −₹280,221.90)**, **Mumbai (−₹12.34)**, **Bengaluru (−₹4.69)**.
- **Business interpretation:** Variable unit economics are virtually identical across all 4 cities (`+₹44.85` to `+₹47.12/order`). The **₹50/order gap** between Bengaluru and Hyderabad is driven almost entirely by **order density per store-night** (`44.9` vs `22.6` orders/store-night).

### Q8. Night Repeat Rate (Since Launch)
- **Metric definition:** Percentage of customers with ≥1 delivered night order since launch who placed ≥2 delivered night orders since launch.
- **Formula:** `100 × COUNT(customers with ≥2 night orders) / COUNT(customers with ≥1 night order)`.
- **SQL query:** `sql/q08_repeat_rate.sql`
- **SQL / Pandas validation:** `85.7159%` vs `85.715879%`.
- **Result:** **85.72%** (**7,687** repeat night customers out of **8,968** unique night customers; avg **3.27** night orders per night customer).
- **Business interpretation:** Very strong retention among night adopters — late-night demand is habitual rather than one-off curiosity.

### Q9. Refund Rate (Night vs Day, Since Launch)
- **Metric definition:** Absolute refunded GMV as a percentage of gross delivered GMV, attributed strictly to the **original delivered order's period**.
- **Formula:** `100 × SUM(-refund_gmv) / SUM(gmv)`.
- **SQL query:** `sql/q09_refund_rate.sql`
- **SQL / Pandas validation:** Night `2.7188%` vs `2.718752%`; Day `1.8104%` vs `1.810398%`.
- **Result:** Night **2.72%** (1,357 refunds; ₹378,998.28 / ₹13,940,154.26; 4.62% order incidence) | Day **1.81%** (4,320 refunds; ₹1,503,782.75 / ₹83,063,651.18; 2.99% order incidence).
- **Business interpretation:** Night refund rate is **+0.91 pp (+50% relative)** higher than day — an operational quality issue concentrated especially at `03:00–04:00 IST` (`3.26%`), costing `₹2.84/order` in lost margin (vs `₹2.29` day).

### Q10. Duplicate Order Rows Removed (Immutable Raw Data)
- **Metric definition:** Repeated `order_id` rows in untouched `raw_orders`.
- **Formula:** `COUNT(*) − COUNT(DISTINCT order_id)` (equiv. `raw_orders.duplicated(subset=["order_id"], keep="first").sum()`).
- **SQL query:** `sql/q10_duplicates.sql`
- **SQL / Pandas validation:** `3,702` vs `3,702` (`abs_diff = 0`).
- **Result:** **3,702** duplicate rows removed (`340,249` raw − `336,547` unique IDs). Zero semantic conflicts across all 3,702 pairs.
- **Business interpretation:** Pipeline ingestion retries (`app` vs `legacy_pos`) inflated raw row counts by `1.09%`. Deduplicating prevents double-counting GMV, orders, and refunds.

### Q11. Raw UTC Timestamp Count (Immutable Raw Data)
- **Metric definition:** Count of raw `created_at` strings ending with literal `'Z'` before any parsing or timezone conversion.
- **Formula:** `COUNT(*) FILTER (WHERE RIGHT(created_at, 1) = 'Z')` on `raw_orders`.
- **SQL query:** `sql/q11_utc_timestamps.sql`
- **SQL / Pandas validation:** `102,224` vs `102,224` (`abs_diff = 0`).
- **Result:** **102,224** raw rows (**30.04%** of raw rows; exact 1:1 with `source_system = 'legacy_pos'`).
- **Business interpretation:** Without UTC→IST conversion (+05:30), **8,835 true night delivered orders** since launch would be misclassified as Day and **3,329 true day orders** as Night, fundamentally corrupting Night Owl metrics.

### Q12. Free-Delivery Experiment: Night Orders per Assigned User & Lift
- **Metric definition:** Total delivered night orders since launch divided by **ALL assigned users** in each arm (`dim_experiment`, including zero-order users).
- **Formula:** `rate = total_night_orders / assigned_users`; `relative_lift_% = 100 × (rate_treatment / rate_control − 1)`.
- **SQL query:** `sql/q12_experiment_lift.sql`
- **SQL / Pandas validation:** Control `0.650129` vs `0.650129`; Treatment `0.746706` vs `0.746706`; Lift `14.8550%` vs `14.854998%`.
- **Result:**
  - **Control (`control`, n = 20,902):** 13,589 night orders → **0.6501** night orders / assigned user.
  - **Treatment (`free_delivery`, n = 21,098):** 15,754 night orders → **0.7467** night orders / assigned user.
  - **Relative lift:** **+14.85%** (exact unrounded `14.854998%`; note: 4-dp rounded SQL `14.8550%` rounds to `14.86%` under half-up rounding, explaining the `0.005 pp` rounding appearance against the `~14.85%` validation reference).
- **Business interpretation:** Free delivery clearly lifts night order volume — **however**, order lift alone does NOT prove profitability because every night order forfeits delivery fee revenue and incurs ₹58 rider + ₹7 packaging costs. Complete financial impact, hypothesis tests, CIs, and novelty effects follow in **Phase 7**.

---

## Reconciliation Note vs Validation Targets

Every single metric aligns identically with the assignment's reference targets:
- Exact integer matches: Q01 (`316,981`), Q10 (`3,702`), Q11 (`102,224`), post-launch totals (`173,726` = `29,343` night + `144,383` day).
- Exact 2-decimal matches: Q03 (`16.89%`), Q04 (`₹475.08` / `₹575.30`), Q05 (`80.31%` / `66.58%`), Q08 (`85.72%`), Q09 (`2.72%` / `1.81%`), Q12 rates (`0.6501` / `0.7467`).
- Tiny display-rounding note on Q12 lift: exact unrounded value is **14.854998%** (`14.85%` truncated/rounded at 2dp from full precision vs `14.86%` if half-up rounding `14.8550%`). No discrepancy in underlying data or logic.
