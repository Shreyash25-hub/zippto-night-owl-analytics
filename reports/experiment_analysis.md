# Free-Delivery Experiment Analysis — Mandatory M4 (Phase 7)

**Verdict: STOP universal free delivery at night.**
Although `free_delivery` generated a statistically significant **+14.85%** cumulative lift in night orders per assigned user over 8 weeks (`+0.0966`, `p = 1.66 × 10⁻¹⁰`), it **destroyed −₹12.73 per assigned user in night variable contribution** (`−33.1%`, 95% bootstrap CI `[−₹14.38, −₹11.15]`, `p = 7.31 × 10⁻⁵⁴` — **−₹534,833 scaled across 42,000 users**), lost money in **all 4 cities**, failed to significantly lift new night customer conversion (`p = 0.377`), and exhibited **strong novelty decay** (`p = 5.48 × 10⁻¹⁴`) — with the weekly order lift evaporating to **−0.03% (`p = 0.994`) by Week 8**.

Reproducible implementation: [experiment.py](../src/experiment.py) (`RANDOM_SEED = 42`, `5,000` bootstrap reps).
Exported data tables:
- [experiment_balance.csv](../exports/experiment_balance.csv)
- [experiment_summary.csv](../exports/experiment_summary.csv)
- [experiment_financial_bridge.csv](../exports/experiment_financial_bridge.csv)
- [experiment_weekly_effects.csv](../exports/experiment_weekly_effects.csv)
- [experiment_city_heterogeneity.csv](../exports/experiment_city_heterogeneity.csv)
- [experiment_novelty_tests.json](../exports/experiment_novelty_tests.json)

---

## 1. Experiment Design, Integrity & Treatment Compliance

- **Randomisation unit:** Individual customer (`customer_id`), **all 42,000 assigned users** included in user-level denominators (**including zero-order users**).
- **Arms:** `free_delivery` (**n = 21,098**, 50.23%) vs `control` (**n = 20,902**, 49.77%).
- **Sample Ratio Mismatch (SRM):** `χ² = 0.9147`, **`p = 0.3389`** → **PASS** (consistent with 50/50 randomisation).
- **Assignment integrity:** 0 duplicate assignments, 0 missing customers, 100% assigned on `2026-09-28` (launch day).
- **Treatment compliance (100.0%):**
  - Pre-launch (Weeks 1–8): 0 night orders; both arms paid **₹15.00** on all 143,255 day orders.
  - Post-launch Day (Weeks 9–16): both arms paid **₹15.00** on all 144,383 day orders.
  - Post-launch Night (Weeks 9–16): **`control` paid ₹25.00 on 13,589 / 13,589 orders (100%)**; **`free_delivery` paid ₹0.00 on 15,754 / 15,754 orders (100%)**.
  - Promo stacking (`NIGHT15`): nearly identical across arms (`18.25%` control vs `18.01%` treatment).

---

## 2. Pre-Treatment Randomisation Balance (Weeks 1–8 Strictly Pre-Launch)

| Covariate | Denominator | Treatment | Control | Diff | SMD / h | p-value | Flag |
|---|---|---:|---:|---:|---:|---:|---|
| Account tenure at launch (days) | All assigned | 253.62 | 256.57 | −2.95 | −0.0256 | 0.0088 | MINOR_DIFF* |
| Pre-launch orders / user (Wks 1–8) | All assigned | 3.4076 | 3.4141 | −0.0065 | −0.0022 | 0.8257 | BALANCED |
| Pre-launch GMV / user (INR) | All assigned | ₹1,961.78 | ₹1,972.91 | −₹11.13 | −0.0061 | 0.5337 | BALANCED |
| Pre-launch discount / user (INR) | All assigned | ₹40.24 | ₹40.53 | −₹0.30 | −0.0050 | 0.6093 | BALANCED |
| Pre-launch promo orders / user | All assigned | 0.6129 | 0.6176 | −0.0046 | −0.0052 | 0.5944 | BALANCED |
| Pre-launch refunded GMV / user (INR) | All assigned | ₹36.49 | ₹34.54 | +₹1.95 | +0.0145 | 0.1363 | BALANCED |
| Pre-launch active buyer share | All assigned | 86.82% | 85.77% | +1.05 pp | +0.0306 | 0.0017 | MINOR_DIFF* |
| Pre-launch night orders / user | All assigned | 0.0000 | 0.0000 | 0.0000 | 0.0000 | 1.0000 | BALANCED |
| Pre-launch customer AOV (INR) | Pre-launch buyers | ₹575.66 | ₹578.49 | −₹2.83 | −0.0158 | 0.1335 | BALANCED |
| City distribution (4 cities, df=3) | All assigned | — | — | max 0.50 pp | max \|h\| 0.013 | 0.4925 | BALANCED |

*\*Interpretation:* All pre-launch core ordering covariates and city shares are well balanced (`|SMD| ≤ 0.031`, well below the standard `0.10` threshold). Two minor `p < 0.05` differences occurred across 13 checks at large `N = 42,000` (tenure −2.95 days; pre-launch active share +1.05 pp). A **covariate-adjusted robust OLS sensitivity check** controlling for `pre_orders`, `pre_has_order`, `tenure_days_at_launch`, and `city` leaves both headline causal estimates virtually unchanged:
- Night orders / user: **+0.0969** (`SE = 0.0151`, `t = 6.41`, `p = 1.48 × 10⁻¹⁰`) vs unadjusted **+0.0966**.
- Night variable CM / user: **−₹12.75** (`SE = ₹0.82`, `t = −15.49`, `p < 10⁻¹⁵`) vs unadjusted **−₹12.73**.

---

## 3. Behavioural & Financial Outcomes (Weeks 9–16 Post-Launch)

![Headline Arm Comparison](experiment_visuals/headline_arm_comparison.png)

### 3.1 Behavioural Metrics

| Metric | Free Delivery | Control | Diff (T − C) | Rel. Lift | 95% CI | Test & p-value | Effect Size |
|---|---:|---:|---:|---:|---|---|---|
| Night conversion (`≥1` order, all users) | 21.53% | 21.18% | +0.35 pp | +1.67% | `[−0.43, +1.14 pp]` | z-test, `p = 0.377` | `h = 0.009` |
| Night repeat user share (`≥2`, all users) | 18.97% | 17.63% | **+1.34 pp** | **+7.59%** | `[+0.60, +2.08 pp]` | z-test, **`p = 0.00039`** | `h = 0.035` |
| Night repeat rate (night buyers only)* | 88.11% | 83.26% | +4.85 pp | +5.83% | `[+3.41, +6.30 pp]` | z-test, `p = 5.15 × 10⁻¹¹` | `h = 0.139` |
| **Night orders / assigned user** | **0.7467** | **0.6501** | **+0.0966** | **+14.85%** | `[+0.0667, +0.1262]` | Welch + Boot, **`p = 1.66 × 10⁻¹⁰`** | `d = 0.062` |
| Day orders / assigned user | 3.4539 | 3.4213 | +0.0326 | +0.95% | `[−0.0262, +0.0908]` | Welch + Boot, `p = 0.275` | `d = 0.011` |
| Total orders / assigned user | 4.2006 | 4.0714 | **+0.1292** | **+3.17%** | `[+0.0657, +0.1916]` | Welch + Boot, **`p = 0.00012`** | `d = 0.038` |
| Night GMV / assigned user | ₹355.09 | ₹308.51 | **+₹46.57** | **+15.10%** | `[+₹31.71, +₹61.05]` | Welch + Boot, **`p = 3.47 × 10⁻¹⁰`** | `d = 0.061` |
| Day GMV / assigned user | ₹1,991.34 | ₹1,963.94 | +₹27.40 | +1.39% | `[−₹8.92, +₹62.66]` | Welch + Boot, `p = 0.126` | `d = 0.015` |
| Total GMV / assigned user | ₹2,346.43 | ₹2,272.46 | **+₹73.97** | **+3.25%** | `[+₹37.30, +₹111.97]` | Welch + Boot, **`p = 0.00014`** | `d = 0.037` |
| Night AOV (order-level GMV)* | ₹475.54 | ₹474.54 | +₹0.99 | +0.21% | `[−₹4.08, +₹6.07]` | Cluster Boot, `p = 0.705` | `+0.21%` |
| Day AOV (order-level GMV)* | ₹576.54 | ₹574.03 | +₹2.51 | +0.44% | `[−₹0.29, +₹5.36]` | Cluster Boot, `p = 0.081` | `+0.44%` |
| Day customer conversion (`≥1` order) | 86.57% | 86.53% | +0.04 pp | +0.05% | `[−0.61, +0.69 pp]` | z-test, `p = 0.905` | `h = 0.001` |

*\*Selection-bias caveat:* Order-level AOV and conditional repeat rate condition on a post-treatment outcome (ordering). Non-significant p-values (`p = 0.377` for night conversion, `p = 0.705` for night AOV, `p = 0.275` for day orders) mean **insufficient evidence of an effect — NOT proven equality.** Note that unconditional `night GMV per assigned user` avoids buyer-selection bias.

**Mechanism insight:** The +14.85% night order lift came predominantly from the **intensive margin** (existing night buyers ordering more frequently — repeat share rose `+1.34 pp`), rather than acquiring new night buyers.

---

### 3.2 Financial Impact per Assigned User (All 42,000 Users)

| Financial Line Item (INR / Assigned User) | Free Delivery | Control | Diff (T − C) | 95% Bootstrap CI | Welch p-value | Effect Size (`d`) |
|---|---:|---:|---:|---|---|---|
| Night delivery fee revenue | ₹0.00 | ₹16.25 | **−₹16.25** | `[−₹16.73, −₹15.75]` | `< 10⁻¹⁵` | −0.632 |
| Night goods contribution (`22% × net goods`) | ₹76.36 | ₹66.30 | **+₹10.05** | `[+₹7.01, +₹13.16]` | `3.12 × 10⁻¹⁰` | +0.061 |
| Night refund impact (`22% × neg. refund GMV`) | −₹2.11 | −₹1.86 | −₹0.26 | `[−₹0.52, +₹0.01]` | `0.064` | −0.018 |
| Night rider cost (`₹58 / order`) | ₹43.31 | ₹37.71 | +₹5.60 | `[+₹3.93, +₹7.34]` | `1.66 × 10⁻¹⁰` | +0.062 |
| Night packaging cost (`₹7 / order`) | ₹5.23 | ₹4.55 | +₹0.68 | `[+₹0.46, +₹0.89]` | `1.66 × 10⁻¹⁰` | +0.062 |
| **Night variable CM (pre-store — causal estimand)** | **₹25.71** | **₹38.44** | **−₹12.73** | **`[−₹14.38, −₹11.15]`** | **`7.31 × 10⁻⁵⁴`** | **−0.151** |
| Night full CM (equal fixed store split)* | −₹23.36 | −₹10.62 | **−₹12.73** | `[−₹14.39, −₹11.07]` | `7.31 × 10⁻⁵⁴` | −0.151 |
| Night full CM (order-allocated store cost)* | −₹26.69 | −₹7.26 | −₹19.43 | `[−₹20.85, −₹18.02]` | `5.10 × 10⁻¹⁶⁶` | −0.269 |
| Day variable CM (spillover check) | ₹328.66 | ₹323.68 | +₹4.98 | `[−₹0.83, +₹10.98]` | `0.102` | +0.016 |
| **Total variable CM (Night + Day)** | **₹354.37** | **₹362.12** | **−₹7.75** | **`[−₹14.14, −₹1.75]`** | **`0.014`** | **−0.024** |

*\*Fixed store-cost treatment note:* Because both arms share the **same 16 night-enabled stores**, fixed store-night costs (`₹2,060,800`, or `₹49.07/assigned user`) do not vary with individual customer assignment in the short run. Splitting fixed costs **equally per user** correctly cancels in `T − C` (`Δ = −₹12.73/user`), whereas **order-based allocation** (`−₹19.43/user`) mechanically penalises Treatment for having more orders and should **not** be used to evaluate marginal promo ROI.

### Exact Night Profit Bridge Decomposition (`T − C` per Assigned User)

![Experiment Financial Bridge](experiment_visuals/experiment_financial_bridge.png)

| Bridge Component | INR / Assigned User | Economic Meaning |
|---|---:|---|
| 1. Direct free-delivery subsidy on baseline orders | **−₹16.25** | `0.6501 × (−₹25.00)` fee waived on orders that would have happened anyway |
| 2. Variable CM from incremental night orders | **+₹3.33** | `+0.0966 × ₹34.43` (each incremental free-delivery order earns only **+₹34.43** vs **+₹59.13** in control!) |
| 3. Basket / discount / refund mix shift | **+₹0.19** | Negligible difference in net goods margin & refund rate on baseline orders |
| **Net Night Variable CM Impact (`T − C`)** | **−₹12.73** | **Subsidy exceeds incremental contribution by nearly 5×** |

---

## 4. Novelty Effect Over Time (Weeks 1–8 Post-Launch)

![Weekly Novelty Effects](experiment_visuals/weekly_novelty_effects.png)

| Post-Launch Week (Cal. Week) | Treat Orders/User | Ctrl Orders/User | Δ Orders/User | Rel. Lift | p-value | Δ Conv. (pp) | Δ Night Var. CM / User |
|---:|---:|---:|---:|---:|---:|---:|---:|
| Wk 1 (W9) | 0.1084 | 0.0794 | **+0.0290** | **+36.6%** | `< 0.0001` | +1.96 pp | −₹0.84 |
| Wk 2 (W10) | 0.1003 | 0.0789 | **+0.0215** | **+27.2%** | `< 0.0001` | +1.40 pp | −₹1.26 |
| Wk 3 (W11) | 0.0954 | 0.0851 | +0.0103 | +12.0% | `0.0023` | +0.58 pp | −₹1.78 |
| Wk 4 (W12) | 0.0904 | 0.0790 | +0.0114 | +14.4% | `0.0004` | +0.74 pp | −₹1.59 |
| Wk 5 (W13) | 0.0883 | 0.0801 | +0.0082 | +10.2% | `0.0112` | +0.53 pp | −₹1.71 |
| Wk 6 (W14) | 0.0917 | 0.0815 | +0.0102 | +12.5% | `0.0017` | +0.65 pp | −₹1.63 |
| Wk 7 (W15) | 0.0880 | 0.0819 | +0.0061 | +7.5% | `0.0620` | +0.42 pp | −₹1.78 |
| **Wk 8 (W16)** | **0.0842** | **0.0843** | **−0.00002** | **−0.03%** | **`0.9940`** | **−0.24 pp** | **−₹2.15** |

### Formal Statistical Tests for Novelty Decay
1. **Customer-clustered OLS interaction regression** (`y_it = β0 + β1·Treat_i + β2·w_t + β3·(Treat_i × w_t) + ε_it`, `336,000` obs, `42,000` clusters, `w_t = 0..7`):
   - `β1` (Week 1 initial treatment effect): **`+0.0239` orders/user/week** (`SE = 0.0025`, `t = 9.43`, **`p < 10⁻¹⁵`**)
   - `β2` (Control weekly trend): **`+0.0005`** (`SE = 0.0003`, `t = 1.55`, `p = 0.120`, flat!)
   - **`β3` (Treatment × Week decay slope):** **`−0.00337` orders/user/week** (`SE = 0.00045`, `t = −7.52`, **`p = 5.48 × 10⁻¹⁴`**)
2. **Early (Weeks 1–2) vs Late (Weeks 7–8) Difference-in-Differences:**
   - Early 2-week lift: **`+0.0505` orders/user**
   - Late 2-week lift: **`+0.0061` orders/user**
   - **DiD (Late − Early):** **`−0.0444` orders/user** (95% bootstrap CI `[−0.0562, −0.0327]`, **`p < 10⁻¹²`**) — **~88% of the initial lift decayed within 8 weeks.**

Because the order lift decayed while the `₹25` delivery-fee subsidy remained constant on every baseline order, the weekly **profit loss steadily worsened from −₹0.84/user in Week 1 to −₹2.15/user in Week 8** (`₹90k/week` run-rate loss across 42,000 users!).

---

## 5. City-Level Heterogeneity

![City Heterogeneity](experiment_visuals/city_heterogeneity.png)

| City | Treat n | Ctrl n | Night Order Lift | Orders p-value | Δ Night Var. CM / User | CM p-value | Δ Total Var. CM / User (Night+Day) |
|---|---:|---:|---:|---:|---:|---:|---:|
| **Bengaluru** | 7,255 | 7,119 | +10.74% | `0.0057` | **−₹12.94** | `< 10⁻¹⁵` | +₹1.35 *(noisy)* |
| **Mumbai** | 6,387 | 6,254 | +18.12% | `0.00002` | **−₹12.55** | `< 10⁻¹⁵` | −₹10.27 |
| **Gurugram** | 3,729 | 3,798 | +21.88% | `0.00015` | **−₹10.58** | `< 10⁻¹⁵` | −₹5.52 |
| **Hyderabad** | 3,727 | 3,731 | +10.47% | `0.0558` | **−₹14.85** | `< 10⁻¹⁵` | −₹23.34 |

*Caveat:* Subgroup analyses are lower-powered and exploratory (multiple-testing risk). Still, **night variable CM impact is significantly negative in every single city** (`−₹10.58` to `−₹14.85/user`), leaving zero city where unconditional free delivery pays for itself.

---

## 6. Key Limitations & Causal Scope

1. **What the experiment *does* causally support:** Offering `₹0` vs `₹25` night delivery fee to individual users (with `₹15` day fee unchanged) increased 8-week night orders by `+14.85%`, strongly decayed over time (`p = 5.5 × 10⁻¹⁴`), and reduced short-run night variable contribution by `−₹12.73/assigned user`.
2. **What it does *not* support:**
   - **City-wide / market-level equilibrium (SUTVA):** Universal free delivery could strain rider supply, worsen ETAs, or change surge pricing — effects invisible in a 50/50 user-level A/B test.
   - **Long-run LTV (> 8 weeks):** Though Week 8 lift hit `0.00%`, we cannot formally rule out small future retention or daytime halo effects beyond the 8-week window.
   - **Fixed store-cost changes:** We cannot infer whether higher demand from a city-wide rollout would justify keeping fewer or more dark stores open (fixed store costs require store-level or geo-holdout testing).
   - **Conditional metrics:** Order-level AOV and buyer-only repeat rate reflect buyer-mix selection, not pure within-person treatment effects.
   - **Threshold/targeted promos untested:** This test evaluated *unconditional* `₹0` delivery on all basket sizes; a **minimum-order-value (MOV) threshold** (e.g., free delivery above ₹699) was not tested and could yield very different economics.

---

## 7. Business Recommendation

**STOP universal night free delivery immediately.**
- It fails both economically (**−₹12.73/user night variable CM; −₹7.75/user even including noisy day spillover**) and dynamically (**88% of the order lift evaporated by Weeks 7–8**, reaching `−0.03%` in Week 8).
- **Do not** roll it out universally or city-wide.
- **Recommended next test (if re-testing subsidies):** Run a tightly bounded experiment on **minimum-order-value (MOV) free delivery** (e.g., free delivery only on baskets ≥ ₹699–₹799) or **first-night-order-only acquisition vouchers** to lift AOV and target non-buyers rather than subsidising existing repeat buyers.
