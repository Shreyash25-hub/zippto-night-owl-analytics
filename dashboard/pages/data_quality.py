"""Page 6: Data Quality Audit (Aggregate-Only, Mandatory M1)."""

from __future__ import annotations

from typing import Any

import pandas as pd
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
        "Data Cleaning: What Was Wrong and How I Fixed It",
        "Summary of checks done on the original raw orders.csv file before building the analysis",
    )

    st.markdown(
        """
        <div class="exec-takeaway">
            <b>Summary of cleaning:</b>
            The original file had <b>340,249 rows</b>. I removed <b>3,702 duplicate order IDs</b> (none had conflicting values), converted <b>102,224 UTC timestamps</b> to IST, cleaned <b>102,359 city spellings</b> (13 versions down to 4 cities), removed <b>917 test rows</b>, set aside <b>8,661 cancelled orders</b>, and matched all <b>10,005 refunds</b> back to their original orders. That left <b>316,981 clean delivered orders</b> (173,726 after launch).
        </div>
        """,
        unsafe_allow_html=True,
    )

    m = data["phase2_metrics"]
    dq = data["dq_summary"]
    city_audit = data["city_audit"]
    other_checks = data["other_checks"]

    c1, c2, c3, c4 = st.columns(4)
    with c1:
        render_kpi_card("Original Rows", f"{m['raw_row_count']:,}", "Raw orders.csv file", "info")
    with c2:
        render_kpi_card("Unique Order IDs", f"{m['unique_order_ids']:,}", "After removing duplicates", "info")
    with c3:
        render_kpi_card("Duplicate Rows Removed", f"{m['dup_order_rows_removed']:,}", "No conflicting values", "pos")
    with c4:
        render_kpi_card("UTC Timestamps ('Z')", f"{m['raw_utc_count']:,}", "Converted to IST (+05:30)", "pos")

    c5, c6, c7, c8 = st.columns(4)
    with c5:
        render_kpi_card("Test Orders Removed", f"{m['test_raw_count']:,} raw", f"{m['test_dedup_count']:,} after dedup", "neutral")
    with c6:
        render_kpi_card("City Spellings Fixed", f"{m['city_rows_changed_raw']:,} rows", "13 spellings → 4 cities", "pos")
    with c7:
        render_kpi_card("Refunds Matched", f"{m['matched_refund_rows']:,} / {m['dedup_refund_rows']:,}", "Every refund matched", "pos")
    with c8:
        render_kpi_card("Clean Delivered Orders", f"{m['delivered_all_16w']:,}", f"{m['delivered_since_launch']:,} after launch", "info")

    col_l, col_r = st.columns(2)
    with col_l:
        stages = [
            "Raw orders.csv",
            "After Dedup (−3,702)",
            "After Test Excl. (−900)",
            "Matched Refunds (−10,005)*",
            "Delivered 16 Wks (−8,661)",
            "Since Launch (Wks 9–16)",
        ]
        counts = [
            m["raw_row_count"],
            m["unique_order_ids"],
            m["unique_order_ids"] - m["test_dedup_count"],
            m["unique_order_ids"] - m["test_dedup_count"] - m["dedup_refund_rows"],
            m["delivered_all_16w"],
            m["delivered_since_launch"],
        ]
        fig_fun = go.Figure(
            go.Funnel(
                y=stages,
                x=counts,
                textinfo="value+percent initial",
                marker=dict(color=[ACCENT_BLUE, "#2563EB", "#0284C7", "#0D9488", ACCENT_TEAL, "#10B981"]),
            )
        )
        st.plotly_chart(style_fig(fig_fun, height=360, title="How Rows Were Filtered During Cleaning"), width="stretch")
        st.caption("*Refunds were **not deleted** — the 10,005 refund rows were moved into their own table and 100% matched back to original delivered orders for Net GMV and contribution calculations. The 8,661 cancelled orders are excluded from delivered-order metrics.")

    with col_r:
        ca_changed = city_audit.loc[city_audit["was_changed"]].sort_values("raw_row_count", ascending=True)
        fig_city = go.Figure(
            go.Bar(
                y=ca_changed["city_variant"].astype(str) + " → " + ca_changed["city_clean"].astype(str),
                x=ca_changed["raw_row_count"],
                orientation="h",
                marker_color=ACCENT_TEAL,
                text=[f"{int(v):,}" for v in ca_changed["raw_row_count"]],
                textposition="outside",
            )
        )
        fig_city.update_xaxes(title="Raw Rows Affected")
        st.plotly_chart(style_fig(fig_city, height=360, title="Which City Spellings Needed Fixing?"), width="stretch")

    r1, r2 = st.columns([1.0, 1.45])
    with r1:
        rc = data["refund_crosstab"]
        ct = rc.pivot(index="period_orig", columns="period_refund", values="refund_count").reindex(
            index=["day", "night"], columns=["day", "night"], fill_value=0
        )
        fig_hm = go.Figure(
            go.Heatmap(
                z=ct.to_numpy(),
                x=[f"Refund Timestamp: {c.title()}" for c in ct.columns],
                y=[f"Original Order: {r.title()}" for r in ct.index],
                colorscale=[[0, "#1E293B"], [1, ACCENT_TEAL]],
                text=ct.to_numpy(),
                texttemplate="%{text:,}",
                showscale=False,
            )
        )
        st.plotly_chart(style_fig(fig_hm, height=270, title="When Refunds Were Logged vs Original Order"), width="stretch")
        st.caption("Every night refund (1,357) was logged 6 hours later during daytime. Matching by order ID keeps them tied to the right period.")

    with r2:
        st.markdown("#### Problems Found in the Original Data")
        dq_disp = dq.rename(
            columns={
                "issue": "Issue",
                "rows_affected": "Rows affected",
                "original_problem": "What was wrong",
                "fix": "How it was fixed",
                "before": "Before",
                "after": "After",
            }
        )
        st.dataframe(dq_disp, width="stretch", hide_index=True)

    with st.expander("See Full City Spelling List & 29 Extra Quality Checks"):
        t1, t2 = st.tabs(["City Spelling List", "Extra Checks (29)"])
        with t1:
            ca_disp = city_audit.rename(
                columns={
                    "city_variant": "Original Spelling",
                    "raw_row_count": "Raw Rows",
                    "dedup_row_count": "Rows After Dedup",
                    "city_clean": "Cleaned City",
                    "was_changed": "Changed?",
                    "change_reason": "Reason",
                }
            )
            st.dataframe(ca_disp, width="stretch", hide_index=True)
        with t2:
            st.caption(
                "Note on test rows and orphan customer IDs: The raw file had **917** QA test rows (`is_test = True`). "
                "After removing duplicate `order_id` rows, **900** test rows remained — and all 900 used the synthetic placeholder "
                "ID `C_TEST_QA`, which does not exist in the customer table. Removing those 900 test rows cleared every orphan "
                "`customer_id` foreign key (`0` remain in clean non-test orders)."
            )
            oc_disp = other_checks.rename(
                columns={
                    "check": "Check",
                    "scope": "Where Checked",
                    "count": "Count",
                    "status": "Result",
                }
            )
            st.dataframe(oc_disp, width="stretch", hide_index=True)

    dl1, dl2, dl3 = st.columns(3)
    with dl1:
        st.download_button("Download Data Cleaning Summary (CSV)", dq.to_csv(index=False).encode("utf-8"), "data_quality_summary.csv", "text/csv")
    with dl2:
        st.download_button("Download City Spelling Fixes (CSV)", city_audit.to_csv(index=False).encode("utf-8"), "city_standardisation_audit.csv", "text/csv")
    with dl3:
        st.download_button("Download Extra Quality Checks (CSV)", other_checks.to_csv(index=False).encode("utf-8"), "other_quality_checks.csv", "text/csv")
