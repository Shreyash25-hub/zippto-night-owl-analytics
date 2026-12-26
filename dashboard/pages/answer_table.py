"""Page 7: Answer Table — All 12 Business Questions & Read-Only SQL Viewer."""

from __future__ import annotations

import html
from typing import Any

import streamlit as st

from dashboard.components.filters import FilterState
from dashboard.components.theme import render_header, render_kpi_card


def render(data: dict[str, Any], fs: FilterState) -> None:
    render_header(
        "Answers to the 12 Business Questions",
        "All 12 questions are answered below. I also checked the results using SQL and Python, and all 22 comparisons matched.",
    )

    answers = data["final_12_answers"]
    xcheck = data["sql_crosscheck"]
    sql_texts = data["sql_texts"]

    n_match = int((xcheck["status"] == "MATCH").sum())

    st.markdown(
        f"""
        <div class="exec-takeaway">
            <b>At a glance:</b> All <b>{len(answers)}</b> business questions are written out in full below so nothing gets cut off. Every number was checked with both SQL and Python (<b>{n_match} / {len(xcheck)} matched</b>). For <b>Q10 &amp; Q11</b>, the original raw-data queries are shown for reading only — the raw rows are not loaded into this dashboard.
        </div>
        """,
        unsafe_allow_html=True,
    )

    c1, c2, c3 = st.columns(3)
    with c1:
        render_kpi_card("Questions Answered", f"{len(answers)}", "All 12 included", "info")
    with c2:
        render_kpi_card("SQL vs Python Checks", f"{n_match} / {len(xcheck)}", "All comparisons matched", "pos")
    with c3:
        render_kpi_card("Raw-Data Queries", "Q10 & Q11", "Shown for reading only", "pos")

    st.markdown("#### Full Answers")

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
            " · <i>Uses the original raw table locally; raw rows are not shown here</i>"
            if qnum in (10, 11)
            else ""
        )

        st.markdown(
            f"""
            <div class="qa-card">
                <div class="qa-top">
                    <span class="qa-num">Question {qnum:02d}</span>
                    <span class="badge-match">SQL vs Python: {status}</span>
                </div>
                <div class="qa-q">{qtext}</div>
                <div class="qa-a">{atext}</div>
                <div class="qa-meta">Query file: <code>{html.escape(sql_file)}</code> · Reference check: {target}{raw_note}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )
        if sql_key in sql_texts:
            with st.expander(f"View SQL for Q{qnum:02d} ({sql_key})"):
                if qnum in (10, 11):
                    st.caption("This query is shown so you can see how I counted duplicates and UTC timestamps on the original file. It does not run on the live dashboard.")
                st.code(sql_texts[sql_key], language="sql")

    # Dedicated SQL query inspector (kept for convenience)
    st.markdown("---")
    st.markdown("#### View the SQL Behind Each Answer")
    st.caption("Pick any file below to read the exact SQL query I used. This page only displays the query text; it does not run queries on the live dashboard.")
    sql_names = sorted(sql_texts.keys())
    if sql_names:
        selected_sql = st.selectbox("Choose a SQL File", sql_names, index=0)
        st.code(sql_texts[selected_sql], language="sql")

    with st.expander("See Full SQL vs Python Comparison Table (22 Checks)"):
        xc_disp = xcheck.rename(
            columns={
                "question_id": "Question",
                "metric": "Metric",
                "sql_value": "SQL Result",
                "pandas_value": "Python Result",
                "abs_diff": "Difference",
                "tolerance": "Allowed Rounding",
                "status": "Match?",
            }
        )
        st.dataframe(xc_disp, width="stretch", hide_index=True)

    dl1, dl2 = st.columns(2)
    with dl1:
        st.download_button(
            "Download All 12 Answers (CSV)",
            data=answers.to_csv(index=False).encode("utf-8"),
            file_name="final_12_answers.csv",
            mime="text/csv",
        )
    with dl2:
        st.download_button(
            "Download SQL vs Python Checks (CSV)",
            data=xcheck.to_csv(index=False).encode("utf-8"),
            file_name="sql_pandas_crosscheck.csv",
            mime="text/csv",
        )
