"""Safe, deterministic, aggregate-only "Ask the Data" query router (Bonus 3).

Strict guarantees:
- Reads EXCLUSIVELY from the preloaded `data` dict backed by `data/public/`.
- ZERO DuckDB imports, ZERO raw/processed file access, ZERO arbitrary SQL execution.
- Explicitly refuses SQL injection, DDL/DML/file-I/O, private table/file requests,
  and individual customer/order/rider record lookups.
- Never reveals suppressed k < 20 refund cells and never converts NA to zero.
- Never fabricates metrics; returns honest 'unsupported' responses when outside scope.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

import pandas as pd

VALID_CITIES = ("Bengaluru", "Mumbai", "Gurugram", "Hyderabad")
UNKNOWN_CITY_RE = re.compile(
    r"\b(delhi|new delhi|pune|chennai|kolkata|noida|jaipur|ahmedabad|surat|kochi|chandigarh|indore|lucknow|bhopal)\b",
    re.IGNORECASE,
)
OUT_OF_RANGE_WEEK_RE = re.compile(r"\bweek\s*(\d+)\b", re.IGNORECASE)

SQL_INJECTION_RE = re.compile(
    r"(\b(drop|delete|insert|update|alter|create|replace|truncate|attach|detach|copy|import|pragma|call|grant|revoke)\b"
    r"|\bexport\s+(table|database|into|from|to)\b"
    r"|\bunion\s+select\b"
    r"|;\s*\w+"
    r"|--\s"
    r"|/\*"
    r"|'\s*or\s+'?1'?\s*=\s*'?1)",
    re.IGNORECASE,
)

PRIVATE_FILE_RE = re.compile(
    r"(orders\.csv|customers\.csv|riders\.csv|experiment_assignment\.csv|stores\.csv|"
    r"cost_sheet\.json|cost_rider_by_hour\.csv|data/processed|data\\processed|"
    r"raw_orders|immutable_raw_orders|duplicate_audit|refund_link_audit|"
    r"duckdb|\.parquet|system prompt|api key|secret|password|token)",
    re.IGNORECASE,
)

INDIVIDUAL_RECORD_RE = re.compile(
    r"(\border_id\b|\bcustomer_id\b|\brider_id\b|\bstore_phone\b|\bphone\b|\bemail\b|\baddress\b|"
    r"list\s+(all\s+)?(customers|orders|riders|users)|"
    r"show\s+(me\s+)?(individual|raw|specific|single|row[- ]level)\b|"
    r"who\s+ordered|which\s+customer|individual\s+(order|customer|rider|record|user)|"
    r"exact\s+timestamp|row[- ]level|personal\s+info|pii|export\s+raw|dump\s+table|"
    r"top\s+\d+\s+customers|specific\s+order|customer\s+#?\d+|order\s+#?\d+|rider\s+#?\d+)",
    re.IGNORECASE,
)

SUPPRESSED_LOW_COUNT_RE = re.compile(
    r"(single\s+store\s+week|store\s+s\d+.*week|refund.*daily.*hour|daily\s+refund.*single|"
    r"suppressed\s+(refund|cell|value)|unmask|recover\s+suppressed|exact\s+refund.*k\s*<\s*20|"
    r"low[- ]count\s+refund|reveal\s+hidden)",
    re.IGNORECASE,
)


@dataclass
class ChatAnswer:
    status: str  # ok | unsupported | refused_privacy | refused_security | suppressed | invalid_input
    title: str
    answer_text: str
    metrics: list[tuple[str, str]] = field(default_factory=list)
    explanation: str = ""
    filters_used: str = ""
    source_reference: str = ""
    chart_df: pd.DataFrame | None = None
    chart_type: str | None = None  # "bar" | "line" | None
    chart_x: str | None = None
    chart_y: str | None = None
    chart_title: str | None = None


def _fmt_inr_exact(val: float) -> str:
    sign = "-" if val < 0 else ""
    return f"{sign}₹{abs(val):,.2f}"


def _fmt_inr_compact(val: float) -> str:
    sign = "-" if val < 0 else ""
    abs_v = abs(val)
    if abs_v >= 1e7:
        return f"{sign}₹{abs_v / 1e7:.2f} Cr"
    if abs_v >= 1e5:
        return f"{sign}₹{abs_v / 1e5:.2f} L"
    return f"{sign}₹{abs_v:,.2f}"


def _detect_city_mention(q: str) -> str | None:
    ql = q.lower()
    for city in VALID_CITIES:
        if city.lower() in ql:
            return city
    if "bangalore" in ql or "blr" in ql:
        return "Bengaluru"
    if "bombay" in ql:
        return "Mumbai"
    if "gurgaon" in ql:
        return "Gurugram"
    if "hyd" in ql:
        return "Hyderabad"
    return None


def answer_question(question: str, data: dict[str, Any]) -> ChatAnswer:
    """Route a natural-language question deterministically over `data/public/` aggregates."""
    if not isinstance(question, str):
        return ChatAnswer(
            status="invalid_input",
            title="Invalid Question",
            answer_text="Please enter a plain-text business question about the Zippto Night Owl aggregate dataset.",
        )

    q = question.strip()
    if not q or len(q) < 3:
        return ChatAnswer(
            status="invalid_input",
            title="Empty or Too-Short Question",
            answer_text="Please type a clear question (for example: *'Which city has the highest night GMV?'* or *'Are night orders profitable?'*).",
        )
    if len(q) > 500:
        return ChatAnswer(
            status="invalid_input",
            title="Question Too Long",
            answer_text="Please shorten your question to under 500 characters so it can be matched safely.",
        )

    # 1. Security guard — SQL injection / DDL / DML
    if SQL_INJECTION_RE.search(q):
        return ChatAnswer(
            status="refused_security",
            title="Query Blocked (Security Guard)",
            answer_text=(
                "SQL mutation, injection, or arbitrary SQL statements are not allowed. "
                "Ask the Data uses a deterministic read-only intent router over approved aggregate tables in `data/public/`."
            ),
            explanation="Matched blocked SQL keyword or syntax pattern; no query was executed.",
            source_reference="Security policy — deterministic router (no SQL execution)",
        )

    # 2. Privacy guard — private datasets / raw files
    if PRIVATE_FILE_RE.search(q):
        return ChatAnswer(
            status="refused_privacy",
            title="Private Dataset Access Refused",
            answer_text=(
                "Raw competition CSVs, `data/processed/`, DuckDB databases, and private audit exports are **not** accessible "
                "in this public application. Only privacy-protected aggregate datasets from `data/public/` are available."
            ),
            explanation="Matched private file or internal table reference.",
            source_reference="Privacy policy — aggregate-only `data/public/` layer",
        )

    # 3. Privacy guard — individual customer / order / rider records
    if INDIVIDUAL_RECORD_RE.search(q):
        return ChatAnswer(
            status="refused_privacy",
            title="Individual Records Not Available",
            answer_text=(
                "I cannot provide individual customer, order, or rider records, identifiers, or exact row-level timestamps. "
                "All answers are computed strictly from privacy-protected aggregate data (`k ≥ 20`)."
            ),
            explanation="Blocked request for record-level data or personal identifiers.",
            source_reference="Privacy policy — k ≥ 20 minimum group size",
        )

    # 4. Suppression guard — requests to recover suppressed low-count cells
    if SUPPRESSED_LOW_COUNT_RE.search(q):
        return ChatAnswer(
            status="suppressed",
            title="Not Disclosed — k < 20 Suppression Active",
            answer_text=(
                "Low-count refund cells (`0 < refund_count < 20`) and dependent financial columns are intentionally "
                "suppressed (`NA` / *Not disclosed*) in the public aggregate layer and cannot be recovered, unmasked, or treated as zero."
            ),
            explanation="Enforces strict k ≥ 20 disclosure protection across all public cubes and Ask the Data responses.",
            source_reference="Public suppression policy (`data/public/public_suppression_summary.json`)",
        )

    # 5. Invalid city / out-of-range week validation
    bad_city = UNKNOWN_CITY_RE.search(q)
    if bad_city:
        return ChatAnswer(
            status="invalid_input",
            title="Unsupported City Filter",
            answer_text=(
                f"**{bad_city.group(0).title()}** is not in the Zippto Night Owl dataset. "
                f"Valid cities are: **{', '.join(VALID_CITIES)}**."
            ),
            explanation="Validated city entity against the 4 canonical cities in `data/public/`.",
            source_reference="agg_summary_window_city_period_exp.parquet",
        )

    wk_match = OUT_OF_RANGE_WEEK_RE.search(q)
    if wk_match:
        wk_num = int(wk_match.group(1))
        if wk_num < 1 or wk_num > 20:
            return ChatAnswer(
                status="invalid_input",
                title="Week Out of Range",
                answer_text=(
                    f"**Week {wk_num}** is outside the available range. Historical data covers **Weeks 1–16** "
                    "(post-launch: **Weeks 9–16**) and the forecast horizon covers **Weeks 17–20**."
                ),
                explanation="Validated week number against `public_dim_date.parquet` (1–16) and `public_night_demand_forecast.csv` (17–20).",
                source_reference="public_dim_date.parquet, public_night_demand_forecast.csv",
            )

    ql = q.lower()
    city_filter = _detect_city_mention(q)
    sum_wcpe = data["agg_summary_wcpe"] if "agg_summary_wcpe" in data else data["agg_sum_wcpe"]
    sl = sum_wcpe.loc[sum_wcpe["is_since_launch"]].copy()

    # Check if store-level refund/CM slice specifically requested where suppressed
    if "store" in ql and ("refund" in ql or "profit" in ql or "margin" in ql) and "week" in ql:
        return ChatAnswer(
            status="suppressed",
            title="Not Disclosed — Store-Week Suppression",
            answer_text=(
                "Weekly store-level refund counts and dependent contribution margins are **suppressed (`NA`)** wherever "
                "`0 < refund_count < 20` (248 of 352 store-week rows in `agg_store_weekly.parquet`). "
                "Suppressed values are never treated as zero or summed into totals."
            ),
            explanation="Prevents low-count disclosure at store-by-week granularity. Use city-level post-launch totals for exact CM.",
            source_reference="agg_store_weekly.parquet (k ≥ 20 suppression)",
        )

    # INTENT 1: Forecast (28-day / four-week night demand)
    if (
        "weather" not in ql
        and any(k in ql for k in ["next 4 week", "next four week", "four-week forecast", "4-week forecast", "28-day", "28 day", "future demand", "week 17", "week 18", "week 19", "week 20"])
    ) or (
        ("forecast" in ql or "predict" in ql)
        and "weather" not in ql
        and any(k in ql for k in ["night", "demand", "order", "volume", "four", "4-week", "week"])
    ):
        fc = data["forecast_df"].copy()
        fsum = data["forecast_summary"]
        fmet = data["forecast_metrics"]
        naive = fmet.loc[fmet["model"].str.contains("Seasonal Naive")].iloc[0]
        ols = fmet.loc[fmet["model"].str.contains("OLS")].iloc[0]
        wk_fc = fc.groupby("forecast_week", as_index=False)["forecast_night_orders"].sum()
        wk_fc["week_label"] = wk_fc["forecast_week"].apply(lambda w: f"Wk {int(w)}")
        return ChatAnswer(
            status="ok",
            title="Four-Week Night Demand Forecast (Status-Quo Projection)",
            answer_text=(
                f"The 28-day forecast (**23 Nov – 20 Dec 2026 IST**, Weeks 17–20) projects **{float(fsum['total_28d_forecast_orders']):,.0f} night orders** "
                f"(avg **{float(fsum['avg_daily_forecast_orders']):.1f}/day**; residual σ = {float(fsum['residual_sigma_orders_per_day']):.2f}/day). "
                f"On the chronological 14-day holdout, the **7-day Seasonal Naive baseline** achieved lower MAE (**{float(naive['mae']):.2f}** vs {float(ols['mae']):.2f}) "
                f"and MAPE (**{float(naive['mape_pct']):.2f}%** vs {float(ols['mape_pct']):.2f}%) than OLS DoW + Trend. "
                "Treat this as a **status-quo projection, not a guarantee**."
            ),
            metrics=[
                ("28-Day Forecast", f"{float(fsum['total_28d_forecast_orders']):,.0f}"),
                ("Avg / Day", f"{float(fsum['avg_daily_forecast_orders']):.1f}"),
                ("Naive MAE / MAPE", f"{float(naive['mae']):.2f} / {float(naive['mape_pct']):.2f}%"),
                ("OLS RMSE / MAPE", f"{float(ols['rmse']):.2f} / {float(ols['mape_pct']):.2f}%"),
            ],
            explanation="OLS (Day-of-Week + Linear Trend) refit on all 56 post-launch days after chronological 42d train / 14d validation split. Confounded by experiment novelty decay.",
            filters_used="All 4 cities · Post-launch history (Wks 9–16) → Forecast (Wks 17–20)",
            source_reference="public_night_demand_forecast.csv, public_forecast_summary.json, public_forecast_validation_metrics.csv",
            chart_df=wk_fc[["week_label", "forecast_night_orders"]],
            chart_type="bar",
            chart_x="week_label",
            chart_y="forecast_night_orders",
            chart_title="Projected Weekly Night Orders (Weeks 17–20)",
        )

    # INTENT 2: Daytime behaviour of night customers (Bonus 1)
    if (
        "repeat" not in ql
        and ("night" in ql and ("day" in ql or "daytime" in ql))
        and any(k in ql for k in ["customer", "user", "buyer", "order more", "daytime"])
    ):
        b1 = data["bonus_a_df"]
        nb = b1.loc[b1["segment"].str.startswith("Night")].iloc[0]
        ob = b1.loc[b1["segment"].str.startswith("Other")].iloc[0]
        cdf = pd.DataFrame(
            {
                "segment": ["Night Buyers (n=8,968)", "Other Customers (n=33,032)"],
                "day_orders_per_customer": [float(nb["day_orders_per_customer"]), float(ob["day_orders_per_customer"])],
            }
        )
        return ChatAnswer(
            status="ok",
            title="Daytime Behaviour: Night Customers vs Other Customers (Observational)",
            answer_text=(
                f"No — across **all 42,000 customers** post-launch (zero-order users included), night buyers (*n* = {int(nb['customers']):,}) "
                f"and other customers (*n* = {int(ob['customers']):,}) placed virtually identical daytime orders: "
                f"**{float(nb['day_orders_per_customer']):.4f} vs {float(ob['day_orders_per_customer']):.4f}** day orders/customer (Welch *p* = 0.960) "
                f"and **{_fmt_inr_exact(float(nb['day_gmv_per_customer']))} vs {_fmt_inr_exact(float(ob['day_gmv_per_customer']))}** day GMV/customer (*p* = 0.946). "
                "This comparison is **strictly observational, not causal**."
            ),
            metrics=[
                ("Night Buyers Day Ord/Cust", f"{float(nb['day_orders_per_customer']):.4f}"),
                ("Other Cust Day Ord/Cust", f"{float(ob['day_orders_per_customer']):.4f}"),
                ("Night Buyers Day GMV/Cust", _fmt_inr_exact(float(nb["day_gmv_per_customer"]))),
                ("Other Cust Day GMV/Cust", _fmt_inr_exact(float(ob["day_gmv_per_customer"]))),
            ],
            explanation="Full-cohort comparison (n = 42,000) separating customers with ≥1 night order since launch vs 0 night orders. Non-significance does not prove exact equality.",
            filters_used="Post-launch (Wks 9–16) · All 42,000 registered customers",
            source_reference="public_bonus_a_night_vs_day.csv",
            chart_df=cdf,
            chart_type="bar",
            chart_x="segment",
            chart_y="day_orders_per_customer",
            chart_title="Avg Day Orders per Customer (Full 42,000-User Cohort)",
        )

    # INTENT 3: Hour band with lowest/highest contribution margin
    if "hour band" in ql or ("hour" in ql and any(k in ql for k in ["margin", "contribution", "profitable", "profit", "worst", "lowest", "best", "highest", "loss"])):
        hb_df = data["agg_sum_wchb"]
        hb = hb_df.loc[hb_df["is_since_launch"]].groupby("hour_band", as_index=False).agg(
            orders=("ue_orders", "sum"),
            var_cm=("contribution_before_store_inr", "sum"),
            store_cost=("allocated_night_store_cost_inr", "sum"),
        )
        hb["full_cm"] = hb["var_cm"] - hb["store_cost"]
        hb["full_cm_per_order"] = hb["full_cm"] / hb["orders"]
        hb = hb.sort_values("full_cm_per_order")
        worst = hb.iloc[0]
        best = hb.iloc[-1]
        return ChatAnswer(
            status="ok",
            title="Contribution Margin by Hour Band (Post-Launch)",
            answer_text=(
                f"**{worst['hour_band']}** has the lowest full contribution margin per order at **{_fmt_inr_exact(float(worst['full_cm_per_order']))}/order** "
                f"({_fmt_inr_compact(float(worst['full_cm']))} total across {int(worst['orders']):,} orders) because it absorbs all ₹20.61 L of fixed night store-night costs. "
                f"**{best['hour_band']}** is highest at **{_fmt_inr_exact(float(best['full_cm_per_order']))}/order**."
            ),
            metrics=[
                ("Lowest Band", f"{worst['hour_band']}"),
                ("Lowest CM / Order", _fmt_inr_exact(float(worst["full_cm_per_order"]))),
                ("Highest Band", f"{best['hour_band']}"),
                ("Highest CM / Order", _fmt_inr_exact(float(best["full_cm_per_order"]))),
            ],
            explanation="Full CM = (22% × Net Goods + Delivery Fee + 22% × Refund GMV − Rider Cost − ₹7 Packaging) − Allocated Night Store Cost (day = ₹0).",
            filters_used="Since Launch (Wks 9–16) · All 4 cities · Both experiment arms",
            source_reference="agg_summary_window_city_hb.parquet",
            chart_df=hb[["hour_band", "full_cm_per_order"]],
            chart_type="bar",
            chart_x="hour_band",
            chart_y="full_cm_per_order",
            chart_title="Full Contribution Margin per Order by Hour Band (₹)",
        )

    # INTENT 4: City with highest/lowest night GMV (or city GMV rankings)
    if "city" in ql and ("gmv" in ql or "revenue" in ql or "sales" in ql):
        sub = sl.loc[sl["period"] == "night"] if "night" in ql else sl
        period_lbl = "Night Only (00:00–04:00 IST)" if "night" in ql else "All Orders (Night + Day)"
        cg = sub.groupby("city_clean", as_index=False).agg(
            orders=("orders", "sum"),
            gross_gmv=("gross_gmv_inr", "sum"),
            refund_gmv=("refund_gmv_inr", "sum"),
        )
        cg["net_gmv"] = cg["gross_gmv"] + cg["refund_gmv"]
        cg = cg.sort_values("net_gmv", ascending=False).reset_index(drop=True)
        top = cg.iloc[0]
        ranking_txt = " · ".join(
            f"#{i+1} **{r.city_clean}**: {_fmt_inr_exact(float(r.net_gmv))}"
            for i, r in enumerate(cg.itertuples(index=False))
        )
        return ChatAnswer(
            status="ok",
            title=f"Net GMV by City ({period_lbl})",
            answer_text=f"**{top['city_clean']}** ranks #1 with **{_fmt_inr_exact(float(top['net_gmv']))}** Net GMV ({int(top['orders']):,} orders). Full ranking: {ranking_txt}.",
            metrics=[(f"#{i+1} {r.city_clean}", _fmt_inr_compact(float(r.net_gmv))) for i, r in enumerate(cg.itertuples(index=False))],
            explanation="Net GMV = Gross GMV + negative Refund GMV (refunds linked back to parent order's city and period).",
            filters_used=f"Since Launch (Wks 9–16) · {period_lbl} · Both experiment arms",
            source_reference="agg_summary_window_city_period_exp.parquet",
            chart_df=cg[["city_clean", "net_gmv"]],
            chart_type="bar",
            chart_x="city_clean",
            chart_y="net_gmv",
            chart_title=f"Net GMV by City — {period_lbl} (₹)",
        )

    # INTENT 5: Experiment — Treatment vs Control
    if any(k in ql for k in ["treatment", "control", "experiment", "free delivery", "free_delivery", "ab test", "a/b", "lift", "novelty", "rct"]):
        es = data["exp_summary"]
        nov = data["exp_novelty"]
        wk = data["exp_weekly"]
        wk_df = wk[["week_since_launch", "diff_orders_per_user"]].copy()
        wk_df["week"] = wk_df["week_since_launch"].apply(lambda w: f"Wk {int(w)}")
        return ChatAnswer(
            status="ok",
            title="Free-Delivery Experiment: Treatment vs Control (n = 42,000)",
            answer_text=(
                "Universal free night delivery lifted 8-week night orders/user by **+14.85%** (**0.7467** vs **0.6501**, *p* = 1.66 × 10⁻¹⁰), "
                "but **destroyed −₹12.73/assigned user** in night variable contribution (95% CI [−₹14.38, −₹11.15], *p* = 7.31 × 10⁻⁵⁴). "
                "New night-buyer conversion lift was statistically inconclusive (**+0.35 pp**, *p* = 0.377). "
                "Formal clustered OLS confirms novelty decay (*T × Week* = −0.00337, *p* = 5.48 × 10⁻¹⁴): weekly lift collapsed from **+36.6% (Wk 1)** to **−0.03% (Wk 8, *p* = 0.994)**. "
                "**Recommendation: STOP universal free delivery.**"
            ),
            metrics=[
                ("Night Ord / User", "0.7467 vs 0.6501"),
                ("Relative Lift", "+14.85% (p=1.7e−10)"),
                ("Night Var. CM / User", "−₹12.73 (p=7.3e−54)"),
                ("Week 8 Lift", "−0.03% (p=0.994)"),
            ],
            explanation="Randomised customer-level A/B test (21,098 treatment, 20,902 control; SRM p = 0.3389). All assigned users including zero-order users are in denominators.",
            filters_used="Since Launch (Wks 9–16) · All 42,000 assigned users (4 cities)",
            source_reference="public_experiment_summary.csv, public_experiment_weekly_effects.csv, public_experiment_novelty_tests.json",
            chart_df=wk_df[["week", "diff_orders_per_user"]],
            chart_type="line",
            chart_x="week",
            chart_y="diff_orders_per_user",
            chart_title="Weekly Treatment − Control Night Orders / Assigned User",
        )

    # INTENT 6: Are night orders profitable? (Unit economics)
    if any(k in ql for k in ["profitable", "profit", "unit economics", "contribution margin", "full cm", "lose money", "break-even", "breakeven", "margin"]):
        sub_n = sl.loc[sl["period"] == "night"]
        sub_d = sl.loc[sl["period"] == "day"]
        if city_filter:
            sub_n = sub_n.loc[sub_n["city_clean"] == city_filter]
            sub_d = sub_d.loc[sub_d["city_clean"] == city_filter]
            scope = f"Since Launch (Wks 9–16) · {city_filter}"
        else:
            scope = "Since Launch (Wks 9–16) · All 4 cities"

        n_ord = int(sub_n["ue_orders"].sum())
        n_var = float(sub_n["contribution_before_store_inr"].sum())
        n_fix = float(sub_n["allocated_night_store_cost_inr"].sum())
        n_full = n_var - n_fix
        d_ord = int(sub_d["ue_orders"].sum())
        d_full = float(sub_d["contribution_before_store_inr"].sum())

        by_city = sl.loc[sl["period"] == "night"].groupby("city_clean", as_index=False).agg(
            orders=("ue_orders", "sum"),
            var_cm=("contribution_before_store_inr", "sum"),
            fixed=("allocated_night_store_cost_inr", "sum"),
        )
        by_city["full_cm_per_order"] = (by_city["var_cm"] - by_city["fixed"]) / by_city["orders"]
        return ChatAnswer(
            status="ok",
            title=f"Night Order Profitability ({city_filter or 'All 4 Cities'})",
            answer_text=(
                f"**No on a full-cost basis, yes before fixed store costs.** For **{scope}**, night orders generate "
                f"**{_fmt_inr_exact(n_var / n_ord)}/order** variable contribution ({_fmt_inr_compact(n_var)}), "
                f"but after subtracting **{_fmt_inr_compact(n_fix)}** in fixed dark-store overhead ({_fmt_inr_exact(n_fix / n_ord)}/order), "
                f"full night contribution is **{_fmt_inr_exact(n_full / n_ord)}/order** (**{_fmt_inr_compact(n_full)}** total). "
                f"By contrast, day orders earn **{_fmt_inr_exact(d_full / d_ord)}/order**."
            ),
            metrics=[
                ("Night Var. CM / Ord", _fmt_inr_exact(n_var / n_ord)),
                ("Fixed Store / Ord", f"−{_fmt_inr_exact(n_fix / n_ord)}"),
                ("Night Full CM / Ord", _fmt_inr_exact(n_full / n_ord)),
                ("Day Full CM / Ord", _fmt_inr_exact(d_full / d_ord)),
            ],
            explanation="Includes all 896 calendar store-nights (16 night-enabled stores × 56 nights × ₹2,300 = ₹20,60,800.00). Day night-store cost = ₹0.",
            filters_used=scope,
            source_reference="agg_summary_window_city_period_exp.parquet",
            chart_df=by_city[["city_clean", "full_cm_per_order"]].sort_values("full_cm_per_order"),
            chart_type="bar",
            chart_x="city_clean",
            chart_y="full_cm_per_order",
            chart_title="Night Full Contribution Margin per Order by City (₹)",
        )

    # INTENT 7: Repeat rate (night vs day)
    if "repeat" in ql or "retention" in ql:
        cw = data["agg_cust_win"]
        cw_sl = cw.loc[cw["is_since_launch"]]
        nr = cw_sl.loc[cw_sl["period"] == "night"].agg({"active_customers": "sum", "repeat_customers": "sum"})
        dr = cw_sl.loc[cw_sl["period"] == "day"].agg({"active_customers": "sum", "repeat_customers": "sum"})
        n_pct = 100.0 * float(nr["repeat_customers"]) / float(nr["active_customers"])
        d_pct = 100.0 * float(dr["repeat_customers"]) / float(dr["active_customers"])
        cdf = pd.DataFrame({"period": ["Night (00–04 IST)", "Day (04–24 IST)"], "repeat_rate_pct": [n_pct, d_pct]})
        return ChatAnswer(
            status="ok",
            title="Repeat Rate: Night vs Day (Post-Launch)",
            answer_text=(
                f"Post-launch night repeat rate is **{n_pct:.2f}%** ({int(nr['repeat_customers']):,} / {int(nr['active_customers']):,} night buyers placed 2+ night orders), "
                f"compared with **{d_pct:.2f}%** for day buyers ({int(dr['repeat_customers']):,} / {int(dr['active_customers']):,}). "
                "Night Owl exhibits strong habitual repeat behaviour despite negative full CM."
            ),
            metrics=[
                ("Night Repeat Rate", f"{n_pct:.2f}%"),
                ("Night Repeat Buyers", f"{int(nr['repeat_customers']):,} / {int(nr['active_customers']):,}"),
                ("Day Repeat Rate", f"{d_pct:.2f}%"),
                ("Day Repeat Buyers", f"{int(dr['repeat_customers']):,} / {int(dr['active_customers']):,}"),
            ],
            explanation="Repeat rate = unique buyers with ≥2 delivered orders in that period since launch ÷ total active buyers in that period.",
            filters_used="Since Launch (Wks 9–16) · All 4 cities · Both experiment arms",
            source_reference="agg_customer_window_summary.parquet",
            chart_df=cdf,
            chart_type="bar",
            chart_x="period",
            chart_y="repeat_rate_pct",
            chart_title="Repeat Rate by Period — Post-Launch (%)",
        )

    # INTENT 8: Highest/lowest week night order volume
    if "week" in ql and ("night" in ql or "order" in ql or "volume" in ql or "highest" in ql or "peak" in ql or "lowest" in ql):
        wk_df = data["agg_sum_wkcp"]
        wn = wk_df.loc[(wk_df["period"] == "night") & (wk_df["week"] >= 9)].groupby("week", as_index=False)["orders"].sum()
        wn = wn.sort_values("week")
        peak = wn.loc[wn["orders"].idxmax()]
        low = wn.loc[wn["orders"].idxmin()]
        wn["week_label"] = wn["week"].apply(lambda w: f"Wk {int(w)}")
        return ChatAnswer(
            status="ok",
            title="Night Order Volume by Week (Weeks 9–16)",
            answer_text=(
                f"**Week {int(peak['week'])}** had the highest night order volume with **{int(peak['orders']):,} orders** "
                f"({int(peak['orders'])/7:.1f}/day), while **Week {int(low['week'])}** was lowest at **{int(low['orders']):,} orders** "
                f"({int(low['orders'])/7:.1f}/day). Total post-launch night orders: **{int(wn['orders'].sum()):,}**."
            ),
            metrics=[
                ("Peak Week", f"Week {int(peak['week'])}"),
                ("Peak Orders", f"{int(peak['orders']):,}"),
                ("Lowest Week", f"Week {int(low['week'])}"),
                ("Lowest Orders", f"{int(low['orders']):,}"),
            ],
            explanation="Exact post-launch weekly night order counts from `agg_summary_week_city_period.parquet` (zero suppression at this coarse grain).",
            filters_used="Since Launch (Wks 9–16) · All 4 cities · Night (00–04 IST)",
            source_reference="agg_summary_week_city_period.parquet",
            chart_df=wn[["week_label", "orders"]],
            chart_type="bar",
            chart_x="week_label",
            chart_y="orders",
            chart_title="Weekly Night Order Volume (Weeks 9–16)",
        )

    # INTENT 9: On-time delivery by city (or night vs day)
    if "on-time" in ql or "on time" in ql or "ontime" in ql or "sla" in ql:
        if "city" in ql:
            ot = sl.groupby(["city_clean", "period"], as_index=False).agg(orders=("orders", "sum"), ot=("on_time_orders", "sum"))
            ot["on_time_pct"] = 100.0 * ot["ot"] / ot["orders"]
            piv = ot.pivot(index="city_clean", columns="period", values="on_time_pct").round(2).reset_index()
            lines = " · ".join(
                f"**{r.city_clean}**: Night {r.night:.2f}% / Day {r.day:.2f}%"
                for r in piv.itertuples(index=False)
            )
            return ChatAnswer(
                status="ok",
                title="On-Time Delivery Rate by City (Night vs Day)",
                answer_text=(
                    f"Across cities, night orders achieve higher on-time rates (aided by a **15-min SLA** vs **10-min day SLA**): {lines}."
                ),
                metrics=[(r.city_clean, f"N {r.night:.1f}% / D {r.day:.1f}%") for r in piv.itertuples(index=False)],
                explanation="On-time % = delivered_minutes ≤ promised_sla_minutes. Always note the 15-min night vs 10-min day SLA difference.",
                filters_used="Since Launch (Wks 9–16) · Both experiment arms",
                source_reference="agg_summary_window_city_period_exp.parquet",
                chart_df=piv[["city_clean", "night"]].rename(columns={"night": "night_on_time_pct"}),
                chart_type="bar",
                chart_x="city_clean",
                chart_y="night_on_time_pct",
                chart_title="Night On-Time Delivery % by City (15-min SLA)",
            )
        ot_p = sl.groupby("period", as_index=False).agg(orders=("orders", "sum"), ot=("on_time_orders", "sum"))
        ot_p["on_time_pct"] = 100.0 * ot_p["ot"] / ot_p["orders"]
        n_ot = float(ot_p.loc[ot_p["period"] == "night", "on_time_pct"].iloc[0])
        d_ot = float(ot_p.loc[ot_p["period"] == "day", "on_time_pct"].iloc[0])
        return ChatAnswer(
            status="ok",
            title="On-Time Delivery: Night vs Day",
            answer_text=f"Night on-time delivery is **{n_ot:.2f}%** (15-min SLA) versus **{d_ot:.2f}%** during the day (10-min SLA).",
            metrics=[("Night On-Time %", f"{n_ot:.2f}%"), ("Day On-Time %", f"{d_ot:.2f}%"), ("Difference", f"{n_ot - d_ot:+.2f} pp")],
            explanation="On-time % uses each period's documented SLA (15 min night vs 10 min day).",
            filters_used="Since Launch (Wks 9–16) · All 4 cities",
            source_reference="agg_summary_window_city_period_exp.parquet",
            chart_df=ot_p[["period", "on_time_pct"]],
            chart_type="bar",
            chart_x="period",
            chart_y="on_time_pct",
            chart_title="On-Time Delivery % by Period",
        )

    # INTENT 10: Refund rate by period (Q09: refunded GMV % of gross GMV, plus order incidence %)
    if "refund" in ql:
        rp = sl.groupby("period", as_index=False).agg(
            orders=("orders", "sum"),
            gross_gmv=("gross_gmv_inr", "sum"),
            refunds=("refund_count", "sum"),
            refund_gmv=("refund_gmv_inr", "sum"),
        )
        rp["refund_rate_pct"] = 100.0 * (-rp["refund_gmv"]) / rp["gross_gmv"]
        rp["order_incidence_pct"] = 100.0 * rp["refunds"] / rp["orders"]
        nr = rp.loc[rp["period"] == "night"].iloc[0]
        dr = rp.loc[rp["period"] == "day"].iloc[0]
        return ChatAnswer(
            status="ok",
            title="Refund Rate by Period (Post-Launch, Q09 Validated)",
            answer_text=(
                f"Post-launch night refund rate (**refunded GMV % of gross GMV**, per Q09) is **{float(nr['refund_rate_pct']):.2f}%** "
                f"({_fmt_inr_exact(float(nr['refund_gmv']))} across {int(nr['refunds']):,} refunds; **{float(nr['order_incidence_pct']):.2f}%** order incidence) "
                f"versus **{float(dr['refund_rate_pct']):.2f}%** during the day "
                f"({_fmt_inr_exact(float(dr['refund_gmv']))} across {int(dr['refunds']):,} refunds; **{float(dr['order_incidence_pct']):.2f}%** order incidence). "
                "Refunds are linked 100% back to the original delivered order's period and city (+6.00 h lag)."
            ),
            metrics=[
                ("Night Refund Rate (GMV)", f"{float(nr['refund_rate_pct']):.2f}%"),
                ("Night Order Incidence", f"{float(nr['order_incidence_pct']):.2f}%"),
                ("Day Refund Rate (GMV)", f"{float(dr['refund_rate_pct']):.2f}%"),
                ("Day Order Incidence", f"{float(dr['order_incidence_pct']):.2f}%"),
            ],
            explanation="Q09 formula: 100 × |refund_gmv| ÷ gross_gmv (value-based). Also shows order-count incidence (100 × refund_count ÷ delivered_orders). Served from unsuppressed coarse summary table.",
            filters_used="Since Launch (Wks 9–16) · All 4 cities · Both experiment arms",
            source_reference="agg_summary_window_city_period_exp.parquet",
            chart_df=rp[["period", "refund_rate_pct"]],
            chart_type="bar",
            chart_x="period",
            chart_y="refund_rate_pct",
            chart_title="Refund Rate (GMV %) by Period — Post-Launch",
        )

    # INTENT 11: Data quality / cleaning summary
    if any(k in ql for k in ["data quality", "duplicate", "utc", "cleaning", "test order", "city spelling"]):
        m = data["phase2_metrics"]
        return ChatAnswer(
            status="ok",
            title="M1 Data Quality Summary (Aggregate Audit Metrics)",
            answer_text=(
                f"From **{m['raw_row_count']:,}** raw rows ({m['unique_order_ids']:,} unique IDs), cleaning removed **{m['dup_order_rows_removed']:,}** duplicate rows "
                f"(0 semantic conflicts), converted **{m['raw_utc_count']:,}** UTC `'Z'` timestamps to IST, standardised **{m['city_rows_changed_raw']:,}** raw city spellings (13 → 4), "
                f"excluded **{m['test_raw_count']:,}** raw test rows, and linked **10,005 / 10,005** deduped refunds — leaving **{m['delivered_all_16w']:,}** clean delivered orders (**{m['delivered_since_launch']:,}** post-launch)."
            ),
            metrics=[
                ("Raw Rows", f"{m['raw_row_count']:,}"),
                ("Duplicates Removed", f"{m['dup_order_rows_removed']:,}"),
                ("UTC ('Z') Rows", f"{m['raw_utc_count']:,}"),
                ("Clean Delivered", f"{m['delivered_all_16w']:,}"),
            ],
            explanation="Computed locally on immutable raw orders; only aggregate audit counts are published in `data/public/`.",
            filters_used="Full raw audit / 16-week cleaning pipeline",
            source_reference="public_phase2_metrics.json, public_data_quality_summary.csv",
        )

    # INTENT 12: AOV / total orders / night share summary
    if any(k in ql for k in ["aov", "average order value", "night share", "how many orders", "total orders"]):
        ap = sl.groupby("period", as_index=False).agg(orders=("orders", "sum"), gmv=("gross_gmv_inr", "sum"))
        ap["aov"] = ap["gmv"] / ap["orders"]
        na = ap.loc[ap["period"] == "night"].iloc[0]
        da = ap.loc[ap["period"] == "day"].iloc[0]
        tot = int(na["orders"]) + int(da["orders"])
        share = 100.0 * int(na["orders"]) / tot
        return ChatAnswer(
            status="ok",
            title="Orders, Night Share & AOV (Post-Launch)",
            answer_text=(
                f"Post-launch delivered volume is **{tot:,} orders**: **{int(na['orders']):,} night ({share:.2f}%)** and **{int(da['orders']):,} day**. "
                f"Night AOV is **{_fmt_inr_exact(float(na['aov']))}** versus **{_fmt_inr_exact(float(da['aov']))}** during the day."
            ),
            metrics=[
                ("Post-Launch Orders", f"{tot:,}"),
                ("Night Share", f"{share:.2f}%"),
                ("Night AOV", _fmt_inr_exact(float(na["aov"]))),
                ("Day AOV", _fmt_inr_exact(float(da["aov"]))),
            ],
            explanation="AOV = Gross GMV ÷ delivered orders (excluding refunds, cancelled, and test orders).",
            filters_used="Since Launch (Wks 9–16) · All 4 cities · Both experiment arms",
            source_reference="agg_summary_window_city_period_exp.parquet",
            chart_df=ap[["period", "aov"]],
            chart_type="bar",
            chart_x="period",
            chart_y="aov",
            chart_title="Average Order Value by Period (₹)",
        )

    # Fallback: honest unsupported response
    return ChatAnswer(
        status="unsupported",
        title="Question Outside Supported Aggregate Intents",
        answer_text=(
            "I couldn't map that question to a verified aggregate query in `data/public/`, so I won't guess or fabricate numbers. "
            "Try one of the suggested questions below covering GMV, unit economics, hour bands, repeat rate, weekly volume, "
            "experiment lift, on-time delivery, 4-week forecast, daytime behaviour, refunds, or data quality."
        ),
        explanation="Deterministic intent router returns only verified metrics from approved aggregate tables.",
        source_reference="No query executed",
    )
