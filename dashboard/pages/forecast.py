"""Page 8: Four-Week Night Demand Forecast (Bonus 2, Aggregate-Only)."""

from __future__ import annotations

from typing import Any

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from dashboard.components.filters import FilterState
from dashboard.components.theme import (
    ACCENT_AMBER,
    ACCENT_BLUE,
    ACCENT_TEAL,
    render_header,
    render_kpi_card,
    style_fig,
)


def render(data: dict[str, Any], fs: FilterState) -> None:
    render_header(
        "Night Demand Forecast — Retrospective 4-Week Estimate",
        "Origin: 22 Nov 2026 (dataset cutoff) · Retrospective horizon: 23 Nov – 20 Dec 2026 (Weeks 17–20), not a current future prediction",
    )

    fc = data["forecast_df"].copy()
    fmetrics = data["forecast_metrics"].copy()
    fsum = data["forecast_summary"]

    # Historical daily actual night orders (post-launch 56 days: 2026-09-28 to 2026-11-22)
    daily_cpe = data["agg_daily_cpe"]
    hist_n = (
        daily_cpe.loc[daily_cpe["period"] == "night"]
        .groupby("order_date_ist", as_index=False)["orders"]
        .sum()
        .sort_values("order_date_ist")
    )
    hist_n["date"] = pd.to_datetime(hist_n["order_date_ist"])
    fc["date"] = pd.to_datetime(fc["forecast_date_ist"])

    total_28d = float(fsum["total_28d_forecast_orders"])
    avg_daily = float(fsum["avg_daily_forecast_orders"])
    sigma = float(fsum["residual_sigma_orders_per_day"])
    best_naive = fmetrics.loc[fmetrics["model"].str.contains("Seasonal Naive")].iloc[0]
    ols_row = fmetrics.loc[fmetrics["model"].str.contains("OLS")].iloc[0]

    st.markdown(
        f"""
        <div class="exec-takeaway">
            <b>4-Week Post-Data Estimate (23 Nov – 20 Dec 2026):</b>
            This forecast starts from the final day of the dataset (<b>22 Nov 2026</b>) and projects the following 28 days (<b>Weeks 17–20</b>).
            Since today is <b>26 Dec 2026</b>, that window has already passed, but the original forecast values are preserved here unchanged.
            Assuming unchanged pricing and store count, the model estimated about <b>{total_28d:,.0f} night orders</b> (around <b>{avg_daily:.1f} per day</b>, typical swing ±{sigma:.2f}/day).
            On earlier data, the simple <b>last-week-repeats baseline</b> was closer on average error (<b>{float(best_naive['mae']):.2f}</b> vs {float(ols_row['mae']):.2f} orders/day; MAPE <b>{float(best_naive['mape_pct']):.2f}%</b> vs {float(ols_row['mape_pct']):.2f}%), so take the downward trend cautiously.
        </div>
        """,
        unsafe_allow_html=True,
    )

    k1, k2, k3, k4 = st.columns(4)
    with k1:
        render_kpi_card("Estimated 28-Day Orders", f"{total_28d:,.0f}", "23 Nov – 20 Dec 2026", "info")
    with k2:
        render_kpi_card("Average per Day", f"{avg_daily:.1f} / day", f"Typical swing: ±{sigma:.2f}", "info")
    with k3:
        render_kpi_card(
            "Simple Baseline Error",
            f"{float(best_naive['mae']):.2f}",
            f"7-day lag (MAPE {float(best_naive['mape_pct']):.2f}%)",
            "pos",
        )
    with k4:
        render_kpi_card(
            "Trend Model (OLS)",
            f"RMSE {float(ols_row['rmse']):.2f}",
            f"MAE {float(ols_row['mae']):.2f} · MAPE {float(ols_row['mape_pct']):.2f}%",
            "neutral",
        )

    st.caption(
        "This forecast uses all 4 cities combined across the 8 weeks after launch (56 days). "
        "Sidebar filters do not change the forecast model."
    )

    # Main Historical + Forecast Chart with 80% & 95% PIs
    fig = go.Figure()
    x_fc = fc["date"].tolist()

    # 95% prediction interval band
    fig.add_trace(
        go.Scatter(
            x=x_fc + x_fc[::-1],
            y=fc["pi_95_hi"].tolist() + fc["pi_95_lo"].tolist()[::-1],
            fill="toself",
            fillcolor="rgba(59, 130, 246, 0.14)",
            line=dict(color="rgba(0,0,0,0)"),
            name="95% Prediction Interval",
            hoverinfo="skip",
        )
    )
    # 80% prediction interval band
    fig.add_trace(
        go.Scatter(
            x=x_fc + x_fc[::-1],
            y=fc["pi_80_hi"].tolist() + fc["pi_80_lo"].tolist()[::-1],
            fill="toself",
            fillcolor="rgba(59, 130, 246, 0.26)",
            line=dict(color="rgba(0,0,0,0)"),
            name="80% Prediction Interval",
            hoverinfo="skip",
        )
    )
    # Historical actuals
    fig.add_trace(
        go.Scatter(
            x=hist_n["date"],
            y=hist_n["orders"],
            mode="lines+markers",
            name="Historical Actuals (Wks 9–16)",
            line=dict(color=ACCENT_TEAL, width=2.4),
            marker=dict(size=5),
            hovertemplate="Actual %{x|%Y-%m-%d}: %{y:,} orders<extra></extra>",
        )
    )
    # Forecast line
    fig.add_trace(
        go.Scatter(
            x=fc["date"],
            y=fc["forecast_night_orders"],
            mode="lines+markers",
            name="OLS Forecast (Wks 17–20)",
            line=dict(color=ACCENT_AMBER, width=2.4, dash="dash"),
            marker=dict(size=5, symbol="diamond"),
            customdata=fc[["pi_80_lo", "pi_80_hi", "pi_95_lo", "pi_95_hi"]].values,
            hovertemplate=(
                "Forecast %{x|%Y-%m-%d}: %{y:.1f} orders<br>"
                "80% PI: [%{customdata[0]:.1f}, %{customdata[1]:.1f}]<br>"
                "95% PI: [%{customdata[2]:.1f}, %{customdata[3]:.1f}]<extra></extra>"
            ),
        )
    )
    # Boundary line between actuals and forecast
    fig.add_vline(x="2026-11-22 12:00:00", line_dash="dot", line_color="#94A3B8", line_width=1.4)
    fig.add_annotation(
        x="2026-11-23",
        y=1.01,
        yref="paper",
        text="28-Day Horizon →",
        showarrow=False,
        font=dict(color="#CBD5E1", size=11),
        xanchor="left",
    )
    fig.update_yaxes(title="Daily Night Orders")
    fig.update_xaxes(title="Date (IST)")
    st.plotly_chart(
        style_fig(fig, height=420, title="Order History (Wks 9–16) vs 4-Week Forecast (23 Nov – 20 Dec 2026)"),
        width="stretch",
    )

    # Weekly Forecast Totals + Validation Metrics
    wk_fc = (
        fc.groupby("forecast_week", as_index=False)
        .agg(
            start_date=("forecast_date_ist", "min"),
            end_date=("forecast_date_ist", "max"),
            forecast_orders=("forecast_night_orders", "sum"),
            avg_daily=("forecast_night_orders", "mean"),
            sum_pi80_lo=("pi_80_lo", "sum"),
            sum_pi80_hi=("pi_80_hi", "sum"),
            sum_pi95_lo=("pi_95_lo", "sum"),
            sum_pi95_hi=("pi_95_hi", "sum"),
        )
        .round(1)
    )

    c1, c2 = st.columns([1.15, 1.0])
    with c1:
        st.markdown("#### Expected Weekly Night Orders (Weeks 17–20)")
        fig_wk = go.Figure(
            go.Bar(
                x=[f"Wk {int(w)}" for w in wk_fc["forecast_week"]],
                y=wk_fc["forecast_orders"],
                marker_color=ACCENT_BLUE,
                text=[f"{v:,.0f}" for v in wk_fc["forecast_orders"]],
                textposition="outside",
            )
        )
        fig_wk.update_yaxes(title="Expected Night Orders", range=[0, wk_fc["forecast_orders"].max() * 1.18])
        st.plotly_chart(style_fig(fig_wk, height=290, title="Projected Orders Each Week"), width="stretch")
        st.dataframe(
            wk_fc.rename(
                columns={
                    "forecast_week": "Week",
                    "start_date": "Start",
                    "end_date": "End",
                    "forecast_orders": "Expected Orders",
                    "avg_daily": "Avg / Day",
                    "sum_pi80_lo": "80% Low*",
                    "sum_pi80_hi": "80% High*",
                    "sum_pi95_lo": "95% Low*",
                    "sum_pi95_hi": "95% High*",
                }
            ),
            width="stretch",
            hide_index=True,
        )
        st.caption("*These weekly ranges simply add up the daily low and high estimates to give a rough sense of uncertainty.")

    with c2:
        st.markdown("#### How the Forecast Performed on Earlier Data")
        st.caption("Trained on the first 42 days after launch (Weeks 9–14) and tested on the next 14 days (Weeks 15–16) — keeping time in order.")
        st.dataframe(
            fmetrics.rename(
                columns={
                    "model": "Model",
                    "mae": "Average Error (MAE)",
                    "rmse": "RMSE (orders/day)",
                    "mape_pct": "Error % (MAPE)",
                }
            ),
            width="stretch",
            hide_index=True,
        )
        st.markdown(
            """
            <div class="insight-box">
                <b>What to keep in mind</b><br>
                • <b>Simple beat complex on MAE:</b> With only 8 weeks of data, repeating last week's day-of-week orders had a lower average error (19.36) than the trend model (23.60).<br>
                • <b>Why the trend slopes down:</b> Part of the drop (−1.05 orders/day²) likely reflects the free-delivery lift fading, not customers abandoning Night Owl.<br>
                • <b>If policies change:</b> Stopping free delivery or closing stores will move demand. This forecast should be rerun 1–2 weeks after any change.<br>
                • <b>Missing factors:</b> Holidays, weather, and competitor offers are not in the data.
            </div>
            """,
            unsafe_allow_html=True,
        )

    with st.expander("See All 28 Daily Estimates (23 Nov – 20 Dec 2026)"):
        st.dataframe(
            fc.drop(columns=["date"]).rename(
                columns={
                    "forecast_date_ist": "Date (IST)",
                    "day_name": "Day",
                    "forecast_week": "Week",
                    "forecast_night_orders": "Forecast Orders",
                    "pi_80_lo": "80% PI Lo",
                    "pi_80_hi": "80% PI Hi",
                    "pi_95_lo": "95% PI Lo",
                    "pi_95_hi": "95% PI Hi",
                }
            ),
            width="stretch",
            hide_index=True,
        )

    dl1, dl2 = st.columns(2)
    with dl1:
        st.download_button(
            "Download 28-Day Forecast Table (CSV)",
            fc.drop(columns=["date"]).to_csv(index=False).encode("utf-8"),
            "night_demand_forecast.csv",
            "text/csv",
        )
    with dl2:
        st.download_button(
            "Download Forecast Accuracy Results (CSV)",
            fmetrics.to_csv(index=False).encode("utf-8"),
            "forecast_validation_metrics.csv",
            "text/csv",
        )
