"""Page 9: Ask the Data — Safe Aggregate-Only Interactive Chat (Bonus 3)."""

from __future__ import annotations

from typing import Any

import plotly.express as px
import streamlit as st

from dashboard.components.ask_data_engine import ChatAnswer, answer_question
from dashboard.components.filters import FilterState
from dashboard.components.theme import (
    ACCENT_BLUE,
    ACCENT_TEAL,
    render_header,
    render_kpi_card,
    style_fig,
)

SUGGESTED_QUESTIONS = [
    "Which city has the highest night GMV?",
    "Are night orders profitable?",
    "Which hour band has the lowest contribution margin?",
    "How does night repeat rate compare with day?",
    "Which week had the highest night order volume?",
    "What is the difference between treatment and control?",
    "How does on-time delivery differ by city?",
    "What does the four-week forecast predict?",
    "Are night customers ordering more during daytime?",
    "What is the refund rate by period?",
]

STATUS_LABELS = {
    "ok": ("From Summary Data", "badge-match"),
    "unsupported": ("Not Covered", "badge-warn"),
    "refused_privacy": ("Kept Private", "badge-block"),
    "refused_security": ("Not Allowed", "badge-block"),
    "suppressed": ("Hidden (Low Count)", "badge-warn"),
    "invalid_input": ("Check Question", "badge-warn"),
}


def _render_answer(ans: ChatAnswer, idx: int) -> None:
    badge_txt, badge_cls = STATUS_LABELS.get(ans.status, ("Info", "badge-match"))
    st.markdown(
        f"""
        <div class="qa-card">
            <div class="qa-top">
                <span class="qa-num">{ans.title}</span>
                <span class="{badge_cls}">{badge_txt}</span>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    st.markdown(ans.answer_text)

    if ans.metrics:
        cols = st.columns(len(ans.metrics))
        for col, (lbl, val) in zip(cols, ans.metrics):
            with col:
                render_kpi_card(lbl, val, "", "info")

    if ans.chart_df is not None and not ans.chart_df.empty and ans.chart_x and ans.chart_y:
        if ans.chart_type == "line":
            fig = px.line(
                ans.chart_df,
                x=ans.chart_x,
                y=ans.chart_y,
                markers=True,
                color_discrete_sequence=[ACCENT_TEAL],
            )
            fig.add_hline(y=0, line_color="#64748B", line_width=1)
        else:
            fig = px.bar(
                ans.chart_df,
                x=ans.chart_x,
                y=ans.chart_y,
                text_auto=".2s",
                color_discrete_sequence=[ACCENT_TEAL if idx % 2 == 0 else ACCENT_BLUE],
            )
        fig.update_layout(showlegend=False)
        st.plotly_chart(
            style_fig(fig, height=270, title=ans.chart_title or ""),
            width="stretch",
            key=f"ask_chart_{idx}",
        )

    if ans.explanation or ans.filters_used or ans.source_reference:
        with st.expander("How I calculated this", expanded=False):
            if ans.explanation:
                st.markdown(f"**How it works:** {ans.explanation}")
            if ans.filters_used:
                st.markdown(f"**Period & scope:** {ans.filters_used}")
            if ans.source_reference:
                st.markdown(f"**Source table:** `{ans.source_reference}`")


def render(data: dict[str, Any], fs: FilterState) -> None:
    render_header(
        "Ask the Data — Explore the Night Owl Data",
        "Ask questions about Night Owl orders, sales, delivery, and contribution margin. The answers come from the summary data prepared for this dashboard.",
    )

    st.info(
        "You can explore overall business results here. Individual customer and order details are kept private."
    )

    if "ask_history" not in st.session_state:
        st.session_state["ask_history"] = []

    st.markdown("#### Try One of These Questions")
    c_left, c_right = st.columns(2)
    clicked_q: str | None = None
    for i, sq in enumerate(SUGGESTED_QUESTIONS):
        target_col = c_left if i % 2 == 0 else c_right
        with target_col:
            if st.button(sq, key=f"sq_btn_{i}", width="stretch"):
                clicked_q = sq

    user_q = st.chat_input("Ask a question (for example: 'Are night orders profitable?')")

    pending_q = clicked_q or user_q
    if pending_q is not None:
        ans = answer_question(pending_q, data)
        st.session_state["ask_history"].append((pending_q, ans))

    if st.session_state["ask_history"]:
        col_h1, col_h2 = st.columns([4, 1])
        with col_h1:
            st.markdown("#### Your Questions & Answers")
        with col_h2:
            if st.button("Clear Chat", width="stretch"):
                st.session_state["ask_history"] = []
                st.rerun()

        for idx, (q_txt, ans) in enumerate(reversed(st.session_state["ask_history"])):
            with st.chat_message("user"):
                st.markdown(q_txt)
            with st.chat_message("assistant"):
                _render_answer(ans, idx)
    else:
        st.caption("Click any question above or type your own below.")
