# Submission Checklist & 20-Minute Walkthrough Guide

## 1. Final Submission Checklist (Phase 14)

- [ ] **GitHub Repository URL:** Create a public GitHub repo (e.g., `https://github.com/<username>/zippto-night-owl`) and push using the commands in [README.md](../README.md).
  - Verify `.gitignore` keeps ALL raw CSVs (`orders.csv`, `customers.csv`, `riders.csv`, `experiment_assignment.csv`, `stores.csv`), ALL `data/processed/*` row-level files, and row-level audit exports out of git while committing only `data/public/**` (`~0.44 MB` aggregate-only, `k >= 20`).
  - Confirm no API keys, `.env`, or `.streamlit/secrets.toml` exist in the repository.
- [ ] **Live Dashboard URL:** Deploy on Streamlit Community Cloud (`https://share.streamlit.io`, Main file path: `dashboard/app.py`, Python 3.11 or 3.12).
- [ ] **Public Report URL:** Link `reports/CFO_memo.pdf` directly on GitHub (raw/blob URL) or Google Drive (anyone with link can view).
- [ ] **Incognito Access Verification:** Open **all three URLs** (GitHub repo, Streamlit live dashboard, CFO memo PDF) in a private/incognito browser window with **no sign-in required**.
- [ ] **Live Filter Spot-Check:** Test City, Period (`Night Only` / `Day Only`), Hour Band, Week, Experiment Group, and `Download CSV` buttons on the live URL.
- [ ] **Final 12-Answer Reconciliation:** Confirm answers submitted in the form match `exports/final_12_answers.csv` verbatim.

### Ready-to-Paste Three-Line Project Description
> Zippto Night Owl Round 2 delivers an audited, reproducible analytics pipeline (Python, Pandas, DuckDB SQL) covering data quality (M1), unit economics (M2), all 12 business questions (M3), and a randomised free-delivery experiment with bootstrap CIs and novelty-decay tests (M4).
> We recommend continuing and restructuring Night Owl while immediately stopping universal free night delivery: night orders earn +₹45.87/order before fixed dark-store overhead (−₹24.36/order full CM), while free delivery destroyed −₹12.73/assigned user (p = 7.3e−54) and decayed to −0.03% lift by Week 8.
> Includes a 7-page interactive dark-navy Streamlit + Plotly dashboard (M5), a one-page vector CFO memo PDF (M6), an honest AI judgment & verification report (M7), chronological 28-day demand forecasting, and automated pytest/validation suites.

---

## 2. Deployment Status Note

- **Local build, from-scratch pipeline, tests, and dashboard smoke tests:** Verified locally.
- **Public GitHub push & Streamlit Community Cloud URL:** **Not yet published** — complete the GitHub/Streamlit steps above from your own account, then verify in incognito mode.

---

## 3. 20-Minute Technical Walkthrough Cheat Sheet

Use this outline to defend every decision clearly and calmly:

1. **Data Quality & Immutability (M1 — ~4 min)**
   - Raw `orders.csv` is never modified (SHA-256 checksum verified).
   - **Q10 (`3,702` duplicates):** `raw_orders.duplicated(subset=["order_id"], keep="first").sum()`. Every pair has multiplicity 2 and **0 semantic conflicts** (1,133 byte-identical, 2,569 format-only differences in city/source/UTC).
   - **Q11 (`102,224` UTC rows):** Counted literal `'Z'` suffix on raw `created_at` string *before* parsing (1:1 with `legacy_pos`). Converting UTC → IST (+05:30) rescues **8,835 true night orders** since launch from being misclassified as Day.
   - **Cities (`102,359` raw rows):** 13 variants (incl. trailing spaces `'bengaluru '`, `'hyderabad '`) explicitly mapped to 4 canonical cities; unknown names raise `ValueError`.
   - **Test orders (`917` raw / `900` dedup):** All `C_TEST_QA`; removing them resolves **100%** of orphan customer FKs (900) and `discount > gmv` anomalies (168).
   - **Refunds (`10,005` dedup):** 100% matched via `order_id` minus `'-R'`, timestamped **exactly +6.00 h later**. Attributing by refund timestamp would shift **all 1,357 night refunds** into Day!

2. **Unit Economics & Reconciliation (M2 — ~4 min)**
   - Financial bridge: `22% × (GMV − discount) + delivery_fee + 22% × negative_refund_gmv − rider_cost − ₹7 packaging`.
   - Night is **variable-positive (`+₹45.87/order`)** before fixed store cost (`+₹13.46 L` total).
   - Fixed store cost: `16 night-enabled stores × 56 calendar nights × ₹2,300 = ₹20,60,800` (0 zero-order store-nights verified). Spread over 29,343 night orders = **`−₹70.23/order` drag** → **`−₹24.36/order` (`−₹7.15 L`)**.
   - **City gap is store density:** Variable CM is flat (`₹44.85–₹47.12/order`) across cities; Hyderabad (`22.6` ord/store-night) loses `−₹54.67/order` while Bengaluru (`45.0`) loses only `−₹4.69/order`.
   - **Sensitivity:** 100% refund loss deepens night CM to `−₹34.44/order`; equal-hour fixed cost split shows `00:00–01:00` is `+₹3.97/order` vs `03:00–04:00` at `−₹128.06/order`.

3. **SQL + Pandas Parity (M3 — ~3 min)**
   - Star schema in DuckDB (`raw_orders`, 6 dims, `store_nights_calendar`, 3 facts).
   - All 12 SQL files (`sql/q01–q12`) cross-checked against independent Pandas calculations → **22 / 22 MATCH** (`0.00` diff on counts, city GMV, Q10, Q11).
   - Note Q12 exact unrounded lift is **`14.854998%`** (`14.85%` at 2 dp from full precision; `14.86%` if half-up rounded from 4-dp SQL `14.8550%`).

4. **Free-Delivery Experiment (M4 — ~5 min)**
   - Denominator = **all 42,000 assigned users** (including zero-order users). SRM `p = 0.339`, 100% fee compliance (`₹0` vs `₹25` night fee).
   - Lift **`+14.85%`** (`0.7467` vs `0.6501`, `p = 1.7e−10`) comes from **repeat buyers** (`+1.34 pp`), NOT new-buyer conversion (`+0.35 pp`, `p = 0.377`).
   - **Profit bridge per user:** `−₹16.25` waived on baseline orders + `+₹3.33` incremental order CM + `+₹0.19` mix = **`−₹12.73/user`** (`95% CI [−₹14.38, −₹11.15]`, `p = 7.3e−54`). Shared fixed store costs cancel in `T − C`.
   - **Novelty decay:** Clustered OLS `treatment × week = −0.00337` (`p = 5.5e−14`); Week 1 `+36.6%` → Week 8 **`−0.03%`** (`p = 0.994`).
   - **Causal limits:** User-level 50/50 test cannot observe city-wide rider supply/equilibrium effects, LTV > 8 wks, or untested MOV thresholds (≥₹699).

5. **Dashboard, CFO Memo & AI Judgment (M5–M7 — ~4 min)**
   - 7-page dark-navy Streamlit + Plotly dashboard with live filters, City→Week→Day→Hour drill-down, and CSV downloads.
   - Control-only counterfactual: restoring `₹25` fee cuts break-even from `50.1` to `38.9` orders/store-night (`Bengaluru` flips positive `+₹0.47 L`; `Gurugram`/`Hyderabad` need piloted `4→2` consolidation).
   - Real AI mistakes caught: Pandas 3.0 `.values` stripping `Asia/Kolkata` tz, `numpy.bool_` JSON key error, and dynamic wording for the 168 `discount > gmv` test rows (`160 DELIVERED + 8 CANCELLED`).
