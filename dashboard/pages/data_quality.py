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
        "Data Quality & Cleaning Pipeline Audit (M1)",
        "Aggregate audit metrics computed locally on immutable raw orders.csv — no row-level records exposed publicly",
    )

    st.markdown(
        """
        <div class="exec-takeaway">
            <b>Audit Takeaway:</b>
            From <b>340,249</b> raw rows, cleaning removed <b>3,702</b> duplicate IDs (0 semantic conflicts), converted <b>102,224</b> UTC (<code>'Z'</code>) timestamps to IST, standardised <b>102,359</b> raw city spellings (13 variants → 4 cities), excluded <b>917</b> raw test rows, separated <b>8,661</b> cancelled orders, and linked <b>10,005 / 10,005</b> negative refund rows (+6.00 h lag) — leaving <b>316,981</b> clean delivered orders (173,726 post-launch).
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
        render_kpi_card("Raw Rows", f"{m['raw_row_count']:,}", "Audited locally (excluded)", "info")
    with c2:
        render_kpi_card("Unique Order IDs", f"{m['unique_order_ids']:,}", "After keep='first' dedup", "info")
    with c3:
        render_kpi_card("Duplicate Rows Removed", f"{m['dup_order_rows_removed']:,}", "0 semantic conflicts", "pos")
    with c4:
        render_kpi_card("Raw UTC ('Z') Rows", f"{m['raw_utc_count']:,}", "Converted UTC → IST (+05:30)", "pos")

    c5, c6, c7, c8 = st.columns(4)
    with c5:
        render_kpi_card("Test Orders Removed", f"{m['test_raw_count']:,} raw", f"{m['test_dedup_count']:,} dedup (synthetic QA)", "neutral")
    with c6:
        render_kpi_card("City Rows Standardised", f"{m['city_rows_changed_raw']:,} raw", "13 variants → 4 cities", "pos")
    with c7:
        render_kpi_card("Refunds Linked", f"{m['matched_refund_rows']:,} / {m['dedup_refund_rows']:,}", "100% matched, 0 unmatched", "pos")
    with c8:
        render_kpi_card("Clean Delivered (16 Wks)", f"{m['delivered_all_16w']:,}", f"{m['delivered_since_launch']:,} since launch", "info")

    col_l, col_r = st.columns(2)
    with col_l:
        stages = [
            "Raw orders.csv",
            "After Dedup (−3,702)",
            "After Test Excl. (−900)",
            "Sep. Refunds (−10,005)",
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
        st.plotly_chart(style_fig(fig_fun, height=360, title="Row Cleaning & Reconciliation Funnel"), width="stretch")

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
        st.plotly_chart(style_fig(fig_city, height=360, title="City Spelling Corrections (102,359 Raw Rows)"), width="stretch")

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
        st.plotly_chart(style_fig(fig_hm, height=270, title="Refund 6-Hr Lag: Orig vs Refund Period"), width="stretch")
        st.caption("All 1,357 true night refunds carry daytime refund timestamps (+6.00 h). Linking by order_id prevents total misattribution.")

    with r2:
        st.markdown("#### M1 Issue-Level Summary")
        st.dataframe(dq, width="stretch", hide_index=True)

    with st.expander("Full City Standardisation Audit Table & 29 Other Quality Checks"):
        t1, t2 = st.tabs(["City Spelling Audit", "Other Quality Checks (29)"])
        with t1:
            st.dataframe(city_audit, width="stretch", hide_index=True)
        with t2:
            st.dataframe(other_checks, width="stretch", hide_index=True)

    dl1, dl2, dl3 = st.columns(3)
    with dl1:
        st.download_button("Download M1 Quality Summary (CSV)", dq.to_csv(index=False).encode("utf-8"), "data_quality_summary.csv", "text/csv")
    with dl2:
        st.download_button("Download City Audit (CSV)", city_audit.to_csv(index=False).encode("utf-8"), "city_standardisation_audit.csv", "text/csv")
    with dl3:
        st.download_button("Download Other Checks (CSV)", other_checks.to_csv(index=False).encode("utf-8"), "other_quality_checks.csv", "text/csv")
