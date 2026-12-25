"""Page 4: Free-Delivery Experiment Analysis (Aggregate-Only, Mandatory M4)."""

from __future__ import annotations

from typing import Any

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from dashboard.components.filters import FilterState
from dashboard.components.theme import (
    ACCENT_NEG,
    ACCENT_TEAL,
    fmt_inr_exact,
    render_header,
    render_kpi_card,
    style_fig,
)


def render(data: dict[str, Any], fs: FilterState) -> None:
    render_header(
        "Free-Delivery Experiment Analysis (RCT)",
        "Aggregate-only view · Randomised user-level test (n = 42,000 assigned users, zero-order users included) · Free Delivery vs Control",
    )

    st.markdown(
        """
        <div class="decision-box">
            <b>Recommendation: STOP universal night free delivery.</b> Although night orders/user rose <b>+14.85%</b> over 8 weeks, the promo destroyed <b>−₹12.73/assigned user</b> in night variable contribution (95% CI [−₹14.38, −₹11.15], p = 7.3 × 10⁻⁵⁴), lost money in <b>all 4 cities</b>, showed no significant new-buyer conversion lift (p = 0.377), and decayed <b>88% by Weeks 7–8</b> (Week 8 lift: <b>−0.03%</b>, p = 0.994).
        </div>
        """,
        unsafe_allow_html=True,
    )

    exp_sum = data["exp_summary"]
    exp_wk = data["exp_weekly"]
    exp_br = data["exp_bridge"]
    exp_city = data["exp_city_het"]
    exp_bal = data["exp_balance"]
    nov = data["exp_novelty"]
    exp_users = data["agg_exp_users_city"]

    sub_u = exp_users.loc[exp_users["city_clean"].isin(fs.cities)]
    if sub_u.empty:
        st.warning("Select at least one city in the sidebar.")
        return

    if len(fs.cities) < 4:
        st.caption(f"Headline KPI cards filtered to {', '.join(fs.cities)} (full 8-week post-launch RCT window). Statistical CIs & novelty panels below reflect the full randomised 42,000-user sample.")

    t_row = sub_u.loc[sub_u["experiment_group"] == "free_delivery"].sum(numeric_only=True)
    c_row = sub_u.loc[sub_u["experiment_group"] == "control"].sum(numeric_only=True)

    n_t, n_c = int(t_row["assigned_users"]), int(c_row["assigned_users"])
    t_conv = 100.0 * float(t_row["night_converting_users"]) / n_t
    c_conv = 100.0 * float(c_row["night_converting_users"]) / n_c
    t_freq = float(t_row["night_orders"]) / n_t
    c_freq = float(c_row["night_orders"]) / n_c
    lift_freq = 100.0 * (t_freq / c_freq - 1.0) if c_freq > 0 else float("nan")
    t_aov = float(t_row["night_gmv_inr"]) / float(t_row["night_orders"]) if t_row["night_orders"] > 0 else float("nan")
    c_aov = float(c_row["night_gmv_inr"]) / float(c_row["night_orders"]) if c_row["night_orders"] > 0 else float("nan")
    t_cm = float(t_row["night_var_cm_inr"]) / n_t
    c_cm = float(c_row["night_var_cm_inr"]) / n_c

    k1, k2, k3, k4, k5 = st.columns(5)
    with k1:
        render_kpi_card("Assigned Users", f"{n_t + n_c:,}", f"T: {n_t:,} | C: {n_c:,}", "info")
    with k2:
        render_kpi_card("Night Conversion", f"{t_conv:.2f}% vs {c_conv:.2f}%", f"Δ {t_conv - c_conv:+.2f} pp (p=0.377 full)", "neutral")
    with k3:
        render_kpi_card("Night Orders / User", f"{t_freq:.4f} vs {c_freq:.4f}", f"Lift: {lift_freq:+.2f}%" if pd.notna(lift_freq) else "N/A", "pos" if pd.notna(lift_freq) and lift_freq > 0 else "neutral")
    with k4:
        render_kpi_card("Night AOV (Order)", f"{fmt_inr_exact(t_aov)} vs {fmt_inr_exact(c_aov)}" if pd.notna(t_aov) and pd.notna(c_aov) else "N/A", "Δ +₹0.99 (p=0.705 full)", "neutral")
    with k5:
        render_kpi_card("Night Var. CM / User", f"{fmt_inr_exact(t_cm)} vs {fmt_inr_exact(c_cm)}", f"Δ {fmt_inr_exact(t_cm - c_cm)} / user", "neg" if (t_cm - c_cm) < 0 else "pos")

    # Charts Row 1: Weekly Novelty + Profit Bridge
    c_l, c_r = st.columns([1.35, 1.0])
    with c_l:
        fig_nov = go.Figure()
        x_w = [f"Wk {int(w)}" for w in exp_wk["week_since_launch"]]
        fig_nov.add_trace(
            go.Scatter(
                x=x_w + x_w[::-1],
                y=exp_wk["diff_orders_ci_hi"].tolist() + exp_wk["diff_orders_ci_lo"].tolist()[::-1],
                fill="toself",
                fillcolor="rgba(20, 184, 166, 0.18)",
                line=dict(color="rgba(0,0,0,0)"),
                hoverinfo="skip",
                name="95% CI",
            )
        )
        fig_nov.add_trace(
            go.Scatter(
                x=x_w,
                y=exp_wk["diff_orders_per_user"],
                mode="lines+markers",
                line=dict(color=ACCENT_TEAL, width=2.5),
                name="Δ Orders / User (T − C)",
                customdata=exp_wk[["rel_lift_orders_pct", "orders_p_value", "diff_night_var_cm_per_user"]].to_numpy(),
                hovertemplate="<b>%{x}</b><br>Δ Orders/User: %{y:+.4f}<br>Rel. Lift: %{customdata[0]:+.1f}%<br>p-value: %{customdata[1]:.4f}<br>Δ Var. CM/User: ₹%{customdata[2]:+.2f}<extra></extra>",
            )
        )
        fig_nov.add_hline(y=0, line_dash="dash", line_color="#94A3B8", line_width=1)
        ols_b3 = nov["ols_night_orders_clustered"]["treatment_x_week"]
        fig_nov.update_yaxes(title="Δ Night Orders / Assigned User")
        st.plotly_chart(style_fig(fig_nov, height=360, title=f"Weekly Novelty Decay (OLS T×Wk = {ols_b3['coef']:.5f}, p = {ols_b3['p_value']:.2e})"), width="stretch")

    with c_r:
        nb = exp_br.loc[exp_br["scope"] == "Night (Variable Bridge)"].copy()
        colors = [ACCENT_NEG if v < 0 else ACCENT_TEAL for v in nb["diff_inr_per_assigned_user"]]
        fig_br = go.Figure(
            go.Bar(
                x=[s.replace("\n", "<br>") for s in nb["component"]],
                y=nb["diff_inr_per_assigned_user"],
                marker_color=colors,
                text=[f"₹{v:+.2f}" for v in nb["diff_inr_per_assigned_user"]],
                textposition="outside",
            )
        )
        fig_br.add_hline(y=0, line_color="#64748B", line_width=1)
        fig_br.update_yaxes(title="₹ / Assigned User (T − C)")
        st.plotly_chart(style_fig(fig_br, height=360, title="Night Profit Bridge (Full RCT, per Assigned User)"), width="stretch")

    c3, c4 = st.columns(2)
    with c3:
        x_w = [f"Wk {int(w)}" for w in exp_wk["week_since_launch"]]
        fig_wcm = go.Figure()
        fig_wcm.add_trace(
            go.Scatter(
                x=x_w + x_w[::-1],
                y=exp_wk["diff_night_var_cm_ci_hi"].tolist() + exp_wk["diff_night_var_cm_ci_lo"].tolist()[::-1],
                fill="toself",
                fillcolor="rgba(244, 63, 94, 0.16)",
                line=dict(color="rgba(0,0,0,0)"),
                hoverinfo="skip",
                name="95% CI",
            )
        )
        fig_wcm.add_trace(go.Scatter(x=x_w, y=exp_wk["diff_night_var_cm_per_user"], mode="lines+markers", line=dict(color=ACCENT_NEG, width=2.5), name="Δ Night Var. CM / User"))
        fig_wcm.add_hline(y=0, line_dash="dash", line_color="#94A3B8", line_width=1)
        fig_wcm.update_yaxes(title="INR / Assigned User")
        st.plotly_chart(style_fig(fig_wcm, height=320, title="Weekly Night Variable CM Loss (₹ / User)"), width="stretch")

    with c4:
        fig_ch = go.Figure()
        fig_ch.add_trace(go.Bar(x=exp_city["city_clean"], y=exp_city["diff_night_var_cm_per_user"], name="Night Δ Var. CM / User", marker_color=ACCENT_NEG, text=[f"₹{v:+.2f}" for v in exp_city["diff_night_var_cm_per_user"]], textposition="outside"))
        fig_ch.add_hline(y=0, line_color="#64748B", line_width=1)
        fig_ch.update_yaxes(title="INR / Assigned User (T − C)")
        st.plotly_chart(style_fig(fig_ch, height=320, title="City-Level Night Variable CM Impact (All 4 Negative)"), width="stretch")

    st.markdown("#### Full Hypothesis Test Results (All 42,000 Assigned Users, Seed = 42, 5,000 Bootstraps)")
    disp_cols = [
        "category", "metric", "treat_value", "ctrl_value", "diff_treat_minus_ctrl",
        "rel_lift_pct", "ci_95_lo", "ci_95_hi", "test_method", "p_value", "effect_size", "stat_sig_5pct",
    ]
    st.dataframe(exp_sum[disp_cols], width="stretch", hide_index=True)

    with st.expander("Pre-Treatment Randomisation Balance & SRM Checks"):
        integ = nov["integrity"]
        st.markdown(
            f"**SRM Check:** `χ² = {integ['srm_chi2']}`, **`p = {integ['srm_p_value']}`** (`PASS`) · "
            f"**Duplicates:** `{integ['duplicate_assignments']}` · **Missing:** `{integ['missing_assignments']}` · "
            f"**City Homogeneity:** `p = {integ['city_homogeneity_p_value']}` · "
            f"**Pre-Launch Night Orders:** `{integ['pre_launch_night_orders']}`"
        )
        st.dataframe(exp_bal, width="stretch", hide_index=True)

    dl1, dl2, dl3 = st.columns(3)
    with dl1:
        st.download_button("Download Experiment Summary (CSV)", exp_sum.to_csv(index=False).encode("utf-8"), "experiment_summary.csv", "text/csv")
    with dl2:
        st.download_button("Download Weekly Effects (CSV)", exp_wk.to_csv(index=False).encode("utf-8"), "experiment_weekly_effects.csv", "text/csv")
    with dl3:
        st.download_button("Download Balance Table (CSV)", exp_bal.to_csv(index=False).encode("utf-8"), "experiment_balance.csv", "text/csv")
