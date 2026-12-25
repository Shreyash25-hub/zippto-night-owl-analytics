# Data Dictionary — Zippto Night Owl (v1.1)

This document describes every source file and every column in the untouched raw dataset, plus key derived fields produced by the Phase 2 cleaning pipeline (`src/clean_data.py`). See `exports/data_inventory.csv` *(local audit artifact)* and [public_manifest.csv](../data/public/public_manifest.csv) for machine-readable row counts, schemas, and public aggregate metadata.

---

## 1. Source Files

### 1.1 `orders.csv` (340,249 raw rows × 15 columns)
SHA-256 prefix: `edc4f4fe34450a06` | Granularity: one raw event row per order/refund (contains 3,702 duplicate `order_id` rows)

| Column | Raw Type | Nulls (Raw) | Description & Observed Values | Key / Integrity Notes |
|---|---|---:|---|---|
| `order_id` | `str` | 0 | Unique order identifier (`O<7-digits>`) or refund identifier (`<order_id>-R`). | PK candidate after deduplicating 3,702 repeated IDs (336,547 unique). |
| `customer_id` | `str` | 0 | Synthetic customer identifier (`C<6-digits>`), or QA placeholder for test orders. | FK → `customers.customer_id` (900 deduped orphans = all `is_test=True`). |
| `store_id` | `str` | 0 | Store identifier (28 dark stores across 4 cities). | FK → `stores.store_id` (0 orphans). |
| `rider_id` | `str` | 0 | Synthetic rider identifier (`R<CITY><3-digits>`). | FK → `riders.rider_id` (0 orphans). |
| `city` | `str` | 0 | Raw city string with **13 variants** (aliases, lowercase, trailing whitespace). | Standardised to 4 canonical cities in `city_clean`. |
| `created_at` | `str` | 0 | Raw order/refund timestamp string: **102,224 UTC (`...Z`)** and **238,025 IST-naive**. | Preserved as `created_at_raw`; converted to `Asia/Kolkata` in `created_at_ist`. |
| `source_system` | `str` | 0 | Source system emitting row: `app` (238,025) or `legacy_pos` (102,224). | Exact 1:1 correspondence: `legacy_pos` ↔ `'Z'` UTC; `app` ↔ IST-naive. |
| `status` | `str` | 0 | Order status: `DELIVERED` (321,328), `REFUNDED` (10,128), `CANCELLED` (8,793). | Only `DELIVERED` non-test rows count as delivered orders. |
| `gmv` | `float64` | 0 | Gross merchandise value in INR. Negative strictly on `REFUNDED` rows (`-3,166.67` to `4,088.40` deduped). | Positive on all non-refund rows; negative on all 10,005 deduped refunds. |
| `discount` | `float64` | 0 | Promo discount in INR (`0.0` to `75.0`). | `min(15% × GMV, ₹75)` on non-test orders; 168 test rows have `discount > gmv`. |
| `delivery_fee` | `float64` | 0 | Delivery fee charged to customer in INR (`0.0`, `15.0`, `25.0`). | Always `0.0` on `REFUNDED` rows. |
| `promo_code` | `str` | 280,899 | Promo code applied: `SAVE15` (53,726), `NIGHT15` (5,624), or blank/null. | Null = no promo applied (exact 1:1 with `discount == 0`). |
| `promised_minutes` | `int64` | 0 | Promised delivery SLA in minutes (`10` or `15`). | Used to compute on-time % (`delivered_minutes <= promised_minutes`). |
| `delivered_minutes` | `float64` | 18,921 | Actual delivery duration in minutes (`4.0` to `27.0`). | Null strictly on `CANCELLED` and `REFUNDED` rows (0 nulls on `DELIVERED`). |
| `is_test` | `bool` | 0 | QA/test flag (`True`: 917 raw / 900 deduped; `False`: 339,332 raw). | Always excluded from business metrics and preserved separately. |

---

### 1.2 `customers.csv` (42,000 rows × 3 columns)
| Column | Raw Type | Nulls | Description |
|---|---|---:|---|
| `customer_id` | `str` | 0 | Primary key (synthetic 7-char ID). 42,000 unique. |
| `city` | `str` | 0 | Canonical city name (Bengaluru: 14,374; Mumbai: 12,641; Gurugram: 7,527; Hyderabad: 7,458). |
| `signup_date` | `str` | 0 | Customer signup date (`2025-06-30` to `2026-08-03`). |

### 1.3 `stores.csv` (28 rows × 3 columns)
| Column | Raw Type | Nulls | Description |
|---|---|---:|---|
| `store_id` | `str` | 0 | Primary key (28 store codes). 7 stores per city (28 total). |
| `city` | `str` | 0 | Canonical city name. |
| `night_enabled` | `bool` | 0 | `True` for 16 stores (4 per city); `False` for 12 stores (3 per city). |

### 1.4 `riders.csv` (240 rows × 2 columns)
| Column | Raw Type | Nulls | Description |
|---|---|---:|---|
| `rider_id` | `str` | 0 | Primary key (synthetic 7-char ID). 60 riders per city (240 total). |
| `city` | `str` | 0 | Canonical city name. |

### 1.5 `experiment_assignment.csv` (42,000 rows × 3 columns)
| Column | Raw Type | Nulls | Description |
|---|---|---:|---|
| `customer_id` | `str` | 0 | Primary key & FK → `customers.customer_id` (1:1 complete coverage, 0 duplicates). |
| `experiment_group` | `str` | 0 | `free_delivery` (21,098) or `control` (20,902). |
| `assigned_at` | `str` | 0 | Single assignment date: `2026-09-28` (launch day) for all 42,000 customers. |

### 1.6 `cost_rider_by_hour.csv` (24 rows × 2 columns)
| Column | Raw Type | Nulls | Description |
|---|---|---:|---|
| `hour` | `int64` | 0 | Primary key: IST hour of day (`0`–`23`). |
| `rider_cost_per_order` | `float64` | 0 | Rider payout per delivered order in INR: `₹58` (`00–03`), `₹42` (`04–05`, `22–23`), `₹34` (`06–21`). |

### 1.7 `cost_sheet.json` (4 keys)
| Key | Type | Value | Notes |
|---|---|---|---|
| `gross_margin_on_goods` | `float` | `0.22` | 22% gross margin on `(GMV - discount)`. |
| `packaging_cost_per_order` | `float` | `7.0` | ₹7.00 per delivered order. |
| `night_store_cost_per_store_per_night_inr` | `float` | `2300.0` | ₹2,300 per night-enabled store per night since launch (`00:00–04:00 IST`). |
| `notes` | `str` | — | Documents net revenue formula and store-night cost allocation rule. |

---

## 2. Key Derived Fields Created in Phase 2 (`src/clean_data.py`)

| Field | Table(s) | Definition |
|---|---|---|
| `created_at_raw` | `orders_deduped_all`, `fact_orders_delivered` | Untouched raw timestamp string copied from `orders.csv`. |
| `is_utc_raw` | `orders_deduped_all`, `fact_orders_delivered` | Boolean flag indicating raw `created_at` ended with literal `'Z'`. |
| `created_at_ist` | All processed order tables | Timezone-aware `datetime64[ns, Asia/Kolkata]` converted from UTC or localized from naive IST. |
| `city_original` | All processed order tables | Untouched raw city spelling from `orders.csv`. |
| `city_clean` | All processed order tables | Standardised canonical city (`Bengaluru`, `Mumbai`, `Gurugram`, `Hyderabad`). |
| `order_date_ist` | All processed order tables | IST calendar date (`YYYY-MM-DD`). |
| `order_hour_ist` | All processed order tables | IST hour (`0`–`23`). |
| `period` | All processed order tables | `night` for hours `00–03` (`00:00` incl. to `04:00` excl. IST); `day` for hours `04–23`. |
| `hour_band` | All processed order tables | Rider-cost-aligned IST band: `00-04 Night`, `04-06 Early Morning`, `06-10 Morning`, `10-16 Midday`, `16-22 Evening`, `22-24 Late Evening`. |
| `week` | All processed order tables | 1-indexed week starting Monday `2026-08-03 00:00 IST` (Weeks 1–16; launch = Week 9). |
| `is_since_launch` | All processed order tables | `True` when `created_at_ist >= 2026-09-28 00:00:00+05:30`. |
| `original_order_id` | `fact_refunds` | Base order ID obtained by stripping trailing `-R` from `refund_order_id`. |
| `refund_lag_hours` | `fact_refunds` | `(refund_created_at_ist - orig_created_at_ist)` in hours (always `6.00`). |
| `refund_gmv_ratio` | `fact_refunds` | `(-refund_gmv) / orig_gmv` (`0.20` to `1.00`, median `0.60`). |
| `refund_type` | `fact_refunds` | `full` (within 1% of `1.00`) or `partial` (`< 0.99`). |
