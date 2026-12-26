"""Page 5: Customer Analysis & Daytime Behaviour (Aggregate-Only, Consistent Population)."""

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
    fmt_inr_exact,
    render_header,
    render_kpi_card,
    style_fig,
)


def render(data: dict[str, Any], fs: FilterState) -> None:
    render_header(
        "Customers & Repeat Buying",
        f"{fs.scope_label} · How often customers order at night, and whether they order more during the day",
    )

    bonus_a = data["bonus_a_df"].copy()
    nb_row = bonus_a.loc[bonus_a["segment"].str.startswith("Night")].iloc[0]
    ob_row = bonus_a.loc[bonus_a["segment"].str.startswith("Other")].iloc[0]

    nb_ord = float(nb_row["day_orders_per_customer"])
    ob_ord = float(ob_row["day_orders_per_customer"])
    nb_gmv = float(nb_row["day_gmv_per_customer"])
    ob_gmv = float(ob_row["day_gmv_per_customer"])
    nb_rep = float(nb_row["day_repeat_rate_pct"])
    ob_rep = float(ob_row["day_repeat_rate_pct"])

    st.markdown(
        f"""
        <div class="exec-takeaway">
            <b>What the numbers show (Weeks 9–16, all 42,000 customers):</b>
            Night Owl has strong repeat buying: <b>85.72%</b> of night buyers (7,687 out of 8,968) ordered at least twice.
            During the day, night buyers (<i>n</i> = {int(nb_row['customers']):,}) and other customers (<i>n</i> = {int(ob_row['customers']):,}) ordered almost the same amount: <b>{nb_ord:.2f} vs {ob_ord:.2f}</b> day orders per customer (<i>p</i> = 0.960; {fmt_inr_exact(nb_gmv)} vs {fmt_inr_exact(ob_gmv)}, <i>p</i> = 0.946). This is a comparison, not proof that night buying causes different daytime habits.
        </div>
        """,
        unsafe_allow_html=True,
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
        st.caption(
            "Active and repeat customer counts below use Weeks 9–16 so the same customer is not counted twice across periods. "
            "The weekly repeat line chart shows every week you selected."
        )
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
        render_kpi_card(
            "Night Customers",
            f"{n_night_buyers:,}",
            f"{100 * n_night_buyers / n_unique:.1f}% of active" if n_unique else "",
            "info",
        )
    with k3:
        render_kpi_card(
            "Night Repeat Rate",
            f"{night_repeat_pct:.2f}%" if pd.notna(night_repeat_pct) else "N/A",
            f"{n_night_repeat:,} repeat night buyers",
            "pos",
        )
    with k4:
        render_kpi_card(
            "Avg Night Ord / Buyer",
            f"{avg_no:.2f}" if pd.notna(avg_no) else "N/A",
            f"Window: {win_lbl}",
            "neutral",
        )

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
                color_discrete_map={
                    "New / Single-Order Night (1)": ACCENT_BLUE,
                    "Repeat Night (2+)": ACCENT_TEAL,
                },
            )
            fig_pie.update_traces(textinfo="percent", textposition="inside", insidetextorientation="horizontal")
            fig_pie.update_layout(
                legend=dict(orientation="h", yanchor="top", y=-0.04, xanchor="center", x=0.5),
            )
            pie_styled = style_fig(fig_pie, height=350, title="New vs Repeat Night Customers")
            pie_styled.update_layout(margin=dict(l=20, r=20, t=58, b=52))
            st.plotly_chart(pie_styled, width="stretch")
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
            freq_df = (
                freq_df.set_index("freq_bin")
                .reindex(["1", "2", "3", "4", "5", "6+"], fill_value=0)
                .reset_index()
            )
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
            fig_freq.update_xaxes(title="Night Orders per Buyer (6+ grouped)")
            fig_freq.update_yaxes(title="Customers")
            st.plotly_chart(
                style_fig(fig_freq, height=330, title="How Many Times Did Night Customers Order?"),
                width="stretch",
            )
        else:
            st.info("Select the Night period and post-launch weeks to see how often night customers ordered.")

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
        labels={
            "week": "Week",
            "repeat_rate_pct": "Within-Week Repeat Rate (%)",
            "period": "Period",
        },
    )
    fig_rw.update_xaxes(dtick=1)
    st.plotly_chart(
        style_fig(fig_rw, height=330, title="How Often Did Customers Order Twice in the Same Week?"),
        width="stretch",
    )
    st.caption(
        "Denominator: unique customers who placed at least one delivered order in that period during that specific week "
        "(so a customer ordering in both Night and Day appears in both denominators)."
    )

    # PRIMARY BONUS 1 PANEL — Consistent Full 42,000-Customer Population
    st.markdown("---")
    st.markdown(
        "#### Daytime Habits of Night Owl Customers"
    )
    st.caption(
        "This compares all 42,000 registered customers after launch (Weeks 9–16), including customers who placed zero orders. "
        "Night buyers ordered at least once at night; other customers never ordered at night. "
        "Sidebar city and group filters do not change this full 42,000-customer comparison."
    )

    b1, b2, b3, b4 = st.columns(4)
    with b1:
        render_kpi_card(
            "Day Orders / Customer",
            f"{nb_ord:.4f} vs {ob_ord:.4f}",
            f"Diff {nb_ord - ob_ord:+.4f} (p = 0.960)",
            "neutral",
        )
    with b2:
        render_kpi_card(
            "Day Spend / Customer",
            f"{fmt_inr_exact(nb_gmv)} vs {fmt_inr_exact(ob_gmv)}",
            f"Diff {fmt_inr_exact(nb_gmv - ob_gmv)} (p = 0.946)",
            "neutral",
        )
    with b3:
        render_kpi_card(
            "Day Repeat Rate (2+)",
            f"{nb_rep:.2f}% vs {ob_rep:.2f}%",
            f"Diff {nb_rep - ob_rep:+.2f} pp",
            "neutral",
        )
    with b4:
        render_kpi_card(
            "Ordered in Day (1+)",
            f"{float(nb_row['day_buyer_share_pct']):.2f}% vs {float(ob_row['day_buyer_share_pct']):.2f}%",
            "Comparison only (not causal)",
            "info",
        )

    short_labels = ["Night Buyers (n=8,968)", "Other Customers (n=33,032)"]
    o1, o2 = st.columns([1.15, 1.15])
    with o1:
        fig_obs = go.Figure(
            go.Bar(
                x=short_labels,
                y=[nb_ord, ob_ord],
                marker_color=[ACCENT_TEAL, ACCENT_BLUE],
                text=[f"{nb_ord:.4f}", f"{ob_ord:.4f}"],
                textposition="outside",
            )
        )
        fig_obs.update_yaxes(title="Average Day Orders per Customer", range=[0, 4.3])
        st.plotly_chart(
            style_fig(fig_obs, height=295, title="Do Night Buyers Order More During the Day?"),
            width="stretch",
        )
    with o2:
        disp_b1 = bonus_a.rename(
            columns={
                "segment": "Customer Group",
                "customers": "Customers",
                "day_orders_per_customer": "Day Orders / Customer",
                "day_gmv_per_customer": "Day Spend / Customer (₹)",
                "day_repeat_rate_pct": "Day Repeat Rate (%)",
                "day_buyer_share_pct": "Ordered in Day (%)",
            }
        )
        st.dataframe(disp_b1, width="stretch", hide_index=True)
        st.markdown(
            """
            <div class="insight-box">
                <b>What this means:</b> Night buyers look a lot like regular Zippto customers during the day. There is no real difference in daytime orders or spend (<i>p</i> ≈ 0.95).
                This is only a comparison of groups — it does not prove that buying at night causes or changes daytime ordering, and a non-significant result does not prove the two groups are identical.
            </div>
            """,
            unsafe_allow_html=True,
        )

    st.download_button(
        "Download Daytime Comparison (All 42,000 Customers, CSV)",
        bonus_a.to_csv(index=False).encode("utf-8"),
        "bonus_a_night_vs_day_customers.csv",
        "text/csv",
    )

    # Secondary filterable ACTIVE-BUYER slice clearly separated inside expander
    with st.expander("See Active Buyers Only (Filtered by City and Experiment Group)"):
        st.caption(
            "This extra table only counts customers who placed at least one order after launch "
            "(37,580 customers: 8,968 night buyers and 28,612 day-only buyers). It leaves out the 4,420 customers who did not order, "
            "so the day-only averages look higher than the full 42,000-customer table above."
        )
        obs_raw = data["agg_obs_nd_city"]
        obs_f = obs_raw.loc[
            obs_raw["city_clean"].isin(fs.cities)
            & obs_raw["experiment_group"].isin(fs.experiment_groups)
        ]
        if not obs_f.empty:
            obs = obs_f.groupby("segment", as_index=False).agg(
                active_buyers=("customers", "sum"),
                day_orders=("day_orders", "sum"),
                day_gmv_inr=("day_gmv_inr", "sum"),
                day_repeat_customers=("day_repeat_customers", "sum"),
            )
            obs["avg_day_orders_active"] = (obs["day_orders"] / obs["active_buyers"]).round(4)
            obs["avg_day_gmv_active"] = (obs["day_gmv_inr"] / obs["active_buyers"]).round(2)
            obs["day_repeat_pct_active"] = (100.0 * obs["day_repeat_customers"] / obs["active_buyers"]).round(2)
            obs_disp = obs.rename(
                columns={
                    "segment": "Customer Group",
                    "active_buyers": "Active Buyers",
                    "day_orders": "Day Orders",
                    "day_gmv_inr": "Day Spend (₹)",
                    "day_repeat_customers": "Repeat Day Buyers",
                    "avg_day_orders_active": "Avg Day Orders",
                    "avg_day_gmv_active": "Avg Day Spend (₹)",
                    "day_repeat_pct_active": "Day Repeat Rate (%)",
                }
            )
            st.dataframe(obs_disp, width="stretch", hide_index=True)
            st.download_button(
                "Download Active-Buyer Daytime Table (CSV)",
                obs.to_csv(index=False).encode("utf-8"),
                "customer_active_buyers_day_activity.csv",
                "text/csv",
            )
        else:
            st.info("Select at least one city and experiment group to view the active-buyer breakdown.")

    st.download_button(
        "Download Weekly Repeat Rates (CSV)",
        rep_wk.to_csv(index=False).encode("utf-8"),
        "customer_weekly_repeat.csv",
        "text/csv",
    )
