
"""Dolomites Weather – egységes alpesi dashboard-megjelenés."""

from html import escape

import streamlit as st


ALPINE_CSS = """
<style>
:root {
    --alpine-bg: #081622;
    --alpine-surface: #112737;
    --alpine-border: rgba(130, 180, 195, 0.18);
    --alpine-teal: #59d5c7;
    --alpine-gold: #e8bd78;
    --alpine-white: #f0f7f8;
    --alpine-muted: #9fb6c3;
}

/* Alkalmazás háttere */
.stApp {
    background:
        radial-gradient(
            ellipse at 82% 0%,
            rgba(35, 115, 125, 0.14),
            transparent 40%
        ),
        linear-gradient(155deg, #081622, #0d1d2b 70%);
    color: var(--alpine-white);
}

/* Tartalom szélessége */
[data-testid="stMainBlockContainer"] {
    max-width: 1540px;
    padding-top: 2.5rem;
    padding-bottom: 4rem;
}

/* Oldalsáv */
[data-testid="stSidebar"] {
    background:
        linear-gradient(180deg, #152e3e, #0c202e);
    border-right: 1px solid var(--alpine-border);
}

[data-testid="stSidebarNav"] a {
    border-radius: 10px;
    transition: background 180ms ease;
}

[data-testid="stSidebarNav"] a:hover {
    background: rgba(89, 213, 199, 0.10);
}

/* Tipográfia */
h1, h2, h3 {
    letter-spacing: -0.035em;
    color: var(--alpine-white);
}

h1 {
    font-weight: 750;
}

h2, h3 {
    font-weight: 650;
}

[data-testid="stCaptionContainer"] {
    color: var(--alpine-muted);
}

/* KPI-kártyák */
[data-testid="stMetric"] {
    background:
        linear-gradient(
            135deg,
            rgba(30, 66, 79, 0.86),
            rgba(15, 36, 52, 0.94)
        );
    border: 1px solid var(--alpine-border);
    border-radius: 16px;
    padding: 20px 22px;
    min-height: 125px;
    transition:
        transform 180ms ease,
        border-color 180ms ease,
        box-shadow 180ms ease;
}

[data-testid="stMetric"]:hover {
    transform: translateY(-2px);
    border-color: rgba(89, 213, 199, 0.45);
    box-shadow: 0 12px 30px rgba(0, 0, 0, 0.18);
}

[data-testid="stMetricLabel"] {
    color: var(--alpine-muted);
}

[data-testid="stMetricValue"] {
    color: var(--alpine-white);
    font-weight: 650;
    letter-spacing: -0.04em;
}

/* Űrlapok */
div[data-baseweb="select"] > div,
div[data-baseweb="input"] > div {
    border-radius: 10px;
    border-color: rgba(130, 180, 195, 0.22);
}

/* Gombok */
.stButton > button,
.stDownloadButton > button {
    border-radius: 11px;
    border: 1px solid rgba(89, 213, 199, 0.38);
    background: rgba(24, 70, 75, 0.58);
    color: var(--alpine-white);
    font-weight: 600;
    transition: all 180ms ease;
}

.stButton > button:hover,
.stDownloadButton > button:hover {
    border-color: var(--alpine-teal);
    background: rgba(35, 95, 98, 0.75);
    color: white;
}

/* Grafikonok és táblázatok */
[data-testid="stPlotlyChart"],
[data-testid="stDataFrame"] {
    border-radius: 14px;
    overflow: hidden;
}

/* Prémium fejléc */
.alpine-hero {
    position: relative;
    overflow: hidden;
    border: 1px solid rgba(89, 213, 199, 0.22);
    border-radius: 22px;
    padding: 36px 40px;
    margin-bottom: 28px;
    background:
        radial-gradient(
            ellipse at 95% 0%,
            rgba(89, 213, 199, 0.19),
            transparent 52%
        ),
        linear-gradient(115deg, #122d3d, #0a1a28);
    box-shadow: 0 18px 55px rgba(0, 0, 0, 0.16);
}

.alpine-hero::after {
    content: "";
    position: absolute;
    width: 290px;
    height: 290px;
    right: -85px;
    top: -125px;
    border: 1px solid rgba(89, 213, 199, 0.18);
    border-radius: 50%;
    box-shadow:
        0 0 0 38px rgba(89, 213, 199, 0.035),
        0 0 0 78px rgba(89, 213, 199, 0.025);
    pointer-events: none;
}

.alpine-eyebrow {
    color: var(--alpine-teal);
    text-transform: uppercase;
    letter-spacing: 0.16em;
    font-weight: 750;
    font-size: 0.72rem;
    margin-bottom: 12px;
}

.alpine-hero h1 {
    font-size: clamp(2rem, 3.5vw, 3.25rem);
    line-height: 1.12;
    margin: 0 0 12px;
}

.alpine-hero p {
    color: #b6cad4;
    font-size: 1rem;
    line-height: 1.7;
    max-width: 780px;
    margin: 0;
}

.alpine-hero-tag {
    display: inline-block;
    margin-top: 22px;
    padding: 7px 12px;
    color: var(--alpine-gold);
    border: 1px solid rgba(232, 189, 120, 0.26);
    background: rgba(232, 189, 120, 0.07);
    border-radius: 30px;
    font-size: 0.75rem;
    font-weight: 600;
}

/* Keskeny kijelzők */
@media (max-width: 768px) {
    .alpine-hero {
        padding: 25px 22px;
        border-radius: 16px;
    }

    [data-testid="stMetric"] {
        min-height: 100px;
        padding: 16px;
    }
}

/* Alpesi kompakt fejléc */
.alpine-section-header {
    border-left: 3px solid #59d5c7;
    padding: 12px 0 12px 24px;
    margin: 0.3rem 0 1.5rem;

    background: linear-gradient(
        90deg,
        rgba(89, 213, 199, 0.075),
        transparent 75%
    );
}

.alpine-section-eyebrow {
    color: #59d5c7;
    font-size: 0.72rem;
    font-weight: 750;
    letter-spacing: 0.13em;
    margin-bottom: 10px;
}

.alpine-section-header h1 {
    color: #f0f7f8;
    font-size: clamp(1.7rem, 2.5vw, 2.5rem);
    font-weight: 730;
    letter-spacing: -0.035em;
    line-height: 1.2;
    margin: 0;
}

@media (max-width: 768px) {
    .alpine-section-header {
        padding-left: 16px;
    }
}

</style>
"""


def apply_alpine_theme() -> None:
    """A közös Streamlit CSS alkalmazása."""
    st.markdown(ALPINE_CSS, unsafe_allow_html=True)


def alpine_hero(
    title: str,
    description: str,
    *,
    eyebrow: str = "ALPINE CLIMATE INTELLIGENCE",
    tag: str = "DOLOMITES WEATHER OBSERVATORY",
) -> None:
    """Egységes, reszponzív fejléc megjelenítése."""

    safe_title = escape(title)
    safe_description = escape(description)
    safe_eyebrow = escape(eyebrow)
    safe_tag = escape(tag)

    st.markdown(
        f"""
        <section class="alpine-hero">
            <div class="alpine-eyebrow">
                {safe_eyebrow}
            </div>
            <h1>{safe_title}</h1>
            <p>{safe_description}</p>
            <span class="alpine-hero-tag">
                {safe_tag}
            </span>
        </section>
        """,
        unsafe_allow_html=True,
    )



def alpine_section_header(
    title: str,
    eyebrow: str,
) -> None:
    """Kompakt, magyar nyelvű alpesi oldalfejléc."""

    safe_title = escape(title)
    safe_eyebrow = escape(eyebrow)

    st.markdown(
        f"""
        <section class="alpine-section-header">
            <div class="alpine-section-eyebrow">
                {safe_eyebrow}
            </div>
            <h1>{safe_title}</h1>
        </section>
        """,
        unsafe_allow_html=True,
    )



def style_alpine_plotly(figure):
    """Egységes alpesi stílus egy meglévő Plotly-ábrához.

    Nem módosítja a mérési adatokat, a görbék színét,
    a tengelycímeket vagy a referenciavonalakat.
    """

    figure.update_layout(
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font=dict(
            family="Arial, sans-serif",
            color="#DCEAF1",
            size=12,
        ),
        hoverlabel=dict(
            bgcolor="#183646",
            bordercolor="#59D5C7",
            font=dict(
                color="#F3FAFA",
            ),
        ),
        legend=dict(
            font=dict(
                color="#C4D8E0",
            ),
            bgcolor="rgba(0,0,0,0)",
        ),
    )

    figure.update_xaxes(
        showgrid=False,
        showline=True,
        linecolor="#36586B",
        zeroline=False,
    )

    figure.update_yaxes(
        showgrid=True,
        gridcolor="rgba(146,180,199,0.12)",
        zeroline=False,
    )

    return figure
