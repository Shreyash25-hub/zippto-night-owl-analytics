# Bonus Analyses Report (Phase 8)

All three bonus analyses were implemented, executed, and verified against the cleaned star schema (`data/processed/zippto_night_owl.duckdb` and Parquet tables). Results clearly separate **observed findings**, **modelling assumptions**, **statistical uncertainty**, and **caveats**.

---

## Bonus A — Do Night Users Order More During the Day? *(Observational)*

Implemented in [bonus_analyses.py](../src/bonus_analyses.py) → exported to [bonus_a_night_vs_day_customers.csv](../exports/bonus_a_night_vs_day_customers.csv).

Comparing all **42,000 customers** post-launch (Weeks 9–16):

| Segment | Customers | Day Orders / Customer | Day GMV / Customer | Day Repeat Rate (≥2) | Day Buyer Share (≥1) |
|---|---:|---:|---:|---:|---:|
| Night Customers (`≥1` night order) | 8,968 | 3.4391 | ₹1,976.54 | 69.40% | 86.31% |
| Other Customers (`0` night orders) | 33,032 | 3.4373 | ₹1,978.02 | 69.42% | 86.62% |

- **Observed differences (Night − Other):**
  - Day orders / customer: **`+0.0018`** (Welch `p = 0.960`)
  - Day GMV / customer: **`−₹1.48`** (Welch `p = 0.946`)
  - Day repeat rate: **`−0.02 pp`**
- **Interpretation & caveat:** This comparison is **strictly observational, not causal**. There is **no statistical evidence** that night buyers are heavier or lighter daytime shoppers than non-night buyers (consistent with `p ≈ 0.95` — though non-significance does *not* prove exact equality). Practically, Night Owl buyers look representative of the broader Zippto customer base rather than a narrow daytime power-user niche.

---

## Bonus B — Four-Week (28-Day) Night Demand Forecast

Implemented in [forecasting.py](../src/forecasting.py) → exported to [night_demand_forecast.csv](../exports/night_demand_forecast.csv), [forecast_validation_metrics.csv](../exports/forecast_validation_metrics.csv), and [forecast_summary.json](../exports/forecast_summary.json).

![28-Day Night Demand Forecast](forecast_visual.png)

### Chronological Validation (NO random splitting)
- **History:** 56 post-launch days (`2026-09-28` to `2026-11-22`).
- **Train / Validation Split:** First **42 days** (Weeks 9–14) → last **14 days** (Weeks 15–16).

| Model | MAE (orders/day) | RMSE (orders/day) | MAPE (%) |
|---|---:|---:|---:|
| **Seasonal Naive (7-day lag baseline)** | **19.36** | 27.33 | **3.91%** |
| Day-of-Week Mean | 23.40 | 29.34 | 4.76% |
| OLS (Day-of-Week + Linear Trend) | 23.60 | **26.70** | 4.61% |

### Forward Forecast (2026-11-23 to 2026-12-20, Status Quo Refit on All 56 Days)
- **Total 28-day forecast:** **13,433 night orders** (avg **479.7 / day**; residual σ = `25.49` orders/day).
- **OLS linear trend slope:** **`−1.0532` orders/day²** (`−7.37` orders/week), pulling the 28-day forecast *below* the Week 16 actual average (`505.4` orders/day) and Week 9 launch average (`563.7` orders/day).
- **Sample first week (80% & 95% prediction intervals):**

| Date (IST) | Day | Forecast | 80% PI | 95% PI |
|---|---|---:|---|---|
| 2026-11-23 | Monday | 483.6 | `[447.4, 519.8]` | `[427.6, 539.6]` |
| 2026-11-24 | Tuesday | 496.8 | `[460.6, 533.0]` | `[440.8, 552.8]` |
| 2026-11-25 | Wednesday | 505.3 | `[469.1, 541.5]` | `[449.3, 561.3]` |
| 2026-11-26 | Thursday | 476.3 | `[440.1, 512.5]` | `[420.3, 532.3]` |
| 2026-11-27 | Friday | 493.1 | `[456.9, 529.3]` | `[437.1, 549.1]` |
| 2026-11-28 | Saturday | 487.6 | `[451.4, 523.8]` | `[431.6, 543.6]` |
| 2026-11-29 | Sunday | 492.9 | `[456.8, 529.1]` | `[436.9, 548.9]` |

### Honest Limitations
1. **Simple baseline wins on MAE/MAPE:** With only 8 weeks of history and low day-of-week variance, the 7-day seasonal naive baseline outperformed OLS on MAE (`19.36` vs `23.60`) and MAPE (`3.91%` vs `4.61%`), showing that linear trend extrapolation can over-react.
2. **Confounded by experiment novelty decay:** The negative OLS slope (`−7.37/week`) partly reflects the decaying `free_delivery` arm lift (Weeks 9–16).
3. **Status-quo assumption only:** If management **stops free delivery** or **consolidates dark stores** (per the CFO Memo), actual demand will shift and should be re-forecast after Week 1–2 post-change.
4. **No external regressors:** Holidays, weather, and competitor promos are not observed in this 56-day window.

---

## Bonus C — Safe Read-Only "Ask the Data" Interface

Implemented via `ask_data_sql()` in [bonus_analyses.py](../src/bonus_analyses.py):
- Connects to `data/processed/zippto_night_owl.duckdb` with **`read_only=True`**.
- Rejects multiple statements (`;`), non-`SELECT`/`WITH` prefixes, and forbidden DDL/DML/I/O keywords (`INSERT`, `UPDATE`, `DELETE`, `DROP`, `ALTER`, `CREATE`, `REPLACE`, `TRUNCATE`, `ATTACH`, `COPY`, `EXPORT`, `IMPORT`, `PRAGMA`, `CALL`).
- Caps output at `max_rows = 100` to prevent accidental large dumps.
- Verified with **1 positive query** (city orders since launch → exact match) and **4 negative injection/mutation tests** (all cleanly blocked with `ValueError`).
