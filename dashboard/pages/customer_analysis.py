"""Page 5: Customer Analysis (Aggregate-Only, k >= 20 Safe)."""

from __future__ import annotations

from typing import Any

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from dashboard.components.filters import FilterState
from dashboard.components.theme import (
    ACCENT_BLUE,
    ACCENT_TEAL,
    render_header,
    render_kpi_card,
    style_fig,
)


def render(data: dict[str, Any], fs: FilterState) -> None:
    render_header(
        "Customer Behaviour & Repeat Analysis",
        f"Aggregate-only view · {fs.scope_label} · Binned frequency (1–5, 6+) with k ≥ 20 minimum group size",
    )

    if not fs.cities or not fs.experiment_groups or not fs.weeks:
        st.warning("Select at least one city, week, and experiment group.")
        return

    # Window selection matching active preset/weeks
    has_pre = any(w < 9 for w in fs.weeks)
    has_post = any(w >= 9 for w in fs.weeks)
    if has_post and not has_pre:
        win_vals, win_lbl = [True], "Since Launch (Wks 9–16)"
    elif has_pre and not has_post:
        win_vals, win_lbl = [False], "Pre-Launch (Wks 1–8)"
    else:
        win_vals, win_lbl = [True, False], "All 16 Weeks (Window-Level)"

    if len(win_vals) == 2:
        st.caption("Showing post-launch window totals for active/repeat buyer counts (customers overlap across pre/post launch). Weekly repeat trend shows all selected weeks.")
        win_vals_cust = [True]
    else:
        win_vals_cust = win_vals

    cw = data["agg_cust_win"]
    cw_city_eg = cw.loc[
        cw["is_since_launch"].isin(win_vals_cust)
        & cw["city_clean"].isin(fs.cities)
        & cw["experiment_group"].isin(fs.experiment_groups)
    ]
    cw_all = cw_city_eg.loc[cw_city_eg["period"] == "all"]
    cw_night = cw_city_eg.loc[cw_city_eg["period"] == "night"]

    n_unique = int(cw_all["active_customers"].sum())
    n_repeat = int(cw_all["repeat_customers"].sum())
    n_night_buyers = int(cw_night["active_customers"].sum()) if "night" in fs.periods else 0
    n_night_repeat = int(cw_night["repeat_customers"].sum()) if "night" in fs.periods else 0
    night_ord_total = int(cw_night["orders"].sum()) if "night" in fs.periods else 0
    night_repeat_pct = 100.0 * n_night_repeat / n_night_buyers if n_night_buyers > 0 else float("nan")
    avg_no = night_ord_total / n_night_buyers if n_night_buyers > 0 else float("nan")

    k1, k2, k3, k4 = st.columns(4)
    with k1:
        render_kpi_card("Active Customers", f"{n_unique:,}", f"{n_repeat:,} repeat (2+ orders)", "info")
    with k2:
        render_kpi_card("Night Customers", f"{n_night_buyers:,}", f"{100 * n_night_buyers / n_unique:.1f}% of active" if n_unique else "", "info")
    with k3:
        render_kpi_card("Night Repeat Rate", f"{night_repeat_pct:.2f}%" if pd.notna(night_repeat_pct) else "N/A", f"{n_night_repeat:,} repeat night buyers", "pos")
    with k4:
        render_kpi_card("Avg Night Ord / Buyer", f"{avg_no:.2f}" if pd.notna(avg_no) else "N/A", f"Window: {win_lbl}", "neutral")

    c1, c2 = st.columns(2)
    with c1:
        if n_night_buyers > 0:
            split_df = pd.DataFrame(
                {
                    "Segment": ["New / Single-Order Night (1)", "Repeat Night (2+)"],
                    "Customers": [n_night_buyers - n_night_repeat, n_night_repeat],
                }
            )
            fig_pie = px.pie(
                split_df,
                names="Segment",
                values="Customers",
                hole=0.58,
                color="Segment",
                color_discrete_map={"New / Single-Order Night (1)": ACCENT_BLUE, "Repeat Night (2+)": ACCENT_TEAL},
            )
            fig_pie.update_traces(textinfo="percent+label")
            st.plotly_chart(style_fig(fig_pie, height=330, title="New vs Repeat Night Customers"), width="stretch")
        else:
            st.info("No night orders in current filter selection.")

    with c2:
        nf = data["agg_night_freq"]
        nf_f = nf.loc[
            nf["is_since_launch"].isin(win_vals_cust)
            & nf["city_clean"].isin(fs.cities)
            & nf["experiment_group"].isin(fs.experiment_groups)
        ]
        if not nf_f.empty and "night" in fs.periods:
            freq_df = nf_f.groupby("freq_bin", as_index=False)["customers"].sum()
            freq_df = freq_df.set_index("freq_bin").reindex(["1", "2", "3", "4", "5", "6+"], fill_value=0).reset_index()
            freq_df.columns = ["Night Orders", "Customers"]
            fig_freq = go.Figure(
                go.Bar(
                    x=freq_df["Night Orders"],
                    y=freq_df["Customers"],
                    marker_color=ACCENT_TEAL,
                    text=[f"{int(v):,}" for v in freq_df["Customers"]],
                    textposition="outside",
                )
            )
            fig_freq.update_xaxes(title="Night Orders per Buyer (Binned, 6+ Cap)")
            fig_freq.update_yaxes(title="Customers")
            st.plotly_chart(style_fig(fig_freq, height=330, title="Night Order Frequency Distribution (k ≥ 20/bin)"), width="stretch")
        else:
            st.info("Select night period and post-launch weeks to view night frequency distribution.")

    # Weekly Repeat Rate Trend
    wcr = data["agg_weekly_cust_rep"]
    wcr_f = wcr.loc[
        wcr["week"].isin(fs.weeks)
        & wcr["city_clean"].isin(fs.cities)
        & wcr["period"].isin(fs.periods)
        & wcr["experiment_group"].isin(fs.experiment_groups)
    ]
    rep_wk = wcr_f.groupby(["week", "period"], as_index=False).agg(
        customers=("wk_unique_customers", "sum"),
        repeat_customers=("wk_repeat_customers", "sum"),
    )
    rep_wk["repeat_rate_pct"] = 100.0 * rep_wk["repeat_customers"] / rep_wk["customers"]
    fig_rw = px.line(
        rep_wk.sort_values("week"),
        x="week",
        y="repeat_rate_pct",
        color="period",
        markers=True,
        color_discrete_map={"night": ACCENT_TEAL, "day": ACCENT_BLUE},
        labels={"week": "Week", "repeat_rate_pct": "Within-Week Repeat Rate (%)", "period": "Period"},
    )
    fig_rw.update_xaxes(dtick=1)
    st.plotly_chart(style_fig(fig_rw, height=300, title="Weekly Repeat Rate Trend (Within-Week 2+ Orders)"), width="stretch")

    # Observational Day Activity (Post-launch aggregate!)
    st.markdown("---")
    st.markdown("#### Day-Time Activity: Night Customers vs Day-Only Customers *(Observational, Post-Launch, Not Causal)*")
    obs_raw = data["agg_obs_nd_city"]
    obs_f = obs_raw.loc[
        obs_raw["city_clean"].isin(fs.cities)
        & obs_raw["experiment_group"].isin(fs.experiment_groups)
    ]
    if not obs_f.empty:
        obs = obs_f.groupby("segment", as_index=False).agg(
            customers=("customers", "sum"),
            day_orders=("day_orders", "sum"),
            day_gmv_inr=("day_gmv_inr", "sum"),
            day_repeat_customers=("day_repeat_customers", "sum"),
        )
        obs["avg_day_orders"] = obs["day_orders"] / obs["customers"]
        obs["avg_day_gmv"] = obs["day_gmv_inr"] / obs["customers"]
        obs["day_repeat_pct"] = 100.0 * obs["day_repeat_customers"] / obs["customers"]

        o1, o2 = st.columns([1.2, 1.0])
        with o1:
            fig_obs = go.Figure(
                go.Bar(
                    x=obs["segment"],
                    y=obs["avg_day_orders"],
                    marker_color=[ACCENT_BLUE, ACCENT_TEAL],
                    text=[f"{v:.2f}" for v in obs["avg_day_orders"]],
                    textposition="outside",
                )
            )
            fig_obs.update_yaxes(title="Avg Day Orders / Active Customer")
            st.plotly_chart(style_fig(fig_obs, height=290, title="Avg Day Orders per Customer (Observational)"), width="stretch")
        with o2:
            st.dataframe(obs[["segment", "customers", "avg_day_orders", "avg_day_gmv", "day_repeat_pct"]].round(2), width="stretch", hide_index=True)
            st.caption("Observational caveat: Higher or similar daytime activity reflects customer composition, NOT proof of causation.")
        st.download_button("Download Night vs Day-Only Comparison (CSV)", obs.to_csv(index=False).encode("utf-8"), "customer_night_vs_day_activity.csv", "text/csv")

    st.download_button("Download Weekly Repeat Table (CSV)", rep_wk.to_csv(index=False).encode("utf-8"), "customer_weekly_repeat.csv", "text/csv")
