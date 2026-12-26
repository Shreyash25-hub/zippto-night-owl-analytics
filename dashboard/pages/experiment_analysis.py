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
        "Did Free Delivery Increase Night Orders?",
        "We compared two groups of 42,000 assigned customers — Free Delivery vs Control — including customers who placed no orders.",
    )

    st.markdown(
        """
        <div class="decision-box">
            <b>Recommendation: Stop free night delivery for everyone.</b> Night orders per customer went up <b>+14.85%</b> over 8 weeks, but the promotion lost <b>−₹12.73 per assigned customer</b> before store costs (95% CI [−₹14.38, −₹11.15], p = 7.3 × 10⁻⁵⁴). It lost money in <b>all 4 cities</b>, did not clearly attract new night buyers (p = 0.377), and the lift faded by <b>88% in Weeks 7–8</b> (Week 8: <b>−0.03%</b>, p = 0.994).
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
        st.caption(f"The cards below are filtered to {', '.join(fs.cities)} (Weeks 9–16). The charts and test tables use all 42,000 customers.")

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
        render_kpi_card("Assigned Customers", f"{n_t + n_c:,}", f"Free: {n_t:,} | Ctrl: {n_c:,}", "info")
    with k2:
        render_kpi_card("Tried Night Ordering", f"{t_conv:.2f}% vs {c_conv:.2f}%", f"Diff {t_conv - c_conv:+.2f} pp (p = 0.377)", "neutral")
    with k3:
        render_kpi_card("Night Orders / Customer", f"{t_freq:.4f} vs {c_freq:.4f}", f"Change: {lift_freq:+.2f}%" if pd.notna(lift_freq) else "N/A", "pos" if pd.notna(lift_freq) and lift_freq > 0 else "neutral")
    with k4:
        render_kpi_card("Night Basket (AOV)", f"{fmt_inr_exact(t_aov)} vs {fmt_inr_exact(c_aov)}" if pd.notna(t_aov) and pd.notna(c_aov) else "N/A", "Diff +₹0.99 (p = 0.705)", "neutral")
    with k5:
        render_kpi_card("Night Contribution / Customer", f"{fmt_inr_exact(t_cm)} vs {fmt_inr_exact(c_cm)}", f"Diff {fmt_inr_exact(t_cm - c_cm)} / customer", "neg" if (t_cm - c_cm) < 0 else "pos")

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
                name="Free Delivery − Control",
                customdata=exp_wk[["rel_lift_orders_pct", "orders_p_value", "diff_night_var_cm_per_user"]].to_numpy(),
                hovertemplate="<b>%{x}</b><br>Order diff / customer: %{y:+.4f}<br>% change: %{customdata[0]:+.1f}%<br>p-value: %{customdata[1]:.4f}<br>Contribution diff / customer: ₹%{customdata[2]:+.2f}<extra></extra>",
            )
        )
        fig_nov.add_hline(y=0, line_dash="dash", line_color="#94A3B8", line_width=1)
        ols_b3 = nov["ols_night_orders_clustered"]["treatment_x_week"]
        fig_nov.update_yaxes(title="Extra Night Orders per Customer")
        st.plotly_chart(style_fig(fig_nov, height=360, title=f"Did the Free-Delivery Lift Last Over Time? (p = {ols_b3['p_value']:.2e})"), width="stretch")

    with c_r:
        nb = exp_br.loc[exp_br["scope"] == "Night (Variable Bridge)"].copy()
        label_map = {
            "1. Direct Fee Subsidy": "1. Fee Subsidy<br>(baseline orders)",
            "2. Incremental Demand": "2. Extra Orders<br>(new demand)",
            "3. Basket / Discount /": "3. Basket / Disc. /<br>Refund Mix",
            "Net Night Δ Var. CM": "Net Change<br>(Free − Control)",
        }
        y_br = [
            label_map.get(s.split("\n")[0].strip(), s.split("\n")[0].strip())
            for s in nb["component"]
        ][::-1]
        v_br = nb["diff_inr_per_assigned_user"].tolist()[::-1]
        colors = [ACCENT_NEG if v < 0 else ACCENT_TEAL for v in v_br]
        fig_br = go.Figure(
            go.Bar(
                y=y_br,
                x=v_br,
                orientation="h",
                marker_color=colors,
                text=[f"₹{v:+.2f}" for v in v_br],
                textposition="outside",
                cliponaxis=False,
            )
        )
        fig_br.add_vline(x=0, line_color="#64748B", line_width=1)
        xmin = min(v_br) * 1.28
        xmax = max(max(v_br) * 1.45, 6.0)
        fig_br.update_xaxes(title="₹ / Customer (Free − Control)", range=[xmin, xmax], automargin=True)
        fig_br.update_yaxes(automargin=True)
        st.plotly_chart(style_fig(fig_br, height=370, title="Where Did the Money Go? (per Customer)"), width="stretch")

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
        fig_wcm.add_trace(go.Scatter(x=x_w, y=exp_wk["diff_night_var_cm_per_user"], mode="lines+markers", line=dict(color=ACCENT_NEG, width=2.5), name="Free Delivery − Control"))
        fig_wcm.add_hline(y=0, line_dash="dash", line_color="#94A3B8", line_width=1)
        fig_wcm.update_yaxes(title="₹ per Customer")
        st.plotly_chart(style_fig(fig_wcm, height=320, title="Weekly Night Contribution Loss per Customer (₹)"), width="stretch")

    with c4:
        fig_ch = go.Figure()
        fig_ch.add_trace(go.Bar(x=exp_city["city_clean"], y=exp_city["diff_night_var_cm_per_user"], name="Free Delivery − Control", marker_color=ACCENT_NEG, text=[f"₹{v:+.2f}" for v in exp_city["diff_night_var_cm_per_user"]], textposition="outside"))
        fig_ch.add_hline(y=0, line_color="#64748B", line_width=1)
        fig_ch.update_yaxes(title="₹ per Customer (Free Delivery − Control)")
        st.plotly_chart(style_fig(fig_ch, height=320, title="Did Free Delivery Lose Money in Every City?"), width="stretch")

    st.markdown("#### Detailed Experiment Results")
    st.caption(
        "All 42,000 assigned customers are included (random seed = 42, 5,000 bootstrap samples). "
        "A small p-value (below 0.05) means the difference is unlikely to be due to random chance; "
        "the 95% confidence interval shows the likely range for the true difference."
    )
    disp_cols = [
        "category", "metric", "treat_value", "ctrl_value", "diff_treat_minus_ctrl",
        "rel_lift_pct", "ci_95_lo", "ci_95_hi", "test_method", "p_value", "effect_size", "stat_sig_5pct",
    ]
    exp_disp = exp_sum[disp_cols].copy()
    # Format 95% CI compactly so the table fits cleanly on normal desktop screens
    exp_disp["95% CI"] = exp_disp.apply(
        lambda r: (
            f"[{r['ci_95_lo']:.4f}, {r['ci_95_hi']:.4f}]"
            if pd.notna(r["ci_95_lo"]) and pd.notna(r["ci_95_hi"])
            else "—"
        ),
        axis=1,
    )
    exp_disp = exp_disp.rename(
        columns={
            "category": "Category",
            "metric": "Metric",
            "treat_value": "Free Del.",
            "ctrl_value": "Control",
            "diff_treat_minus_ctrl": "Diff (T − C)",
            "rel_lift_pct": "% Change",
            "test_method": "Test",
            "p_value": "P-value",
            "effect_size": "Effect Size",
            "stat_sig_5pct": "Sig. (5%)?",
        }
    )
    show_cols = [
        "Metric", "Free Del.", "Control", "Diff (T − C)", "% Change",
        "95% CI", "P-value", "Sig. (5%)?", "Test", "Effect Size", "Category",
    ]
    st.dataframe(exp_disp[show_cols], width="stretch", hide_index=True)

    with st.expander("Were the Two Groups Balanced Before Launch?"):
        integ = nov["integrity"]
        st.markdown(
            f"**Group-size check (SRM):** `χ² = {integ['srm_chi2']}`, **`p = {integ['srm_p_value']}`** (balanced — close to 50/50) · "
            f"**Duplicate assignments:** `{integ['duplicate_assignments']}` · **Missing:** `{integ['missing_assignments']}` · "
            f"**City split check:** `p = {integ['city_homogeneity_p_value']}` · "
            f"**Night orders before launch:** `{integ['pre_launch_night_orders']}`"
        )
        bal_disp = exp_bal.rename(
            columns={
                "covariate": "Pre-Launch Measure",
                "denominator": "Who Is Included",
                "treat_n": "Free Delivery Count",
                "ctrl_n": "Control Count",
                "treat_mean": "Free Delivery Average",
                "ctrl_mean": "Control Average",
                "diff_treat_minus_ctrl": "Difference Between Groups",
                "smd": "Standardised Difference",
                "t_or_chi2_stat": "Test Statistic",
                "p_value": "P-value",
                "balanced_flag": "Balance Check",
            }
        )
        st.dataframe(bal_disp, width="stretch", hide_index=True)

    dl1, dl2, dl3 = st.columns(3)
    with dl1:
        st.download_button("Download Experiment Results (CSV)", exp_sum.to_csv(index=False).encode("utf-8"), "experiment_summary.csv", "text/csv")
    with dl2:
        st.download_button("Download Weekly Experiment Effects (CSV)", exp_wk.to_csv(index=False).encode("utf-8"), "experiment_weekly_effects.csv", "text/csv")
    with dl3:
        st.download_button("Download Group Balance Check (CSV)", exp_bal.to_csv(index=False).encode("utf-8"), "experiment_balance.csv", "text/csv")
