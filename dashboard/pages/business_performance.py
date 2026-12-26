"""Page 2: Business Performance (Aggregate-Only, k >= 20 Safe Drill-Down)."""

from __future__ import annotations

from typing import Any

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from dashboard.components.data_loader import HOUR_BAND_ORDER
from dashboard.components.filters import (
    FilterState,
    filter_aggregate_orders,
    filter_hourly_window_cube,
    filter_weekly_hb_cube,
)
from dashboard.components.theme import (
    ACCENT_AMBER,
    ACCENT_BLUE,
    ACCENT_NEG,
    ACCENT_TEAL,
    render_header,
    style_fig,
)


def render(data: dict[str, Any], fs: FilterState) -> None:
    render_header(
        "Orders, Delivery & Refund Trends",
        f"{fs.scope_label} · Explore order volume, basket size, on-time delivery, and refunds by city, week, and hour",
    )

    st.markdown(
        """
        <div class="exec-takeaway">
            <b>What stands out (Weeks 9–16):</b>
            Night orders make up <b>16.89%</b> of orders after launch (29,343 of 173,726). They arrive on time more often (<b>80.31%</b> vs 66.58% during the day), though the night target is 15 minutes compared with 10 minutes in the day. On the downside, night baskets are smaller (<b>₹475.08</b> vs ₹575.30) and night refund rates are higher (<b>2.72%</b> vs 1.81%).
        </div>
        """,
        unsafe_allow_html=True,
    )

    agg, _ = filter_aggregate_orders(data, fs)
    if agg.empty:
        st.warning("No orders match these filters. Try broadening your selection on the left.")
        return

    hourly_df, hourly_note = filter_hourly_window_cube(data, fs)
    wk_hb_df = filter_weekly_hb_cube(data, fs)

    # Row 1: Orders by hour + Orders by week
    c1, c2 = st.columns(2)
    with c1:
        by_hour = hourly_df.groupby(["order_hour_ist", "period"], as_index=False).agg(orders=("orders", "sum"))
        fig_h = px.bar(
            by_hour,
            x="order_hour_ist",
            y="orders",
            color="period",
            color_discrete_map={"night": ACCENT_TEAL, "day": ACCENT_BLUE},
            labels={"order_hour_ist": "Hour of Day (IST)", "orders": "Delivered Orders", "period": "Period"},
        )
        fig_h.update_xaxes(dtick=1, range=[-0.6, 23.6])
        st.plotly_chart(style_fig(fig_h, height=340, title=f"When Do Customers Order? ({hourly_note}) — Closed 4–5 AM"), width="stretch")

    with c2:
        by_wk = agg.groupby(["week", "period"], as_index=False).agg(orders=("orders", "sum")).sort_values("week")
        fig_w = px.bar(
            by_wk,
            x="week",
            y="orders",
            color="period",
            barmode="stack",
            color_discrete_map={"day": ACCENT_BLUE, "night": ACCENT_TEAL},
            category_orders={"period": ["day", "night"]},
            labels={"week": "Week Number", "orders": "Delivered Orders", "period": "Period"},
        )
        if by_wk["week"].min() < 9 <= by_wk["week"].max():
            fig_w.add_vline(x=8.5, line_dash="dash", line_color=ACCENT_AMBER, annotation_text="Launch Wk 9", annotation_position="top left")
        fig_w.update_xaxes(dtick=1)
        st.plotly_chart(style_fig(fig_w, height=340, title="How Did Night and Day Orders Track Each Week?"), width="stretch")

    # Row 2: Orders by city + AOV weekly trend
    c3, c4 = st.columns(2)
    with c3:
        by_city = agg.groupby(["city_clean", "period"], as_index=False).agg(orders=("orders", "sum")).sort_values("orders", ascending=False)
        fig_c = px.bar(
            by_city,
            x="city_clean",
            y="orders",
            color="period",
            barmode="group",
            color_discrete_map={"night": ACCENT_TEAL, "day": ACCENT_BLUE},
            text_auto=",",
            labels={"city_clean": "City", "orders": "Delivered Orders", "period": "Period"},
        )
        st.plotly_chart(style_fig(fig_c, height=330, title="Which Cities Had the Most Orders?"), width="stretch")

    with c4:
        wk_aov = agg.groupby(["week", "period"], as_index=False).agg(gmv=("gross_gmv_inr", "sum"), orders=("orders", "sum"))
        wk_aov["aov"] = wk_aov["gmv"] / wk_aov["orders"]
        fig_aov = px.line(
            wk_aov.sort_values("week"),
            x="week",
            y="aov",
            color="period",
            markers=True,
            color_discrete_map={"night": ACCENT_TEAL, "day": ACCENT_BLUE},
            labels={"week": "Week Number", "aov": "AOV (₹ GMV / Order)", "period": "Period"},
        )
        fig_aov.update_xaxes(dtick=1)
        st.plotly_chart(style_fig(fig_aov, height=330, title="How Does Average Order Value Compare?"), width="stretch")

    # Row 3: On-time %, Refund rate %, Weekly Repeat Rate %
    c5, c6, c7 = st.columns(3)
    with c5:
        ot_wk = agg.groupby(["week", "period"], as_index=False).agg(ot=("on_time_orders", "sum"), ord=("orders", "sum"))
        ot_wk["on_time_pct"] = 100.0 * ot_wk["ot"] / ot_wk["ord"]
        fig_ot = px.line(
            ot_wk.sort_values("week"),
            x="week",
            y="on_time_pct",
            color="period",
            markers=True,
            color_discrete_map={"night": ACCENT_TEAL, "day": ACCENT_BLUE},
            labels={"week": "Week", "on_time_pct": "On-Time %", "period": "Period"},
        )
        fig_ot.update_yaxes(range=[50, 95])
        st.plotly_chart(style_fig(fig_ot, height=300, title="On-Time Delivery %"), width="stretch")

    with c6:
        wk_ex = data["agg_sum_wkcp"]
        wk_ex_f = wk_ex.loc[
            wk_ex["week"].isin(sorted(agg["week"].unique()))
            & wk_ex["city_clean"].isin(fs.cities)
            & wk_ex["period"].isin(fs.periods)
        ]
        rr_wp = wk_ex_f.groupby(["week", "period"], as_index=False).agg(gmv=("gross_gmv_inr", "sum"), ref=("refund_gmv_inr", "sum"))
        rr_wp["refund_rate_pct"] = 100.0 * (-rr_wp["ref"]) / rr_wp["gmv"]
        fig_rr = px.line(
            rr_wp.sort_values("week"),
            x="week",
            y="refund_rate_pct",
            color="period",
            markers=True,
            color_discrete_map={"night": ACCENT_NEG, "day": ACCENT_BLUE},
            labels={"week": "Week", "refund_rate_pct": "Refund Rate (% GMV)", "period": "Period"},
        )
        st.plotly_chart(style_fig(fig_rr, height=300, title="Refund Rate (% of Sales)"), width="stretch")

    with c7:
        wcr = data["agg_weekly_cust_rep"]
        wcr_f = wcr.loc[
            wcr["week"].isin(sorted(agg["week"].unique()))
            & wcr["city_clean"].isin(fs.cities)
            & wcr["period"].isin(fs.periods)
            & wcr["experiment_group"].isin(fs.experiment_groups)
        ]
        rep_wk = wcr_f.groupby(["week", "period"], as_index=False).agg(
            uniq=("wk_unique_customers", "sum"),
            rep=("wk_repeat_customers", "sum"),
        )
        rep_wk["repeat_pct"] = 100.0 * rep_wk["rep"] / rep_wk["uniq"]
        fig_rep = px.line(
            rep_wk.sort_values("week"),
            x="week",
            y="repeat_pct",
            color="period",
            markers=True,
            color_discrete_map={"night": ACCENT_TEAL, "day": ACCENT_BLUE},
            labels={"week": "Week", "repeat_pct": "Weekly Repeat % (2+ ord/wk)", "period": "Period"},
        )
        st.plotly_chart(style_fig(fig_rep, height=300, title="Weekly Repeat Rate (2+ Orders)"), width="stretch")

    # Privacy-Safe Aggregate Drill-Down: City → Week → Hour Band (k >= 131!)
    st.markdown("---")
    st.markdown("#### Drill Down: City → Week → Hour Band")
    d1, d2 = st.columns(2)
    with d1:
        dd_city = st.selectbox("Choose a City", ["All Filtered"] + sorted(wk_hb_df["city_clean"].unique().tolist()))
    sub_dd = wk_hb_df if dd_city == "All Filtered" else wk_hb_df.loc[wk_hb_df["city_clean"] == dd_city]
    with d2:
        avail_weeks = sorted(int(w) for w in sub_dd["week"].unique())
        dd_week = st.selectbox("Choose a Week", ["All Weeks"] + avail_weeks)
    if dd_week != "All Weeks":
        sub_dd = sub_dd.loc[sub_dd["week"] == dd_week]

    if dd_week != "All Weeks":
        dd_agg = sub_dd.groupby(["hour_band", "period"], as_index=False).agg(
            orders=("orders", "sum"),
            gross_gmv_inr=("gross_gmv_inr", "sum"),
            on_time_orders=("on_time_orders", "sum"),
            delivered_minutes_sum=("delivered_minutes_sum", "sum"),
        )
        dd_agg["_ord"] = dd_agg["hour_band"].map({b: i for i, b in enumerate(HOUR_BAND_ORDER)})
        dd_agg = dd_agg.sort_values("_ord").drop(columns="_ord").rename(columns={"hour_band": "level"})
        x_title = f"Hour Band in Week {dd_week}"
    else:
        dd_agg = sub_dd.groupby(["week", "period"], as_index=False).agg(
            orders=("orders", "sum"),
            gross_gmv_inr=("gross_gmv_inr", "sum"),
            on_time_orders=("on_time_orders", "sum"),
            delivered_minutes_sum=("delivered_minutes_sum", "sum"),
        ).rename(columns={"week": "level"})
        x_title = f"Week ({dd_city})"

    dd_agg["on_time_pct"] = 100.0 * dd_agg["on_time_orders"] / dd_agg["orders"]
    dd_agg["avg_delivered_min"] = dd_agg["delivered_minutes_sum"] / dd_agg["orders"]

    fig_dd = go.Figure()
    for p_val, color in [("day", ACCENT_BLUE), ("night", ACCENT_TEAL)]:
        slp = dd_agg.loc[dd_agg["period"] == p_val]
        if not slp.empty:
            fig_dd.add_trace(
                go.Bar(
                    x=slp["level"].astype(str),
                    y=slp["orders"],
                    name=p_val.title(),
                    marker_color=color,
                    customdata=slp[["gross_gmv_inr", "on_time_pct", "avg_delivered_min"]].to_numpy(),
                    hovertemplate=(
                        "<b>%{x}</b><br>Orders: %{y:,}<br>GMV: ₹%{customdata[0]:,.0f}"
                        "<br>On-Time: %{customdata[1]:.1f}%<br>Avg Delivery: %{customdata[2]:.1f} min<extra></extra>"
                    ),
                )
            )
    fig_dd.update_layout(barmode="stack", xaxis_title=x_title, yaxis_title="Delivered Orders")
    st.plotly_chart(style_fig(fig_dd, height=320, title=f"Orders Breakdown: {dd_city} → Week {dd_week}"), width="stretch")

    st.download_button(
        "Download Drill-Down Data (CSV)",
        data=dd_agg.to_csv(index=False).encode("utf-8"),
        file_name="business_performance_drilldown.csv",
        mime="text/csv",
    )
