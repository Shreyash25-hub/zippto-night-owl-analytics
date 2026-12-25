# Zippto Night Owl — Round 2 Analytics Build

End-to-end data engineering, SQL/Pandas analytics, unit economics, causal experiment analysis, four-week forecasting, aggregate-only Ask the Data assistant, executive CFO memo, and interactive **9-page Streamlit + Plotly BI dashboard** for **India AI Open / AccioJob Round 2 — Data Analyst (Build)**.

**Live Dashboard:** https://zippto-night-owl-shreyash.streamlit.app  
**Repository:** `zippto-night-owl-analytics`

*(Original competition source CSVs and static files are preserved locally and excluded from Git for strict competition-policy compliance.)*

---

## Three-Line Project Summary

1. **Business Problem:** Evaluates whether Zippto's overnight delivery pilot (`00:00–04:00 IST`) is commercially sustainable across Bengaluru, Mumbai, Gurugram, and Hyderabad, and whether its universal free-delivery promotion creates profitable demand.
2. **Analytical & Technical Work:** Implements an immutable raw-data cleaning pipeline (`340,249 → 316,981` delivered orders), 12 cross-checked DuckDB SQL + Pandas queries (`22/22 MATCH`), full unit-economics waterfall (`0.00` reconciliation), randomised A/B experiment analysis (`n = 42,000`, bootstrap CIs & clustered novelty OLS), 28-day chronological forecast, and a privacy-hardened 9-page Streamlit dashboard backed strictly by `data/public/` aggregates (`k ≥ 20`).
3. **Decision & Insight:** **Continue & restructure Night Owl — stop universal free night delivery immediately.** Night orders are variable-positive (`+₹45.87/order`) with `85.72%` repeat buyers, but lose `−₹24.36/order` (`−₹7.15 L`) after fixed dark-store costs (`₹20.61 L`); free delivery destroyed `−₹12.73/user` with lift collapsing from `+36.6%` (Wk 1) to `−0.03%` (Wk 8).

---

## Executive Headline

- **Decision:** **Continue & restructure Night Owl — stop universal free night delivery immediately.**
- **Unit Economics (M2):** Night orders earn **`+₹45.87/order`** variable contribution before fixed dark-store overhead, but **`−₹24.36/order` (`−₹7.15 L`)** after allocating all `896` calendar store-nights (`16 × 56 × ₹2,300 = ₹20.61 L`). Day orders earn **`+₹94.88/order` (`+₹136.99 L`)**.
- **Experiment (M4):** Free night delivery lifted 8-week night orders **`+14.85%`** (`p = 1.7e−10`), but **destroyed `−₹12.73/assigned user`** (`95% CI [−₹14.38, −₹11.15]`, `p = 7.3e−54`) and **decayed `88%` by Weeks 7–8** (Week 8 lift: **`−0.03%`**, `p = 0.994`).
- **City Strategy:** Bengaluru flips positive (`+₹0.47 L`) on restoring the `₹25` fee; Mumbai nears break-even (`−₹0.31 L`, trim `4→3`); Gurugram (`−₹2.41 L`) and Hyderabad (`−₹2.21 L`) require piloting `4→2` store consolidation.

---

## Methodology Summary

### Data Cleaning (M1)
- Immutable raw `orders.csv` (`340,249` rows, SHA-256 verified) — never overwritten.
- `3,702` duplicate `order_id` rows removed (`keep="first"`, `0` semantic conflicts).
- `102,224` UTC (`'Z'`) timestamps (`legacy_pos`) converted to `Asia/Kolkata` IST; prevents misclassifying midnight-to-4 AM orders.
- `102,359` raw city spellings (`13 → 4` canonical cities: Bengaluru, Mumbai, Gurugram, Hyderabad).
- `917` raw (`900` deduped) synthetic QA test rows (`C_TEST_QA`) excluded; resolves all `168` `discount > gmv` and `900` orphan FK anomalies.
- `10,005 / 10,005` deduped negative refund rows (`+6.00 h` lag) linked 100% back to parent delivered order's city and period.

### Unit Economics (M2)
- `Goods contribution = 22% × (GMV − discount)`
- `Contribution before fixed store costs = Goods contribution + delivery fee + 22% × refund GMV − rider cost − ₹7 packaging`
- `Full contribution = Variable contribution − allocated night store cost` (`16` night-enabled stores × `56` calendar nights × `₹2,300` = `₹20,60,800.00`; Day = `₹0`).

### Experiment Analysis (M4)
- Randomised user-level A/B test (`n = 42,000`: `21,098` `free_delivery`, `20,902` `control`; SRM `p = 0.3389`).
- Zero-order assigned users included in all user-level denominators; 5,000-rep percentile bootstrap CIs (`RANDOM_SEED = 42`), cluster-bootstrap AOV, and customer-clustered OLS novelty interaction regression.

### Forecasting (Bonus 2)
- Chronological split (`42` train days → `14` validation days; zero random splitting).
- Compares 7-day Seasonal Naive (`MAE 19.36`, `MAPE 3.91%`), Day-of-Week Mean (`MAE 23.40`, `MAPE 4.76%`), and OLS DoW + Linear Trend (`MAE 23.60`, `RMSE 26.70`, `MAPE 4.61%`).
- 28-day status-quo projection (`23 Nov – 20 Dec 2026 IST`): `13,433` orders (`479.7/day`, `σ = 25.49`) with 80% and 95% prediction intervals.

### Ask the Data Architecture (Bonus 3)
- Implemented in `dashboard/components/ask_data_engine.py` and `dashboard/pages/ask_the_data.py`.
- Uses a **deterministic natural-language intent router** strictly over preloaded `data/public/` aggregates — **zero DuckDB imports, zero arbitrary SQL execution, zero raw/processed file access**.
- Explicitly blocks SQL injection/DDL/DML, private file references, individual customer/order/rider record lookups, and attempts to unmask suppressed `k < 20` cells; returns honest unsupported responses instead of fabricating numbers.

### Privacy Safeguards
- Public dashboard reads **exclusively from `data/public/`** (`~0.44 MB`, zero row-level IDs or raw timestamps).
- Minimum group-size threshold `k ≥ 20`; low-count refund cells (`0 < refund_count < 20`) and dependent financial columns are suppressed to `NA` / `"Not disclosed"` (never converted to zero or summed into headlines).
- Genuine structural zeros (e.g., `night/night = 0` refund lag crosstab) remain distinct from suppressed cells.
- Raw CSVs (`orders.csv`, `customers.csv`, `riders.csv`, `experiment_assignment.csv`, `stores.csv`), 4 original static files (`cost_rider_by_hour.csv`, `cost_sheet.json`, `DATASET_README.md`, `questions.md`), all `data/processed/*`, and row-level audit exports are excluded via `.gitignore`.

### AI Usage & Verification (M7)
- Documented honestly in `reports/AI_judgment.md`, including where AI helped, how outputs were verified (SHA-256, `22/22` SQL ↔ Pandas checks, `8/8` `0.00` reconciliations, automated tests), and 3 real development mistakes caught and corrected.

---

## All 12 Business Questions (M3)

| # | Question | Validated Answer | SQL |
|---|---|---|---|
| 1 | Total delivered orders (all 16 weeks) | **316,981** | `sql/q01_delivered_orders.sql` |
| 2 | Net GMV by city since launch | #1 Bengaluru ₹32.12M · #2 Mumbai ₹29.16M · #3 Gurugram ₹17.02M · #4 Hyderabad ₹16.82M | `sql/q02_city_net_gmv.sql` |
| 3 | Night order share since launch | **16.89%** (`29,343 / 173,726`) | `sql/q03_night_order_share.sql` |
| 4 | Night vs day AOV | Night **₹475.08** vs Day **₹575.30** | `sql/q04_aov.sql` |
| 5 | Night vs day on-time % | Night **80.31%** (15-min SLA) vs Day **66.58%** (10-min SLA) | `sql/q05_on_time.sql` |
| 6 | Full contribution margin / order | Night **−₹24.36** (`+₹45.87` var.) vs Day **+₹94.88** | `sql/q06_contribution_margin.sql` |
| 7 | Worst city by night CM / order | **Hyderabad (`−₹54.67/order`)** | `sql/q07_worst_city.sql` |
| 8 | Night repeat rate | **85.72%** (`7,687 / 8,968`) | `sql/q08_repeat_rate.sql` |
| 9 | Night vs day refund rate | Night **2.72%** vs Day **1.81%** | `sql/q09_refund_rate.sql` |
| 10 | Duplicate order rows removed (raw) | **3,702** | `sql/q10_duplicates.sql` |
| 11 | Raw UTC (`'Z'`) timestamp count | **102,224** | `sql/q11_utc_timestamps.sql` |
| 12 | Free-delivery experiment lift | Control `0.6501` vs Treatment `0.7467` (`+14.85%` exact; `+14.86%` 4-dp SQL display) | `sql/q12_experiment_lift.sql` |

---

## Dashboard Features (9 Pages)

1. **Executive Overview** — CFO takeaway, KPIs, daily order trend, city Net GMV & contribution.
2. **Business Performance** — Hourly/weekly/city volume, GMV/AOV, on-time SLA, refund rate & drill-down.
3. **Unit Economics** — Financial waterfall, variable vs full CM, hourly/city/hour-band breakdown, equal-hour sensitivity, suppressed store-weekly view.
4. **Experiment Analysis** — Balance checks, conversion/frequency/AOV/CM, CIs, p-values, weekly novelty decay.
5. **Customer Analysis (Bonus 1)** — Repeat rate, binned frequency (`k ≥ 20`), consistent full 42,000-customer daytime comparison (+ expandable active-buyer slice).
6. **Data Quality (M1)** — Raw audit KPIs, before/after cleaning table, city standardisation & refund linkage audits.
7. **Answer Table (M3)** — Full untruncated Q&A cards for all 12 questions, read-only SQL inspector, `22/22` cross-check table.
8. **Demand Forecast (Bonus 2)** — Historical actuals vs 28-day forecast, 80%/95% PIs, weekly totals, MAE/RMSE/MAPE holdout metrics, limitations.
9. **Ask the Data (Bonus 3)** — Safe deterministic aggregate chat with example prompts, charts, calculation explanations, and privacy/security guards.

---

## Repository Structure

```text
zippto-night-owl-analytics/
├── .streamlit/config.toml         # Dark navy theme + hide duplicate native sidebar nav
├── dashboard/                     # 9-page aggregate-only Streamlit + Plotly dashboard
│   ├── app.py                     # Entrypoint (Main file path for deployment)
│   ├── components/                # data_loader.py, filters.py, theme.py, ask_data_engine.py
│   └── pages/                     # 9 analytical & bonus pages
├── data/public/                   # Aggregate-only public layer (~0.44 MB, k >= 20, zero IDs)
├── exports/                       # Aggregate summary CSVs & JSONs (raw/row-level excluded)
├── reports/                       # M1–M7 Markdown reports, 1-page CFO PDF & visuals
├── sql/                           # q01–q12 DuckDB SQL queries
├── src/                           # Modular reproducible pipeline
├── tests/                         # pytest (pipeline + bonus/chat/forecast) & AppTest smoke suite
├── requirements.txt
├── run_dashboard.bat
└── README.md
```

---

## Installation & Running

### Local Dashboard (Aggregate-Only, No Raw Data Required)
```powershell
python -m pip install -r requirements.txt
streamlit run dashboard/app.py
```

### Reproduce Full Local Pipeline (Requires Local Competition Source CSVs)
```powershell
python -m src.clean_data
python -m src.build_model
python -m src.unit_economics
python -m src.metrics
python -m src.experiment
python -m src.forecasting
python -m src.bonus_analyses
python -m src.build_public_aggregates
python -m src.build_cfo_memo
```

### Automated Validation & Tests
```powershell
python -m src.validate_data
pytest -v tests/test_pipeline.py tests/test_bonus_features.py
python tests/test_dashboard_smoke.py
```

---

## Deployment (Streamlit Community Cloud)

1. Push approved files to public GitHub repo `https://github.com/<your-username>/zippto-night-owl-analytics.git` (`main` branch).
2. Confirm `.gitignore` keeps raw CSVs, `data/processed/*`, and private audit files excluded.
3. On https://share.streamlit.io → **New app**:
   - **Repository:** `<your-username>/zippto-night-owl-analytics`
   - **Branch:** `main`
   - **Main file path:** `dashboard/app.py`
4. Verify the live URL opens **in an incognito window without login**.

---

## Key Limitations

- **Experiment horizon & equilibrium:** 8-week user-level A/B test cannot observe LTV beyond 8 weeks or city-wide rider supply/equilibrium effects.
- **Forecast confounding:** Negative linear trend reflects decaying free-delivery lift; status-quo projection only (re-forecast after policy changes).
- **Fixed-cost divisibility:** Verify whether `₹2,300/store-night` is hourly-divisible before trimming `02:00–04:00` closing hours.
- **Refund accounting rule:** Primary model uses 22% margin loss; under 100% unrecoverable goods loss, night full CM deepens from `−₹24.36` to `−₹34.44/order`.
- **Observational Bonus 1:** Daytime behaviour comparison is correlational, not causal.
