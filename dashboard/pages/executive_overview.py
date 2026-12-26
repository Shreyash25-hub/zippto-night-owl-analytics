"""Page 1: Executive Overview (Aggregate-Only, Unsuppressed Exact Headline Metrics)."""

from __future__ import annotations

from typing import Any

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from dashboard.components.filters import (
    FilterState,
    filter_aggregate_orders,
    filter_exact_summary,
    filter_store_night_city_daily,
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


def render(data: dict[str, Any], fs: FilterState) -> None:
    render_header(
        "Zippto Night Owl — Overview",
        f"{fs.scope_label} · {len(fs.cities)} cities · Period: {', '.join(p.title() for p in fs.periods)} · Groups: {', '.join('Free Delivery' if g == 'free_delivery' else 'Control' for g in fs.experiment_groups)}",
    )

    st.markdown(
        """
        <div class="exec-takeaway">
            <b>The short story (Weeks 9–16):</b>
            Customers keep coming back to Night Owl — <b>85.72% of night buyers ordered more than once</b>.
            Still, night orders lost <b>−₹24.36 per order</b> overall, while day orders made <b>+₹94.88 per order</b>.
            Before store costs, night orders actually earn <b>+₹45.87 per order</b>. Fixed night store costs (₹70.23 per order) are what pull the margin negative, especially in lower-volume cities (<b>Bengaluru −₹4.69</b> vs <b>Hyderabad −₹54.67</b>). So fixing the setup makes more sense than shutting Night Owl down.
        </div>
        """,
        unsafe_allow_html=True,
    )

    agg, grain_note = filter_aggregate_orders(data, fs)
    if agg.empty:
        st.warning("No orders match these filters. Try selecting more cities, weeks, or hour bands on the left.")
        return

    # Use ONLY exact unsuppressed coarse tables for Net GMV, Refunds, and Full CM!
    exact_df, exact_mode = filter_exact_summary(data, fs)
    has_exact = not exact_df.empty

    if grain_note == "weekly_privacy_rollup":
        st.info("Showing weekly totals for this combination because daily slices would be too small to display safely.")
    if not has_exact:
        st.caption("Refunds, Net GMV, and full contribution are hidden for this custom slice because there are too few refund records to show them safely. Orders, Gross GMV, AOV, and On-Time % are still exact.")

    cal = filter_store_night_city_daily(data, fs)
    full_arms_selected = len(fs.experiment_groups) == 2

    total_orders = int(agg["orders"].sum())
    night_df = agg.loc[agg["period"] == "night"]
    day_df = agg.loc[agg["period"] == "day"]
    n_night = int(night_df["orders"].sum())
    n_day = int(day_df["orders"].sum())
    night_share = 100.0 * n_night / total_orders if total_orders > 0 else 0.0

    gross_gmv = float(agg["gross_gmv_inr"].sum())
    if has_exact:
        ex_gross = float(exact_df["gross_gmv_inr"].sum())
        ex_refund = float(exact_df["refund_gmv_inr"].sum())
        net_gmv = ex_gross + ex_refund
        net_gmv_txt = fmt_inr(net_gmv)
        net_gmv_sub = f"Gross {fmt_inr(ex_gross)}"
    else:
        net_gmv = float("nan")
        net_gmv_txt = "Not disclosed"
        net_gmv_sub = f"Gross {fmt_inr(gross_gmv)} (exact)"

    night_aov = float(night_df["gross_gmv_inr"].sum() / n_night) if n_night > 0 else float("nan")
    night_on_time = float(100.0 * night_df["on_time_orders"].sum() / n_night) if n_night > 0 else float("nan")

    # Night repeat rate from public customer-window aggregate
    cw = data["agg_cust_win"]
    cw_n = cw.loc[
        cw["is_since_launch"]
        & (cw["period"] == "night")
        & cw["city_clean"].isin(fs.cities)
        & cw["experiment_group"].isin(fs.experiment_groups)
    ]
    is_full_sl_night = (
        set(fs.weeks) >= set(range(9, 17))
        and not any(w < 9 for w in fs.weeks)
        and "00-04 Night" in fs.hour_bands
    )
    if is_full_sl_night and not cw_n.empty and n_night > 0:
        night_repeat = 100.0 * float(cw_n["repeat_customers"].sum()) / float(cw_n["active_customers"].sum())
        repeat_sub = "2+ orders (post-launch)"
    elif n_night > 0:
        wcr = data["agg_weekly_cust_rep"]
        wcr_n = wcr.loc[
            wcr["week"].isin(fs.weeks)
            & (wcr["period"] == "night")
            & wcr["city_clean"].isin(fs.cities)
            & wcr["experiment_group"].isin(fs.experiment_groups)
        ]
        night_repeat = (
            100.0 * float(wcr_n["wk_repeat_customers"].sum()) / float(wcr_n["wk_unique_customers"].sum())
            if not wcr_n.empty and wcr_n["wk_unique_customers"].sum() > 0
            else float("nan")
        )
        repeat_sub = "Within-week 2+ orders"
    else:
        night_repeat = float("nan")
        repeat_sub = "No night orders"

    # Contribution metrics strictly from exact unsuppressed coarse table
    night_cm_order = night_cm_var = day_cm_order = float("nan")
    if has_exact:
        ex_n = exact_df.loc[exact_df["period"] == "night"]
        ex_d = exact_df.loc[exact_df["period"] == "day"]
        if int(ex_n["ue_orders"].sum()) > 0:
            n_ue = int(ex_n["ue_orders"].sum())
            night_fixed = (
                float(cal["night_store_cost_inr"].sum())
                if (full_arms_selected and not cal.empty and exact_mode != "exact_window_city_hb")
                else float(ex_n["allocated_night_store_cost_inr"].sum())
            )
            night_cm_var = float(ex_n["contribution_before_store_inr"].sum()) / n_ue
            night_cm_order = (float(ex_n["contribution_before_store_inr"].sum()) - night_fixed) / n_ue
        if int(ex_d["ue_orders"].sum()) > 0:
            day_cm_order = float(ex_d["contribution_before_store_inr"].sum()) / int(ex_d["ue_orders"].sum())

    # KPI Row 1
    c1, c2, c3, c4, c5 = st.columns(5)
    with c1:
        render_kpi_card("Delivered Orders", f"{total_orders:,}", f"{n_day:,} day orders", "info")
    with c2:
        render_kpi_card("Night Orders", f"{n_night:,}", "00:00–04:00 IST", "info")
    with c3:
        render_kpi_card("Night Order Share", f"{night_share:.2f}%", "of filtered orders", "info")
    with c4:
        render_kpi_card("Net GMV", net_gmv_txt, net_gmv_sub, "pos" if has_exact else "neutral")
    with c5:
        render_kpi_card("Night AOV", fmt_inr_exact(night_aov) if pd.notna(night_aov) else "N/A", "Average basket size", "neutral")

    # KPI Row 2
    c6, c7, c8, c9 = st.columns(4)
    with c6:
        if pd.notna(night_cm_order):
            render_kpi_card("Night Contribution / Order", fmt_inr_exact(night_cm_order), f"Before store cost: {fmt_inr_exact(night_cm_var)}", "neg" if night_cm_order < 0 else "pos")
        else:
            render_kpi_card("Night Contribution / Order", "Hidden" if (not has_exact and n_night > 0) else "N/A", "Needs wider date/group filter", "neutral")
    with c7:
        if pd.notna(day_cm_order):
            render_kpi_card("Day Contribution / Order", fmt_inr_exact(day_cm_order), "No night store cost", "pos" if day_cm_order >= 0 else "neg")
        else:
            render_kpi_card("Day Contribution / Order", "Hidden" if (not has_exact and n_day > 0) else "N/A", "Needs wider date/group filter", "neutral")
    with c8:
        render_kpi_card("Night Repeat Rate", f"{night_repeat:.2f}%" if pd.notna(night_repeat) else "N/A", repeat_sub, "pos" if pd.notna(night_repeat) and night_repeat >= 75 else "neutral")
    with c9:
        render_kpi_card("Night On-Time %", f"{night_on_time:.2f}%" if pd.notna(night_on_time) else "N/A", "15-minute night target", "pos" if pd.notna(night_on_time) and night_on_time >= 75 else "neutral")

    # Charts Row 1
    col_l, col_r = st.columns([1.65, 1.0])
    with col_l:
        x_col = "order_date_ist" if "order_date_ist" in agg.columns else "week"
        x_lbl = "Date (IST)" if x_col == "order_date_ist" else "Week Number"
        trend = agg.groupby([x_col, "period"], as_index=False)["orders"].sum().sort_values(x_col)
        fig_daily = px.area(
            trend,
            x=x_col,
            y="orders",
            color="period",
            color_discrete_map={"day": ACCENT_BLUE, "night": ACCENT_TEAL},
            category_orders={"period": ["day", "night"]},
            labels={x_col: x_lbl, "orders": "Delivered Orders", "period": "Period"},
        )
        fig_daily.update_traces(line=dict(width=1.8))
        if x_col == "order_date_ist" and trend[x_col].min() < "2026-09-28" <= trend[x_col].max():
            fig_daily.add_vline(x="2026-09-28", line_dash="dash", line_color="#F59E0B", annotation_text="Night Launch", annotation_position="top left")
        title_t = "How Did Daily Orders Change Over Time?" if x_col == "order_date_ist" else "How Did Weekly Orders Change Over Time?"
        st.plotly_chart(style_fig(fig_daily, height=340, title=title_t), width="stretch")

    with col_r:
        metric_options = ["CM / Order (₹)", "AOV (₹)", "On-Time %", "Refund %", "Orders"] if has_exact else ["AOV (₹)", "On-Time %", "Orders"]
        metric_pick = st.selectbox("Compare Metric (Night vs Day)", metric_options, index=0)
        comp_rows = []
        for p_label, df_p in [("Night", night_df), ("Day", day_df)]:
            n_p = int(df_p["orders"].sum())
            if n_p == 0:
                continue
            gmv_p = float(df_p["gross_gmv_inr"].sum())
            row_d: dict[str, Any] = {
                "Period": p_label,
                "Orders": n_p,
                "AOV (₹)": gmv_p / n_p,
                "On-Time %": 100.0 * float(df_p["on_time_orders"].sum()) / n_p,
            }
            if has_exact:
                ex_p = exact_df.loc[exact_df["period"] == p_label.lower()]
                ex_g = float(ex_p["gross_gmv_inr"].sum())
                row_d["Refund %"] = 100.0 * (-float(ex_p["refund_gmv_inr"].sum())) / ex_g if ex_g > 0 else 0.0
                cm_val = night_cm_order if p_label == "Night" else day_cm_order
                row_d["CM / Order (₹)"] = cm_val if pd.notna(cm_val) else 0.0
            comp_rows.append(row_d)
        comp_df = pd.DataFrame(comp_rows)
        colors = [
            ACCENT_NEG if (metric_pick == "CM / Order (₹)" and v < 0) else (ACCENT_TEAL if p == "Night" else ACCENT_BLUE)
            for p, v in zip(comp_df["Period"], comp_df[metric_pick])
        ]
        fig_comp = go.Figure(
            go.Bar(
                x=comp_df["Period"],
                y=comp_df[metric_pick],
                marker_color=colors,
                text=[f"{v:,.2f}" if metric_pick != "Orders" else f"{int(v):,}" for v in comp_df[metric_pick]],
                textposition="outside",
            )
        )
        fig_comp.add_hline(y=0, line_color="#475569", line_width=1)
        st.plotly_chart(style_fig(fig_comp, height=295, title=f"Night vs Day: {metric_pick}"), width="stretch")

    # Charts Row 2: City Net GMV (exact coarse) or Gross GMV + City Full CM
    col_c1, col_c2 = st.columns(2)
    if has_exact:
        city_gmv = exact_df.groupby("city_clean", as_index=False).agg(
            orders=("orders", "sum"),
            gross_gmv=("gross_gmv_inr", "sum"),
            refund_gmv=("refund_gmv_inr", "sum"),
        )
        city_gmv["net_gmv"] = city_gmv["gross_gmv"] + city_gmv["refund_gmv"]
        city_gmv = city_gmv.sort_values("net_gmv", ascending=False)
        y_col_c, title_c = "net_gmv", "Which Cities Brought In the Most Net GMV?"
    else:
        city_gmv = agg.groupby("city_clean", as_index=False).agg(orders=("orders", "sum"), gross_gmv=("gross_gmv_inr", "sum")).sort_values("gross_gmv", ascending=False)
        y_col_c, title_c = "gross_gmv", "Which Cities Brought In the Most Gross GMV?"

    with col_c1:
        fig_cg = go.Figure(
            go.Bar(
                x=city_gmv["city_clean"],
                y=city_gmv[y_col_c],
                marker_color=ACCENT_BLUE,
                text=[fmt_inr(v) for v in city_gmv[y_col_c]],
                textposition="outside",
            )
        )
        st.plotly_chart(style_fig(fig_cg, height=340, title=title_c), width="stretch")

    with col_c2:
        ue_ex = exact_df.loc[exact_df["ue_orders"] > 0] if has_exact else pd.DataFrame()
        if not ue_ex.empty:
            city_ue = ue_ex.groupby(["city_clean", "period"], as_index=False).agg(
                ue_orders=("ue_orders", "sum"),
                var_cm=("contribution_before_store_inr", "sum"),
                alloc_store=("allocated_night_store_cost_inr", "sum"),
            )
            city_ue["full_cm"] = city_ue["var_cm"] - city_ue["alloc_store"]
            city_ue["full_cm_per_order"] = city_ue["full_cm"] / city_ue["ue_orders"]
            has_neg_n = (city_ue.loc[city_ue["period"] == "night", "full_cm_per_order"] < 0).any()
            fig_cm = px.bar(
                city_ue,
                x="city_clean",
                y="full_cm_per_order",
                color="period",
                barmode="group",
                color_discrete_map={"night": ACCENT_NEG if has_neg_n else ACCENT_TEAL, "day": ACCENT_BLUE},
                text_auto=".2f",
                labels={"city_clean": "City", "full_cm_per_order": "Full CM / Order (₹)", "period": "Period"},
            )
            fig_cm.add_hline(y=0, line_color="#64748B", line_width=1)
            st.plotly_chart(style_fig(fig_cm, height=340, title="How Does Contribution / Order Compare by City? (₹)"), width="stretch")
        else:
            st.info("Widen your date or group filter to view city-level contribution per order.")

    worst_city_line = ""
    if has_exact and pd.notna(night_cm_order):
        ex_n = exact_df.loc[(exact_df["period"] == "night") & (exact_df["ue_orders"] > 0)]
        cn = ex_n.groupby("city_clean", as_index=False).agg(
            n=("ue_orders", "sum"),
            var_cm=("contribution_before_store_inr", "sum"),
            alloc=("allocated_night_store_cost_inr", "sum"),
        )
        cn["cm_ord"] = (cn["var_cm"] - cn["alloc"]) / cn["n"]
        worst = cn.sort_values("cm_ord").iloc[0]
        best = cn.sort_values("cm_ord", ascending=False).iloc[0]
        worst_city_line = (
            f"<br>• <b>City gap (night contribution/order):</b> Lowest is <b>{worst['city_clean']} ({fmt_inr_exact(worst['cm_ord'])})</b> "
            f"and closest to breaking even is <b>{best['city_clean']} ({fmt_inr_exact(best['cm_ord'])})</b>."
        )

    st.markdown(
        f"""
        <div class="insight-box">
            <b>Summary for current filters ({fs.scope_label}):</b><br>
            • Orders: <b>{total_orders:,}</b> delivered ({night_share:.2f}% at night){f", with <b>{fmt_inr_exact(net_gmv)}</b> in Net GMV" if has_exact else f" (Gross GMV <b>{fmt_inr_exact(gross_gmv)}</b>; Net GMV is hidden for this custom slice)"}.
            {f"<br>• Night Contribution / Order: <b>{fmt_inr_exact(night_cm_var)}</b> before store costs, and <b>{fmt_inr_exact(night_cm_order)}</b> after store costs." if pd.notna(night_cm_order) else ""}
            {worst_city_line}
        </div>
        """,
        unsafe_allow_html=True,
    )

    st.download_button(
        "Download City Sales Table (CSV)",
        data=city_gmv.to_csv(index=False).encode("utf-8"),
        file_name="executive_city_gmv.csv",
        mime="text/csv",
    )
