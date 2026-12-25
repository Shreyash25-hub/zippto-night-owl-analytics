# Data Quality Report — Mandatory M1 (Phase 2)

This report documents the reproducible cleaning pipeline implemented in [load_data.py](../src/load_data.py) and [clean_data.py](../src/clean_data.py). Raw source files were never altered; raw `orders.csv` SHA-256 remains `edc4f4fe34450a0651fdc2e34a60a2aca5d440c7de36e5461391f58b191b643a`.

Machine-readable outputs:
- [data_quality_summary.csv](../exports/data_quality_summary.csv)
- `exports/duplicate_audit.csv` *(local audit artifact)*
- [city_standardisation_audit.csv](../exports/city_standardisation_audit.csv)
- `exports/refund_link_audit.csv` *(local audit artifact)*
- [other_quality_checks.csv](../exports/other_quality_checks.csv)

---

## 1. Issue-Level Summary Table (M1)

| Issue | Rows affected | Original problem | Fix | Before | After |
|---|---:|---|---|---|---|
| Duplicate `order_id` rows | 3,702 | 3,702 repeated `order_id` rows (all appearing exactly twice): 1,133 exact duplicates + 2,569 format-only equivalents (`city`/`source_system`/UTC-vs-IST representation); **0 semantic conflicts**. | Retained first occurrence using `keep="first"` after auditing all 3,702 pairs; saved `duplicate_audit.csv`. | 340,249 raw rows (336,547 unique IDs) | 336,547 unique order rows |
| Mixed UTC and IST timestamps | 102,224 | 102,224 raw rows from `legacy_pos` stamped in UTC (`'Z'` suffix) mixed with 238,025 IST-naive `app` rows. | Counted raw `'Z'` strings before parsing; converted UTC to `Asia/Kolkata` and localized naive `app` timestamps to `Asia/Kolkata`; preserved `created_at_raw`. | 102,224 UTC `'Z'` + 238,025 naive IST (10,087 true night & 7,424 true day UTC rows at risk of flip) | 0 mixed timezones; all 336,547 deduped rows in `Asia/Kolkata` IST |
| Inconsistent city spellings & whitespace | 102,359 | 13 raw city strings (aliases like `BLR`/`Bangalore`/`Bombay`/`Gurgaon`/`Hyd`, lowercase, and trailing spaces like `'bengaluru '` and `'hyderabad '`). | Explicit `strip().lower()` mapping into `city_clean` while preserving `city_original`; zero unknown values silently mapped. | 13 distinct raw city strings | 4 canonical cities (`Bengaluru`, `Mumbai`, `Gurugram`, `Hyderabad`); 101,238 deduped rows standardised |
| QA / test orders | 917 | 917 raw rows (900 deduped) flagged `is_test=True` with synthetic `customer_id = C_TEST_QA`, causing all orphan customer FKs and all `discount > gmv` anomalies. | Excluded `is_test=True` from business fact tables; preserved separately in `excluded_test_orders.parquet`. | 336,547 deduped rows incl. 900 test rows | 335,647 non-test business rows (900 test rows archived) |
| Refund negative ledger rows | 10,005 | 10,005 deduped `REFUNDED` negative rows (10,128 raw) suffixed `'-R'`, timestamped exactly **6.00 hours after** the original order. | Separated into `fact_refunds` (never counted as delivered orders); linked via `order_id` minus `'-R'` to parent delivered order's city, date, and night/day period. | Mixed with orders; 4,303 refunds cross night/day boundary at refund time | 100% (10,005 / 10,005) linked to original delivered orders |
| Cancelled orders | 8,661 | 8,661 non-test `CANCELLED` orders (no `delivered_minutes` by design). | Excluded from delivered-order business metrics per assignment definition; archived in `orders_cancelled.parquet`. | 335,647 non-test rows (all statuses) | 316,981 cleaned `DELIVERED` orders across 16 weeks |
| Test-order `discount > gmv` anomalies | 168 | 168 deduped test rows (160 `DELIVERED` + 8 `CANCELLED`) had `discount > gmv` — all exclusively inside `is_test=True` (`C_TEST_QA`). | Resolved automatically by test-order exclusion; verified 0 occurrences in cleaned delivered orders. | 168 deduped rows with `discount > gmv` (all `is_test=True`) | 0 cleaned delivered rows with `discount > gmv` |
| Orphan `customer_id` foreign keys | 900 | 900 deduped rows referenced `C_TEST_QA`, absent from `customers.csv` and `experiment_assignment.csv`. | Resolved automatically by test-order exclusion; verified 0 orphan FKs for customer, store, and rider on non-test data. | 900 orphan `customer_id` rows | 0 orphan FKs across customers, stores, and riders |

---

## 2. Detailed Validation by Cleaning Step

### A. Duplicate Orders (`raw_orders.duplicated(subset=["order_id"], keep="first")`)
- **Raw rows:** `340,249`
- **Unique `order_id` values:** `336,547`
- **Duplicate rows removed (`keep="first"`):** `3,702` (matches validation target `3,702`)
- Every repeated `order_id` appears **exact multiplicity = 2**.
- Breakdown of the 3,702 duplicate pairs:
  - **1,133** exact byte-identical pairs.
  - **2,569** format-only equivalent pairs — differing strictly on `city` (1,794 pairs), `created_at` (1,547 pairs), and `source_system` (1,547 pairs).
  - **0 semantic conflicts** after standardising `city_clean` and converting `created_at_ist` (maximum timestamp difference across all 3,702 pairs is `0` seconds!).
- Breakdown of removed duplicate rows: `DELIVERED`: 3,477 | `REFUNDED`: 123 | `CANCELLED`: 102 | `is_test=True`: 17 | UTC (`'Z'`): 1,087.
- **Resolution rule:** `keep="first"` is lossless for every business attribute because no pair conflicts semantically.

### B. Mixed UTC and IST Timestamps
- **Raw UTC (`'Z'`) count (before parsing):** `102,224` (matches validation target `102,224`)
- **Raw IST-naive (`app`) count:** `238,025`
- Exact 1:1 mapping verified: `legacy_pos` = 102,224 UTC `'Z'`, `app` = 238,025 IST-naive (0 mismatches).
- **Why timezone conversion matters around midnight:**
  - India Standard Time is **UTC+05:30**.
  - True night orders (`00:00–03:59 IST`) correspond to `18:30–22:29 UTC` on the *previous* UTC calendar date.
  - Leaving UTC strings unconverted would misclassify **10,087 true night rows** (including **8,835 delivered night orders since launch**) as Day, and misclassify **7,424 true day rows** (`00:00–03:59 UTC` = `05:30–09:29 IST`, including **3,329 delivered day orders since launch**) as Night!

### C. City Spelling Standardisation
| Raw Spelling (`city_original`) | Standardised (`city_clean`) | Raw Rows | Dedup Rows | Change Reason |
|---|---|---:|---:|---|
| `Bengaluru` | `Bengaluru` | 80,300 | 79,411 | no change |
| `bengaluru ` | `Bengaluru` | 11,624 | 11,500 | trailing whitespace + lowercase |
| `Bangalore` | `Bengaluru` | 11,578 | 11,470 | legacy alias / abbreviation |
| `BLR` | `Bengaluru` | 11,501 | 11,370 | legacy alias / abbreviation |
| `Gurugram` | `Gurugram` | 42,640 | 42,169 | no change |
| `Gurgaon` | `Gurugram` | 9,228 | 9,112 | legacy alias / abbreviation |
| `gurugram` | `Gurugram` | 9,088 | 8,983 | lowercase |
| `Hyderabad` | `Hyderabad` | 42,111 | 41,667 | no change |
| `hyderabad ` | `Hyderabad` | 9,041 | 8,945 | trailing whitespace + lowercase |
| `Hyd` | `Hyderabad` | 9,035 | 8,932 | legacy alias / abbreviation |
| `Mumbai` | `Mumbai` | 72,839 | 72,062 | no change |
| `Bombay` | `Mumbai` | 15,687 | 15,521 | legacy alias / abbreviation |
| `mumbai` | `Mumbai` | 15,577 | 15,405 | lowercase |

- Total changed: **102,359 raw rows** (**101,238 deduped rows**). Unknown unmapped cities: **0**.
- After cleaning, **0** non-test orders disagree with `customers.city`, `stores.city`, or `riders.city`.

### D. Test Orders (`is_test == True`)
- Raw test rows: **917** (`DELIVERED`: 886, `CANCELLED`: 31, `REFUNDED`: 0).
- Deduped test rows removed: **900** (`DELIVERED`: 870, `CANCELLED`: 30, `REFUNDED`: 0; 17 were duplicates).
- All 900 deduped test rows share `customer_id = 'C_TEST_QA'`.
- Preserved in `data/processed/excluded_test_orders.parquet`.

### E. Refunds (`status == "REFUNDED"`)
- Raw refund rows: **10,128** (123 duplicates removed).
- Deduped refund rows: **10,005** — **100%** carry the `'-R'` suffix and **100%** link 1:1 to a unique non-test `DELIVERED` order (`0` unmatched, `0` multi-refunds).
- 100% agreement with parent order on `customer_id`, `store_id`, `rider_id`, and `city_clean`.
- Refund magnitude: **108 full refunds** (within 1% of original GMV) and **9,897 partial refunds** (ratio `0.20` to `1.00`, median `0.60`).
- **Critical attribution finding (6-hour lag):** Every refund row is timestamped **exactly 6.00 hours after** its original delivered order. Attributing refunds by refund timestamp instead of parent order would shift **all 1,357 true night refunds** into Day (`06:00–09:59 IST`) and pull **2,946 true day refunds** (from `18:00–21:59 IST`) into Night (`00:00–03:59 IST`).
- Preliminary verification check (since launch, attributed to original order):
  - Night refund rate: **2.7188%** (1,357 refunds; 19 full, 1,338 partial)
  - Day refund rate: **1.8104%** (4,320 refunds; 44 full, 4,276 partial)

### F. Other Quality Checks (`other_quality_checks.csv`)
- Missing IDs (`order_id`, `customer_id`, `store_id`, `rider_id`): **0**
- Invalid IST timestamps: **0**
- Negative or zero GMV on non-refund rows: **0**
- Non-negative GMV on refund rows: **0**
- Negative discount or negative delivery fee: **0**
- `discount > gmv` on cleaned delivered orders: **0** (all **168** deduped occurrences were `is_test=True`: 160 `DELIVERED`, 8 `CANCELLED`)
- Missing or `<= 0` `delivered_minutes` on cleaned delivered orders: **0** (null strictly on `CANCELLED` and `REFUNDED`)
- Duplicate/invalid/missing experiment assignments: **0** (42,000 / 42,000 exact 1:1 coverage with `customers.csv`)
- Orphan foreign keys on non-test data (`customer_id`, `store_id`, `rider_id`): **0**

---

## 3. Row Reconciliation Funnel

| Stage | Row Count | Delta | Notes |
|---|---:|---:|---|
| Raw `orders.csv` | 340,249 | — | Immutable input (`raw_orders`) |
| After deduplication (`keep="first"`) | 336,547 | −3,702 | Saved `duplicate_audit.csv` |
| After removing `is_test = True` | 335,647 | −900 | Archived in `excluded_test_orders.parquet` |
| Separate `REFUNDED` ledger rows | 325,642 | −10,005 | Moved to `fact_refunds.parquet` (100% linked) |
| Exclude `CANCELLED` orders | **316,981** | −8,661 | Cleaned `DELIVERED` orders across all 16 weeks |
| Filter `>= 2026-09-28 00:00 IST` (since launch) | **173,726** | −143,255 | Weeks 9–16 (56 IST dates) |
| └ Night (`00:00–04:00 IST`) | **29,343** | — | 16.89% share (matches reference) |
| └ Day (`04:00–24:00 IST`) | **144,383** | — | 83.11% share |
