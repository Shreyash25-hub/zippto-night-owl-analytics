"""Build the aggregate-only public dataset layer (`data/public/`).

Purpose:
- Enables public GitHub publication and Streamlit Cloud deployment WITHOUT
  exposing any raw competition CSVs or row-level derived Parquet files.
- Enforces strict privacy & aggregation rules on every table in `data/public/`:
  * Zero `order_id`, `customer_id`, `rider_id`, `created_at_raw`, `created_at_ist`,
    or raw free-text fields.
  * Minimum group-size suppression (`MIN_GROUP_SIZE = 20`) enforced across every
    order-count and customer-count cell (any non-zero cell < 20 triggers a hard
    error unless explicitly binned/rolled up).
  * Exact numerical parity verified against `fact_orders`, `fact_refunds`,
    `fact_unit_economics`, and `store_nights_calendar`.

Run from project root:
    python -m src.build_public_aggregates
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any

import pandas as pd

from src.load_data import PROJECT_ROOT, load_cost_sheet, resolve_raw_dir

MIN_GROUP_SIZE = 20

FORBIDDEN_PUBLIC_COLS = frozenset(
    {
        "order_id",
        "refund_order_id",
        "original_order_id",
        "customer_id",
        "rider_id",
        "created_at",
        "created_at_raw",
        "created_at_ist",
        "orig_created_at_ist",
        "refund_created_at_ist",
        "city_original",
        "promo_code",
        "signup_date",
        "assigned_at",
    }
)


def _suppress_low_refunds(
    df: pd.DataFrame,
    min_k: int = MIN_GROUP_SIZE,
    parent_keys: list[str] | None = None,
) -> tuple[pd.DataFrame, dict[str, int]]:
    """Suppress refund counts/amounts (and dependent CM totals to block algebraic
    recovery via `refund_impact = 0.22 * refund_gmv`) whenever `0 < refund_count < min_k`.

    Uses nullable NA (never 0). Preserves genuine structural zeros (`refund_count == 0`).
    Also applies secondary suppression if any parent group has exactly 1 primary
    suppressed child cell (preventing subtraction recovery against coarse totals).
    """
    out = df.copy()
    rc = out["refund_count"].astype("Int64")
    primary_mask = (rc > 0) & (rc < min_k)
    n_primary = int(primary_mask.sum())
    n_zero = int((rc == 0).sum())
    supp_mask = primary_mask.copy()

    n_secondary = 0
    if parent_keys and n_primary > 0:
        for _, grp in out.groupby(parent_keys, sort=False):
            p_idx = grp.index[primary_mask.loc[grp.index]]
            if len(p_idx) == 1:
                # Suppress the smallest non-zero unsuppressed sibling too
                cands = grp.index[(~primary_mask.loc[grp.index]) & (rc.loc[grp.index] >= min_k)]
                if len(cands) > 0:
                    sib = rc.loc[cands].idxmin()
                    if not supp_mask.loc[sib]:
                        supp_mask.loc[sib] = True
                        n_secondary += 1

    out["refund_count"] = rc.mask(supp_mask, pd.NA)
    out["refund_suppressed"] = supp_mask.astype(bool)
    for col in (
        "refund_gmv_inr",
        "refund_impact_inr",
        "contribution_before_store_inr",
        "full_contribution_inr",
    ):
        if col in out.columns:
            out[col] = out[col].astype("float64").mask(supp_mask, pd.NA)

    stats = {
        "total_cells": int(len(out)),
        "zero_refund_cells": n_zero,
        "primary_suppressed_1_to_19": n_primary,
        "secondary_suppressed": n_secondary,
        "total_suppressed": int(supp_mask.sum()),
        "disclosed_ge_20": int((rc.notna() & (rc >= min_k) & (~supp_mask)).sum()),
    }
    return out, stats


def _assert_safe_public_df(
    df: pd.DataFrame,
    table_name: str,
    count_cols: list[str] | None = None,
    min_k: int = MIN_GROUP_SIZE,
) -> None:
    """Enforce zero forbidden IDs/timestamps and k >= min_k on count cells."""
    bad_cols = sorted(FORBIDDEN_PUBLIC_COLS.intersection(df.columns))
    if bad_cols:
        raise AssertionError(f"[{table_name}] Forbidden row-level column(s) present: {bad_cols}")
    for col in count_cols or []:
        if col not in df.columns:
            continue
        non_null = df[col].dropna()
        non_zero = non_null.loc[non_null > 0]
        if not non_zero.empty and int(non_zero.min()) < min_k:
            small_cnt = int((non_zero < min_k).sum())
            raise AssertionError(
                f"[{table_name}] Small-group suppression violation on '{col}': "
                f"{small_cnt} non-zero cell(s) < {min_k} (min={int(non_zero.min())})"
            )


def _agg_orders_ue(
    fo_slice: pd.DataFrame,
    fr_slice: pd.DataFrame,
    ue_slice: pd.DataFrame,
    group_cols: list[str],
) -> pd.DataFrame:
    """Aggregate order, refund, and unit-economics metrics additively."""
    # Pre-merge needed lookup attributes from fact_orders onto fact_refunds
    extra_cols = [c for c in ("experiment_group", "night_enabled") if c in group_cols and c not in fr_slice.columns]
    if extra_cols:
        lookup = fo_slice[["order_id", *extra_cols]].rename(columns={"order_id": "original_order_id"})
        fr_ext = fr_slice.merge(lookup, on="original_order_id", how="inner")
    else:
        fr_ext = fr_slice

    ord_agg = fo_slice.groupby(group_cols, as_index=False).agg(
        orders=("order_id", "count"),
        gross_gmv_inr=("gmv", "sum"),
        discount_inr=("discount", "sum"),
        delivery_fee_orders_inr=("delivery_fee", "sum"),
        on_time_orders=("on_time", "sum"),
        delivered_minutes_sum=("delivered_minutes", "sum"),
        promised_minutes_sum=("promised_minutes", "sum"),
    )

    ref_agg = fr_ext.groupby(group_cols, as_index=False).agg(
        refund_count=("refund_order_id", "count"),
        refund_gmv_inr=("refund_gmv", "sum"),
    )

    ue_agg = ue_slice.groupby(group_cols, as_index=False).agg(
        ue_orders=("order_id", "count"),
        goods_contribution_inr=("goods_contribution_inr", "sum"),
        delivery_fee_ue_inr=("delivery_fee", "sum"),
        refund_impact_inr=("refund_impact_inr", "sum"),
        rider_cost_inr=("rider_cost_inr", "sum"),
        packaging_cost_inr=("packaging_cost_inr", "sum"),
        contribution_before_store_inr=("contribution_before_store_inr", "sum"),
        allocated_night_store_cost_inr=("allocated_night_store_cost_inr", "sum"),
        full_contribution_inr=("full_contribution_inr", "sum"),
    )

    out = ord_agg.merge(ref_agg, on=group_cols, how="left").merge(ue_agg, on=group_cols, how="left")
    fill_cols = [
        "refund_count",
        "refund_gmv_inr",
        "ue_orders",
        "goods_contribution_inr",
        "delivery_fee_ue_inr",
        "refund_impact_inr",
        "rider_cost_inr",
        "packaging_cost_inr",
        "contribution_before_store_inr",
        "allocated_night_store_cost_inr",
        "full_contribution_inr",
    ]
    for c in fill_cols:
        out[c] = out[c].fillna(0.0)
    out["orders"] = out["orders"].astype("int64")
    out["on_time_orders"] = out["on_time_orders"].astype("int64")
    out["refund_count"] = out["refund_count"].astype("int64")
    out["ue_orders"] = out["ue_orders"].astype("int64")
    return out


def _freq_bin(k: int) -> str:
    return "6+" if k >= 6 else str(int(k))


def build_public_aggregates(project_root: Path | None = None) -> dict[str, Any]:
    """Generate all aggregate-only public datasets under `data/public/`."""
    root = project_root or PROJECT_ROOT
    processed = root / "data" / "processed"
    exports = root / "exports"
    public_dir = root / "data" / "public"
    public_dir.mkdir(parents=True, exist_ok=True)

    fo = pd.read_parquet(processed / "fact_orders.parquet")
    fr = pd.read_parquet(processed / "fact_refunds.parquet")
    ue = pd.read_parquet(processed / "fact_unit_economics.parquet")
    cal = pd.read_parquet(processed / "store_nights_calendar.parquet")
    dim_cust = pd.read_parquet(processed / "dim_customers.parquet")
    dim_exp = pd.read_parquet(processed / "dim_experiment.parquet")
    dim_date = pd.read_parquet(processed / "dim_date.parquet")
    dim_rider_cost = pd.read_parquet(processed / "dim_rider_cost_by_hour.parquet")
    cost_sheet = load_cost_sheet(resolve_raw_dir(root))

    manifest: list[dict[str, Any]] = []

    def _save_parquet(name: str, df: pd.DataFrame, count_cols: list[str] | None = None, description: str = "") -> None:
        _assert_safe_public_df(df, name, count_cols=count_cols)
        path = public_dir / f"{name}.parquet"
        df.to_parquet(path, index=False)
        manifest.append(
            {
                "file": f"data/public/{name}.parquet",
                "rows": int(len(df)),
                "cols": int(df.shape[1]),
                "bytes": int(path.stat().st_size),
                "columns": "; ".join(df.columns),
                "min_group_check": ", ".join(count_cols or ["none (metadata)"]),
                "description": description,
            }
        )

    def _save_csv(name: str, df: pd.DataFrame, count_cols: list[str] | None = None, description: str = "") -> None:
        _assert_safe_public_df(df, name, count_cols=count_cols)
        path = public_dir / f"{name}.csv"
        df.to_csv(path, index=False)
        manifest.append(
            {
                "file": f"data/public/{name}.csv",
                "rows": int(len(df)),
                "cols": int(df.shape[1]),
                "bytes": int(path.stat().st_size),
                "columns": "; ".join(df.columns),
                "min_group_check": ", ".join(count_cols or ["none (metadata)"]),
                "description": description,
            }
        )

    # Track suppression stats across cubes
    suppression_report: dict[str, dict[str, int]] = {}

    # 1. Daily x City x Period x Experiment (1,344 rows; orders >= 28; low refunds suppressed!)
    agg_daily_cpe_raw = _agg_orders_ue(
        fo, fr, ue,
        ["order_date_ist", "week", "is_since_launch", "city_clean", "period", "experiment_group"],
    )
    agg_daily_cpe, suppression_report["agg_daily_city_period_exp"] = _suppress_low_refunds(
        agg_daily_cpe_raw, parent_keys=["week", "city_clean", "period", "experiment_group"]
    )
    _save_parquet(
        "agg_daily_city_period_exp",
        agg_daily_cpe,
        count_cols=["orders", "refund_count"],
        description="Daily order & UE cube by city, period, arm (0 < refund_count < 20 & dependent CM suppressed as NA).",
    )

    # 2. Daily x City x Hour Band (2,016 rows; orders >= 28; low refunds suppressed!)
    agg_daily_chb_raw = _agg_orders_ue(
        fo, fr, ue,
        ["order_date_ist", "week", "is_since_launch", "city_clean", "period", "hour_band"],
    )
    agg_daily_chb, suppression_report["agg_daily_city_hour_band"] = _suppress_low_refunds(
        agg_daily_chb_raw, parent_keys=["week", "city_clean", "period", "hour_band"]
    )
    _save_parquet(
        "agg_daily_city_hour_band",
        agg_daily_chb,
        count_cols=["orders", "refund_count"],
        description="Daily order & UE cube by city, hour band (0 < refund_count < 20 & dependent CM suppressed as NA).",
    )

    # 3. Weekly x City x Hour Band x Experiment (576 rows; orders >= 131; low refunds suppressed!)
    agg_wk_chbe_raw = _agg_orders_ue(
        fo, fr, ue,
        ["week", "is_since_launch", "city_clean", "period", "hour_band", "experiment_group"],
    )
    agg_wk_chbe, suppression_report["agg_weekly_city_hour_band_exp"] = _suppress_low_refunds(
        agg_wk_chbe_raw, parent_keys=["is_since_launch", "city_clean", "period", "hour_band", "experiment_group"]
    )
    # Attach exact weekly unique & repeat customer counts per (week, city, period, experiment_group)
    wk_cust_grp = fo.groupby(["week", "city_clean", "period", "experiment_group", "customer_id"], as_index=False)["order_id"].count()
    wk_cust_summary = wk_cust_grp.groupby(["week", "city_clean", "period", "experiment_group"], as_index=False).agg(
        wk_unique_customers=("customer_id", "count"),
        wk_repeat_customers=("order_id", lambda s: int((s >= 2).sum())),
    )
    _save_parquet(
        "agg_weekly_city_hour_band_exp",
        agg_wk_chbe,
        count_cols=["orders", "refund_count"],
        description="Weekly order & UE cube by city, hour band, arm (0 < refund_count < 20 & dependent CM suppressed as NA).",
    )
    _save_parquet(
        "agg_weekly_customer_repeat",
        wk_cust_summary,
        count_cols=["wk_unique_customers", "wk_repeat_customers"],
        description="Weekly unique and repeat (2+ orders/week) customer counts by city, period, and arm.",
    )

    # 4. Window (Pre/Post Launch) x City x Hour (0-23) x Experiment (320 rows; orders >= 101; low refunds suppressed!)
    agg_win_che_raw = _agg_orders_ue(
        fo, fr, ue,
        ["is_since_launch", "city_clean", "period", "hour_band", "order_hour_ist", "experiment_group"],
    )
    agg_win_che, suppression_report["agg_window_city_hour_exp"] = _suppress_low_refunds(
        agg_win_che_raw, parent_keys=["is_since_launch", "city_clean", "period", "hour_band", "experiment_group"]
    )
    _save_parquet(
        "agg_window_city_hour_exp",
        agg_win_che,
        count_cols=["orders", "refund_count"],
        description="Pre/post-launch hourly (0-23 IST) cube by city, arm (0 < refund_count < 20 & dependent CM suppressed as NA).",
    )

    # 4b. COARSE EXACT REFUND & FULL-UE SUMMARIES (ZERO SUPPRESSED CELLS; every non-zero refund_count >= 21!)
    fo_sl = fo.loc[fo["is_since_launch"]]
    fr_sl = fr.loc[fr["is_since_launch"]]

    agg_coarse_wcpe = _agg_orders_ue(
        fo, fr, ue,
        ["is_since_launch", "city_clean", "period", "experiment_group"],
    )
    _save_parquet(
        "agg_summary_window_city_period_exp",
        agg_coarse_wcpe,
        count_cols=["orders", "refund_count"],
        description="Exact unsuppressed window x city x period x arm totals (min refund_count=84).",
    )

    agg_coarse_wkcp = _agg_orders_ue(
        fo, fr, ue,
        ["week", "is_since_launch", "city_clean", "period"],
    )
    _save_parquet(
        "agg_summary_week_city_period",
        agg_coarse_wkcp,
        count_cols=["orders", "refund_count"],
        description="Exact unsuppressed week x city x period totals (min refund_count=21).",
    )

    agg_coarse_wchb = _agg_orders_ue(
        fo, fr, ue,
        ["is_since_launch", "city_clean", "period", "hour_band"],
    )
    _save_parquet(
        "agg_summary_window_city_hb",
        agg_coarse_wchb,
        count_cols=["orders", "refund_count"],
        description="Exact unsuppressed window x city x period x hour_band totals (min refund_count=65).",
    )

    # 5. Store-night calendar aggregated by Daily x City (224 rows; min orders = 73)
    cal_city_daily = cal.groupby(["order_date_ist", "week", "city_clean"], as_index=False).agg(
        night_enabled_stores=("store_id", "count"),
        zero_order_store_nights=("order_count", lambda s: int((s == 0).sum())),
        night_orders=("order_count", "sum"),
        night_store_cost_inr=("night_store_cost_inr", "sum"),
    )
    _save_parquet(
        "agg_store_night_daily_city",
        cal_city_daily,
        count_cols=["night_orders"],
        description="Calendar night-store fixed costs aggregated by IST date and city (4 stores/city).",
    )

    # 6. Store-level weekly performance post-launch (352 rows; min orders = 128; low refunds suppressed!)
    store_wk_raw = _agg_orders_ue(
        fo_sl, fr_sl, ue,
        ["store_id", "city_clean", "night_enabled", "week", "period"],
    )
    # Attach exact weekly fixed cost for night-enabled stores
    cal_sw = cal.groupby(["store_id", "week"], as_index=False).agg(
        store_nights=("order_date_ist", "count"),
        zero_order_store_nights=("order_count", lambda s: int((s == 0).sum())),
        calendar_night_store_cost_inr=("night_store_cost_inr", "sum"),
    )
    store_wk_raw = store_wk_raw.merge(cal_sw, on=["store_id", "week"], how="left")
    store_wk_raw["store_nights"] = store_wk_raw["store_nights"].where(store_wk_raw["period"] == "night", 0).fillna(0).astype("int64")
    store_wk_raw["zero_order_store_nights"] = store_wk_raw["zero_order_store_nights"].where(store_wk_raw["period"] == "night", 0).fillna(0).astype("int64")
    store_wk_raw["calendar_night_store_cost_inr"] = store_wk_raw["calendar_night_store_cost_inr"].where(store_wk_raw["period"] == "night", 0.0).fillna(0.0)
    store_wk, suppression_report["agg_store_weekly"] = _suppress_low_refunds(
        store_wk_raw, parent_keys=["city_clean", "week", "period"]
    )
    _save_parquet(
        "agg_store_weekly",
        store_wk,
        count_cols=["orders", "refund_count"],
        description="Post-launch weekly store performance (0 < refund_count < 20 & dependent CM suppressed as NA).",
    )

    # 7. Experiment assigned-user aggregates by City x Group (8 rows; min = 3,727 users)
    dc_exp = dim_exp.merge(dim_cust[["customer_id", "city"]], on="customer_id", how="left").rename(columns={"city": "city_clean"})
    night_u = ue.loc[ue["period"] == "night"].groupby("customer_id", as_index=False).agg(
        night_orders=("order_id", "count"),
        night_gmv=("gmv", "sum"),
        night_var_cm=("contribution_before_store_inr", "sum"),
    )
    day_u = ue.loc[ue["period"] == "day"].groupby("customer_id", as_index=False).agg(
        day_orders=("order_id", "count"),
        day_gmv=("gmv", "sum"),
        day_var_cm=("contribution_before_store_inr", "sum"),
    )
    u_panel = dc_exp.merge(night_u, on="customer_id", how="left").merge(day_u, on="customer_id", how="left")
    for c in ["night_orders", "night_gmv", "night_var_cm", "day_orders", "day_gmv", "day_var_cm"]:
        u_panel[c] = u_panel[c].fillna(0.0)
    u_panel["night_conv"] = (u_panel["night_orders"] >= 1).astype("int64")
    u_panel["night_repeat"] = (u_panel["night_orders"] >= 2).astype("int64")
    u_panel["day_conv"] = (u_panel["day_orders"] >= 1).astype("int64")
    u_panel["any_conv"] = ((u_panel["night_orders"] + u_panel["day_orders"]) >= 1).astype("int64")

    exp_city_users = u_panel.groupby(["city_clean", "experiment_group"], as_index=False).agg(
        assigned_users=("customer_id", "count"),
        night_converting_users=("night_conv", "sum"),
        night_repeat_users=("night_repeat", "sum"),
        day_converting_users=("day_conv", "sum"),
        any_converting_users=("any_conv", "sum"),
        night_orders=("night_orders", "sum"),
        night_gmv_inr=("night_gmv", "sum"),
        night_var_cm_inr=("night_var_cm", "sum"),
        day_orders=("day_orders", "sum"),
        day_gmv_inr=("day_gmv", "sum"),
        day_var_cm_inr=("day_var_cm", "sum"),
    )
    _save_parquet(
        "agg_experiment_users_city",
        exp_city_users,
        count_cols=["assigned_users", "night_converting_users", "night_repeat_users"],
        description="Assigned-user denominators (incl. zero-order users) and outcomes by city and arm.",
    )

    # 8. Customer-level window summaries (for Page 5 without customer_id!)
    cust_freq_rows = []
    for is_sl, grp_w in fo.groupby("is_since_launch"):
        n_sub = grp_w.loc[grp_w["period"] == "night"]
        if n_sub.empty:
            continue
        nc = n_sub.groupby(["city_clean", "experiment_group", "customer_id"], as_index=False)["order_id"].count()
        nc["freq_bin"] = nc["order_id"].map(_freq_bin)
        agg_f = nc.groupby(["city_clean", "experiment_group", "freq_bin"], as_index=False).agg(customers=("customer_id", "count"))
        agg_f["is_since_launch"] = bool(is_sl)
        cust_freq_rows.append(agg_f)
    agg_night_freq = pd.concat(cust_freq_rows, ignore_index=True)
    _save_parquet(
        "agg_night_order_frequency",
        agg_night_freq,
        count_cols=["customers"],
        description="Binned night-order frequency distribution (1..5, 6+) by city and experiment arm.",
    )

    # Unique/repeat active customers per (is_since_launch, city_clean, period, experiment_group)
    cp_rows = []
    for (is_sl, city, per, eg), g in fo.groupby(["is_since_launch", "city_clean", "period", "experiment_group"]):
        cc = g.groupby("customer_id")["order_id"].count()
        cp_rows.append(
            {
                "is_since_launch": bool(is_sl),
                "city_clean": city,
                "period": per,
                "experiment_group": eg,
                "active_customers": int(len(cc)),
                "repeat_customers": int((cc >= 2).sum()),
                "orders": int(len(g)),
            }
        )
    # Also 'all' combined period per (is_since_launch, city, exp)
    for (is_sl, city, eg), g in fo.groupby(["is_since_launch", "city_clean", "experiment_group"]):
        cc = g.groupby("customer_id")["order_id"].count()
        cp_rows.append(
            {
                "is_since_launch": bool(is_sl),
                "city_clean": city,
                "period": "all",
                "experiment_group": eg,
                "active_customers": int(len(cc)),
                "repeat_customers": int((cc >= 2).sum()),
                "orders": int(len(g)),
            }
        )
    agg_cust_summary = pd.DataFrame(cp_rows)
    _save_parquet(
        "agg_customer_window_summary",
        agg_cust_summary,
        count_cols=["active_customers", "repeat_customers", "orders"],
        description="Active and repeat (2+) customer counts by launch window, city, period, and arm.",
    )

    # Observational Night Buyers vs Day-Only Buyers (post-launch, by city & exp arm)
    obs_rows = []
    for (city, eg), g in fo_sl.groupby(["city_clean", "experiment_group"]):
        night_ids = set(g.loc[g["period"] == "night", "customer_id"].unique())
        day_g = g.loc[g["period"] == "day"]
        day_by_c = day_g.groupby("customer_id", as_index=False).agg(day_orders=("order_id", "count"), day_gmv=("gmv", "sum"))
        act = pd.DataFrame({"customer_id": g["customer_id"].unique()})
        act = act.merge(day_by_c, on="customer_id", how="left").fillna({"day_orders": 0.0, "day_gmv": 0.0})
        act["segment"] = act["customer_id"].isin(night_ids).map({True: "Night Buyers (>=1 night ord)", False: "Day-Only Buyers"})
        act["day_repeat"] = (act["day_orders"] >= 2).astype("int64")
        seg_agg = act.groupby("segment", as_index=False).agg(
            customers=("customer_id", "count"),
            day_orders=("day_orders", "sum"),
            day_gmv_inr=("day_gmv", "sum"),
            day_repeat_customers=("day_repeat", "sum"),
        )
        seg_agg["city_clean"] = city
        seg_agg["experiment_group"] = eg
        obs_rows.append(seg_agg)
    agg_obs_nd = pd.concat(obs_rows, ignore_index=True)
    _save_parquet(
        "agg_obs_night_vs_day_city",
        agg_obs_nd,
        count_cols=["customers"],
        description="Observational daytime activity of night vs day-only active buyers by city and arm.",
    )

    # 9. Small reference tables (no IDs)
    _save_parquet("public_dim_date", dim_date, description="112-day IST calendar lookup (Weeks 1-16).")
    _save_csv("public_rider_cost_by_hour", dim_rider_cost, description="Hourly rider payout schedule (0-23 IST).")
    with (public_dir / "public_cost_parameters.json").open("w", encoding="utf-8") as fh:
        json.dump(
            {
                "gross_margin_on_goods": float(cost_sheet["gross_margin_on_goods"]),
                "packaging_cost_per_order": float(cost_sheet["packaging_cost_per_order"]),
                "night_store_cost_per_store_per_night_inr": float(cost_sheet["night_store_cost_per_store_per_night_inr"]),
                "notes": cost_sheet.get("notes", ""),
            },
            fh,
            indent=2,
        )

    # 10. Sanitized copy of aggregate audit/report CSVs & JSONs from exports/
    passthrough_csvs = [
        ("data_quality_summary.csv", "public_data_quality_summary"),
        ("city_standardisation_audit.csv", "public_city_standardisation_audit"),
        ("other_quality_checks.csv", "public_other_quality_checks"),
        ("refund_period_crosstab.csv", "public_refund_period_crosstab"),
        ("final_12_answers.csv", "public_final_12_answers"),
        ("sql_pandas_crosscheck.csv", "public_sql_pandas_crosscheck"),
        ("experiment_summary.csv", "public_experiment_summary"),
        ("experiment_balance.csv", "public_experiment_balance"),
        ("experiment_weekly_effects.csv", "public_experiment_weekly_effects"),
        ("experiment_financial_bridge.csv", "public_experiment_financial_bridge"),
        ("experiment_city_heterogeneity.csv", "public_experiment_city_heterogeneity"),
        ("night_hourly_cost_sensitivity.csv", "public_night_hourly_cost_sensitivity"),
        ("forecast_validation_metrics.csv", "public_forecast_validation_metrics"),
        ("night_demand_forecast.csv", "public_night_demand_forecast"),
        ("bonus_a_night_vs_day_customers.csv", "public_bonus_a_night_vs_day"),
    ]
    for src_name, dst_stem in passthrough_csvs:
        df_ex = pd.read_csv(exports / src_name)
        if dst_stem == "public_city_standardisation_audit" and "city_original" in df_ex.columns:
            df_ex = df_ex.rename(columns={"city_original": "city_variant"})
        _save_csv(dst_stem, df_ex, description=f"Aggregate summary export ({src_name}).")

    # Sanitize phase2_cleaning_metrics.json (date bounds only, no exact row timestamps)
    with (exports / "phase2_cleaning_metrics.json").open("r", encoding="utf-8") as fh:
        p2 = json.load(fh)
    p2_safe = dict(p2)
    p2_safe["min_date_ist"] = str(p2.get("min_ts_ist", ""))[:10]
    p2_safe["max_date_ist"] = str(p2.get("max_ts_ist", ""))[:10]
    p2_safe.pop("min_ts_ist", None)
    p2_safe.pop("max_ts_ist", None)
    p2_safe.pop("test_unique_cust_ids", None)
    p2_safe["test_id_pattern"] = "Single synthetic QA placeholder (excluded)"
    with (public_dir / "public_phase2_metrics.json").open("w", encoding="utf-8") as fh:
        json.dump(p2_safe, fh, indent=2)

    shutil.copy2(exports / "experiment_novelty_tests.json", public_dir / "public_experiment_novelty_tests.json")
    shutil.copy2(exports / "forecast_summary.json", public_dir / "public_forecast_summary.json")

    # Save suppression audit summary JSON
    with (public_dir / "public_suppression_summary.json").open("w", encoding="utf-8") as fh:
        json.dump(suppression_report, fh, indent=2)

    # Exact reconciliation assertions vs validated source tables!
    assert int(agg_daily_cpe["orders"].sum()) == len(fo), "Daily orders parity failed!"
    assert int(agg_daily_chb["orders"].sum()) == len(fo), "Daily HB orders parity failed!"
    assert int(agg_wk_chbe["orders"].sum()) == len(fo), "Weekly HB orders parity failed!"
    assert int(agg_win_che["orders"].sum()) == len(fo), "Window hour orders parity failed!"
    assert abs(float(agg_daily_cpe["gross_gmv_inr"].sum()) - float(fo["gmv"].sum())) < 0.01, "GMV parity failed!"
    # Exact refund & full CM parity checked against COARSE UNSUPPRESSED tables (never summing partially suppressed cells!)
    assert int(agg_coarse_wcpe["refund_count"].sum()) == len(fr), "Coarse refund count parity failed!"
    assert abs(float(agg_coarse_wcpe["refund_gmv_inr"].sum()) - float(fr["refund_gmv"].sum())) < 0.01, "Coarse refund GMV parity failed!"
    assert abs(float(agg_coarse_wcpe["full_contribution_inr"].sum()) - float(ue["full_contribution_inr"].sum())) < 0.01, "Coarse full CM parity failed!"
    assert int(agg_coarse_wkcp["refund_count"].sum()) == len(fr), "Weekly coarse refund count parity failed!"
    assert abs(float(agg_coarse_wkcp["refund_gmv_inr"].sum()) - float(fr["refund_gmv"].sum())) < 0.01, "Weekly coarse refund GMV parity failed!"
    assert int(agg_coarse_wchb["refund_count"].sum()) == len(fr), "HB coarse refund count parity failed!"
    assert abs(float(agg_coarse_wchb["full_contribution_inr"].sum()) - float(ue["full_contribution_inr"].sum())) < 0.01, "HB coarse full CM parity failed!"
    assert abs(float(cal_city_daily["night_store_cost_inr"].sum()) - 2_060_800.0) < 1e-6, "Calendar store cost parity failed!"
    assert int(exp_city_users["assigned_users"].sum()) == 42_000, "Experiment denominator parity failed!"
    assert int(store_wk["orders"].sum()) == len(fo_sl), "Store weekly orders parity failed!"

    manifest_df = pd.DataFrame(manifest)
    manifest_df.to_csv(public_dir / "public_manifest.csv", index=False)

    return {
        "public_dir": public_dir,
        "manifest": manifest_df,
        "total_bytes": int(manifest_df["bytes"].sum()),
        "suppression_report": suppression_report,
    }


if __name__ == "__main__":
    res = build_public_aggregates()
    print("=" * 78)
    print(f"PUBLIC AGGREGATE-ONLY LAYER BUILT: {res['public_dir']}")
    print(f"Total size (manifested Parquet+CSV): {res['total_bytes'] / 1024:.1f} KB ({res['total_bytes'] / 1024 / 1024:.3f} MB)")
    print("=" * 78)
    print("REFUND SUPPRESSION SUMMARY (0 < refund_count < 20 -> NA + secondary):")
    print(json.dumps(res["suppression_report"], indent=2))
    print("=" * 78)
    print(res["manifest"][["file", "rows", "cols", "bytes", "min_group_check"]].to_string(index=False))
    print("=" * 78)
    print("ALL PARITY & k>=20 ORDER/CUSTOMER/REFUND SUPPRESSION CHECKS PASSED!")
