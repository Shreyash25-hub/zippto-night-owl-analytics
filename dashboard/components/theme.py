"""Enterprise dark-navy theme, KPI cards, and Plotly layout defaults."""

from __future__ import annotations

import plotly.graph_objects as go
import streamlit as st

# Restrained enterprise analytics palette
BG_PRIMARY = "#0B1120"
BG_CARD = "#111827"
BG_SURFACE = "#1E293B"
BORDER_SUBTLE = "#263349"
TEXT_PRIMARY = "#F1F5F9"
TEXT_MUTED = "#94A3B8"
ACCENT_TEAL = "#14B8A6"
ACCENT_BLUE = "#3B82F6"
ACCENT_SLATE = "#64748B"
ACCENT_AMBER = "#F59E0B"
ACCENT_NEG = "#F43F5E"


def inject_custom_css() -> None:
    """Apply cohesive dark enterprise styling across all Streamlit pages."""
    st.markdown(
        f"""
        <style>
        .stApp {{
            background-color: {BG_PRIMARY};
            color: {TEXT_PRIMARY};
        }}
        section[data-testid="stSidebar"] {{
            background-color: {BG_CARD};
            border-right: 1px solid {BORDER_SUBTLE};
        }}
        [data-testid="stSidebarNav"] {{
            display: none !important;
        }}
        .block-container {{
            padding-top: 1.5rem;
            padding-bottom: 2.5rem;
            max-width: 1400px;
        }}
        .hero-header {{
            background: linear-gradient(135deg, #111827 0%, #0F1F3A 100%);
            border: 1px solid {BORDER_SUBTLE};
            border-left: 4px solid {ACCENT_TEAL};
            border-radius: 10px;
            padding: 1.05rem 1.35rem;
            margin-bottom: 1.15rem;
        }}
        .hero-title {{
            font-size: 1.45rem;
            font-weight: 700;
            color: {TEXT_PRIMARY};
            margin: 0 0 0.25rem 0;
            letter-spacing: -0.01em;
        }}
        .hero-subtitle {{
            font-size: 0.88rem;
            color: {TEXT_MUTED};
            margin: 0;
        }}
        .kpi-card {{
            background-color: {BG_CARD};
            border: 1px solid {BORDER_SUBTLE};
            border-radius: 10px;
            padding: 0.85rem 1.0rem;
            margin-bottom: 0.7rem;
            height: 100%;
        }}
        .kpi-label {{
            font-size: 0.74rem;
            font-weight: 600;
            text-transform: uppercase;
            letter-spacing: 0.05em;
            color: {TEXT_MUTED};
            margin-bottom: 0.28rem;
        }}
        .kpi-value {{
            font-size: 1.42rem;
            font-weight: 700;
            color: {TEXT_PRIMARY};
            line-height: 1.2;
        }}
        .kpi-delta {{
            font-size: 0.76rem;
            color: {TEXT_MUTED};
            margin-top: 0.24rem;
        }}
        .kpi-pos {{ color: {ACCENT_TEAL}; }}
        .kpi-neg {{ color: {ACCENT_NEG}; }}
        .kpi-info {{ color: {ACCENT_BLUE}; }}
        .insight-box {{
            background-color: {BG_CARD};
            border: 1px solid {BORDER_SUBTLE};
            border-left: 3px solid {ACCENT_BLUE};
            border-radius: 8px;
            padding: 0.85rem 1.1rem;
            font-size: 0.88rem;
            color: {TEXT_PRIMARY};
            margin: 0.6rem 0 1.0rem 0;
        }}
        .decision-box {{
            background-color: #1F121A;
            border: 1px solid #4C1D2D;
            border-left: 4px solid {ACCENT_NEG};
            border-radius: 8px;
            padding: 0.9rem 1.15rem;
            font-size: 0.9rem;
            color: {TEXT_PRIMARY};
            margin: 0.6rem 0 1.0rem 0;
        }}
        .exec-takeaway {{
            background: linear-gradient(135deg, #0D1F2D 0%, #111827 100%);
            border: 1px solid #1E3A4C;
            border-left: 4px solid {ACCENT_TEAL};
            border-radius: 8px;
            padding: 0.85rem 1.15rem;
            font-size: 0.9rem;
            line-height: 1.48;
            color: {TEXT_PRIMARY};
            margin: 0.25rem 0 0.95rem 0;
        }}
        .qa-card {{
            background-color: {BG_CARD};
            border: 1px solid {BORDER_SUBTLE};
            border-left: 3px solid {ACCENT_TEAL};
            border-radius: 8px;
            padding: 0.85rem 1.05rem;
            margin-bottom: 0.6rem;
        }}
        .qa-top {{
            display: flex;
            justify-content: space-between;
            align-items: center;
            gap: 0.6rem;
            flex-wrap: wrap;
            margin-bottom: 0.3rem;
        }}
        .qa-num {{
            font-size: 0.74rem;
            font-weight: 700;
            text-transform: uppercase;
            letter-spacing: 0.05em;
            color: {ACCENT_TEAL};
        }}
        .badge-match {{
            font-size: 0.71rem;
            font-weight: 700;
            color: #5EEAD4;
            background-color: #0D2D2B;
            border: 1px solid #14B8A6;
            border-radius: 999px;
            padding: 0.1rem 0.55rem;
        }}
        .badge-warn {{
            font-size: 0.71rem;
            font-weight: 700;
            color: #FCD34D;
            background-color: #2D220D;
            border: 1px solid {ACCENT_AMBER};
            border-radius: 999px;
            padding: 0.1rem 0.55rem;
        }}
        .badge-block {{
            font-size: 0.71rem;
            font-weight: 700;
            color: #FDA4AF;
            background-color: #2D0F18;
            border: 1px solid {ACCENT_NEG};
            border-radius: 999px;
            padding: 0.1rem 0.55rem;
        }}
        .qa-q {{
            font-size: 0.92rem;
            font-weight: 600;
            color: {TEXT_PRIMARY};
            margin-bottom: 0.32rem;
            line-height: 1.38;
        }}
        .qa-a {{
            font-size: 0.9rem;
            color: #E2E8F0;
            background-color: #0F172A;
            border: 1px solid #1E293B;
            border-radius: 6px;
            padding: 0.5rem 0.72rem;
            line-height: 1.45;
            white-space: normal;
            word-wrap: break-word;
            margin-bottom: 0.35rem;
        }}
        .qa-meta {{
            font-size: 0.76rem;
            color: {TEXT_MUTED};
            line-height: 1.35;
        }}
        div[data-testid="stDataFrame"] {{
            border: 1px solid {BORDER_SUBTLE};
            border-radius: 8px;
            overflow: hidden;
        }}
        .stDownloadButton > button {{
            background-color: {BG_SURFACE};
            border: 1px solid {BORDER_SUBTLE};
            color: {TEXT_PRIMARY};
            border-radius: 6px;
            font-size: 0.82rem;
            padding: 0.35rem 0.8rem;
        }}
        .stDownloadButton > button:hover {{
            border-color: {ACCENT_TEAL};
            color: {ACCENT_TEAL};
        }}
        </style>
        """,
        unsafe_allow_html=True,
    )


def render_header(title: str, subtitle: str) -> None:
    """Render a consistent enterprise page banner."""
    st.markdown(
        f"""
        <div class="hero-header">
            <div class="hero-title">{title}</div>
            <div class="hero-subtitle">{subtitle}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_kpi_card(
    label: str,
    value: str,
    delta_text: str = "",
    tone: str = "neutral",
) -> None:
    """Render a clean KPI card with optional toned sub-label."""
    cls = {"pos": "kpi-pos", "neg": "kpi-neg", "info": "kpi-info"}.get(tone, "")
    delta_html = f'<div class="kpi-delta {cls}">{delta_text}</div>' if delta_text else ""
    st.markdown(
        f"""
        <div class="kpi-card">
            <div class="kpi-label">{label}</div>
            <div class="kpi-value">{value}</div>
            {delta_html}
        </div>
        """,
        unsafe_allow_html=True,
    )


def style_fig(fig: go.Figure, height: int = 380, title: str = "") -> go.Figure:
    """Apply consistent dark-navy Plotly styling to any figure."""
    has_legend = bool(getattr(fig.layout, "showlegend", True)) and len(fig.data) > 1
    top_margin = 84 if (title and has_legend) else (58 if title else 32)
    layout_kwargs = dict(
        height=height,
        paper_bgcolor=BG_CARD,
        plot_bgcolor=BG_CARD,
        font=dict(color=TEXT_PRIMARY, family="sans-serif", size=12),
        margin=dict(l=54, r=24, t=top_margin, b=54),
        legend=dict(
            orientation="h",
            yanchor="bottom",
            y=1.02,
            xanchor="left",
            x=0.0,
            bgcolor="rgba(0,0,0,0)",
            font=dict(size=11, color=TEXT_MUTED),
        ),
        xaxis=dict(
            gridcolor=BORDER_SUBTLE,
            zerolinecolor=BORDER_SUBTLE,
            tickfont=dict(color=TEXT_MUTED),
            automargin=True,
        ),
        yaxis=dict(
            gridcolor=BORDER_SUBTLE,
            zerolinecolor=BORDER_SUBTLE,
            tickfont=dict(color=TEXT_MUTED),
            automargin=True,
        ),
        hoverlabel=dict(bgcolor=BG_SURFACE, bordercolor=BORDER_SUBTLE, font_color=TEXT_PRIMARY),
    )
    if title:
        layout_kwargs["title"] = dict(
            text=title,
            font=dict(size=14, color=TEXT_PRIMARY),
            x=0.02,
            xanchor="left",
            y=0.96,
            yanchor="top",
        )
    fig.update_layout(**layout_kwargs)
    return fig


def fmt_inr(val: float, decimals: int = 0) -> str:
    """Format INR with readable Indian-style comma grouping."""
    sign = "-" if val < 0 else ""
    abs_v = abs(val)
    if abs_v >= 1e7:
        return f"{sign}₹{abs_v / 1e7:.2f} Cr"
    if abs_v >= 1e5:
        return f"{sign}₹{abs_v / 1e5:.2f} L"
    return f"{sign}₹{abs_v:,.{decimals}f}"


def fmt_inr_exact(val: float, decimals: int = 2) -> str:
    """Format exact INR value with standard commas."""
    sign = "-" if val < 0 else ""
    return f"{sign}₹{abs(val):,.{decimals}f}"
