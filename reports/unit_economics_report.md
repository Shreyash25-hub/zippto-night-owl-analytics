# Unit Economics & Financial Reconciliation Report — Mandatory M2 (Phase 6)

All assumptions were loaded programmatically from `cost_sheet.json` and `cost_rider_by_hour.csv` — zero hardcoded parameters. Full exported tables:
- [hourly_unit_economics.csv](../exports/hourly_unit_economics.csv)
- [hour_band_unit_economics.csv](../exports/hour_band_unit_economics.csv)
- [city_unit_economics.csv](../exports/city_unit_economics.csv)
- [city_hour_band_unit_economics.csv](../exports/city_hour_band_unit_economics.csv)
- [financial_reconciliation.csv](../exports/financial_reconciliation.csv)
- [night_hourly_cost_sensitivity.csv](../exports/night_hourly_cost_sensitivity.csv)

---

## 1. Cost Model Parameters & Store-Night Calendar Verification

- **Gross margin on goods (`gross_margin_on_goods`):** `22%` of `(GMV − discount)`
- **Packaging cost (`packaging_cost_per_order`):** `₹7.00` per delivered order
- **Rider cost (`cost_rider_by_hour.csv`):** `₹58.00` (`00–03 IST`), `₹42.00` (`04–05`, `22–23 IST`), `₹34.00` (`06–21 IST`)
- **Fixed night store cost (`night_store_cost_per_store_per_night_inr`):** `₹2,300.00` per night-enabled store per calendar night since launch (`00:00–04:00 IST`)
- **Calendar store-nights check (`store_nights_calendar`):**
  - Night-enabled stores: **16** (4 per city in Bengaluru, Mumbai, Gurugram, Hyderabad)
  - Post-launch calendar nights (`2026-09-28` to `2026-11-22`): **56** (Weeks 9–16)
  - Total calendar store-nights: `16 × 56` = **896 store-nights**
  - Zero-order store-nights: **0** (every store-night recorded 10 to 66 orders; median 31, mean 32.75)
  - Total fixed night store cost: `896 × ₹2,300` = **₹2,060,800.00** (`₹515,200.00` per city)
  - Non-night-enabled stores fulfilling night orders: **0**

> **Cross-grain reconciliation:** All 8 automated reconciliation assertions (calendar vs allocated fixed cost, hourly sum, hour-band sum, city overall sum, city × hour-band sum, night+day vs overall, and order counts) equal **0.00** difference.

---

## 2. Executive Financial Waterfall (Since Launch: Weeks 9–16)

| Financial Bridge Step | Night (`00–04 IST`) Total | Night / Order | Day (`04–24 IST`) Total | Day / Order | Overall Total | Overall / Order |
|---|---:|---:|---:|---:|---:|---:|
| Delivered Orders | 29,343 | — | 144,383 | — | 173,726 | — |
| 1. Gross GMV | ₹13,940,154.26 | ₹475.08 | ₹83,063,651.18 | ₹575.30 | ₹97,003,805.44 | ₹558.37 |
| 2. Discounts | −₹318,078.94 | −₹10.84 | −₹1,693,106.82 | −₹11.73 | −₹2,011,185.76 | −₹11.58 |
| 3. Net Goods Value (`GMV − Discount`) | ₹13,622,075.32 | ₹464.24 | ₹81,370,544.36 | ₹563.57 | ₹94,992,619.68 | ₹546.80 |
| 4. Goods Contribution (`22% × Net Goods`) | ₹2,996,856.57 | ₹102.13 | ₹17,901,519.76 | ₹123.99 | ₹20,898,376.33 | ₹120.30 |
| 5. Delivery Fee Revenue | ₹339,725.00 | ₹11.58 | ₹2,165,745.00 | ₹15.00 | ₹2,505,470.00 | ₹14.42 |
| 6. Refund Impact (`22% × Neg. Refund GMV`) | −₹83,379.62 | −₹2.84 | −₹330,832.21 | −₹2.29 | −₹414,211.83 | −₹2.38 |
| 7. Rider Cost | −₹1,701,894.00 | −₹58.00 | −₹5,026,270.00 | −₹34.81 | −₹6,728,164.00 | −₹38.73 |
| 8. Packaging Cost (`₹7/order`) | −₹205,401.00 | −₹7.00 | −₹1,010,681.00 | −₹7.00 | −₹1,216,082.00 | −₹7.00 |
| **9. Contribution Before Fixed Store Costs** | **₹1,345,906.95** | **+₹45.87** | **₹13,699,481.55** | **+₹94.88** | **₹15,045,388.50** | **+₹86.60** |
| 10. Fixed Night Store Cost (`896 × ₹2,300`) | −₹2,060,800.00 | −₹70.23 | ₹0.00 | ₹0.00 | −₹2,060,800.00 | −₹11.86 |
| **11. Full Contribution Margin** | **−₹714,893.05** | **−₹24.36** | **₹13,699,481.55** | **+₹94.88** | **₹12,984,588.50** | **+₹74.74** |

> **Critical distinction:** Do not confuse **delivery-fee economics** (`₹11.58` fee vs `₹58.00` rider = `−₹46.42`) or **variable CM before fixed store costs** (`+₹45.87/order`) with **full contribution margin** (`−₹24.36/order`).

---

## 3. Core Answers

### Are night orders contribution-positive?
- **Variable basis (before fixed dark-store overhead): YES** — `+₹45.87/order` (`+₹1.35M` total across 29,343 orders).
- **Full economic basis (including ₹2,060,800 fixed night store cost): NO** — **`−₹24.36/order` (`−₹714,893.05` total, −5.13% of GMV)**.
- Break-even volume at current unit contribution (`₹45.87/order`) requires **~50.1 orders per store-night** (vs current **32.75** orders/store-night) — a **+53% density increase** or a corresponding reduction in night-enabled store footprint/fixed costs.

### What is the impact of fixed night store costs?
Fixed store costs (`₹2,060,800`) swing Night Owl from **+₹1.35M profit to −₹0.71M loss** — a **`−₹70.23/order` drag** (more than 1.5× the entire variable contribution per order).

---

## 4. City-Level Night Unit Economics (Worst → Best per Order)

Each city operates 4 night-enabled stores × 56 nights = **224 store-nights (`₹515,200` fixed cost)**.

| City | Night Orders | Orders / Store-Night | AOV | CM Before Store / Order | Fixed Store / Order | Full CM / Order | Total Night Full CM | Break-Even Orders / Store-Night |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| **Hyderabad** | 5,061 | 22.6 | ₹478.21 | +₹47.12 | −₹101.80 | **−₹54.67** | −₹276,700.42 | 48.8 |
| **Gurugram** | 5,239 | 23.4 | ₹471.39 | +₹44.85 | −₹98.34 | **−₹53.49** | **−₹280,221.90** | 51.3 |
| **Mumbai** | 8,973 | 40.1 | ₹472.94 | +₹45.08 | −₹57.42 | **−₹12.34** | −₹110,717.87 | 51.0 |
| **Bengaluru** | 10,070 | 45.0 | ₹477.32 | +₹46.47 | −₹51.16 | **−₹4.69** | −₹47,252.86 | 49.5 |

**Key takeaway:** Variable margins are virtually identical across cities (`+₹44.85` to `+₹47.12/order`). The problem in **Hyderabad and Gurugram (77.9% of total night losses!)** is **low store density** — cutting 2 of 4 night stores per city (if demand can be served) would push remaining stores toward ~45–47 orders/store-night, near break-even.

---

## 5. Hour-Band & Individual Hour Breakdown

| Hour Band | Period | Orders | AOV | Rider Cost / Order | Refund Rate | On-Time % | CM Before Store / Order | Full CM / Order | Total Full CM |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `00-04 Night` | night | 29,343 | ₹475.08 | ₹58.00 | 2.72% | 80.31% | +₹45.87 | **−₹24.36** | −₹714,893.05 |
| `06-10 Morning` | day | 14,529 | ₹573.72 | ₹34.00 | 1.92% | 66.56% | +₹95.23 | +₹95.23 | +₹1,383,539.73 |
| `10-16 Midday` | day | 46,520 | ₹577.36 | ₹34.00 | 1.86% | 66.98% | +₹96.07 | +₹96.07 | +₹4,469,398.68 |
| `16-22 Evening` | day | 68,678 | ₹574.20 | ₹34.00 | 1.75% | 66.16% | +₹95.54 | +₹95.54 | +₹6,561,441.15 |
| `22-24 Late Evening` | day | 14,656 | ₹575.48 | ₹42.00 | 1.85% | 67.34% | +₹87.68 | +₹87.68 | +₹1,285,102.00 |

*(Hours `04:00–05:59 IST` have 0 delivered orders — stores are closed between Night Owl shutdown and morning opening.)*

### Night Hourly Sensitivity: Order-Based vs Equal-Hour Fixed Cost Allocation

| IST Hour | Orders | % of Night Orders | Refund Rate | Order-Based Full CM / Order (`cost_sheet.json`) | Equal-Hour Fixed Cost / Order (`₹515,200 / hr`) | Equal-Hour Full CM / Order |
|---:|---:|---:|---:|---:|---:|---:|
| `00:00` | 12,281 | 41.9% | 2.80% | −₹24.17 | −₹41.95 | **+₹3.97** |
| `01:00` | 8,796 | 30.0% | 2.47% | −₹24.41 | −₹58.57 | **−₹12.95** |
| `02:00` | 5,303 | 18.1% | 2.65% | −₹24.32 | −₹97.15 | **−₹50.99** |
| `03:00` | 2,963 | 10.1% | **3.26%** | **−₹25.10** | −₹173.88 | **−₹128.06** |

> **Operational insight:** Under order-based allocation, all 4 night hours look uniformly unprofitable (~`−₹24` to `−₹25`). Under equal-hour allocation (relevant *if* night shift costs scale with operating hours), **`00:00–01:00` is profitable (+₹3.97/order)** while **`02:00–04:00` carries only 28.2% of volume yet consumes 50% of operating hours** — with `03:00–04:00` also showing the worst refund rate (3.26%). Verify whether the `₹2,300` store-night cost is a flat shift fee or divisible by hour before cutting closing hours.

---

## 6. Refund Accounting Sensitivity Check

| Refund Accounting Rule | Night Full CM / Order | Day Full CM / Order |
|---|---:|---:|
| **Canonical (`cost_sheet.json` / assignment):** 22% margin loss on negative refund GMV | **−₹24.36** | **+₹94.88** |
| **Conservative stress test:** 100% full refund GMV loss (e.g., perished/unrecoverable goods) | **−₹34.44** | **+₹86.76** |

Even under the conservative 100% loss stress test, the strategic conclusion is identical: **Day remains highly profitable (+₹86.76/order) while Night deepens to −₹34.44/order.**
