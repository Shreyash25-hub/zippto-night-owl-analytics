# Zippto Night Owl — Round 2 Analytics Build

End-to-end data engineering, SQL/Pandas analytics, unit economics, causal experiment analysis, forecasting, executive CFO memo, and interactive Streamlit + Plotly BI dashboard for **India AI Open, Round 2 — Data Analyst (Build)**.

*(Original dataset README is preserved locally and excluded from Git for conservative competition-policy compliance.)*

---

## Executive Headline

- **Decision:** **Continue & restructure Night Owl — stop universal free night delivery immediately.**
- **Unit Economics (M2):** Night orders are **variable-positive (`+₹45.87/order`)** before fixed dark-store overhead, but **`−₹24.36/order` (`−₹7.15 L`)** after allocating all `896` calendar store-nights (`16 × 56 × ₹2,300 = ₹20.61 L`). Day orders earn **`+₹94.88/order` (`+₹136.99 L`)**.
- **Experiment (M4):** Free night delivery lifted 8-week night orders **`+14.85%`** (`p = 1.7e−10`), but **destroyed `−₹12.73/assigned user`** (`95% CI [−₹14.38, −₹11.15]`, `p = 7.3e−54`) and **decayed `88%` by Weeks 7–8** (Week 8 lift: **`−0.03%`**, `p = 0.994`).
- **City Strategy:** Bengaluru flips positive (`+₹0.47 L`) on restoring the `₹25` fee; Mumbai nears break-even (`−₹0.31 L`, trim `4→3`); Gurugram (`−₹2.41 L`) and Hyderabad (`−₹2.21 L`) require piloting `4→2` store consolidation.

---

## Repository Structure

```text
Zippto-Night-Owl/
├── .streamlit/config.toml        # Dark navy Streamlit Cloud theme
├── dashboard/                    # 7-page Streamlit + Plotly dashboard
│   ├── app.py                    # Entrypoint (Main file path for deployment)
│   ├── components/               # data_loader.py, filters.py, theme.py
│   └── pages/                    # 7 interactive analytical pages
├── data/public/                  # Aggregate-only public layer (<0.5 MB, k >= 20, zero IDs)
├── exports/                      # Aggregate summary CSVs & JSONs (raw/row-level excluded)
├── reports/                      # M1–M7 Markdown reports, 1-page CFO PDF & visuals
├── sql/                          # q01–q12 DuckDB SQL queries
├── src/                          # Modular reproducible pipeline
│   ├── load_data.py              # Immutable raw_orders loader + SHA-256 check
│   ├── clean_data.py             # Phase 1 inventory + Phase 2 cleaning (M1)
│   ├── build_model.py            # Local Parquet + DuckDB star schema
│   ├── unit_economics.py         # Financial waterfall & reconciliation (M2)
│   ├── metrics.py                # 12 SQL queries + Pandas cross-check (M3)
│   ├── experiment.py             # RCT balance, CIs, novelty OLS (M4)
│   ├── forecasting.py            # Bonus B 28-day chronological forecast
│   ├── bonus_analyses.py         # Bonus A observational + Bonus C safe SQL
│   ├── build_public_aggregates.py# Aggregate-only public layer builder (k >= 20)
│   ├── build_cfo_memo.py         # Dynamic 1-page PDF memo + forecast chart
│   └── validate_data.py          # End-to-end automated validation harness
├── tests/                        # pytest & Streamlit AppTest suites
├── requirements.txt
├── run_dashboard.bat
└── README.md
```

---

## Reproduce Pipeline From Scratch

```powershell
# 1. Install dependencies
python -m pip install -r requirements.txt

# 2. Execute full pipeline (raw source CSVs untouched)
python -m src.clean_data
python -m src.build_model
python -m src.unit_economics
python -m src.metrics
python -m src.experiment
python -m src.forecasting
python -m src.bonus_analyses
python -m src.build_public_aggregates
python -m src.build_cfo_memo

# 3. Validate & run automated tests
python -m src.validate_data
pytest -v tests/test_pipeline.py
python tests/test_dashboard_smoke.py
```

---

## Launch Aggregate-Only Public Dashboard Locally

The dashboard reads **exclusively from `data/public/`** (`~0.44 MB`, strictly aggregated with `k >= 20` minimum group size, zero raw CSVs or row-level IDs required).

```powershell
streamlit run dashboard/app.py
```

Windows users can also double-click `run_dashboard.bat`.

---

## Public Deployment (Streamlit Community Cloud)

1. Create a public GitHub repository (e.g., `zippto-night-owl-analytics`).
2. Confirm `.gitignore` excludes ALL raw competition CSVs (`orders.csv`, `customers.csv`, `riders.csv`, `experiment_assignment.csv`, `stores.csv`), ALL `data/processed/*` row-level/intermediate files, and row-level audit exports — while keeping `data/public/**` (`~0.44 MB` aggregate-only), `exports/` summary tables, `sql/`, `dashboard/`, and `.streamlit/config.toml`.
3. Push the repository:
   ```powershell
   git init
   git add .
   git commit -m "Zippto Night Owl Round 2 complete build"
   git branch -M main
   git remote add origin https://github.com/<your-username>/zippto-night-owl-analytics.git
   git push -u origin main
   ```
4. Go to https://share.streamlit.io → **New app**:
   - **Repository:** `<your-username>/zippto-night-owl-analytics`
   - **Branch:** `main`
   - **Main file path:** `dashboard/app.py`
   - **Python version:** `3.11` or `3.12`
5. Click **Deploy**, wait for startup, then verify the live URL opens **in an incognito window without login**.

---

## Key Deliverables Index (M1–M7)

| Req | Deliverable | File |
|---|---|---|
| **M1** | Data quality & cleaning audits | `reports/data_quality_report.md`, `exports/data_quality_summary.csv`, `exports/duplicate_audit.csv`, `exports/city_standardisation_audit.csv`, `exports/refund_link_audit.csv` |
| **M2** | Unit economics & waterfall | `reports/unit_economics_report.md`, `exports/hourly_unit_economics.csv`, `exports/hour_band_unit_economics.csv`, `exports/city_unit_economics.csv`, `exports/financial_reconciliation.csv` |
| **M3** | 12 business questions & SQL | `reports/12_business_questions.md`, `exports/final_12_answers.csv`, `exports/sql_pandas_crosscheck.csv`, `sql/q01–q12` |
| **M4** | Experiment analysis & novelty | `reports/experiment_analysis.md`, `exports/experiment_*.csv`, `reports/experiment_visuals/*.png` |
| **M5** | Interactive BI dashboard | `dashboard/app.py` (7 pages, all mandatory filters, drill-down, CSV exports) |
| **M6** | One-page CFO memo | `reports/CFO_memo.pdf`, `reports/CFO_memo.md` |
| **M7** | AI judgment & verification | `reports/AI_judgment.md` |
| **Bonus** | Day activity, forecast, safe SQL | `reports/bonus_analyses.md`, `exports/night_demand_forecast.csv`, `reports/forecast_visual.png` |
