"""Shared UI components for BeatMetrics."""

from __future__ import annotations

import html
from typing import Any, Callable, Iterable

import streamlit as st

from src.dashboard import theme
from src.dashboard.data import fmt_int, fmt_min, fmt_pct


def hero() -> None:
    st.markdown(
        f"""
        <div class="bm-hero">
          <div class="bm-brand">
            <span class="bm-mark" aria-hidden="true"><span></span><span></span><span></span></span>
            <span class="bm-wordmark">BeatMetrics</span>
          </div>
          <div class="bm-tagline">Catálogo de música electrónica · mercado CO · 2018–2025</div>
          <div class="bm-badges">
            <span class="bm-badge">Datos: Spotify Web API</span>
            <span class="bm-badge">Captura diaria</span>
            <span class="bm-badge">Lectura descriptiva, no consumo</span>
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def sidebar_filters(tracks: list[dict[str, Any]]) -> dict[str, Any]:
    from src.dashboard.data import filter_options

    options = filter_options(tracks)
    years = options["years"]
    terms = options["terms"]

    with st.sidebar:
        st.markdown("### Filtros")
        if years:
            default_years = (years[0], years[-1])
            year_range = st.slider(
                "Año de lanzamiento",
                min_value=years[0],
                max_value=years[-1],
                value=default_years,
                key="bm_year",
                help="El año de lanzamiento está limitado a 2018–2025 por la matriz de búsqueda.",
            )
        else:
            year_range = (None, None)

        selected_terms = st.multiselect(
            "Términos de búsqueda",
            options=terms,
            default=terms,
            key="bm_terms",
            help="No son géneros: son los términos con los que se consultó la API.",
        )
        artist_query = st.text_input(
            "Artista contiene",
            key="bm_artist",
            placeholder="Ej. Armin, Rampa, TNT",
        )
        collab_label = st.segmented_control(
            "Créditos",
            options=["Todos", "Solo", "Colaboración"],
            default="Todos",
            key="bm_collab",
        )
        explicit_only = st.toggle(
            "Solo tracks explícitos",
            key="bm_explicit",
            help="El campo explicit está presente en el 100% de los tracks.",
        )
        if st.button("Restablecer filtros", key="bm_reset", width="stretch"):
            for key in ["bm_year", "bm_terms", "bm_artist", "bm_collab", "bm_explicit"]:
                st.session_state.pop(key, None)
            st.rerun()

        st.divider()
        st.caption(
            "Fuente: Spotify Web API. BeatMetrics no está afiliado ni "
            "patrocinado por Spotify. Los metadatos se muestran sin portadas."
        )

    collab = {"Todos": "all", "Solo": "solo", "Colaboración": "collab"}.get(
        collab_label or "Todos", "all"
    )
    return {
        "year_min": year_range[0],
        "year_max": year_range[1],
        "all_years": bool(years) and year_range == (years[0], years[-1]),
        "terms": selected_terms,
        "artist": artist_query,
        "collab": collab,
        "explicit_only": explicit_only,
    }


def section(title: str, subtitle: str | None = None, kicker: str | None = None) -> None:
    if kicker:
        st.markdown(f'<div class="bm-kicker">{html.escape(kicker)}</div>', unsafe_allow_html=True)
    st.markdown(f"### {title}")
    if subtitle:
        st.markdown(f'<div class="bm-note">{html.escape(subtitle)}</div>', unsafe_allow_html=True)


def callout(title: str, body: str) -> None:
    st.markdown(
        f'<div class="bm-callout"><strong>{html.escape(title)}</strong><br>{body}</div>',
        unsafe_allow_html=True,
    )


def note(text: str) -> None:
    st.markdown(f'<div class="bm-note">{text}</div>', unsafe_allow_html=True)


def empty_state(message: str) -> None:
    st.info(message)


def kpi_cards(kpis: dict[str, Any], stale: int = 0) -> None:
    col1, col2, col3, col4 = st.columns(4)
    col1.metric(
        "Tracks analizados",
        fmt_int(kpis["tracks"]),
        delta=f"{fmt_int(stale)} pendientes" if stale else None,
        delta_color="off",
        border=True,
        help="Documentos en analysis_tracks después de los filtros. El delta es la diferencia con curated_tracks.",
        chart_data=kpis.get("spark") or None,
        chart_type="bar",
    )
    col2.metric(
        "Artistas únicos",
        fmt_int(kpis["artists"]),
        border=True,
        help="Conteo por artist_id cuando está disponible; si no, por nombre.",
    )
    col3.metric(
        "Colaboraciones",
        fmt_pct(kpis["collab_pct"]),
        border=True,
        help="Porcentaje de tracks con 2 o más artistas acreditados. No mide colaboración artística real.",
    )
    col4.metric(
        "Duración mediana",
        fmt_min(kpis["median_duration"]),
        border=True,
        help="Mediana de duration_min; los tracks de más de 15 minutos se recortan solo en el histograma.",
    )


def html_table(
    rows: Iterable[dict[str, Any]],
    columns: list[tuple[str, str]],
    limit: int | None = None,
    link_key: str | None = None,
    formatters: dict[str, Callable[[Any], str]] | None = None,
) -> None:
    rows = list(rows)
    if limit is not None:
        rows = rows[:limit]
    formatters = formatters or {}
    header = "".join(f"<th>{html.escape(label)}</th>" for _, label in columns)
    body = []
    for row in rows:
        cells = []
        for key, _ in columns:
            value = row.get(key)
            if formatters.get(key):
                text = formatters[key](value)
            elif value is None:
                text = "—"
            elif isinstance(value, list):
                text = ", ".join(str(item) for item in value)
            elif isinstance(value, float):
                text = f"{value:.2f}".replace(".", ",")
            else:
                text = str(value)
            if key == link_key and value:
                safe_url = html.escape(str(value), quote=True)
                cells.append(f'<td><a href="{safe_url}" target="_blank" rel="noopener noreferrer">Abrir</a></td>')
            else:
                cells.append(f"<td>{html.escape(text)}</td>")
        body.append("<tr>" + "".join(cells) + "</tr>")
    st.markdown(
        f'<div class="bm-table-wrap"><table class="bm-table"><thead><tr>{header}</tr></thead>'
        f'<tbody>{"".join(body)}</tbody></table></div>',
        unsafe_allow_html=True,
    )


def footer() -> None:
    st.markdown(
        """
        <div class="bm-footer">
          <strong>BeatMetrics</strong> · Proyecto de portafolio de ingeniería y análisis de datos.
          Fuente de datos: <a href="https://developer.spotify.com/documentation/web-api" target="_blank" rel="noopener noreferrer">Spotify Web API</a>.
          Los metadatos se presentan sin portadas ni logotipos de terceros.
          BeatMetrics no está afiliado, patrocinado ni respaldado por Spotify.
        </div>
        """,
        unsafe_allow_html=True,
    )
