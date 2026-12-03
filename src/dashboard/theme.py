"""Visual system for the BeatMetrics dashboard."""

from __future__ import annotations

from typing import Any

# Brand palette. Contrast ratios against BG were checked with WCAG 2.2.
BG = "#0B0710"
SURFACE = "#141020"
SURFACE_2 = "#1C1530"
BORDER = "#2E2445"
TEXT = "#F3EEFF"
TEXT_MUTED = "#C9BEE3"
MUTED = "#9A8DB8"
ACCENT = "#B388FF"
PRIMARY = "#7C3AED"
CYAN = "#22D3EE"
GREEN = "#4ADE80"
YELLOW = "#FBBF24"
PINK = "#FB7185"
SLATE = "#999999"

CATEGORICAL = [
    "#B388FF",
    "#56B4E9",
    "#E69F00",
    "#009E73",
    "#F0E442",
    "#D55E00",
    "#CC79A7",
    "#999999",
]

SEQUENTIAL = [
    "#0B0710",
    "#1B0F33",
    "#2E1065",
    "#4C1D95",
    "#6D28D9",
    "#8B5CF6",
    "#A855F7",
    "#C084FC",
    "#DDD6FE",
    "#F5F3FF",
]

DIVERGING = [
    "#0891B2",
    "#22D3EE",
    "#67E8F9",
    "#A5F3FC",
    "#1C1530",
    "#F9A8D4",
    "#F472B6",
    "#EC4899",
    "#DB2777",
    "#9D174D",
]

# Stable colors for the terms that appear most often. Everything else is muted
# so the reader does not have to decode 32 arbitrary colors.
TERM_COLORS = {
    "melodic techno": "#B388FF",
    "progressive": "#56B4E9",
    "tech-house": "#E69F00",
    "techno": "#009E73",
    "afro house": "#F0E442",
    "minimal": "#D55E00",
    "edm": "#CC79A7",
    "breakbeat": "#999999",
    "dub techno": "#8B5CF6",
    "uk garage": "#F472B6",
}

STATUS_LABELS = {
    "completed": "Completada",
    "quota_exhausted": "Cuota agotada",
    "skipped_quota": "Omitida por cuota",
    "completed_with_errors": "Con errores",
}

STATUS_COLORS = {
    "completed": GREEN,
    "quota_exhausted": YELLOW,
    "skipped_quota": MUTED,
    "completed_with_errors": PINK,
}

CSS = f"""
<style>
:root {{
    --bm-bg: {BG};
    --bm-surface: {SURFACE};
    --bm-surface-2: {SURFACE_2};
    --bm-border: {BORDER};
    --bm-text: {TEXT};
    --bm-muted: {MUTED};
    --bm-accent: {ACCENT};
}}
.stApp {{ background: var(--bm-bg); color: var(--bm-text); }}
[data-testid="stSidebar"] {{
    background: #100B1A;
    border-right: 1px solid var(--bm-border);
}}
header[data-testid="stHeader"] {{ background: transparent; border-bottom: none; }}
/* Keep the toolbar container because it hosts the sidebar expand button. */
[data-testid="stToolbar"] {{ background: transparent; }}
[data-testid="stMainMenu"],
[data-testid="stAppDeployButton"],
[data-testid="stStatusWidget"] {{ display: none; }}
[data-testid="stExpandSidebarButton"],
[data-testid="stSidebarCollapseButton"] {{ color: var(--bm-text); }}
[data-testid="stDecoration"] {{ display: none; }}
.block-container {{ max-width: 1320px; padding-top: 4.5rem; padding-bottom: 2rem; }}
@media (max-width: 700px) {{
    .block-container {{ padding-top: 3.5rem; }}
}}
h1, h2, h3 {{ color: var(--bm-text); letter-spacing: -0.02em; }}
p, li, label {{ color: var(--bm-text); }}
.bm-hero {{
    border: 1px solid var(--bm-border);
    background: linear-gradient(135deg, #171022 0%, #0B0710 70%);
    border-radius: 18px;
    padding: 1.25rem 1.4rem 1.1rem 1.4rem;
    margin-bottom: 1rem;
}}
.bm-brand {{ display: flex; align-items: center; gap: .7rem; }}
.bm-mark {{ display: inline-flex; align-items: flex-end; gap: 3px; height: 30px; }}
.bm-mark span {{ display: block; width: 5px; border-radius: 3px; background: {ACCENT}; }}
.bm-mark span:nth-child(1) {{ height: 12px; opacity: .65; }}
.bm-mark span:nth-child(2) {{ height: 24px; }}
.bm-mark span:nth-child(3) {{ height: 17px; opacity: .85; }}
.bm-wordmark {{ font-size: 2.0rem; font-weight: 760; letter-spacing: -0.04em; line-height: 1; }}
.bm-tagline {{ color: {TEXT_MUTED}; font-size: .98rem; margin-top: .35rem; }}
.bm-badges {{ display: flex; flex-wrap: wrap; gap: .4rem; margin-top: .8rem; }}
.bm-badge {{
    border: 1px solid {BORDER}; background: {SURFACE}; color: {TEXT_MUTED};
    border-radius: 999px; padding: .18rem .6rem; font-size: .76rem;
}}
.bm-callout {{
    border-left: 3px solid {ACCENT}; background: {SURFACE};
    padding: .85rem 1rem; border-radius: 0 10px 10px 0; margin: .7rem 0 1rem 0;
}}
.bm-callout strong {{ color: {TEXT}; }}
.bm-note {{ color: {MUTED}; font-size: .84rem; line-height: 1.35; }}
.bm-section {{ margin-top: 1.2rem; }}
.bm-kicker {{ color: {ACCENT}; font-size: .78rem; font-weight: 700; letter-spacing: .08em; text-transform: uppercase; }}
.bm-table-wrap {{ overflow-x: auto; border: 1px solid {BORDER}; border-radius: 10px; }}
.bm-table {{ width: 100%; border-collapse: collapse; font-size: .84rem; }}
.bm-table th {{ text-align: left; color: {TEXT_MUTED}; background: {SURFACE_2}; padding: .5rem .6rem; border-bottom: 1px solid {BORDER}; white-space: nowrap; }}
.bm-table td {{ padding: .45rem .6rem; border-bottom: 1px solid #241A38; color: {TEXT}; vertical-align: top; }}
.bm-table tr:hover td {{ background: #191128; }}
.bm-table a {{ color: {ACCENT}; text-decoration: none; }}
.bm-footer {{ margin-top: 2rem; padding-top: 1rem; border-top: 1px solid {BORDER}; color: {MUTED}; font-size: .8rem; }}
[data-testid="stMetric"] {{ background: {SURFACE}; border: 1px solid {BORDER}; border-radius: 14px; padding: .8rem 1rem; }}
[data-testid="stMetricLabel"] {{ color: {TEXT_MUTED}; }}
[data-testid="stMetricValue"] {{ color: {TEXT}; }}
[data-testid="stExpander"] {{ border-color: {BORDER}; }}
.stTabs [data-baseweb="tab-list"] {{ gap: .4rem; }}
.stTabs [data-baseweb="tab"] {{ background: {SURFACE}; border: 1px solid {BORDER}; border-radius: 8px; padding: .3rem .7rem; }}
</style>
"""


def term_color(term: str) -> str:
    return TERM_COLORS.get(term, MUTED)


def rgba(hex_color: str, alpha: float) -> str:
    value = hex_color.lstrip("#")
    r, g, b = (int(value[i:i + 2], 16) for i in (0, 2, 4))
    return f"rgba({r},{g},{b},{alpha})"


def apply_plotly_style(fig: Any, height: int = 420, showlegend: bool = False) -> Any:
    """Apply the shared dark layout without changing trace colors."""
    fig.update_layout(
        height=height,
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font=dict(family="Inter, system-ui, sans-serif", color=TEXT, size=13),
        margin=dict(l=8, r=8, t=18, b=8),
        hoverlabel=dict(bgcolor=SURFACE_2, bordercolor=BORDER, font_color=TEXT),
        showlegend=showlegend,
        legend=dict(
            orientation="h",
            yanchor="bottom",
            y=1.02,
            x=0,
            bgcolor="rgba(0,0,0,0)",
            font=dict(color=TEXT_MUTED),
        ),
        xaxis=dict(
            gridcolor="#2A1F40",
            zerolinecolor=BORDER,
            linecolor=BORDER,
            tickfont=dict(color=TEXT_MUTED),
            title_font=dict(color=TEXT_MUTED),
        ),
        yaxis=dict(
            gridcolor="#2A1F40",
            zerolinecolor=BORDER,
            linecolor=BORDER,
            tickfont=dict(color=TEXT_MUTED),
            title_font=dict(color=TEXT_MUTED),
        ),
    )
    return fig
