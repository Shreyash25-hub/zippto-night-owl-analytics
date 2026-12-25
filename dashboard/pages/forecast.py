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
        "Four-Week Night Demand Forecast (Bonus 2)",
        "Status-quo statistical projection (23 Nov – 20 Dec 2026 IST) · Chronological 42d train / 14d validation split · Aggregate-only",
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
            <b>Forecast Takeaway (Status-Quo Projection — Not a Guarantee):</b>
            Assuming unchanged pricing and dark-store footprint, the next 28 days (<b>Weeks 17–20</b>) are projected at
            <b>{total_28d:,.0f} night orders</b> (avg <b>{avg_daily:.1f}/day</b>; residual σ = {sigma:.2f}/day).
            On the chronological 14-day holdout, the simple <b>7-day Seasonal Naive baseline</b> beat OLS on MAE
            (<b>{float(best_naive['mae']):.2f}</b> vs {float(ols_row['mae']):.2f}) and MAPE (<b>{float(best_naive['mape_pct']):.2f}%</b> vs {float(ols_row['mape_pct']):.2f}%),
            so treat the negative linear trend slope cautiously.
        </div>
        """,
        unsafe_allow_html=True,
    )

    k1, k2, k3, k4 = st.columns(4)
    with k1:
        render_kpi_card("28-Day Forecast Total", f"{total_28d:,.0f}", "Weeks 17–20 (23 Nov–20 Dec)", "info")
    with k2:
        render_kpi_card("Avg Daily Forecast", f"{avg_daily:.1f} / day", f"Residual σ = {sigma:.2f} / day", "info")
    with k3:
        render_kpi_card(
            "Best MAE Baseline",
            f"{float(best_naive['mae']):.2f}",
            f"Seasonal Naive (MAPE {float(best_naive['mape_pct']):.2f}%)",
            "pos",
        )
    with k4:
        render_kpi_card(
            "OLS (DoW + Trend)",
            f"RMSE {float(ols_row['rmse']):.2f}",
            f"MAE {float(ols_row['mae']):.2f} · MAPE {float(ols_row['mape_pct']):.2f}%",
            "neutral",
        )

    st.caption(
        "Scope note: Forecast outputs reflect the validated all-city post-launch aggregate series (Weeks 9–16, n = 56 days). "
        "Sidebar city/week filters do not retrain the underlying time-series model."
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
        y=1.02,
        yref="paper",
        text="Forecast Horizon →",
        showarrow=False,
        font=dict(color="#CBD5E1", size=11),
        xanchor="left",
    )
    fig.update_yaxes(title="Daily Night Orders")
    fig.update_xaxes(title="Date (IST)")
    st.plotly_chart(
        style_fig(fig, height=400, title="Historical Actuals vs 28-Day Night Demand Forecast (with 80% & 95% PIs)"),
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
        st.markdown("#### Weekly Forecast Totals (Weeks 17–20)")
        fig_wk = go.Figure(
            go.Bar(
                x=[f"Wk {int(w)}" for w in wk_fc["forecast_week"]],
                y=wk_fc["forecast_orders"],
                marker_color=ACCENT_BLUE,
                text=[f"{v:,.0f}" for v in wk_fc["forecast_orders"]],
                textposition="outside",
            )
        )
        fig_wk.update_yaxes(title="Projected Weekly Night Orders", range=[0, wk_fc["forecast_orders"].max() * 1.18])
        st.plotly_chart(style_fig(fig_wk, height=290, title="Weekly Projected Night Order Volume"), width="stretch")
        st.dataframe(
            wk_fc.rename(
                columns={
                    "forecast_week": "Week",
                    "start_date": "Start",
                    "end_date": "End",
                    "forecast_orders": "Forecast Orders",
                    "avg_daily": "Avg / Day",
                    "sum_pi80_lo": "80% Lo*",
                    "sum_pi80_hi": "80% Hi*",
                    "sum_pi95_lo": "95% Lo*",
                    "sum_pi95_hi": "95% Hi*",
                }
            ),
            width="stretch",
            hide_index=True,
        )
        st.caption("*Sum of daily prediction-interval bounds shown for directional range; true weekly variance accounts for forecast error correlation across days.")

    with c2:
        st.markdown("#### Chronological Holdout Performance (42d Train → 14d Val)")
        st.dataframe(
            fmetrics.rename(
                columns={
                    "model": "Model",
                    "mae": "MAE (orders/day)",
                    "rmse": "RMSE (orders/day)",
                    "mape_pct": "MAPE (%)",
                }
            ),
            width="stretch",
            hide_index=True,
        )
        st.markdown(
            """
            <div class="insight-box">
                <b>Methodology & Key Limitations</b><br>
                • <b>No random splitting:</b> Trained on first 42 post-launch days (Wks 9–14), evaluated on final 14 days (Wks 15–16), then refit on all 56 days.<br>
                • <b>Simple baseline wins on MAE/MAPE:</b> With only 8 weeks of history, 7-day Seasonal Naive outperformed OLS on MAE (19.36 vs 23.60) and MAPE (3.91% vs 4.61%).<br>
                • <b>Novelty-decay confounding:</b> The OLS linear slope (−1.05 orders/day²) partly reflects decaying free-delivery lift rather than organic demand erosion.<br>
                • <b>Status-quo assumption:</b> Ending free delivery or consolidating dark stores will shift demand — re-forecast 1–2 weeks after any policy change.<br>
                • <b>No external regressors:</b> Holidays, weather, and competitor promos are unobserved in this window.
            </div>
            """,
            unsafe_allow_html=True,
        )

    with st.expander("View All 28 Daily Forecast Rows (23 Nov – 20 Dec 2026 IST)"):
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
            "Download 28-Day Forecast (CSV)",
            fc.drop(columns=["date"]).to_csv(index=False).encode("utf-8"),
            "night_demand_forecast.csv",
            "text/csv",
        )
    with dl2:
        st.download_button(
            "Download Forecast Validation Metrics (CSV)",
            fmetrics.to_csv(index=False).encode("utf-8"),
            "forecast_validation_metrics.csv",
            "text/csv",
        )
