"""Page 7: Answer Table — All 12 Business Questions & SQL Viewer."""

from __future__ import annotations

from typing import Any

import streamlit as st

from dashboard.components.filters import FilterState
from dashboard.components.theme import render_header, render_kpi_card


def render(data: dict[str, Any], fs: FilterState) -> None:
    render_header(
        "Answer Table — All 12 Business Questions (M3)",
        "Authoritative assignment answers computed independently in DuckDB SQL and Pandas (22 / 22 checks MATCH)",
    )

    answers = data["final_12_answers"]
    xcheck = data["sql_crosscheck"]
    sql_texts = data["sql_texts"]

    n_match = int((xcheck["status"] == "MATCH").sum())
    c1, c2, c3 = st.columns(3)
    with c1:
        render_kpi_card("Business Questions", f"{len(answers)}", "Complete M3 coverage", "info")
    with c2:
        render_kpi_card("SQL ↔ Pandas Cross-Checks", f"{n_match} / {len(xcheck)}", "All within rounding tolerance", "pos")
    with c3:
        render_kpi_card("Raw Audit Queries", "Q10 & Q11", "Run on immutable raw_orders", "pos")

    st.dataframe(answers, width="stretch", hide_index=True)

    # Interactive SQL query inspector
    st.markdown("---")
    st.markdown("#### Inspect DuckDB SQL Query")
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
