# Initial Data Quality Report (Phase 1 — Raw Inspection)

This report summarises raw-data findings captured **before** cleaning, using read-only inspection of the untouched source files in the project root directory. Full machine-readable metadata is kept locally in `exports/data_inventory.csv` *(local audit artifact)*; public aggregate metadata is in [public_manifest.csv](../data/public/public_manifest.csv).

---

## 1. Source File Inventory Summary

| Filename | Size | Rows | Cols | Missing Values | Exact Dup Rows | PK Dup Rows | Date Range |
|---|---:|---:|---:|---:|---:|---:|---|
| `orders.csv` | 36.92 MB | 340,249 | 15 | 299,820 (`promo_code`: 280,899; `delivered_minutes`: 18,921) | 1,133 | 3,702 (`order_id`) | `2026-08-03` to `2026-11-23` (IST; refunds spill into Nov 23) |
| `customers.csv` | 1.17 MB | 42,000 | 3 | 0 | 0 | 0 (`customer_id`) | `2025-06-30` to `2026-08-03` (`signup_date`) |
| `stores.csv` | 628 B | 28 | 3 | 0 | 0 | 0 (`store_id`) | N/A |
| `riders.csv` | 4.09 KB | 240 | 2 | 0 | 0 | 0 (`rider_id`) | N/A |
| `experiment_assignment.csv` | 1.26 MB | 42,000 | 3 | 0 | 0 | 0 (`customer_id`) | `2026-09-28` (`assigned_at`, all rows) |
| `cost_rider_by_hour.csv` | 208 B | 24 | 2 | 0 | 0 | 0 (`hour`) | N/A |
| `cost_sheet.json` | 324 B | 4 keys | 2 | 0 | 0 | 0 | Static config |

Raw `orders.csv` SHA-256: `edc4f4fe34450a0651fdc2e34a60a2aca5d440c7de36e5461391f58b191b643a`.

---

## 2. Key Issues Spotted in Raw Data

1. **Duplicate `order_id` rows (3,702 rows):**
   - `340,249` raw rows vs `336,547` unique `order_id` values.
   - Only `1,133` are byte-for-byte identical; the remaining `2,569` pairs differ in raw formatting (`city` spelling, `source_system`, and UTC vs IST timestamp representation).
2. **Mixed UTC and IST timestamps (102,224 UTC rows):**
   - Every `legacy_pos` row (`102,224`) uses UTC ISO-8601 format ending in `'Z'` (format: `YYYY-MM-DDTHH:MM:SSZ`).
   - Every `app` row (`238,025`) uses timezone-naive IST strings (format: `YYYY-MM-DD HH:MM:SS`).
   - Zero rows contain numeric offsets (`+HH:MM`/`-HH:MM`) and zero timestamps fail parsing.
3. **Inconsistent city spellings & trailing spaces (13 raw strings, 102,359 raw rows affected):**
   - Four canonical cities appear under 13 variants, including trailing spaces (`'bengaluru '`, `'hyderabad '`), lowercase (`'mumbai'`, `'gurugram'`), abbreviations (`'BLR'`, `'Hyd'`), and legacy names (`'Bangalore'`, `'Bombay'`, `'Gurgaon'`).
4. **QA / test orders (`is_test = True`: 917 raw rows):**
   - Present across `DELIVERED` (886) and `CANCELLED` (31); none in `REFUNDED` (0).
   - Uses synthetic `customer_id = 'C_TEST_QA'`, absent from `customers.csv` and `experiment_assignment.csv`.
   - Also accounts for **100%** of `discount > gmv` anomalies.
5. **Negative refund ledger rows (`status = REFUNDED`: 10,128 raw rows):**
   - Stored inside `orders.csv` with negative `gmv`, `-R` suffix on `order_id`, zero `discount`/`delivery_fee`, and null `delivered_minutes`.
   - Timestamped **exactly 6.00 hours after** the original delivered order, which causes night orders to carry daytime refund timestamps and evening orders to carry nighttime refund timestamps.
6. **Clean dimension & experiment tables:**
   - Zero nulls, zero duplicates, complete 1:1 coverage between `customers.csv` (42,000) and `experiment_assignment.csv` (42,000), and balanced city structure (7 stores & 60 riders per city; 4 night-enabled stores per city = 16 night-enabled stores total).

---

## 3. Structural Observation on Date Span

- `DELIVERED` orders span **strictly 16 full weeks (112 IST dates)**: `2026-08-03` to `2026-11-22` (IST).
- Post-launch window (Weeks 9–16) spans **strictly 8 full weeks (56 IST dates)**: `2026-09-28` to `2026-11-22`.
- The 36 rows on `2026-11-23` (early morning IST) are exclusively `REFUNDED` rows linked to Week 16 (`2026-11-22`) evening delivered orders.
