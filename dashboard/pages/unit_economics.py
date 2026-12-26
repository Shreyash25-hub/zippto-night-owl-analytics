"""Page 3: Unit Economics & Financial Waterfall (Aggregate-Only, Unsuppressed Exact Totals)."""

from __future__ import annotations

from typing import Any

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from dashboard.components.data_loader import HOUR_BAND_ORDER
from dashboard.components.filters import (
    FilterState,
    filter_exact_summary,
    filter_hourly_window_cube,
    filter_store_night_city_daily,
    filter_store_weekly,
)
from dashboard.components.theme import (
    ACCENT_BLUE,
    ACCENT_NEG,
    ACCENT_TEAL,
    fmt_inr,
    fmt_inr_exact,
    render_header,
    render_kpi_card,
    style_fig,
)


def _compute_fixed_cost(ue_night: pd.DataFrame, cal_sub: pd.DataFrame, full_arms: bool, exact_mode: str) -> float:
    if ue_night.empty or int(ue_night["ue_orders"].sum()) == 0:
        return 0.0
    if full_arms and not cal_sub.empty and exact_mode != "exact_window_city_hb":
        return float(cal_sub["night_store_cost_inr"].sum())
    return float(ue_night["allocated_night_store_cost_inr"].sum())


def render(data: dict[str, Any], fs: FilterState) -> None:
    render_header(
        "Unit Economics — Do Night Orders Make Money?",
        "Step-by-step contribution breakdown after discounts, delivery fees, refunds, rider pay, packaging, and night store costs",
    )

    st.markdown(
        """
        <div class="exec-takeaway">
            <b>Why Night Owl loses money overall (Weeks 9–16):</b>
            Every night order actually earns <b>+₹45.87 before fixed store costs</b> (between +₹44.85 and +₹47.12 across all 4 cities), even after ₹58 rider pay.
            The overall night loss (<b>−₹24.36 per order</b>, or −₹7.15 L total) comes from paying <b>₹20.61 L</b> in fixed night store costs (896 store-nights × ₹2,300). That cost hits hardest in lower-volume cities like Hyderabad (22.6 orders per store-night) and Gurugram (23.4).
        </div>
        """,
        unsafe_allow_html=True,
    )

    exact_df, exact_mode = filter_exact_summary(data, fs)
    ue = exact_df.loc[exact_df["ue_orders"] > 0] if not exact_df.empty else pd.DataFrame()
    if ue.empty:
        st.warning(
            "Contribution numbers are hidden for this custom slice because there are too few orders and refunds to show them safely. "
            "Try selecting Weeks 9–16, all hour bands, or both Free Delivery and Control groups."
        )
        return

    cal = filter_store_night_city_daily(data, fs)
    full_arms = len(fs.experiment_groups) == 2

    if not full_arms:
        st.info("You selected only one experiment group, so night store cost is split by order share. Select both groups to see the full store-night cost.")

    ue_night = ue.loc[ue["period"] == "night"]
    ue_day = ue.loc[ue["period"] == "day"]
    night_fixed = _compute_fixed_cost(ue_night, cal, full_arms, exact_mode)

    cm_before_total = float(ue["contribution_before_store_inr"].sum())
    full_cm_total = cm_before_total - night_fixed
    n_ord = int(ue["ue_orders"].sum())
    n_store_nights = int(cal["night_enabled_stores"].sum()) if (full_arms and not cal.empty and exact_mode != "exact_window_city_hb") else 0

    k1, k2, k3, k4, k5 = st.columns(5)
    with k1:
        render_kpi_card("Contribution Before Store Cost", fmt_inr(cm_before_total), f"{fmt_inr_exact(cm_before_total / n_ord)} / order", "pos")
    with k2:
        render_kpi_card(
            "Fixed Night Store Cost",
            fmt_inr(-night_fixed),
            f"{n_store_nights:,} store-nights" if n_store_nights > 0 else "split by order share",
            "neg" if night_fixed > 0 else "neutral",
        )
    with k3:
        render_kpi_card("Final Contribution", fmt_inr(full_cm_total), f"{fmt_inr_exact(full_cm_total / n_ord)} / order", "pos" if full_cm_total >= 0 else "neg")
    with k4:
        n_n = int(ue_night["ue_orders"].sum())
        if n_n > 0:
            n_var = float(ue_night["contribution_before_store_inr"].sum()) / n_n
            n_cm = (float(ue_night["contribution_before_store_inr"].sum()) - night_fixed) / n_n
            render_kpi_card("Night Contribution / Order", fmt_inr_exact(n_cm), f"Before store cost: {fmt_inr_exact(n_var)}", "neg" if n_cm < 0 else "pos")
        else:
            render_kpi_card("Night Contribution / Order", "N/A", "No night orders", "neutral")
    with k5:
        n_d = int(ue_day["ue_orders"].sum())
        if n_d > 0:
            d_cm = float(ue_day["contribution_before_store_inr"].sum()) / n_d
            render_kpi_card("Day Contribution / Order", fmt_inr_exact(d_cm), "No night store cost", "pos")
        else:
            render_kpi_card("Day Contribution / Order", "N/A", "No day orders", "neutral")

    # Waterfall controls & chart
    wf_col1, _ = st.columns([1.0, 2.2])
    with wf_col1:
        wf_scope = st.radio("Show Breakdown For", ["Night (00–04 IST)", "Day (04–24 IST)", "Overall Filtered"], index=0)
        wf_basis = st.radio("Show Values As", ["Per Order (₹)", "Total (₹)"], index=0)

    if wf_scope == "Night (00–04 IST)":
        wf_df, wf_fixed = ue_night, night_fixed
    elif wf_scope == "Day (04–24 IST)":
        wf_df, wf_fixed = ue_day, 0.0
    else:
        wf_df, wf_fixed = ue, night_fixed

    wf_n = int(wf_df["ue_orders"].sum())
    if wf_n > 0:
        denom = wf_n if wf_basis == "Per Order (₹)" else 1.0
        gmv = float(wf_df["gross_gmv_inr"].sum()) / denom
        disc = -float(wf_df["discount_inr"].sum()) / denom
        gc = float(wf_df["goods_contribution_inr"].sum()) / denom
        dfee = float(wf_df["delivery_fee_ue_inr"].sum()) / denom
        ref = float(wf_df["refund_impact_inr"].sum()) / denom
        rider = -float(wf_df["rider_cost_inr"].sum()) / denom
        pack = -float(wf_df["packaging_cost_inr"].sum()) / denom
        store = -wf_fixed / denom
        cm_full = gc + dfee + ref + rider + pack + store

        labels = [
            "Goods Contrib<br>(22% Net GMV)", "Delivery Fee", "Refund Impact<br>(22% Ref GMV)",
            "Rider Cost", "Packaging<br>(₹7/order)", "CM Before<br>Store Cost",
            "Night Store<br>Fixed Cost", "Full CM",
        ]
        measures = ["relative", "relative", "relative", "relative", "relative", "total", "relative", "total"]
        vals = [gc, dfee, ref, rider, pack, 0, store, 0]
        texts = [
            fmt_inr_exact(v) if denom > 1 else fmt_inr(v)
            for v in [gc, dfee, ref, rider, pack, gc + dfee + ref + rider + pack, store, cm_full]
        ]
        fig_wf = go.Figure(
            go.Waterfall(
                orientation="v",
                measure=measures,
                x=labels,
                y=vals,
                text=texts,
                textposition="outside",
                increasing=dict(marker=dict(color=ACCENT_TEAL)),
                decreasing=dict(marker=dict(color=ACCENT_NEG)),
                totals=dict(marker=dict(color=ACCENT_BLUE if cm_full >= 0 else ACCENT_NEG)),
                connector=dict(line=dict(color="#475569", width=1)),
            )
        )
        gmv_txt = fmt_inr_exact(gmv) if denom > 1 else fmt_inr(gmv)
        disc_txt = fmt_inr_exact(disc) if denom > 1 else fmt_inr(disc)
        st.plotly_chart(style_fig(fig_wf, height=390, title=f"Contribution Bridge — {wf_scope} ({wf_basis}) | Gross GMV: {gmv_txt} | Discounts: {disc_txt}"), width="stretch")
    else:
        st.info(f"No post-launch orders in active filters for '{wf_scope}'.")

    # Charts Row 2: Hourly CM (strictly masking hours with ANY suppressed cell!) & Hour-Band CM (exact coarse!)
    c_l, c_r = st.columns(2)
    h_df, _ = filter_hourly_window_cube(data, fs)
    h_ue = h_df.loc[h_df["ue_orders"] > 0]
    h_rows = []
    for (hr, per), grp in h_ue.groupby(["order_hour_ist", "period"]):
        if bool(grp["refund_suppressed"].any()):
            h_rows.append({"order_hour_ist": int(hr), "period": per, "orders": int(grp["ue_orders"].sum()), "full_cm_per_order": None, "var_cm_per_order": None, "status": "Not disclosed"})
        else:
            n_h = int(grp["ue_orders"].sum())
            cm_b = float(grp["contribution_before_store_inr"].sum())
            sc = float(grp["allocated_night_store_cost_inr"].sum())
            h_rows.append({"order_hour_ist": int(hr), "period": per, "orders": n_h, "full_cm_per_order": (cm_b - sc) / n_h, "var_cm_per_order": cm_b / n_h, "status": "Disclosed"})
    hourly = pd.DataFrame(h_rows).sort_values("order_hour_ist") if h_rows else pd.DataFrame(columns=["order_hour_ist", "period", "orders", "full_cm_per_order", "var_cm_per_order", "status"])
    hourly_disc = hourly.loc[hourly["status"] == "Disclosed"]

    with c_l:
        if not hourly_disc.empty:
            fig_hr = go.Figure()
            fig_hr.add_trace(go.Bar(x=hourly_disc["order_hour_ist"], y=hourly_disc["full_cm_per_order"], name="Contribution / Order", marker_color=[ACCENT_NEG if v < 0 else ACCENT_TEAL for v in hourly_disc["full_cm_per_order"]]))
            fig_hr.add_trace(go.Scatter(x=hourly_disc["order_hour_ist"], y=hourly_disc["var_cm_per_order"], name="Before Store Cost", mode="lines+markers", line=dict(color=ACCENT_BLUE, width=2)))
            fig_hr.add_hline(y=0, line_color="#64748B", line_width=1)
            fig_hr.update_xaxes(dtick=1, range=[-0.6, 23.6], title="Hour of Day (IST)")
            fig_hr.update_yaxes(title="Contribution / Order (₹)")
            n_nd = int((hourly["status"] == "Not disclosed").sum())
            st.plotly_chart(style_fig(fig_hr, height=360, title="Contribution / Order by Hour"), width="stretch")
            if n_nd > 0:
                st.caption(f"{n_nd} hour(s) are hidden here because there are not enough orders or refunds in those hours to show them safely.")
        else:
            st.info("Hourly contribution figures are hidden for this slice because there are not enough orders or refunds to show them safely.")

    # Exact unsuppressed hour-band summary (from agg_sum_wchb)
    hb_raw = data["agg_sum_wchb"]
    hb_f = hb_raw.loc[
        hb_raw["is_since_launch"]
        & hb_raw["city_clean"].isin(fs.cities)
        & hb_raw["period"].isin(fs.periods)
        & hb_raw["hour_band"].isin(fs.hour_bands)
    ]
    hb = hb_f.groupby(["hour_band", "period"], as_index=False).agg(
        orders=("ue_orders", "sum"),
        cm_before=("contribution_before_store_inr", "sum"),
        store_cost=("allocated_night_store_cost_inr", "sum"),
    )
    hb["full_cm_per_order"] = (hb["cm_before"] - hb["store_cost"]) / hb["orders"]
    hb["_ord"] = hb["hour_band"].map({b: i for i, b in enumerate(HOUR_BAND_ORDER)})
    hb = hb.sort_values("_ord").drop(columns="_ord")

    with c_r:
        fig_hb = go.Figure(
            go.Bar(
                x=hb["hour_band"],
                y=hb["full_cm_per_order"],
                marker_color=[ACCENT_NEG if v < 0 else ACCENT_BLUE for v in hb["full_cm_per_order"]],
                text=[f"₹{v:.2f}" for v in hb["full_cm_per_order"]],
                textposition="outside",
            )
        )
        fig_hb.add_hline(y=0, line_color="#64748B", line_width=1)
        fig_hb.update_yaxes(title="Contribution / Order (₹)")
        st.plotly_chart(style_fig(fig_hb, height=360, title="Contribution / Order by Time Band (Weeks 9–16)"), width="stretch")

    # Row 3: City Night Bridge + Fixed-Cost Sensitivity
    c3, c4 = st.columns(2)
    with c3:
        if not ue_night.empty and int(ue_night["ue_orders"].sum()) > 0:
            city_n = ue_night.groupby("city_clean", as_index=False).agg(
                orders=("ue_orders", "sum"),
                cm_before=("contribution_before_store_inr", "sum"),
                alloc_store=("allocated_night_store_cost_inr", "sum"),
            )
            city_n["cm_before_per_order"] = city_n["cm_before"] / city_n["orders"]
            city_n["store_per_order"] = -city_n["alloc_store"] / city_n["orders"]
            city_n["full_cm_per_order"] = city_n["cm_before_per_order"] + city_n["store_per_order"]
            city_n = city_n.sort_values("full_cm_per_order")

            fig_cn = go.Figure()
            fig_cn.add_trace(go.Bar(x=city_n["city_clean"], y=city_n["cm_before_per_order"], name="Before Store Cost", marker_color=ACCENT_TEAL))
            fig_cn.add_trace(go.Bar(x=city_n["city_clean"], y=city_n["store_per_order"], name="Fixed Store Cost", marker_color=ACCENT_NEG))
            fig_cn.add_trace(go.Scatter(x=city_n["city_clean"], y=city_n["full_cm_per_order"], name="Final Contribution / Order", mode="markers+text", text=[f"₹{v:.2f}" for v in city_n["full_cm_per_order"]], textposition="bottom center", marker=dict(size=10, color="#F59E0B")))
            fig_cn.update_layout(barmode="relative", yaxis_title="Contribution / Order (₹)")
            fig_cn.add_hline(y=0, line_color="#64748B", line_width=1)
            st.plotly_chart(style_fig(fig_cn, height=360, title="How Store Costs Affect Night Contribution by City"), width="stretch")
        else:
            st.info("Select the Night period to compare store costs across cities.")

    with c4:
        sens = data["night_hourly_sens"].copy()
        fig_s = go.Figure()
        fig_s.add_trace(go.Bar(x=[f"0{int(h)}:00" for h in sens["order_hour_ist"]], y=sens["full_cm_per_order_inr"], name="Split by Order Share", marker_color=ACCENT_BLUE))
        fig_s.add_trace(go.Bar(x=[f"0{int(h)}:00" for h in sens["order_hour_ist"]], y=sens["equal_hour_full_cm_per_order_inr"], name="Equal Split per Hour (₹515.2k / hr)", marker_color=ACCENT_NEG))
        fig_s.update_layout(barmode="group", yaxis_title="Contribution / Order (₹)", xaxis_title="Night Hour (IST)")
        fig_s.add_hline(y=0, line_color="#64748B", line_width=1)
        st.plotly_chart(style_fig(fig_s, height=360, title="What If Store Costs Were Split Equally Across Night Hours?"), width="stretch")
        st.caption(
            "Comparison of two ways to split the ₹20.61 L fixed night store cost (896 store-nights × ₹2,300): "
            "blue bars divide cost across orders (same ₹70.23/order for every hour); "
            "red bars divide cost equally across the 4 open hours (₹5.15 L per hour), which penalises quieter hours like 03:00–04:00."
        )

    # Store-level weekly aggregate view (NEVER sums suppressed weekly refund/CM cells!)
    with st.expander("Night Performance by Store (Weekly Totals — Some Contribution Cells Hidden)"):
        sw = filter_store_weekly(data, fs)
        sw_n = sw.loc[sw["period"] == "night"]
        if not sw_n.empty:
            st_rows = []
            for (sid, city), grp in sw_n.groupby(["store_id", "city_clean"]):
                n_ord_s = int(grp["orders"].sum())
                st_nights = int(grp["store_nights"].sum())
                fixed_s = float(grp["calendar_night_store_cost_inr"].sum())
                has_supp = bool(grp["refund_suppressed"].any())
                st_rows.append(
                    {
                        "store_id": sid,
                        "city_clean": city,
                        "night_orders": n_ord_s,
                        "store_nights": st_nights,
                        "orders_per_store_night": round(n_ord_s / st_nights, 2) if st_nights > 0 else None,
                        "fixed_cost_inr": round(fixed_s, 2),
                        "full_cm_status": "Hidden (too few refunds)" if has_supp else "Shown",
                        "full_cm_inr": None if has_supp else round(float(grp["contribution_before_store_inr"].sum()) - fixed_s, 2),
                        "full_cm_per_order_inr": None if has_supp else round((float(grp["contribution_before_store_inr"].sum()) - fixed_s) / n_ord_s, 2),
                    }
                )
            st_sum = pd.DataFrame(st_rows).sort_values(["city_clean", "orders_per_store_night"], ascending=[True, False])
            st_disp = st_sum.copy()
            for col in ("full_cm_inr", "full_cm_per_order_inr"):
                st_disp[col] = st_disp[col].apply(lambda v: "Hidden" if pd.isna(v) else f"₹{v:,.2f}")
            st_disp = st_disp.rename(
                columns={
                    "store_id": "Store",
                    "city_clean": "City",
                    "night_orders": "Orders",
                    "store_nights": "Nights",
                    "orders_per_store_night": "Ord / Night",
                    "fixed_cost_inr": "Fixed Cost (₹)",
                    "full_cm_status": "Visibility",
                    "full_cm_inr": "Final Contrib. (₹)",
                    "full_cm_per_order_inr": "Contrib. / Ord (₹)",
                }
            )
            st.caption(
                "Why some cells say **Hidden (too few refunds)**: Under the dashboard's privacy rule, store-level rows with 1–19 refunds "
                "hide refund and dependent contribution values so small groups are not exposed. "
                "Those rows are **never treated as zero**; use the city-level summary above for exact unsuppressed totals."
            )
            st.dataframe(st_disp, width="stretch", hide_index=True)
            st.download_button("Download Store-Level Night Results (CSV)", st_disp.to_csv(index=False).encode("utf-8"), "store_level_night_summary.csv", "text/csv")
        else:
            st.info("Select the Night period and post-launch weeks to view store-level night results.")

    dl1, dl2, dl3 = st.columns(3)
    with dl1:
        st.download_button("Download Contribution by Hour (CSV)", hourly.to_csv(index=False).encode("utf-8"), "filtered_hourly_ue.csv", "text/csv")
    with dl2:
        st.download_button("Download Contribution by Time Band (CSV)", hb.to_csv(index=False).encode("utf-8"), "filtered_hour_band_ue.csv", "text/csv")
    with dl3:
        st.download_button("Download Night Cost Split Comparison (CSV)", sens.to_csv(index=False).encode("utf-8"), "night_hourly_cost_sensitivity.csv", "text/csv")
