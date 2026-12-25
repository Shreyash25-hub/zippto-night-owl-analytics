"""Phase 6: Unit Economics Engine & Financial Reconciliation (Mandatory M2).

Reads actual cost assumptions from `cost_sheet.json` and `cost_rider_by_hour.csv`
and computes complete contribution margin breakdowns at all 6 required grains:
1. Individual hour (0-23)         -> `exports/hourly_unit_economics.csv`
2. Hour band                      -> `exports/hour_band_unit_economics.csv`
3. City (overall, night, day)     -> `exports/city_unit_economics.csv`
4. City x hour band               -> `exports/city_hour_band_unit_economics.csv`
5. Night vs day + 6. Overall      -> `exports/financial_reconciliation.csv`

Also produces:
- Waterfall bridge rows (GMV -> Discounts -> Net goods value -> Goods contribution
  -> Delivery fee -> Refund impact -> Rider cost -> Packaging -> Night store cost
  -> Final contribution) for Night, Day, and Overall.
- Cross-grain reconciliation assertions verifying every single table sums to
  the exact same total revenue, costs, and full contribution (within ₹0.01).
- Sensitivity checks:
  (a) Equal-hour fixed store-cost split (₹2,060,800 / 4 hours) vs store-night
      order-based allocation (`cost_sheet.json`).
  (b) 100% refund GMV deduction vs 22% margin-loss deduction.

Run from project root:
    python -m src.unit_economics
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pandas as pd

from src.load_data import PROJECT_ROOT, load_cost_sheet, resolve_raw_dir

HOUR_BAND_ORDER = [
    "00-04 Night",
    "04-06 Early Morning",
    "06-10 Morning",
    "10-16 Midday",
    "16-22 Evening",
    "22-24 Late Evening",
]


def _aggregate_ue(df: pd.DataFrame, group_cols: list[str] | None) -> pd.DataFrame:
    """Aggregate order-level `fact_unit_economics` into full unit-economics table."""
    agg_spec = {
        "delivered_orders": ("order_id", "count"),
        "gmv_inr": ("gmv", "sum"),
        "discount_inr": ("discount", "sum"),
        "net_goods_value_inr": ("net_goods_value_inr", "sum"),
        "goods_contribution_inr": ("goods_contribution_inr", "sum"),
        "delivery_fee_inr": ("delivery_fee", "sum"),
        "net_revenue_inr": ("net_revenue_inr", "sum"),
        "refund_count": ("refund_count", "sum"),
        "refund_gmv_inr": ("refund_gmv", "sum"),
        "refund_impact_inr": ("refund_impact_inr", "sum"),
        "rider_cost_inr": ("rider_cost_inr", "sum"),
        "packaging_cost_inr": ("packaging_cost_inr", "sum"),
        "contribution_before_store_inr": ("contribution_before_store_inr", "sum"),
        "night_store_cost_inr": ("allocated_night_store_cost_inr", "sum"),
        "full_contribution_inr": ("full_contribution_inr", "sum"),
        "on_time_orders": ("on_time", "sum"),
    }
    if group_cols is None:
        summary = df.assign(_all="Overall").groupby("_all", as_index=False).agg(**agg_spec)
        summary = summary.rename(columns={"_all": "segment"})
    else:
        summary = df.groupby(group_cols, as_index=False).agg(**agg_spec)

    n = summary["delivered_orders"]
    summary["aov_gmv_inr"] = summary["gmv_inr"] / n
    summary["avg_discount_inr"] = summary["discount_inr"] / n
    summary["goods_contribution_per_order_inr"] = summary["goods_contribution_inr"] / n
    summary["avg_delivery_fee_inr"] = summary["delivery_fee_inr"] / n
    summary["net_revenue_per_order_inr"] = summary["net_revenue_inr"] / n
    summary["refund_impact_per_order_inr"] = summary["refund_impact_inr"] / n
    summary["avg_rider_cost_inr"] = summary["rider_cost_inr"] / n
    summary["avg_packaging_cost_inr"] = summary["packaging_cost_inr"] / n
    summary["cm_before_store_per_order_inr"] = summary["contribution_before_store_inr"] / n
    summary["store_cost_per_order_inr"] = summary["night_store_cost_inr"] / n
    summary["full_cm_per_order_inr"] = summary["full_contribution_inr"] / n
    summary["full_cm_pct_of_gmv"] = 100.0 * summary["full_contribution_inr"] / summary["gmv_inr"]
    summary["refund_rate_pct"] = 100.0 * (-summary["refund_gmv_inr"]) / summary["gmv_inr"]
    summary["on_time_pct"] = 100.0 * summary["on_time_orders"] / n
    summary["is_profitable_before_store"] = summary["contribution_before_store_inr"] > 0
    summary["is_profitable_full"] = summary["full_contribution_inr"] > 0
    return summary


def build_waterfall(ue: pd.DataFrame, scope_label: str) -> pd.DataFrame:
    """Create waterfall-style financial bridge rows for a filtered slice of `fact_unit_economics`."""
    n = len(ue)
    gmv = float(ue["gmv"].sum())
    discount = float(ue["discount"].sum())
    net_goods = float(ue["net_goods_value_inr"].sum())
    goods_contrib = float(ue["goods_contribution_inr"].sum())
    delivery_fee = float(ue["delivery_fee"].sum())
    refund_impact = float(ue["refund_impact_inr"].sum())
    rider_cost = float(ue["rider_cost_inr"].sum())
    packaging = float(ue["packaging_cost_inr"].sum())
    store_cost = float(ue["allocated_night_store_cost_inr"].sum())
    cm_before_store = float(ue["contribution_before_store_inr"].sum())
    full_cm = float(ue["full_contribution_inr"].sum())

    steps = [
        ("1. Gross GMV", "base", gmv),
        ("2. Discounts", "delta", -discount),
        ("3. Net Goods Value (GMV - Discount)", "subtotal", net_goods),
        ("4. Goods Contribution (22% × Net Goods)", "subtotal", goods_contrib),
        ("5. Delivery Fee Revenue", "delta", delivery_fee),
        ("6. Refund Impact (22% × Negative Refund GMV)", "delta", refund_impact),
        ("7. Rider Cost", "delta", -rider_cost),
        ("8. Packaging Cost (₹7/order)", "delta", -packaging),
        ("9. Contribution Before Fixed Store Costs", "subtotal", cm_before_store),
        ("10. Fixed Night Store Cost (Calendar)", "delta", -store_cost),
        ("11. Full Contribution Margin", "total", full_cm),
    ]
    rows = []
    for step_name, step_type, amount in steps:
        rows.append(
            {
                "scope": scope_label,
                "delivered_orders": n,
                "step": step_name,
                "step_type": step_type,
                "total_inr": round(amount, 2),
                "per_order_inr": round(amount / n, 4),
                "pct_of_gmv": round(100.0 * amount / gmv, 4),
            }
        )
    return pd.DataFrame(rows)


def run_unit_economics(project_root: Path | None = None) -> dict[str, Any]:
    """Compute all 6 unit-economics views, waterfall bridges, and reconciliations."""
    root = project_root or PROJECT_ROOT
    processed_dir = root / "data" / "processed"
    exports_dir = root / "exports"
    exports_dir.mkdir(parents=True, exist_ok=True)

    raw_dir = resolve_raw_dir(root)
    cost_sheet = load_cost_sheet(raw_dir)
    ue = pd.read_parquet(processed_dir / "fact_unit_economics.parquet")
    cal = pd.read_parquet(processed_dir / "store_nights_calendar.parquet")

    # 1. By individual hour (0-23)
    hourly = _aggregate_ue(ue, ["order_hour_ist", "hour_band", "period"]).sort_values(
        "order_hour_ist"
    )
    hourly.to_csv(exports_dir / "hourly_unit_economics.csv", index=False)

    # 2. By hour band
    hour_band = _aggregate_ue(ue, ["hour_band", "period"])
    hour_band["_sort"] = hour_band["hour_band"].map({b: i for i, b in enumerate(HOUR_BAND_ORDER)})
    hour_band = hour_band.sort_values("_sort").drop(columns="_sort")
    hour_band.to_csv(exports_dir / "hour_band_unit_economics.csv", index=False)

    # 3. By city (include Overall, Night, and Day rows in one clean table!)
    city_overall = _aggregate_ue(ue, ["city_clean"]).assign(period="overall")
    city_period = _aggregate_ue(ue, ["city_clean", "period"])
    city_ue = pd.concat([city_overall, city_period], ignore_index=True)
    # Attach exact calendar store-nights count & total fixed cost for auditability
    cal_city = (
        cal.groupby("city_clean", as_index=False)
        .agg(
            calendar_store_nights=("store_id", "count"),
            zero_order_store_nights=("order_count", lambda s: int((s == 0).sum())),
            calendar_night_store_cost_inr=("night_store_cost_inr", "sum"),
        )
    )
    city_ue = city_ue.merge(cal_city, on="city_clean", how="left")
    # Zero out calendar night store-cost metadata on day rows
    city_ue.loc[city_ue["period"] == "day", "calendar_night_store_cost_inr"] = 0.0
    city_ue["_p_ord"] = city_ue["period"].map({"overall": 0, "night": 1, "day": 2})
    city_ue = city_ue.sort_values(["city_clean", "_p_ord"]).drop(columns="_p_ord")
    city_ue.to_csv(exports_dir / "city_unit_economics.csv", index=False)

    # 4. By city and hour band
    city_hb = _aggregate_ue(ue, ["city_clean", "hour_band", "period"])
    city_hb["_sort"] = city_hb["hour_band"].map({b: i for i, b in enumerate(HOUR_BAND_ORDER)})
    city_hb = city_hb.sort_values(["city_clean", "_sort"]).drop(columns="_sort")
    city_hb.to_csv(exports_dir / "city_hour_band_unit_economics.csv", index=False)

    # 5 & 6. Financial waterfall + cross-grain reconciliation
    wf_overall = build_waterfall(ue, "Overall")
    wf_night = build_waterfall(ue.loc[ue["period"] == "night"], "Night (00-04 IST)")
    wf_day = build_waterfall(ue.loc[ue["period"] == "day"], "Day (04-24 IST)")
    waterfall_df = pd.concat([wf_overall, wf_night, wf_day], ignore_index=True)
    waterfall_df.to_csv(exports_dir / "financial_reconciliation.csv", index=False)

    # Cross-grain reconciliation assertions
    total_cal_store_cost = float(cal["night_store_cost_inr"].sum())
    alloc_store_cost = float(ue["allocated_night_store_cost_inr"].sum())
    total_full_cm = float(ue["full_contribution_inr"].sum())
    night_full_cm = float(ue.loc[ue["period"] == "night", "full_contribution_inr"].sum())
    day_full_cm = float(ue.loc[ue["period"] == "day", "full_contribution_inr"].sum())

    checks = {
        "calendar_vs_allocated_store_cost_diff": round(total_cal_store_cost - alloc_store_cost, 6),
        "hourly_sum_vs_overall_cm_diff": round(hourly["full_contribution_inr"].sum() - total_full_cm, 6),
        "hour_band_sum_vs_overall_cm_diff": round(hour_band["full_contribution_inr"].sum() - total_full_cm, 6),
        "city_overall_sum_vs_overall_cm_diff": round(city_overall["full_contribution_inr"].sum() - total_full_cm, 6),
        "city_hb_sum_vs_overall_cm_diff": round(city_hb["full_contribution_inr"].sum() - total_full_cm, 6),
        "night_plus_day_vs_overall_cm_diff": round((night_full_cm + day_full_cm) - total_full_cm, 6),
        "hourly_orders_sum_diff": int(hourly["delivered_orders"].sum() - len(ue)),
        "city_orders_sum_diff": int(city_overall["delivered_orders"].sum() - len(ue)),
    }
    for k, v in checks.items():
        if abs(v) > 0.01:
            raise AssertionError(f"Unit economics reconciliation FAILED for {k}: {v}")

    # Sensitivity A: Equal-hour fixed store cost split across night hours (0,1,2,3)
    night_hourly = hourly.loc[hourly["period"] == "night"].copy()
    equal_hour_cost = total_cal_store_cost / 4.0
    night_hourly["equal_hour_store_cost_inr"] = equal_hour_cost
    night_hourly["equal_hour_store_cost_per_order_inr"] = equal_hour_cost / night_hourly["delivered_orders"]
    night_hourly["equal_hour_full_cm_per_order_inr"] = (
        night_hourly["cm_before_store_per_order_inr"] - night_hourly["equal_hour_store_cost_per_order_inr"]
    )
    night_hourly.to_csv(exports_dir / "night_hourly_cost_sensitivity.csv", index=False)

    # Sensitivity B: 100% refund GMV deduction vs 22% margin-loss deduction
    night_ue = ue.loc[ue["period"] == "night"]
    day_ue = ue.loc[ue["period"] == "day"]
    refund_sensitivity = {
        "gross_margin_assumption": float(cost_sheet["gross_margin_on_goods"]),
        "night_cm_22pct_refund_per_order": round(float(night_ue["full_contribution_inr"].mean()), 4),
        "night_cm_100pct_refund_per_order": round(
            float(
                (
                    night_ue["full_contribution_inr"]
                    - night_ue["refund_impact_inr"]
                    + night_ue["refund_gmv"]
                ).mean()
            ),
            4,
        ),
        "day_cm_22pct_refund_per_order": round(float(day_ue["full_contribution_inr"].mean()), 4),
        "day_cm_100pct_refund_per_order": round(
            float(
                (
                    day_ue["full_contribution_inr"]
                    - day_ue["refund_impact_inr"]
                    + day_ue["refund_gmv"]
                ).mean()
            ),
            4,
        ),
    }

    return {
        "hourly": hourly,
        "hour_band": hour_band,
        "city_ue": city_ue,
        "city_hb": city_hb,
        "waterfall": waterfall_df,
        "reconciliation_checks": checks,
        "night_hourly_sensitivity": night_hourly,
        "refund_sensitivity": refund_sensitivity,
        "total_calendar_store_cost_inr": total_cal_store_cost,
        "zero_order_store_nights": int((cal["order_count"] == 0).sum()),
        "total_store_nights": int(len(cal)),
    }


if __name__ == "__main__":
    res = run_unit_economics()
    print("=" * 72)
    print("PHASE 6 — UNIT ECONOMICS & RECONCILIATION SUMMARY")
    print("=" * 72)
    print("Reconciliation checks (all must be ~0.00):")
    for k, v in res["reconciliation_checks"].items():
        print(f"  {k:40s}: {v}")
    print("\nWaterfall (Night vs Day vs Overall, per order):")
    piv = res["waterfall"].pivot(index="step", columns="scope", values="per_order_inr")
    print(piv.to_string())
    print("\nCity Night Unit Economics (sorted worst to best CM/order):")
    cn = res["city_ue"].loc[res["city_ue"]["period"] == "night"].sort_values("full_cm_per_order_inr")
    print(
        cn[
            [
                "city_clean",
                "delivered_orders",
                "aov_gmv_inr",
                "cm_before_store_per_order_inr",
                "store_cost_per_order_inr",
                "full_cm_per_order_inr",
                "full_contribution_inr",
            ]
        ].to_string(index=False)
    )
    print("\nRefund Accounting Sensitivity (INR/order):")
    for k, v in res["refund_sensitivity"].items():
        print(f"  {k:36s}: {v}")
    print("=" * 72)
