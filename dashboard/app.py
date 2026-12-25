"""Zippto Night Owl — Round 2 Interactive BI Dashboard (Streamlit + Plotly).

Run from project root:
    streamlit run dashboard/app.py
"""

from __future__ import annotations

import sys
from pathlib import Path

# Ensure repository root is importable regardless of cwd
REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import streamlit as st

st.set_page_config(
    page_title="Zippto Night Owl — Analytics Dashboard",
    page_icon="🦉",
    layout="wide",
    initial_sidebar_state="expanded",
)

from dashboard.components.data_loader import load_dashboard_data
from dashboard.components.filters import render_sidebar_filters
from dashboard.components.theme import inject_custom_css
from dashboard.pages import (
    answer_table,
    ask_the_data,
    business_performance,
    customer_analysis,
    data_quality,
    executive_overview,
    experiment_analysis,
    forecast,
    unit_economics,
)

PAGES = {
    "1. Executive Overview": executive_overview.render,
    "2. Business Performance": business_performance.render,
    "3. Unit Economics": unit_economics.render,
    "4. Experiment Analysis": experiment_analysis.render,
    "5. Customer Analysis": customer_analysis.render,
    "6. Data Quality": data_quality.render,
    "7. Answer Table": answer_table.render,
    "8. Demand Forecast": forecast.render,
    "9. Ask the Data": ask_the_data.render,
}


def main() -> None:
    inject_custom_css()
    data = load_dashboard_data()

    st.sidebar.markdown(
        """
        <div style="padding:0.2rem 0 0.6rem 0;border-bottom:1px solid #263349;margin-bottom:0.8rem;">
            <div style="font-size:1.15rem;font-weight:700;color:#F1F5F9;">Zippto Night Owl</div>
            <div style="font-size:0.78rem;color:#94A3B8;">Round 2 Analytics Dashboard · v1.1</div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    page_name = st.sidebar.radio("Navigate", list(PAGES.keys()), index=0)
    st.sidebar.markdown("---")
    fs = render_sidebar_filters(data)

    st.sidebar.markdown("---")
    st.sidebar.caption(
        "Night = 00:00–04:00 IST · Launch = 28 Sep 2026 IST · "
        "All metrics served from verified aggregate-only public tables (k ≥ 20)."
    )

    PAGES[page_name](data, fs)


if __name__ == "__main__":
    main()
