"""Phase 7: Free-Delivery Randomised Experiment Analysis (Mandatory M4).

Design principles:
- Assignment unit & denominator: ALL 42,000 assigned users in `dim_experiment`
  (`free_delivery`: 21,098 | `control`: 20,902), INCLUDING zero-order users.
- Fixed random seed (`RANDOM_SEED = 42`) for 100% reproducible bootstrap CIs.
- Pre-treatment balance checks strictly use pre-launch data (< 2026-09-28 IST).
- Separates causal variable contribution effects (shared-store reality) from
  fixed-store-cost allocation artifacts.
- Tests novelty formally via customer-clustered OLS interaction regression
  plus early-vs-late week contrasts (never eyeballing charts alone).
- Produces publication-quality charts in `reports/experiment_visuals/`.

Run from project root:
    python -m src.experiment
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy import stats

from src.clean_data import LAUNCH_TIMESTAMP_IST
from src.load_data import PROJECT_ROOT

RANDOM_SEED = 42
BOOTSTRAP_REPS = 5000
ALPHA = 0.05
TREAT_GROUP = "free_delivery"
CTRL_GROUP = "control"


# ---------------------------------------------------------------------------
# Statistical helper functions
# ---------------------------------------------------------------------------
def cohens_d(treat: np.ndarray, ctrl: np.ndarray) -> float:
    """Compute Hedges-style pooled-SD Cohen's d (treat - ctrl)."""
    n1, n0 = len(treat), len(ctrl)
    s1, s0 = np.var(treat, ddof=1), np.var(ctrl, ddof=1)
    sp = np.sqrt(((n1 - 1) * s1 + (n0 - 1) * s0) / (n1 + n0 - 2))
    return float((np.mean(treat) - np.mean(ctrl)) / sp) if sp > 0 else 0.0


def cohens_h(p_treat: float, p_ctrl: float) -> float:
    """Compute Cohen's h effect size for difference in two proportions."""
    return float(2.0 * (np.arcsin(np.sqrt(p_treat)) - np.arcsin(np.sqrt(p_ctrl))))


def bootstrap_diff_ci(
    treat: np.ndarray,
    ctrl: np.ndarray,
    rng: np.random.Generator,
    n_boot: int = BOOTSTRAP_REPS,
    alpha: float = ALPHA,
) -> tuple[float, float]:
    """Fast vectorized percentile bootstrap CI for E[treat] - E[ctrl]."""
    n1, n0 = len(treat), len(ctrl)
    # Process in chunks to keep RAM tiny
    chunk = 500
    diffs = np.empty(n_boot, dtype=np.float64)
    for start in range(0, n_boot, chunk):
        size = min(chunk, n_boot - start)
        idx1 = rng.integers(0, n1, size=(size, n1))
        idx0 = rng.integers(0, n0, size=(size, n0))
        diffs[start : start + size] = treat[idx1].mean(axis=1) - ctrl[idx0].mean(axis=1)
    lo, hi = np.quantile(diffs, [alpha / 2.0, 1.0 - alpha / 2.0])
    return float(lo), float(hi)


def cluster_bootstrap_aov_diff_ci(
    order_df: pd.DataFrame,
    value_col: str,
    rng: np.random.Generator,
    n_boot: int = 2000,
    alpha: float = ALPHA,
) -> tuple[float, float, float, float, float]:
    """Customer-cluster bootstrap CI for order-level AOV difference (treat - ctrl).

    Because repeat customers generate multiple correlated orders, resampling
    customers (with their sum and count of orders) yields valid CIs.
    """
    cust_agg = (
        order_df.groupby(["experiment_group", "customer_id"], as_index=False)
        .agg(val_sum=(value_col, "sum"), n_ord=(value_col, "count"))
    )
    t_df = cust_agg.loc[cust_agg["experiment_group"] == TREAT_GROUP]
    c_df = cust_agg.loc[cust_agg["experiment_group"] == CTRL_GROUP]
    ts, tn = t_df["val_sum"].to_numpy(dtype=np.float64), t_df["n_ord"].to_numpy(dtype=np.float64)
    cs, cn = c_df["val_sum"].to_numpy(dtype=np.float64), c_df["n_ord"].to_numpy(dtype=np.float64)

    mean_t = float(ts.sum() / tn.sum())
    mean_c = float(cs.sum() / cn.sum())
    point = mean_t - mean_c

    nt, nc = len(ts), len(cs)
    diffs = np.empty(n_boot, dtype=np.float64)
    chunk = 250
    for start in range(0, n_boot, chunk):
        size = min(chunk, n_boot - start)
        it = rng.integers(0, nt, size=(size, nt))
        ic = rng.integers(0, nc, size=(size, nc))
        mt = ts[it].sum(axis=1) / tn[it].sum(axis=1)
        mc = cs[ic].sum(axis=1) / cn[ic].sum(axis=1)
        diffs[start : start + size] = mt - mc

    se = float(np.std(diffs, ddof=1))
    lo, hi = np.quantile(diffs, [alpha / 2.0, 1.0 - alpha / 2.0])
    z = point / se if se > 0 else 0.0
    p_val = float(2.0 * (1.0 - stats.norm.cdf(abs(z))))
    return mean_t, mean_c, float(lo), float(hi), p_val


def two_prop_z_test(x1: int, n1: int, x0: int, n0: int) -> dict[str, float]:
    """Two-proportion z-test (pooled variance for p-value, unpooled Wald 95% CI)."""
    p1 = x1 / n1
    p0 = x0 / n0
    diff = p1 - p0
    p_pool = (x1 + x0) / (n1 + n0)
    se_pool = np.sqrt(p_pool * (1.0 - p_pool) * (1.0 / n1 + 1.0 / n0))
    z = diff / se_pool if se_pool > 0 else 0.0
    p_val = float(2.0 * (1.0 - stats.norm.cdf(abs(z))))
    se_unpool = np.sqrt(p1 * (1.0 - p1) / n1 + p0 * (1.0 - p0) / n0)
    ci_lo = diff - 1.959964 * se_unpool
    ci_hi = diff + 1.959964 * se_unpool
    rel_lift_pct = 100.0 * (p1 / p0 - 1.0) if p0 > 0 else np.nan
    return {
        "treat_mean": float(p1),
        "ctrl_mean": float(p0),
        "diff": float(diff),
        "rel_lift_pct": float(rel_lift_pct),
        "ci_lo": float(ci_lo),
        "ci_hi": float(ci_hi),
        "test_stat": float(z),
        "p_value": p_val,
        "effect_size": cohens_h(p1, p0),
    }


def continuous_comparison(
    treat: np.ndarray,
    ctrl: np.ndarray,
    rng: np.random.Generator,
    n_boot: int = BOOTSTRAP_REPS,
) -> dict[str, float]:
    """Welch t-test + customer bootstrap 95% CI + Mann-Whitney U + Cohen's d."""
    m1, m0 = float(np.mean(treat)), float(np.mean(ctrl))
    diff = m1 - m0
    t_res = stats.ttest_ind(treat, ctrl, equal_var=False)
    mw_res = stats.mannwhitneyu(treat, ctrl, alternative="two-sided")
    boot_lo, boot_hi = bootstrap_diff_ci(treat, ctrl, rng=rng, n_boot=n_boot)
    rel_lift_pct = 100.0 * (m1 / m0 - 1.0) if abs(m0) > 1e-12 else np.nan
    return {
        "treat_mean": m1,
        "ctrl_mean": m0,
        "diff": diff,
        "rel_lift_pct": float(rel_lift_pct),
        "ci_lo": boot_lo,
        "ci_hi": boot_hi,
        "test_stat": float(t_res.statistic),
        "p_value": float(t_res.pvalue),
        "mw_p_value": float(mw_res.pvalue),
        "effect_size": cohens_d(treat, ctrl),
    }


def ols_customer_clustered(
    df: pd.DataFrame, y_col: str, treat_col: str = "is_treat", week_col: str = "w_idx"
) -> dict[str, Any]:
    """Closed-form OLS `y = b0 + b1*Treat + b2*w + b3*(Treat*w)` with customer-clustered SEs.

    Because our panel is balanced across 42,000 independent customer clusters
    (each observed in all 8 post-launch weeks), computing the exact sandwich
    variance estimator `(X'X)^-1 (sum_i X_i' e_i e_i' X_i) (X'X)^-1` is exact
    and runs in < 0.2 seconds with zero extra dependencies.
    """
    y = df[y_col].to_numpy(dtype=np.float64)
    tr = df[treat_col].to_numpy(dtype=np.float64)
    w = df[week_col].to_numpy(dtype=np.float64)
    X = np.column_stack([np.ones_like(tr), tr, w, tr * w])

    xtx_inv = np.linalg.inv(X.T @ X)
    beta = xtx_inv @ (X.T @ y)
    resid = y - X @ beta

    # Sum score contributions X_i' e_i per customer cluster
    scores = X * resid[:, None]
    cluster_codes = pd.Categorical(df["customer_id"]).codes
    n_clusters = int(cluster_codes.max()) + 1
    G = np.zeros((n_clusters, 4), dtype=np.float64)
    np.add.at(G, cluster_codes, scores)

    # Small-sample CR1 correction factor
    n_obs, k = X.shape
    dfc = (n_clusters / (n_clusters - 1)) * ((n_obs - 1) / (n_obs - k))
    meat = dfc * (G.T @ G)
    vcov = xtx_inv @ meat @ xtx_inv
    se = np.sqrt(np.diag(vcov))
    t_stats = beta / se
    p_vals = 2.0 * (1.0 - stats.t.cdf(np.abs(t_stats), df=n_clusters - 1))

    names = ["intercept", "treatment_wk1", "week_trend_ctrl", "treatment_x_week"]
    out = {}
    for i, nm in enumerate(names):
        ci_lo = beta[i] - 1.959964 * se[i]
        ci_hi = beta[i] + 1.959964 * se[i]
        out[nm] = {
            "coef": float(beta[i]),
            "se_clustered": float(se[i]),
            "t_stat": float(t_stats[i]),
            "p_value": float(p_vals[i]),
            "ci_lo": float(ci_lo),
            "ci_hi": float(ci_hi),
        }
    return out


# ---------------------------------------------------------------------------
# A. Randomisation & Pre-Treatment Balance Checks
# ---------------------------------------------------------------------------
def run_balance_checks(
    dim_exp: pd.DataFrame,
    dim_cust: pd.DataFrame,
    fact_orders: pd.DataFrame,
    fact_refunds: pd.DataFrame,
) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Verify SRM, assignment integrity, and pre-launch covariate balance."""
    # Assignment integrity
    n_total = len(dim_exp)
    n_treat = int((dim_exp["experiment_group"] == TREAT_GROUP).sum())
    n_ctrl = int((dim_exp["experiment_group"] == CTRL_GROUP).sum())
    srm_chi2, srm_p = stats.chisquare([n_treat, n_ctrl], f_exp=[n_total / 2, n_total / 2])

    # Pre-treatment orders strictly BEFORE launch (Weeks 1-8)
    pre_orders = fact_orders.loc[~fact_orders["is_since_launch"]].copy()
    pre_refunds = fact_refunds.loc[~fact_refunds["is_since_launch"]].copy()
    pre_ref_by_cust = pre_refunds.groupby("customer_id")["refund_gmv"].sum().rename("pre_refund_gmv")

    pre_agg = (
        pre_orders.groupby("customer_id", as_index=False)
        .agg(
            pre_orders=("order_id", "count"),
            pre_gmv=("gmv", "sum"),
            pre_discount=("discount", "sum"),
            pre_promo_orders=("promo_code", lambda s: int(s.notna().sum())),
            pre_night_orders=("period", lambda s: int((s == "night").sum())),
            pre_on_time_orders=("on_time", "sum"),
        )
    )

    panel = (
        dim_exp.merge(dim_cust, on="customer_id", how="left")
        .merge(pre_agg, on="customer_id", how="left")
        .merge(pre_ref_by_cust, on="customer_id", how="left")
    )
    for col in [
        "pre_orders",
        "pre_gmv",
        "pre_discount",
        "pre_promo_orders",
        "pre_night_orders",
        "pre_on_time_orders",
        "pre_refund_gmv",
    ]:
        panel[col] = panel[col].fillna(0.0)

    launch_day = pd.Timestamp("2026-09-28")
    panel["tenure_days_at_launch"] = (
        launch_day - pd.to_datetime(panel["signup_date"])
    ).dt.days.astype(float)
    panel["pre_has_order"] = (panel["pre_orders"] >= 1).astype(float)
    panel["pre_cust_aov"] = np.where(panel["pre_orders"] > 0, panel["pre_gmv"] / panel["pre_orders"], np.nan)
    panel["pre_refund_abs"] = -panel["pre_refund_gmv"]

    treat_p = panel.loc[panel["experiment_group"] == TREAT_GROUP]
    ctrl_p = panel.loc[panel["experiment_group"] == CTRL_GROUP]

    balance_rows: list[dict[str, Any]] = []
    continuous_vars = [
        ("tenure_days_at_launch", "Account tenure at launch (days)", "All assigned"),
        ("pre_orders", "Pre-launch orders per user (Wks 1-8)", "All assigned"),
        ("pre_gmv", "Pre-launch GMV per user (INR, Wks 1-8)", "All assigned"),
        ("pre_discount", "Pre-launch discount per user (INR)", "All assigned"),
        ("pre_promo_orders", "Pre-launch promo orders per user", "All assigned"),
        ("pre_refund_abs", "Pre-launch refunded GMV per user (INR)", "All assigned"),
        ("pre_has_order", "Pre-launch active buyer share", "All assigned"),
        ("pre_night_orders", "Pre-launch night orders per user", "All assigned"),
        ("pre_cust_aov", "Pre-launch customer AOV (INR, buyers only)", "Pre-launch buyers"),
    ]
    for col, label, denom in continuous_vars:
        tv = treat_p[col].dropna().to_numpy(dtype=np.float64)
        cv = ctrl_p[col].dropna().to_numpy(dtype=np.float64)
        tm, cm = float(tv.mean()), float(cv.mean())
        diff = tm - cm
        d = cohens_d(tv, cv)
        if tv.std() == 0 and cv.std() == 0:
            p_val = 1.0
            t_stat = 0.0
        else:
            t_res = stats.ttest_ind(tv, cv, equal_var=False)
            t_stat, p_val = float(t_res.statistic), float(t_res.pvalue)
        balance_rows.append(
            {
                "covariate": label,
                "denominator": denom,
                "treat_n": len(tv),
                "ctrl_n": len(cv),
                "treat_mean": round(tm, 4),
                "ctrl_mean": round(cm, 4),
                "diff_treat_minus_ctrl": round(diff, 4),
                "smd": round(d, 5),
                "t_or_chi2_stat": round(t_stat, 4),
                "p_value": round(p_val, 4),
                "balanced_flag": "BALANCED" if (abs(d) < 0.05 and p_val >= 0.05) else ("MINOR_DIFF" if abs(d) < 0.05 else "IMBALANCED"),
            }
        )

    # City distribution homogeneity check
    ct = pd.crosstab(panel["experiment_group"], panel["city"])
    chi2_city, p_city, dof_city, _ = stats.chi2_contingency(ct)
    for city in sorted(panel["city"].unique()):
        tp = float((treat_p["city"] == city).mean())
        cp = float((ctrl_p["city"] == city).mean())
        balance_rows.append(
            {
                "covariate": f"City share: {city}",
                "denominator": "All assigned",
                "treat_n": len(treat_p),
                "ctrl_n": len(ctrl_p),
                "treat_mean": round(tp, 4),
                "ctrl_mean": round(cp, 4),
                "diff_treat_minus_ctrl": round(tp - cp, 4),
                "smd": round(cohens_h(tp, cp), 5),
                "t_or_chi2_stat": round(float(chi2_city), 4),
                "p_value": round(float(p_city), 4),
                "balanced_flag": "BALANCED" if p_city >= 0.05 else "MINOR_DIFF",
            }
        )

    integrity = {
        "total_assigned_users": n_total,
        "treatment_users": n_treat,
        "control_users": n_ctrl,
        "treatment_share_pct": round(100.0 * n_treat / n_total, 4),
        "srm_chi2": round(float(srm_chi2), 4),
        "srm_p_value": round(float(srm_p), 4),
        "srm_pass": bool(srm_p >= 0.01),
        "duplicate_assignments": int(dim_exp.duplicated(subset=["customer_id"]).sum()),
        "missing_assignments": int((~dim_cust["customer_id"].isin(dim_exp["customer_id"])).sum()),
        "assignment_dates": dim_exp["assigned_at"].value_counts().to_dict(),
        "city_homogeneity_chi2": round(float(chi2_city), 4),
        "city_homogeneity_p_value": round(float(p_city), 4),
        "city_homogeneity_dof": int(dof_city),
        "pre_launch_night_orders": int((pre_orders["period"] == "night").sum()),
    }
    return pd.DataFrame(balance_rows), integrity


# ---------------------------------------------------------------------------
# Visualization builder (enterprise dark navy style matching future dashboard)
# ---------------------------------------------------------------------------
def build_visuals(
    weekly_df: pd.DataFrame,
    city_df: pd.DataFrame,
    bridge_df: pd.DataFrame,
    user_panel: pd.DataFrame,
    visuals_dir: Path,
) -> list[str]:
    """Generate clean, high-resolution experiment analysis charts."""
    visuals_dir.mkdir(parents=True, exist_ok=True)
    saved: list[str] = []

    BG = "#0F172A"
    PANEL = "#1E293B"
    GRID = "#334155"
    TEXT = "#E2E8F0"
    MUTED = "#94A3B8"
    TEAL = "#14B8A6"
    BLUE = "#3B82F6"
    CORAL = "#F43F5E"
    AMBER = "#F59E0B"

    plt.rcParams.update(
        {
            "figure.facecolor": BG,
            "axes.facecolor": PANEL,
            "axes.edgecolor": GRID,
            "axes.labelcolor": TEXT,
            "xtick.color": MUTED,
            "ytick.color": MUTED,
            "text.color": TEXT,
            "grid.color": GRID,
            "grid.alpha": 0.5,
            "font.size": 10,
        }
    )

    # 1. Weekly novelty effect (2x2 panel)
    fig, axes = plt.subplots(2, 2, figsize=(13, 8.5))
    fig.suptitle(
        "Free-Delivery Experiment — Weekly Trends & Novelty Check (Weeks 1–8 Post-Launch)",
        fontsize=14,
        fontweight="bold",
        y=0.98,
    )
    w = weekly_df["week_since_launch"].to_numpy()
    wlabels = [f"Wk {int(x)}" for x in w]

    # Top-left: Night orders per user
    ax = axes[0, 0]
    ax.plot(w, weekly_df["treat_night_orders_per_user"], marker="o", color=TEAL, lw=2.3, label="Free Delivery")
    ax.plot(w, weekly_df["ctrl_night_orders_per_user"], marker="s", color=BLUE, lw=2.3, label="Control")
    ax.set_title("Night Orders per Assigned User")
    ax.set_xticks(w, wlabels)
    ax.grid(True, axis="y")
    ax.legend(frameon=False)

    # Top-right: Weekly difference with 95% CI
    ax = axes[0, 1]
    d = weekly_df["diff_orders_per_user"].to_numpy()
    lo = weekly_df["diff_orders_ci_lo"].to_numpy()
    hi = weekly_df["diff_orders_ci_hi"].to_numpy()
    ax.axhline(0, color=MUTED, ls="--", lw=1)
    ax.fill_between(w, lo, hi, color=TEAL, alpha=0.22, label="95% CI")
    ax.plot(w, d, marker="o", color=TEAL, lw=2.3, label="Treatment − Control")
    ax.set_title("Night Order Frequency Lift (Δ Orders/User, 95% CI)")
    ax.set_xticks(w, wlabels)
    ax.grid(True, axis="y")
    ax.legend(frameon=False)

    # Bottom-left: Weekly conversion
    ax = axes[1, 0]
    ax.plot(w, weekly_df["treat_conversion_pct"], marker="o", color=TEAL, lw=2.3, label="Free Delivery")
    ax.plot(w, weekly_df["ctrl_conversion_pct"], marker="s", color=BLUE, lw=2.3, label="Control")
    ax.set_title("Weekly Night Customer Conversion (%)")
    ax.set_xticks(w, wlabels)
    ax.set_ylabel("% of assigned users")
    ax.grid(True, axis="y")
    ax.legend(frameon=False)

    # Bottom-right: Weekly variable CM diff per user
    ax = axes[1, 1]
    cm_d = weekly_df["diff_night_var_cm_per_user"].to_numpy()
    cm_lo = weekly_df["diff_night_var_cm_ci_lo"].to_numpy()
    cm_hi = weekly_df["diff_night_var_cm_ci_hi"].to_numpy()
    ax.axhline(0, color=MUTED, ls="--", lw=1)
    ax.fill_between(w, cm_lo, cm_hi, color=CORAL, alpha=0.20, label="95% CI")
    ax.plot(w, cm_d, marker="o", color=CORAL, lw=2.3, label="Δ Night Var. CM / User")
    ax.set_title("Weekly Night Variable CM Impact (INR/User, 95% CI)")
    ax.set_xticks(w, wlabels)
    ax.set_ylabel("INR per assigned user")
    ax.grid(True, axis="y")
    ax.legend(frameon=False)

    plt.tight_layout(rect=[0, 0, 1, 0.94])
    p1 = visuals_dir / "weekly_novelty_effects.png"
    fig.savefig(p1, dpi=150)
    plt.close(fig)
    saved.append(str(p1))

    # 2. Financial decomposition waterfall (Treatment - Control per assigned user, Night)
    night_b = bridge_df.loc[bridge_df["scope"] == "Night (Variable Bridge)"].copy()
    fig, ax = plt.subplots(figsize=(11.5, 5.8))
    labels = night_b["component"].tolist()
    vals = night_b["diff_inr_per_assigned_user"].to_numpy()
    colors = []
    for ctype, v in zip(night_b["row_type"], vals):
        if ctype == "total":
            colors.append(CORAL if v < 0 else TEAL)
        else:
            colors.append(TEAL if v >= 0 else CORAL)
    x = np.arange(len(labels))
    bars = ax.bar(x, vals, color=colors, width=0.62, edgecolor=BG, lw=0.8)
    ax.axhline(0, color=MUTED, lw=1)
    for bar, v in zip(bars, vals):
        va = "bottom" if v >= 0 else "top"
        offset = 0.35 if v >= 0 else -0.35
        ax.text(
            bar.get_x() + bar.get_width() / 2,
            v + offset,
            f"₹{v:+.2f}",
            ha="center",
            va=va,
            fontsize=9.5,
            fontweight="bold",
            color=TEXT,
        )
    ax.set_xticks(x, labels, rotation=16, ha="right")
    ax.set_ylabel("INR per Assigned User (Treatment − Control)")
    ax.set_title("Night Experiment Profit Bridge: Free Delivery vs Control (Per Assigned User)", fontsize=13, fontweight="bold")
    ax.grid(True, axis="y")
    plt.tight_layout()
    p2 = visuals_dir / "experiment_financial_bridge.png"
    fig.savefig(p2, dpi=150)
    plt.close(fig)
    saved.append(str(p2))

    # 3. City heterogeneity (order lift vs variable CM impact)
    fig, axes = plt.subplots(1, 2, figsize=(12, 4.8))
    cities = city_df["city_clean"].tolist()
    xc = np.arange(len(cities))

    ax = axes[0]
    bars = ax.bar(xc, city_df["lift_night_orders_pct"], color=TEAL, width=0.55)
    for bar, v in zip(bars, city_df["lift_night_orders_pct"]):
        ax.text(bar.get_x() + bar.get_width() / 2, v + 0.4, f"+{v:.1f}%", ha="center", fontsize=9.5, fontweight="bold")
    ax.set_xticks(xc, cities)
    ax.set_ylabel("Relative Lift (%)")
    ax.set_title("Night Order Frequency Lift by City")
    ax.grid(True, axis="y")

    ax = axes[1]
    cm_vals = city_df["diff_night_var_cm_per_user"].to_numpy()
    bcolors = [CORAL if v < 0 else TEAL for v in cm_vals]
    bars = ax.bar(xc, cm_vals, color=bcolors, width=0.55)
    ax.axhline(0, color=MUTED, lw=1)
    for bar, v in zip(bars, cm_vals):
        va = "top" if v < 0 else "bottom"
        off = -0.35 if v < 0 else 0.35
        ax.text(bar.get_x() + bar.get_width() / 2, v + off, f"₹{v:+.2f}", ha="center", va=va, fontsize=9.5, fontweight="bold")
    ax.set_xticks(xc, cities)
    ax.set_ylabel("Δ Night Var. CM / Assigned User (INR)")
    ax.set_title("Night Variable CM Impact by City")
    ax.grid(True, axis="y")

    fig.suptitle("City-Level Heterogeneity — Free-Delivery Experiment (Since Launch)", fontsize=13, fontweight="bold", y=0.99)
    plt.tight_layout(rect=[0, 0, 1, 0.94])
    p3 = visuals_dir / "city_heterogeneity.png"
    fig.savefig(p3, dpi=150)
    plt.close(fig)
    saved.append(str(p3))

    # 4. Arm comparison summary (Night orders, Conversion, Variable CM)
    fig, axes = plt.subplots(1, 3, figsize=(12.5, 4.4))
    arms = ["Control", "Free Delivery"]
    t_sub = user_panel.loc[user_panel["experiment_group"] == TREAT_GROUP]
    c_sub = user_panel.loc[user_panel["experiment_group"] == CTRL_GROUP]

    specs = [
        ("Night Conversion (%)", [100 * c_sub["night_conv"].mean(), 100 * t_sub["night_conv"].mean()], "%"),
        ("Night Orders / Assigned User", [c_sub["night_orders"].mean(), t_sub["night_orders"].mean()], ""),
        ("Night Variable CM / Assigned User", [c_sub["night_var_cm"].mean(), t_sub["night_var_cm"].mean()], "₹"),
    ]
    for ax, (title, vals, unit) in zip(axes, specs):
        bars = ax.bar(arms, vals, color=[BLUE, TEAL], width=0.5)
        for bar, v in zip(bars, vals):
            lbl = f"{v:.2f}%" if unit == "%" else (f"₹{v:.2f}" if unit == "₹" else f"{v:.4f}")
            ax.text(bar.get_x() + bar.get_width() / 2, v + (max(vals) * 0.02), lbl, ha="center", fontweight="bold")
        ax.set_title(title)
        ax.set_ylim(0, max(vals) * 1.18)
        ax.grid(True, axis="y")

    fig.suptitle("Headline Experiment Outcomes (All 42,000 Assigned Users, Incl. Zero-Order Users)", fontsize=12.5, fontweight="bold", y=0.99)
    plt.tight_layout(rect=[0, 0, 1, 0.93])
    p4 = visuals_dir / "headline_arm_comparison.png"
    fig.savefig(p4, dpi=150)
    plt.close(fig)
    saved.append(str(p4))

    return saved


# ---------------------------------------------------------------------------
# Main Experiment Pipeline
# ---------------------------------------------------------------------------
def run_experiment_analysis(project_root: Path | None = None) -> dict[str, Any]:
    """Execute complete Phase 7 experiment analysis and save all outputs."""
    root = project_root or PROJECT_ROOT
    processed = root / "data" / "processed"
    exports_dir = root / "exports"
    visuals_dir = root / "reports" / "experiment_visuals"
    exports_dir.mkdir(parents=True, exist_ok=True)
    visuals_dir.mkdir(parents=True, exist_ok=True)

    rng = np.random.default_rng(RANDOM_SEED)

    dim_exp = pd.read_parquet(processed / "dim_experiment.parquet")
    dim_cust = pd.read_parquet(processed / "dim_customers.parquet")
    fact_orders = pd.read_parquet(processed / "fact_orders.parquet")
    fact_refunds = pd.read_parquet(processed / "fact_refunds.parquet")
    ue = pd.read_parquet(processed / "fact_unit_economics.parquet")
    cal = pd.read_parquet(processed / "store_nights_calendar.parquet")

    # A. Randomisation & pre-treatment balance
    balance_df, integrity = run_balance_checks(dim_exp, dim_cust, fact_orders, fact_refunds)
    balance_df.to_csv(exports_dir / "experiment_balance.csv", index=False)

    # Build assigned-user-level post-launch outcome table (42,000 rows incl. zeros!)
    def _agg_slice(df: pd.DataFrame, prefix: str) -> pd.DataFrame:
        return (
            df.groupby("customer_id", as_index=False)
            .agg(
                **{
                    f"{prefix}_orders": ("order_id", "count"),
                    f"{prefix}_gmv": ("gmv", "sum"),
                    f"{prefix}_discount": ("discount", "sum"),
                    f"{prefix}_goods_contrib": ("goods_contribution_inr", "sum"),
                    f"{prefix}_delivery_fee": ("delivery_fee", "sum"),
                    f"{prefix}_refund_gmv": ("refund_gmv", "sum"),
                    f"{prefix}_refund_impact": ("refund_impact_inr", "sum"),
                    f"{prefix}_rider_cost": ("rider_cost_inr", "sum"),
                    f"{prefix}_packaging_cost": ("packaging_cost_inr", "sum"),
                    f"{prefix}_var_cm": ("contribution_before_store_inr", "sum"),
                    f"{prefix}_alloc_store_cost": ("allocated_night_store_cost_inr", "sum"),
                    f"{prefix}_full_cm_order_alloc": ("full_contribution_inr", "sum"),
                }
            )
        )

    night_u = _agg_slice(ue.loc[ue["period"] == "night"], "night")
    day_u = _agg_slice(ue.loc[ue["period"] == "day"], "day")
    tot_u = _agg_slice(ue, "total")

    user_panel = (
        dim_exp.merge(dim_cust[["customer_id", "city"]], on="customer_id", how="left")
        .merge(night_u, on="customer_id", how="left")
        .merge(day_u, on="customer_id", how="left")
        .merge(tot_u, on="customer_id", how="left")
    )
    num_cols = [c for c in user_panel.columns if c not in ("customer_id", "experiment_group", "assigned_at", "city")]
    user_panel[num_cols] = user_panel[num_cols].fillna(0.0)

    # Equal per-user fixed night store cost allocation (reflects shared dark-store reality!)
    total_cal_store_cost = float(cal["night_store_cost_inr"].sum())
    per_user_fixed_store = total_cal_store_cost / len(user_panel)
    user_panel["equal_fixed_store_cost"] = per_user_fixed_store
    user_panel["night_full_cm_equal_store"] = user_panel["night_var_cm"] - per_user_fixed_store
    user_panel["total_full_cm_equal_store"] = user_panel["total_var_cm"] - per_user_fixed_store

    # Binary indicators (denominator = ALL assigned users)
    user_panel["night_conv"] = (user_panel["night_orders"] >= 1).astype(int)
    user_panel["night_repeat_all"] = (user_panel["night_orders"] >= 2).astype(int)
    user_panel["day_conv"] = (user_panel["day_orders"] >= 1).astype(int)
    user_panel["any_conv"] = (user_panel["total_orders"] >= 1).astype(int)

    t_df = user_panel.loc[user_panel["experiment_group"] == TREAT_GROUP]
    c_df = user_panel.loc[user_panel["experiment_group"] == CTRL_GROUP]
    n_t, n_c = len(t_df), len(c_df)

    # B, C, D. Hypothesis tests & bootstrap CIs
    summary_rows: list[dict[str, Any]] = []

    def _add_binary(metric_name: str, category: str, col: str, note: str = "") -> None:
        r = two_prop_z_test(int(t_df[col].sum()), n_t, int(c_df[col].sum()), n_c)
        summary_rows.append(
            {
                "category": category,
                "metric": metric_name,
                "unit": "proportion",
                "treat_n": n_t,
                "ctrl_n": n_c,
                "treat_value": round(r["treat_mean"], 6),
                "ctrl_value": round(r["ctrl_mean"], 6),
                "diff_treat_minus_ctrl": round(r["diff"], 6),
                "rel_lift_pct": round(r["rel_lift_pct"], 4),
                "ci_95_lo": round(r["ci_lo"], 6),
                "ci_95_hi": round(r["ci_hi"], 6),
                "test_method": "two_proportion_z_test",
                "test_stat": round(r["test_stat"], 4),
                "p_value": r["p_value"],
                "mw_p_value": np.nan,
                "effect_size_name": "cohens_h",
                "effect_size": round(r["effect_size"], 5),
                "stat_sig_5pct": bool(r["p_value"] < ALPHA),
                "notes": note,
            }
        )

    def _add_cont(metric_name: str, category: str, col: str, unit: str, note: str = "") -> None:
        tv = t_df[col].to_numpy(dtype=np.float64)
        cv = c_df[col].to_numpy(dtype=np.float64)
        r = continuous_comparison(tv, cv, rng=rng, n_boot=BOOTSTRAP_REPS)
        summary_rows.append(
            {
                "category": category,
                "metric": metric_name,
                "unit": unit,
                "treat_n": n_t,
                "ctrl_n": n_c,
                "treat_value": round(r["treat_mean"], 6),
                "ctrl_value": round(r["ctrl_mean"], 6),
                "diff_treat_minus_ctrl": round(r["diff"], 6),
                "rel_lift_pct": round(r["rel_lift_pct"], 4) if pd.notna(r["rel_lift_pct"]) else np.nan,
                "ci_95_lo": round(r["ci_lo"], 6),
                "ci_95_hi": round(r["ci_hi"], 6),
                "test_method": "welch_t + bootstrap_5000",
                "test_stat": round(r["test_stat"], 4),
                "p_value": r["p_value"],
                "mw_p_value": r["mw_p_value"],
                "effect_size_name": "cohens_d",
                "effect_size": round(r["effect_size"], 5),
                "stat_sig_5pct": bool(r["p_value"] < ALPHA),
                "notes": note,
            }
        )

    # Behavioural — binary conversion & repeat
    _add_binary("Night customer conversion (>=1 night order)", "Behavioural", "night_conv", "Denominator: all assigned users")
    _add_binary("Night repeat user share (>=2 night orders)", "Behavioural", "night_repeat_all", "Unconditional (all assigned users)")
    _add_binary("Day customer conversion (>=1 day order)", "Behavioural", "day_conv", "Spillover check")
    _add_binary("Any order conversion (>=1 order)", "Behavioural", "any_conv", "Denominator: all assigned users")

    # Behavioural — order frequency & GMV per assigned user
    _add_cont("Night orders per assigned user", "Behavioural", "night_orders", "orders/user", "Primary Q12 metric")
    _add_cont("Day orders per assigned user", "Behavioural", "day_orders", "orders/user", "Cannibalisation/halo check")
    _add_cont("Total orders per assigned user", "Behavioural", "total_orders", "orders/user", "Night + Day")
    _add_cont("Night GMV per assigned user", "Behavioural", "night_gmv", "INR/user", "Unconditional (incl. 0-order users)")
    _add_cont("Day GMV per assigned user", "Behavioural", "day_gmv", "INR/user", "Spillover check")
    _add_cont("Total GMV per assigned user", "Behavioural", "total_gmv", "INR/user", "Night + Day")

    # Order-level AOV (with cluster-robust customer bootstrap!) + conditional night repeat rate
    for label, sub_df, note in [
        ("Night AOV (order-level GMV)", ue.loc[ue["period"] == "night"], "Conditional on ordering; subject to buyer selection bias"),
        ("Day AOV (order-level GMV)", ue.loc[ue["period"] == "day"], "Conditional on ordering"),
        ("Overall AOV (order-level GMV)", ue, "Conditional on ordering"),
    ]:
        mt, mc, clo, chi, p_cl = cluster_bootstrap_aov_diff_ci(sub_df, "gmv", rng=rng, n_boot=2000)
        summary_rows.append(
            {
                "category": "Behavioural (Order-Level)",
                "metric": label,
                "unit": "INR/order",
                "treat_n": int((sub_df["experiment_group"] == TREAT_GROUP).sum()),
                "ctrl_n": int((sub_df["experiment_group"] == CTRL_GROUP).sum()),
                "treat_value": round(mt, 4),
                "ctrl_value": round(mc, 4),
                "diff_treat_minus_ctrl": round(mt - mc, 4),
                "rel_lift_pct": round(100.0 * (mt / mc - 1.0), 4),
                "ci_95_lo": round(clo, 4),
                "ci_95_hi": round(chi, 4),
                "test_method": "customer_cluster_bootstrap_2000",
                "test_stat": np.nan,
                "p_value": p_cl,
                "mw_p_value": np.nan,
                "effect_size_name": "pct_diff",
                "effect_size": round(100.0 * (mt / mc - 1.0), 4),
                "stat_sig_5pct": bool(p_cl < ALPHA),
                "notes": note,
            }
        )

    # Conditional night repeat rate (among night buyers — flagged as conditional!)
    nt_b = int(t_df["night_conv"].sum())
    nc_b = int(c_df["night_conv"].sum())
    r_rep_cond = two_prop_z_test(int(t_df["night_repeat_all"].sum()), nt_b, int(c_df["night_repeat_all"].sum()), nc_b)
    summary_rows.append(
        {
            "category": "Behavioural (Conditional)",
            "metric": "Night repeat rate (among night buyers)",
            "unit": "proportion",
            "treat_n": nt_b,
            "ctrl_n": nc_b,
            "treat_value": round(r_rep_cond["treat_mean"], 6),
            "ctrl_value": round(r_rep_cond["ctrl_mean"], 6),
            "diff_treat_minus_ctrl": round(r_rep_cond["diff"], 6),
            "rel_lift_pct": round(r_rep_cond["rel_lift_pct"], 4),
            "ci_95_lo": round(r_rep_cond["ci_lo"], 6),
            "ci_95_hi": round(r_rep_cond["ci_hi"], 6),
            "test_method": "two_proportion_z_test",
            "test_stat": round(r_rep_cond["test_stat"], 4),
            "p_value": r_rep_cond["p_value"],
            "mw_p_value": np.nan,
            "effect_size_name": "cohens_h",
            "effect_size": round(r_rep_cond["effect_size"], 5),
            "stat_sig_5pct": bool(r_rep_cond["p_value"] < ALPHA),
            "notes": "Conditional on >=1 night order (selection bias caveat)",
        }
    )

    # Financial impact per assigned user
    _add_cont("Night delivery fee revenue per user", "Financial (Night)", "night_delivery_fee", "INR/user", "Direct subsidy shows up here")
    _add_cont("Night goods contribution per user", "Financial (Night)", "night_goods_contrib", "INR/user", "22% * (GMV - discount)")
    _add_cont("Night refund impact per user", "Financial (Night)", "night_refund_impact", "INR/user", "22% * negative refund GMV")
    _add_cont("Night rider cost per user", "Financial (Night)", "night_rider_cost", "INR/user", "₹58 * night orders")
    _add_cont("Night packaging cost per user", "Financial (Night)", "night_packaging_cost", "INR/user", "₹7 * night orders")
    _add_cont("Night variable CM per assigned user (pre-store)", "Financial (Night)", "night_var_cm", "INR/user", "Primary causal incremental profit estimand")
    _add_cont("Night full CM per user (equal store-cost split)", "Financial (Night)", "night_full_cm_equal_store", "INR/user", "Shared stores: fixed cost cancels in diff")
    _add_cont("Night full CM per user (order-allocated store cost)", "Financial (Night)", "night_full_cm_order_alloc", "INR/user", "Mechanical allocation artifact — see report")
    _add_cont("Day variable CM per assigned user", "Financial (Day)", "day_var_cm", "INR/user", "Spillover check")
    _add_cont("Total variable CM per assigned user (Night+Day)", "Financial (Total)", "total_var_cm", "INR/user", "Combined short-run causal profit effect")
    _add_cont("Total full CM per user (equal store-cost split)", "Financial (Total)", "total_full_cm_equal_store", "INR/user", "Combined after fixed store cost")

    summary_df = pd.DataFrame(summary_rows)
    summary_df.to_csv(exports_dir / "experiment_summary.csv", index=False)

    # ------------------------------------------------------------------
    # Exact Financial Bridge Decomposition (Treatment - Control / user)
    # ------------------------------------------------------------------
    ctrl_n_rate = float(c_df["night_orders"].mean())
    treat_n_rate = float(t_df["night_orders"].mean())
    delta_n_rate = treat_n_rate - ctrl_n_rate

    # Baseline order fee subsidy vs incremental night order variable contribution
    ctrl_fee_per_ord = float(c_df["night_delivery_fee"].sum() / c_df["night_orders"].sum())
    treat_fee_per_ord = float(t_df["night_delivery_fee"].sum() / t_df["night_orders"].sum())
    direct_fee_subsidy_baseline = ctrl_n_rate * (treat_fee_per_ord - ctrl_fee_per_ord)

    # Variable CM excluding delivery fee per night order
    ctrl_exfee_per_ord = float((c_df["night_var_cm"].sum() - c_df["night_delivery_fee"].sum()) / c_df["night_orders"].sum())
    treat_exfee_per_ord = float((t_df["night_var_cm"].sum() - t_df["night_delivery_fee"].sum()) / t_df["night_orders"].sum())
    # Exact identity: treat_cm - ctrl_cm =
    #   ctrl_rate * (treat_fee - ctrl_fee)
    # + delta_rate * treat_cm_per_ord (since treat_fee == 0)
    # + ctrl_rate * (treat_exfee - ctrl_exfee)
    treat_var_cm_per_ord = float(t_df["night_var_cm"].sum() / t_df["night_orders"].sum())
    incr_demand_contrib = delta_n_rate * treat_var_cm_per_ord
    basket_refund_mix_effect = ctrl_n_rate * (treat_exfee_per_ord - ctrl_exfee_per_ord)
    exact_night_diff = float(t_df["night_var_cm"].mean() - c_df["night_var_cm"].mean())
    exact_day_diff = float(t_df["day_var_cm"].mean() - c_df["day_var_cm"].mean())
    exact_total_diff = float(t_df["total_var_cm"].mean() - c_df["total_var_cm"].mean())

    assert abs((direct_fee_subsidy_baseline + incr_demand_contrib + basket_refund_mix_effect) - exact_night_diff) < 1e-6

    bridge_rows = [
        {"scope": "Night (Variable Bridge)", "component": "1. Direct Fee Subsidy\n(baseline orders)", "row_type": "delta", "diff_inr_per_assigned_user": round(direct_fee_subsidy_baseline, 4)},
        {"scope": "Night (Variable Bridge)", "component": "2. Incremental Demand\n(new night orders CM)", "row_type": "delta", "diff_inr_per_assigned_user": round(incr_demand_contrib, 4)},
        {"scope": "Night (Variable Bridge)", "component": "3. Basket / Discount /\nRefund Mix Shift", "row_type": "delta", "diff_inr_per_assigned_user": round(basket_refund_mix_effect, 4)},
        {"scope": "Night (Variable Bridge)", "component": "Net Night Δ Var. CM\n(Treat − Control)", "row_type": "total", "diff_inr_per_assigned_user": round(exact_night_diff, 4)},
        {"scope": "Line-Item Night Bridge", "component": "Δ Goods Contribution", "row_type": "delta", "diff_inr_per_assigned_user": round(float(t_df["night_goods_contrib"].mean() - c_df["night_goods_contrib"].mean()), 4)},
        {"scope": "Line-Item Night Bridge", "component": "Δ Delivery Fee Revenue", "row_type": "delta", "diff_inr_per_assigned_user": round(float(t_df["night_delivery_fee"].mean() - c_df["night_delivery_fee"].mean()), 4)},
        {"scope": "Line-Item Night Bridge", "component": "Δ Refund Impact", "row_type": "delta", "diff_inr_per_assigned_user": round(float(t_df["night_refund_impact"].mean() - c_df["night_refund_impact"].mean()), 4)},
        {"scope": "Line-Item Night Bridge", "component": "Δ Rider Cost (cost sign)", "row_type": "delta", "diff_inr_per_assigned_user": round(float(-(t_df["night_rider_cost"].mean() - c_df["night_rider_cost"].mean())), 4)},
        {"scope": "Line-Item Night Bridge", "component": "Δ Packaging Cost (cost sign)", "row_type": "delta", "diff_inr_per_assigned_user": round(float(-(t_df["night_packaging_cost"].mean() - c_df["night_packaging_cost"].mean())), 4)},
        {"scope": "Line-Item Night Bridge", "component": "Net Night Δ Var. CM", "row_type": "total", "diff_inr_per_assigned_user": round(exact_night_diff, 4)},
        {"scope": "Total (Night + Day)", "component": "Net Night Δ Var. CM", "row_type": "delta", "diff_inr_per_assigned_user": round(exact_night_diff, 4)},
        {"scope": "Total (Night + Day)", "component": "Net Day Δ Var. CM (spillover)", "row_type": "delta", "diff_inr_per_assigned_user": round(exact_day_diff, 4)},
        {"scope": "Total (Night + Day)", "component": "Combined Total Δ Var. CM", "row_type": "total", "diff_inr_per_assigned_user": round(exact_total_diff, 4)},
    ]
    bridge_df = pd.DataFrame(bridge_rows)
    bridge_df.to_csv(exports_dir / "experiment_financial_bridge.csv", index=False)

    # ------------------------------------------------------------------
    # E. Weekly Novelty Effect Analysis (Balanced 42,000 x 8 Panel)
    # ------------------------------------------------------------------
    night_ue = ue.loc[ue["period"] == "night"].copy()
    night_ue["week_since_launch"] = (night_ue["week"] - 8).astype(int)

    wk_cust_agg = (
        night_ue.groupby(["week_since_launch", "customer_id"], as_index=False)
        .agg(
            night_orders=("order_id", "count"),
            night_gmv=("gmv", "sum"),
            night_var_cm=("contribution_before_store_inr", "sum"),
        )
    )
    weeks_df = pd.DataFrame({"week_since_launch": list(range(1, 9))})
    panel_wk = dim_exp[["customer_id", "experiment_group"]].assign(_k=1).merge(
        weeks_df.assign(_k=1), on="_k"
    ).drop(columns="_k")
    panel_wk = panel_wk.merge(wk_cust_agg, on=["week_since_launch", "customer_id"], how="left")
    for col in ["night_orders", "night_gmv", "night_var_cm"]:
        panel_wk[col] = panel_wk[col].fillna(0.0)
    panel_wk["night_conv"] = (panel_wk["night_orders"] >= 1).astype(float)
    panel_wk["is_treat"] = (panel_wk["experiment_group"] == TREAT_GROUP).astype(float)
    panel_wk["w_idx"] = (panel_wk["week_since_launch"] - 1).astype(float)

    weekly_rows: list[dict[str, Any]] = []
    for wk in range(1, 9):
        sub = panel_wk.loc[panel_wk["week_since_launch"] == wk]
        tw = sub.loc[sub["experiment_group"] == TREAT_GROUP]
        cw = sub.loc[sub["experiment_group"] == CTRL_GROUP]

        # Orders / user (Welch CI)
        to, co = tw["night_orders"].to_numpy(), cw["night_orders"].to_numpy()
        tr_o = stats.ttest_ind(to, co, equal_var=False)
        se_o = np.sqrt(np.var(to, ddof=1) / len(to) + np.var(co, ddof=1) / len(co))
        diff_o = float(to.mean() - co.mean())

        # Conversion
        rc = two_prop_z_test(int(tw["night_conv"].sum()), len(tw), int(cw["night_conv"].sum()), len(cw))

        # Variable CM / user
        tcm, ccm = tw["night_var_cm"].to_numpy(), cw["night_var_cm"].to_numpy()
        tr_cm = stats.ttest_ind(tcm, ccm, equal_var=False)
        se_cm = np.sqrt(np.var(tcm, ddof=1) / len(tcm) + np.var(ccm, ddof=1) / len(ccm))
        diff_cm = float(tcm.mean() - ccm.mean())

        # Order-level AOV that week
        w_ord = night_ue.loc[night_ue["week_since_launch"] == wk]
        t_aov = float(w_ord.loc[w_ord["experiment_group"] == TREAT_GROUP, "gmv"].mean())
        c_aov = float(w_ord.loc[w_ord["experiment_group"] == CTRL_GROUP, "gmv"].mean())

        weekly_rows.append(
            {
                "calendar_week": wk + 8,
                "week_since_launch": wk,
                "treat_night_orders_per_user": round(float(to.mean()), 5),
                "ctrl_night_orders_per_user": round(float(co.mean()), 5),
                "diff_orders_per_user": round(diff_o, 5),
                "diff_orders_ci_lo": round(diff_o - 1.959964 * se_o, 5),
                "diff_orders_ci_hi": round(diff_o + 1.959964 * se_o, 5),
                "rel_lift_orders_pct": round(100.0 * (to.mean() / co.mean() - 1.0), 3),
                "orders_p_value": round(float(tr_o.pvalue), 6),
                "treat_conversion_pct": round(100.0 * rc["treat_mean"], 4),
                "ctrl_conversion_pct": round(100.0 * rc["ctrl_mean"], 4),
                "diff_conversion_pp": round(100.0 * rc["diff"], 4),
                "conversion_p_value": round(float(rc["p_value"]), 6),
                "treat_night_aov_inr": round(t_aov, 2),
                "ctrl_night_aov_inr": round(c_aov, 2),
                "diff_night_aov_inr": round(t_aov - c_aov, 2),
                "treat_night_var_cm_per_user": round(float(tcm.mean()), 4),
                "ctrl_night_var_cm_per_user": round(float(ccm.mean()), 4),
                "diff_night_var_cm_per_user": round(diff_cm, 4),
                "diff_night_var_cm_ci_lo": round(diff_cm - 1.959964 * se_cm, 4),
                "diff_night_var_cm_ci_hi": round(diff_cm + 1.959964 * se_cm, 4),
                "night_var_cm_p_value": round(float(tr_cm.pvalue), 6),
            }
        )
    weekly_df = pd.DataFrame(weekly_rows)
    weekly_df.to_csv(exports_dir / "experiment_weekly_effects.csv", index=False)

    # Formal novelty tests (customer-clustered OLS interaction + early vs late DiD)
    ols_orders = ols_customer_clustered(panel_wk, "night_orders")
    ols_conv = ols_customer_clustered(panel_wk, "night_conv")
    ols_cm = ols_customer_clustered(panel_wk, "night_var_cm")

    # Early (Wk 1-2) vs Late (Wk 7-8) difference-in-differences per customer
    early_c = panel_wk.loc[panel_wk["week_since_launch"].isin([1, 2])].groupby(["customer_id", "experiment_group"], as_index=False)["night_orders"].sum()
    late_c = panel_wk.loc[panel_wk["week_since_launch"].isin([7, 8])].groupby(["customer_id", "experiment_group"], as_index=False)["night_orders"].sum()
    el = early_c.merge(late_c, on=["customer_id", "experiment_group"], suffixes=("_early", "_late"))
    el["late_minus_early"] = el["night_orders_late"] - el["night_orders_early"]
    did_res = continuous_comparison(
        el.loc[el["experiment_group"] == TREAT_GROUP, "late_minus_early"].to_numpy(),
        el.loc[el["experiment_group"] == CTRL_GROUP, "late_minus_early"].to_numpy(),
        rng=rng,
        n_boot=2000,
    )

    novelty_tests = {
        "ols_night_orders_clustered": ols_orders,
        "ols_night_conv_clustered": ols_conv,
        "ols_night_var_cm_clustered": ols_cm,
        "early_wks1_2_vs_late_wks7_8_orders_did": {
            "early_diff_per_user_2wks": round(float(el.loc[el["experiment_group"] == TREAT_GROUP, "night_orders_early"].mean() - el.loc[el["experiment_group"] == CTRL_GROUP, "night_orders_early"].mean()), 5),
            "late_diff_per_user_2wks": round(float(el.loc[el["experiment_group"] == TREAT_GROUP, "night_orders_late"].mean() - el.loc[el["experiment_group"] == CTRL_GROUP, "night_orders_late"].mean()), 5),
            "did_late_minus_early": round(did_res["diff"], 5),
            "ci_95_lo": round(did_res["ci_lo"], 5),
            "ci_95_hi": round(did_res["ci_hi"], 5),
            "p_value": round(did_res["p_value"], 6),
        },
        "integrity": integrity,
        "total_cal_store_cost_inr": total_cal_store_cost,
        "treat_var_cm_per_night_order_inr": round(treat_var_cm_per_ord, 4),
        "ctrl_var_cm_per_night_order_inr": round(float(c_df["night_var_cm"].sum() / c_df["night_orders"].sum()), 4),
        "total_subsidy_cost_inr_observed": round(float(c_df["night_delivery_fee"].sum() * (n_t / n_c)), 2),
        "scaled_night_var_cm_diff_all_42k_inr": round(exact_night_diff * len(user_panel), 2),
    }
    with (exports_dir / "experiment_novelty_tests.json").open("w", encoding="utf-8") as fh:
        json.dump(novelty_tests, fh, indent=2)

    # ------------------------------------------------------------------
    # City-level heterogeneity check
    # ------------------------------------------------------------------
    city_rows = []
    for city in sorted(user_panel["city"].unique()):
        sub = user_panel.loc[user_panel["city"] == city]
        tc = sub.loc[sub["experiment_group"] == TREAT_GROUP]
        cc = sub.loc[sub["experiment_group"] == CTRL_GROUP]
        tr_ord = stats.ttest_ind(tc["night_orders"], cc["night_orders"], equal_var=False)
        tr_cm = stats.ttest_ind(tc["night_var_cm"], cc["night_var_cm"], equal_var=False)
        rc = two_prop_z_test(int(tc["night_conv"].sum()), len(tc), int(cc["night_conv"].sum()), len(cc))
        city_rows.append(
            {
                "city_clean": city,
                "treat_n": len(tc),
                "ctrl_n": len(cc),
                "treat_night_orders_per_user": round(float(tc["night_orders"].mean()), 4),
                "ctrl_night_orders_per_user": round(float(cc["night_orders"].mean()), 4),
                "lift_night_orders_pct": round(100.0 * (tc["night_orders"].mean() / cc["night_orders"].mean() - 1.0), 2),
                "orders_p_value": round(float(tr_ord.pvalue), 6),
                "treat_conv_pct": round(100.0 * rc["treat_mean"], 2),
                "ctrl_conv_pct": round(100.0 * rc["ctrl_mean"], 2),
                "diff_conv_pp": round(100.0 * rc["diff"], 2),
                "treat_night_var_cm_per_user": round(float(tc["night_var_cm"].mean()), 2),
                "ctrl_night_var_cm_per_user": round(float(cc["night_var_cm"].mean()), 2),
                "diff_night_var_cm_per_user": round(float(tc["night_var_cm"].mean() - cc["night_var_cm"].mean()), 2),
                "night_var_cm_p_value": round(float(tr_cm.pvalue), 6),
                "diff_total_var_cm_per_user": round(float(tc["total_var_cm"].mean() - cc["total_var_cm"].mean()), 2),
            }
        )
    city_df = pd.DataFrame(city_rows)
    city_df.to_csv(exports_dir / "experiment_city_heterogeneity.csv", index=False)

    # Generate charts
    visual_paths = build_visuals(weekly_df, city_df, bridge_df, user_panel, visuals_dir)

    return {
        "integrity": integrity,
        "balance": balance_df,
        "summary": summary_df,
        "bridge": bridge_df,
        "weekly": weekly_df,
        "novelty_tests": novelty_tests,
        "city_het": city_df,
        "visuals": visual_paths,
    }


if __name__ == "__main__":
    out = run_experiment_analysis()
    print("=" * 78)
    print("PHASE 7 — FREE-DELIVERY EXPERIMENT SUMMARY (SEED=42)")
    print("=" * 78)
    print("Integrity / SRM:", out["integrity"])
    print("\n--- Key Headline Outcomes ---")
    cols = ["metric", "treat_value", "ctrl_value", "diff_treat_minus_ctrl", "rel_lift_pct", "ci_95_lo", "ci_95_hi", "p_value", "effect_size", "stat_sig_5pct"]
    print(out["summary"][cols].to_string(index=False))
    print("\n--- Night Profit Bridge (INR / Assigned User) ---")
    print(out["bridge"].to_string(index=False))
    print("\n--- Weekly Novelty Regression (Clustered SE, Night Orders) ---")
    print(json.dumps(out["novelty_tests"]["ols_night_orders_clustered"], indent=2))
    print("\n--- Early (Wk 1-2) vs Late (Wk 7-8) DiD ---")
    print(json.dumps(out["novelty_tests"]["early_wks1_2_vs_late_wks7_8_orders_did"], indent=2))
    print("\n--- City Heterogeneity ---")
    print(out["city_het"].to_string(index=False))
    print("\nCharts saved:", out["visuals"])
    print("=" * 78)
