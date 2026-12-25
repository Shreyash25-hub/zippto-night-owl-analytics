"""Page 7: Answer Table — All 12 Business Questions & Read-Only SQL Viewer."""

from __future__ import annotations

import html
from typing import Any

import streamlit as st

from dashboard.components.filters import FilterState
from dashboard.components.theme import render_header, render_kpi_card


def render(data: dict[str, Any], fs: FilterState) -> None:
    render_header(
        "Answer Table — All 12 Business Questions (M3)",
        "Full untruncated answers validated independently across DuckDB SQL and Pandas (22 / 22 checks MATCH)",
    )

    answers = data["final_12_answers"]
    xcheck = data["sql_crosscheck"]
    sql_texts = data["sql_texts"]

    n_match = int((xcheck["status"] == "MATCH").sum())

    st.markdown(
        f"""
        <div class="exec-takeaway">
            <b>Key Takeaway:</b> All <b>{len(answers)}</b> required business questions are answered below without truncation and cross-checked across DuckDB SQL and Pandas (<b>{n_match} / {len(xcheck)} MATCH</b>). Raw-data audit queries (<b>Q10 &amp; Q11</b>) display <b>read-only SQL text only</b> — no raw records, IDs, or row-level query results are exposed publicly.
        </div>
        """,
        unsafe_allow_html=True,
    )

    c1, c2, c3 = st.columns(3)
    with c1:
        render_kpi_card("Business Questions", f"{len(answers)}", "Complete M3 coverage", "info")
    with c2:
        render_kpi_card("SQL ↔ Pandas Cross-Checks", f"{n_match} / {len(xcheck)}", "All within rounding tolerance", "pos")
    with c3:
        render_kpi_card("Raw Audit Queries", "Q10 & Q11", "SQL text only (private raw table)", "pos")

    st.markdown("#### Complete Business Questions & Validated Answers")

    # Full-width wrapped Q&A cards — prevents truncation of city rankings & longer answers
    for row in answers.itertuples(index=False):
        qnum = int(row.question_number)
        qtext = html.escape(str(row.question))
        atext = html.escape(str(row.answer))
        sql_file = str(row.sql_file)
        sql_key = sql_file.split("/")[-1]
        status = html.escape(str(row.pandas_sql_check))
        target = html.escape(str(row.validation_target))
        raw_note = (
            " · <i>Query text references private local table; zero raw rows exposed publicly</i>"
            if qnum in (10, 11)
            else ""
        )

        st.markdown(
            f"""
            <div class="qa-card">
                <div class="qa-top">
                    <span class="qa-num">Question {qnum:02d}</span>
                    <span class="badge-match">SQL ↔ Pandas: {status}</span>
                </div>
                <div class="qa-q">{qtext}</div>
                <div class="qa-a">{atext}</div>
                <div class="qa-meta">Query: <code>{html.escape(sql_file)}</code> · Target check: {target}{raw_note}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )
        if sql_key in sql_texts:
            with st.expander(f"View SQL for Q{qnum:02d} ({sql_key})"):
                if qnum in (10, 11):
                    st.caption("Read-only SQL text for transparency only — `raw_orders` is kept private/local and is not bundled or queryable in this public app.")
                st.code(sql_texts[sql_key], language="sql")

    # Dedicated SQL query inspector (kept for convenience)
    st.markdown("---")
    st.markdown("#### Quick SQL Query Inspector (Read-Only Text Only)")
    st.caption("Displays static SQL source files from `sql/` only. This viewer does not execute queries or access private/row-level tables.")
    sql_names = sorted(sql_texts.keys())
    if sql_names:
        selected_sql = st.selectbox("Select SQL File", sql_names, index=0)
        st.code(sql_texts[selected_sql], language="sql")

    with st.expander("View Full SQL vs Pandas Cross-Check Table (22 Assertions)"):
        st.dataframe(xcheck, width="stretch", hide_index=True)

    dl1, dl2 = st.columns(2)
    with dl1:
        st.download_button(
            "Download Final 12 Answers (CSV)",
            data=answers.to_csv(index=False).encode("utf-8"),
            file_name="final_12_answers.csv",
            mime="text/csv",
        )
    with dl2:
        st.download_button(
            "Download SQL-Pandas Cross-Check (CSV)",
            data=xcheck.to_csv(index=False).encode("utf-8"),
            file_name="sql_pandas_crosscheck.csv",
            mime="text/csv",
        )
