"""Dashboard pages."""

from __future__ import annotations

import csv
import io
from typing import Any

import streamlit as st

from src.dashboard import figures
from src.dashboard import theme
from src.dashboard.components import (
    callout,
    empty_state,
    html_table,
    kpi_cards,
    note,
    section,
)
from src.dashboard.data import (
    apply_filters,
    artist_concentration,
    artist_counts,
    build_collaboration_arcs,
    build_word_graph,
    capture_daily,
    collaboration_distribution,
    collection_counts,
    duration_by_term,
    duration_summary,
    fmt_date,
    fmt_int,
    fmt_min,
    fmt_pct,
    format_counts,
    kpis,
    load_runs,
    quality_summary,
    status_counts,
    term_counts,
    term_year_links,
    top_words,
    word_pairs,
    year_counts,
)

PLOTLY_CONFIG = {
    "displayModeBar": False,
    "responsive": True,
}


def _filters() -> dict[str, Any]:
    return st.session_state.get("bm_filters", {})


def _filtered(tracks: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return apply_filters(tracks, _filters())


def _chart(fig: Any, key: str | None = None) -> None:
    st.plotly_chart(
        fig,
        width="stretch",
        theme="streamlit",
        config=PLOTLY_CONFIG,
        key=key,
    )


def panorama(tracks: list[dict[str, Any]]) -> None:
    filtered = _filtered(tracks)
    st.markdown("## Panorama del catálogo")
    if not filtered:
        empty_state("No hay tracks con los filtros seleccionados. Restablece los filtros en la barra lateral.")
        return

    counts = collection_counts()
    summary = kpis(filtered, tracks)
    kpi_cards(summary, stale=int(counts.get("curated", 0)) - len(tracks))

    callout(
        "Qué muestra y qué no",
        "Muestra tracks que la Spotify Web API devolvió para 32 términos y 8 años, "
        "con mercado CO. No prueba que sean los más escuchados en Colombia, no mide "
        "popularidad y no permite leer los años como una tendencia de lanzamientos.",
    )

    left, right = st.columns([3, 2])
    with left:
        section(
            "Cobertura por año de lanzamiento",
            "Cada año aporta un volumen parecido porque la matriz de búsqueda usa "
            "32 términos × 8 años. La forma la define el diseño, no el mercado.",
        )
        years, missing = year_counts(filtered)
        _chart(figures.year_coverage_figure(years, missing), key="year_coverage")
    with right:
        section(
            "Términos más productivos",
            "Son términos de búsqueda, no géneros. Un track queda asociado al último "
            "término que lo encontró.",
        )
        _chart(figures.term_bar_figure(term_counts(filtered), top_n=12), key="term_bar")

    daily = capture_daily(tracks)
    runs = load_runs()
    left, right = st.columns([3, 2])
    with left:
        section(
            "Actividad de captura",
            "Tracks nuevos por día, derivados del ObjectId de MongoDB. Es actividad "
            "del pipeline, no una serie de lanzamientos ni de consumo.",
        )
        if daily:
            _chart(figures.capture_figure(daily), key="capture")
        else:
            empty_state("No hay fechas de captura disponibles.")
    with right:
        section(
            "Estado de las corridas",
            "Incluye corridas completas, con cuota agotada y omitidas. "
            "No todas las fechas tienen una corrida.",
        )
        statuses = status_counts(runs)
        if statuses:
            _chart(figures.status_figure(statuses), key="run_status")
        else:
            empty_state("No hay corridas registradas.")

    section("Hallazgos para leer primero")
    top_term, top_term_count = term_counts(filtered)[0]
    concentration = artist_concentration(filtered)
    long_tracks = sum(1 for track in filtered if (track.get("duration_min") or 0) > 10)
    col1, col2, col3 = st.columns(3)
    col1.metric(
        "Término más frecuente",
        top_term,
        f"{fmt_int(top_term_count)} tracks",
        delta_color="off",
        border=True,
        help="Asociación por búsqueda; no es un género musical.",
    )
    col2.metric(
        "Top 10% de artistas",
        fmt_pct(100 * concentration["top10"]),
        "de los créditos",
        delta_color="off",
        border=True,
        help="Concentración de créditos por nombre de artista; Gini "
             f"{concentration['gini']:.2f}.",
    )
    col3.metric(
        "Tracks de más de 10 min",
        fmt_int(long_tracks),
        f"{fmt_pct(100 * long_tracks / len(filtered))} del corpus filtrado",
        delta_color="off",
        border=True,
        help="Útil para explicar los outliers de duración; no es un error por sí solo.",
    )


def catalog(tracks: list[dict[str, Any]]) -> None:
    filtered = _filtered(tracks)
    st.markdown("## Catálogo: co-ocurrencia y composición")
    st.caption(
        "La red muestra qué palabras aparecen juntas en los títulos y álbumes. "
        "El Sankey muestra cómo se reparte el corpus entre términos y años."
    )
    if not filtered:
        empty_state("No hay tracks con los filtros seleccionados.")
        return

    control1, control2 = st.columns([2, 2])
    with control1:
        min_tracks = st.select_slider(
            "Mínimo de tracks por par",
            options=[1, 2, 3, 5, 8],
            value=3,
            key="bm_min_pair",
            help="Por defecto se exigen 3 tracks; baja a 1 para ver la red completa.",
        )
    with control2:
        top_nodes = st.select_slider(
            "Palabras visibles en la red",
            options=[30, 40, 50, 60],
            value=40,
            key="bm_top_nodes",
            help="Se seleccionan por grado ponderado; el resto se omite para evitar un hairball.",
        )

    pairs = word_pairs(filtered, min_tracks=min_tracks)
    graph = build_word_graph(pairs, top_nodes=top_nodes)
    terms, years, links = term_year_links(filtered, top_terms=12)

    section(
        "Lenguaje y composición",
        "Izquierda: palabras que co-aparecen en títulos y álbumes. Derecha: términos de "
        "búsqueda hacia años. La red es simétrica; el Sankey sí tiene una dirección de lectura.",
    )
    left, right = st.columns([7, 5])
    with left:
        st.markdown("#### ¿Qué palabras aparecen juntas?")
        if graph:
            _chart(figures.word_network_figure(graph), key="word_network")
            note(
                f"{fmt_int(graph['n_edges'])} aristas entre {fmt_int(graph['n_nodes'])} palabras · "
                f"{fmt_int(len(pairs))} pares con ≥{min_tracks} track(s). "
                "La red parte de los pares más fuertes y se expande a palabras vecinas; "
                "las líneas blancas comunican los pares."
            )
        else:
            empty_state("No hay pares de palabras con este mínimo. Baja el filtro o amplía los años.")
        st.caption(
            "Se excluyen términos de género y formato (trance, house, techno, mix, vol, "
            "essential, etc.), reguetón, reggaeton, guarachas, nombres de artistas, números "
            "y palabras funcionales. La arista significa que las dos palabras aparecen en el "
            "título o álbum del mismo track; no es una relación musical."
        )
    with right:
        st.markdown("#### ¿Cómo se reparte el corpus?")
        if links:
            _chart(figures.sankey_figure(terms, years, links), key="term_year_sankey")
            note("Flujo término → año de lanzamiento. La forma anual refleja la matriz de búsqueda.")
        else:
            empty_state("No hay enlaces término–año para los filtros actuales.")

    if pairs:
        with st.expander("Ver tabla de pares de palabras más frecuentes"):
            pair_rows = [
                {"word_a": a, "word_b": b, "tracks": weight}
                for a, b, weight in sorted(pairs, key=lambda item: item[2], reverse=True)[:40]
            ]
            html_table(
                pair_rows,
                [("word_a", "Palabra A"), ("word_b", "Palabra B"), ("tracks", "Tracks juntos")],
            )

    st.divider()
    left, right = st.columns([2, 3])
    with left:
        section(
            "Artistas con más tracks",
            "El top 1 no llega al 0,3% del corpus. Es una distribución de cola larga, "
            "no un ranking de popularidad.",
        )
        _chart(figures.artist_ranking_figure(artist_counts(filtered), top_n=15), key="artist_rank")
    with right:
        section(
            "Concentración de artistas",
            "La curva de Lorenz muestra cuánto del total de créditos acumula el "
            "10% de artistas. Los nombres pueden tener variantes; la KPI usa IDs.",
        )
        _chart(figures.lorenz_figure(artist_concentration(filtered)), key="artist_lorenz")

    st.divider()
    section(
        "Colaboraciones entre artistas",
        "Cada arco une dos artistas acreditados en el mismo track. Su grosor es el "
        "número de tracks compartidos; los nombres se ordenan por comunidad.",
    )
    arcs = build_collaboration_arcs(filtered, top_artists=20, min_tracks=2)
    if arcs:
        _chart(figures.collaboration_arc_figure(arcs), key="artist_collaboration_arcs")
        note(
            f"{fmt_int(arcs['n_edges'])} pares visibles entre {fmt_int(arcs['n_nodes'])} artistas · "
            f"{fmt_int(arcs['pairs_total'])} pares con ≥2 tracks. "
            "Arco = tracks juntos; no implica dirección ni colaboración artística."
        )
        with st.expander("Ver pares de colaboración más frecuentes"):
            html_table(
                [
                    {"artist_a": edge["source"], "artist_b": edge["target"], "tracks": edge["weight"]}
                    for edge in arcs["edges"][:30]
                ],
                [("artist_a", "Artista A"), ("artist_b", "Artista B"), ("tracks", "Tracks juntos")],
            )
    else:
        empty_state("No hay colaboraciones con al menos 2 tracks para los filtros actuales.")
    st.caption(
        "Co-creditación: ambos nombres aparecen en `artists` del mismo track. "
        "Puede incluir colectivos, sellos o compilaciones; no hay historial temporal."
    )

    st.divider()
    left, right = st.columns(2)
    with left:
        section(
            "Duración de las pistas",
            "Mediana y percentiles; el histograma recorta a 15 minutos para que "
            "los DJ sets no aplasten la escala.",
        )
        duration = duration_summary(filtered)
        _chart(figures.duration_hist_figure(duration), key="duration_hist")
        note(
            f"Mediana {fmt_min(duration['median'])} · p90 {fmt_min(duration['p90'])} · "
            f"{fmt_int(duration['outliers'])} tracks superan 15 min."
        )
    with right:
        section(
            "Duración por término",
            "Barras = mediana; línea = rango intercuartílico. Es una asociación por "
            "término de búsqueda, no una diferencia de género.",
        )
        _chart(figures.duration_by_term_figure(duration_by_term(filtered, top_n=10)), key="duration_term")

    st.divider()
    left, right = st.columns(2)
    with left:
        section(
            "Tamaño de la colaboración",
            "Cuántos artistas aparecen acreditados por track. El 41,6% tiene dos o más.",
        )
        _chart(figures.collaboration_figure(collaboration_distribution(filtered)), key="collab_dist")
    with right:
        section(
            "Formatos en los títulos",
            "Porcentaje de títulos que contienen remix, extended, radio edit, feat., etc. "
            "Es una señal del catálogo, no de calidad musical.",
        )
        _chart(figures.format_figure(format_counts(filtered)), key="format_counts")

    section(
        "Palabras frecuentes en títulos",
        "Sin términos de búsqueda ni palabras de formato. Aun así, el lenguaje de los "
        "títulos es genérico: sirve como exploración, no como conclusión musical.",
    )
    _chart(figures.words_figure(top_words(filtered, limit=18)), key="top_words")


def data_page(tracks: list[dict[str, Any]]) -> None:
    filtered = _filtered(tracks)
    st.markdown("## Datos y método")
    st.caption(
        "Explora el corpus, revisa su calidad y entiende qué se puede y qué no se puede "
        "afirmar con estos datos."
    )

    section(
        "Explorador",
        "Búsqueda libre sobre track, álbum y artistas; los filtros globales de la "
        "barra lateral también aplican.",
    )
    search = st.text_input(
        "Buscar en track, álbum o artistas",
        key="bm_explorer_search",
        placeholder="Ej. trance, Rampa, 2023",
    )
    explorer = filtered
    if search:
        needle = search.lower().strip()
        explorer = [
            track for track in explorer
            if needle in " ".join([
                track.get("track_name") or "",
                track.get("album_name") or "",
                " ".join(track.get("artist_names") or []),
            ]).lower()
        ]
    terms = sorted({track.get("search_term") for track in filtered if track.get("search_term")})
    selected_terms = st.multiselect(
        "Filtrar términos en el explorador",
        options=terms,
        default=[],
        key="bm_explorer_terms",
        help="Vacío = todos los términos ya filtrados en la barra lateral.",
    )
    if selected_terms:
        explorer = [track for track in explorer if track.get("search_term") in selected_terms]

    only_explicit = st.toggle("Solo explícitos en el explorador", key="bm_explorer_explicit")
    if only_explicit:
        explorer = [track for track in explorer if track.get("explicit")]

    default_columns = [
        "track_name", "artist_names", "album_name", "release_year",
        "search_term", "duration_min", "explicit", "spotify_url",
    ]
    columns = st.multiselect(
        "Columnas visibles",
        options=[
            "track_name", "artist_names", "album_name", "release_year",
            "search_term", "duration_min", "explicit", "spotify_url",
            "release_date", "artist_count", "captured_date",
        ],
        default=default_columns,
        key="bm_explorer_columns",
    )
    limit = st.slider("Filas visibles", min_value=10, max_value=250, value=50, step=10, key="bm_explorer_limit")

    if explorer and columns:
        labels = {
            "track_name": "Track",
            "artist_names": "Artistas",
            "album_name": "Álbum",
            "release_year": "Año",
            "search_term": "Término",
            "duration_min": "Min",
            "explicit": "Explícito",
            "spotify_url": "Spotify",
            "release_date": "Fecha",
            "artist_count": "N.º artistas",
            "captured_date": "Capturado",
        }
        html_table(
            explorer,
            [(column, labels.get(column, column)) for column in columns],
            limit=limit,
            link_key="spotify_url",
            formatters={
                "artist_names": lambda value: ", ".join(value or []),
                "explicit": lambda value: "Sí" if value else "No",
                "duration_min": lambda value: fmt_min(value),
                "spotify_url": lambda value: "Abrir" if value else "—",
            },
        )
        st.caption(f"Mostrando {min(limit, len(explorer))} de {fmt_int(len(explorer))} tracks filtrados.")
    else:
        empty_state("No hay filas para mostrar con los filtros actuales.")

    csv_buffer = io.StringIO()
    writer = csv.writer(csv_buffer)
    csv_columns = [
        "track_id", "track_name", "artist_names", "album_name", "release_year",
        "search_term", "duration_min", "explicit", "spotify_url", "captured_date",
    ]
    writer.writerow(csv_columns)
    for track in explorer:
        writer.writerow([
            track.get("track_id"),
            track.get("track_name"),
            "; ".join(track.get("artist_names") or []),
            track.get("album_name"),
            track.get("release_year"),
            track.get("search_term"),
            track.get("duration_min"),
            track.get("explicit"),
            track.get("spotify_url"),
            track.get("captured_date"),
        ])
    st.download_button(
        "Descargar CSV filtrado",
        data=csv_buffer.getvalue().encode("utf-8-sig"),
        file_name="beatmetrics_tracks.csv",
        mime="text/csv",
        width="stretch",
    )

    st.divider()
    counts = collection_counts()
    runs = load_runs()
    quality = quality_summary(tracks, int(counts.get("curated", 0)), runs)
    section(
        "Calidad del dato",
        "Lo que falta también es parte del resultado. Estos chequeos se calculan "
        "sobre el corpus completo, no sobre los filtros de la página.",
    )
    col1, col2, col3 = st.columns(3)
    col1.metric("Tracks en curated", fmt_int(counts.get("curated", 0)), border=True)
    col2.metric("Tracks en analysis", fmt_int(counts.get("analysis", 0)),
                delta=f"{fmt_int(quality['stale'])} pendientes", delta_color="off", border=True)
    col3.metric("Corridas registradas", fmt_int(quality["runs"]), border=True)
    col1, col2, col3 = st.columns(3)
    col1.metric("Sin año", fmt_int(quality["missing_year"]), border=True,
                help="Fechas con precisión de solo año que el parser actual no convierte.")
    col2.metric("Grupos duplicados", fmt_int(quality["duplicate_groups"]), border=True,
                help="Mismo título normalizado + artista principal; pueden ser versiones legítimas.")
    col3.metric("Outliers de duración", fmt_int(quality["duration_outliers"]), border=True,
                help="Menos de 0,5 min o más de 20 min.")
    col1, col2, col3 = st.columns(3)
    col1.metric("Popularity nula", fmt_pct(100 * quality["popularity_null"] / max(quality["analyzed"], 1)), border=True,
                help="No hay visualizaciones de popularidad porque el 100% es nulo.")
    col2.metric("Preview nulo", fmt_pct(100 * quality["preview_null"] / max(quality["analyzed"], 1)), border=True)
    col3.metric("Nombres de artista colisionando", fmt_int(quality["artist_name_collisions"]), border=True,
                help="Variantes de nombre que normalizan al mismo valor; no se fusionan automáticamente.")

    st.divider()
    section(
        "Corridas de ingesta",
        "El pipeline corre a diario, pero no todas las fechas tienen una corrida y "
        "algunas terminan con cuota agotada. La serie de captura es operativa, no musical.",
    )
    if runs:
        statuses = status_counts(runs)
        _chart(figures.status_figure(statuses), key="data_run_status")
        run_rows = [
            {
                "run_started_at": run.get("run_started_at", "")[:16].replace("T", " "),
                "mode": run.get("mode", "—"),
                "status": theme.STATUS_LABELS.get(run.get("status"), run.get("status", "—")),
                "requests": run.get("total_requests", 0),
                "new": run.get("total_inserted_new"),
                "stop_reason": run.get("stop_reason", "—"),
            }
            for run in runs[:12]
        ]
        html_table(
            run_rows,
            [
                ("run_started_at", "Inicio UTC"),
                ("mode", "Modo"),
                ("status", "Estado"),
                ("requests", "Requests"),
                ("new", "Nuevos"),
                ("stop_reason", "Stop"),
            ],
        )
    else:
        empty_state("No hay corridas registradas.")

    st.divider()
    section("Método y límites")
    st.markdown(
        """
        - **Muestra intencional, no aleatoria.** La matriz consulta 32 términos × 8 años
          y usa el ranking de búsqueda de Spotify; no es una muestra probabilística.
        - **`market=CO` no significa artistas colombianos.** No hay campo de país ni de sello.
        - **Los términos no son géneros.** Cada track conserva el último término que lo encontró;
          la co-ocurrencia de términos no se puede reconstruir.
        - **Popularity y preview no están disponibles.** `popularity` es nula en el 100% de los
          documentos y `preview_url` también. No se muestran rankings de “éxitos”.
        - **No hay historial por track.** El upsert sobrescribe; la fecha de captura se deriva
          del `ObjectId` y es una aproximación de primera inserción.
        - **2018–2025.** No hay lanzamientos de 2026 porque `end_year` está fijado en 2025.
        - **No hay `raw_search_results`.** La base consultada contiene `curated_tracks`,
          `analysis_tracks`, `ingestion_runs` y `query_cursors`.
        - **Co-creditación no es colaboración.** Dos nombres en `artists` pueden ser un feat,
          un colectivo, un sello o una compilación.
        - **Fuente y atribución.** Metadatos de la Spotify Web API, mostrados sin portadas.
          BeatMetrics no está afiliado ni patrocinado por Spotify.
        """
    )
    st.caption(
        f"Última captura visible: {fmt_date(quality['last_capture'])} · "
        f"analysis_tracks: {fmt_int(counts.get('analysis', 0))} · "
        f"curated_tracks: {fmt_int(counts.get('curated', 0))}"
    )
