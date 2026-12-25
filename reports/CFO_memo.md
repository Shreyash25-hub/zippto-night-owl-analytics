# Executive Memorandum — Zippto Night Owl

**TO:** Chief Financial Officer  
**FROM:** Analytics Team  
**DATE:** 25 December 2026  
**PERIOD:** 8 Weeks Post-Launch (28 Sep – 22 Nov 2026, IST)  
**BASE:** 173,726 Cleaned Delivered Orders (29,343 Night) · 16 Night-Enabled Stores · 42,000 Experiment Users

*(Editable Markdown version of [CFO_memo.pdf](CFO_memo.pdf) — strictly 1 page.)*

---

## Decision: **Continue & Restructure Night Owl — Stop Universal Free Delivery Immediately**

Night Owl is **variable-contribution positive before fixed store overhead** (`+₹45.87/order`), and daytime operations remain strong (`+₹94.88/order`). The 8-week night loss (`−₹7.15 L`) stems from **two fixable drags**: (1) an unconditional `₹25` night delivery-fee waiver destroying `−₹12.73/assigned user` with no lasting lift, and (2) under-utilised dark stores in Gurugram and Hyderabad.

---

## Three Pieces of Numerical Evidence

1. **Observed Full Night CM / Order:** **`−₹24.36`** (`+₹45.87` variable CM minus `₹70.23` fixed store drag across 896 store-nights × `₹2,300 = ₹20.61 L`). Total night loss: **`−₹7.15 L`** vs Day profit **`+₹136.99 L`** (blended **`+₹129.85 L`**).
2. **Free-Delivery Profit Impact (Causal RCT):** **`−₹12.73 / assigned user`** in night variable CM (95% bootstrap CI `[−₹14.38, −₹11.15]`, `p = 7.3 × 10⁻⁵⁴`). Weekly order lift collapsed from **`+36.6%` (Week 1) to `−0.03%` (Week 8, `p = 0.994`)**.
3. **Demand & Retention:** Night orders represent **`16.89%`** of post-launch volume (`29,343 / 173,726`) with **`85.72%` repeat night buyers** (`7,687 / 8,968`).

---

## Financial Impact & Control-Only Counterfactual

- **Observed 8-week night bridge:** `+₹13.46 L` variable CM − `₹20.61 L` fixed store cost = **`−₹7.15 L`**.
- **Control-only counterfactual (assumption: ₹25 fee restored for all 42,000 users, 0% promo lift):** Restoring `₹25` lifts variable CM per night order from `₹45.87` to **`₹59.13`**, reducing break-even density from **`50.1` to `38.9` orders/store-night** and saving **`≈ +₹2.69 L` per 8 weeks** (narrowing total night loss from `−₹7.15 L` to `−₹4.46 L`).
- **Hour-band sensitivity (assumption: divisible fixed cost):** Under equal-hour allocation (`₹5.15 L/hr`), `00:00–01:00 IST` earns **`+₹3.97/order`**, while `03:00–04:00 IST` drops to **`−₹128.06/order`** and posts the worst refund rate (**`3.26%`**).

---

## City-Level Recommendation

Each city carries 4 night-enabled stores (`₹5.15 L` fixed cost per 8 weeks).

| City | Observed Night Orders | Orders / Store-Night | Observed Full CM / Order | CF: ₹25 Fee (4 Stores)* | CF: ₹25 Fee (2 Stores)* | Recommended Action |
|---|---:|---:|---:|---:|---:|---|
| **Bengaluru** | 10,070 | 45.0 | −₹4.69 | **+₹0.47 L** | +₹3.04 L | **Keep 4 stores; stop free delivery** |
| **Mumbai** | 8,973 | 40.1 | −₹12.34 | −₹0.31 L | +₹2.27 L | **Trim 4 → 3 stores; stop free delivery** |
| **Gurugram** | 5,239 | 23.4 | −₹53.49 | −₹2.41 L | +₹0.17 L | **Consolidate 4 → 2 stores (pilot)** |
| **Hyderabad** | 5,061 | 22.6 | −₹54.67 | −₹2.21 L | +₹0.36 L | **Consolidate 4 → 2 stores (pilot)** |

*\*Illustrative counterfactual applying control-arm economics assuming constant demand and unchanged SLAs. Realised gains from store consolidation will be lower if longer delivery radii erode conversion or increase rider payout.*

---

## Free-Delivery Experiment Interpretation

- **Observed:** Night orders/user rose **`+14.85%`** (`0.7467` vs `0.6501`, `p = 1.7 × 10⁻¹⁰`), driven by repeat buyers (`+1.34 pp`), while new night-buyer conversion was statistically inconclusive (`+0.35 pp`, `p = 0.377`). Day spillover was inconclusive (`+₹4.98/user`, `p = 0.102`).
- **Mechanism:** `−₹16.25/user` waived on baseline orders generated only `+₹3.33/user` from incremental orders (`+₹0.19` mix) = **`−₹12.73/user` net night loss** (`−₹7.75/user` combined Night + Day, `p = 0.014`). Every city lost money (`p < 10⁻¹⁵`).
- **Novelty decay:** Formal clustered OLS confirms decay (`treatment × week = −0.00337`, `p = 5.5 × 10⁻¹⁴`). Do **not** roll out free delivery universally.

---

## Key Risks & Uncertainty

- **Store-consolidation risk:** Cutting stores in Hyderabad/Gurugram may stretch rider distance, degrade the 15-minute SLA, or lose demand.
- **Experiment scope limit:** A 50/50 user-level A/B test cannot measure city-wide rider supply/equilibrium effects or LTV beyond 8 weeks.
- **Fixed-cost contract structure:** Confirm whether `₹2,300/store-night` is divisible by hour before trimming `02:00–04:00` closing hours.
- **Refund accounting sensitivity:** At 100% unrecoverable goods loss (instead of 22% margin loss), night CM worsens from `−₹24.36` to **`−₹34.44/order`** (Day stays strong at `+₹86.76/order`).
- **Operational quality:** Night refund rate (**`2.72%`**) exceeds day (**`1.81%`**) — highest at `03:00–04:00` (`3.26%`).

---

## 90-Day Next Actions

1. **Day 1:** End universal free night delivery; restore `₹25` fee (est. `+₹2.69 L` per 8 weeks).
2. **Weeks 1–4:** Pilot 4 → 2 night-store consolidation in Hyderabad & Gurugram (and 4 → 3 in Mumbai); monitor demand retention, rider utilisation, and 15-minute on-time %.
3. **Weeks 2–6:** Audit `03:00–04:00` picking/packing & stockouts to close the night refund gap (`2.72%` → `1.81%`).
4. **Weeks 4–8:** Verify hourly divisibility of the `₹2,300` shift cost; if divisible, pilot closing low-density stores at `02:00 IST`.
5. **Next promo test:** Only test bounded **minimum-order-value (MOV) free delivery** (e.g., ≥ `₹699`) or first-night-order vouchers.
