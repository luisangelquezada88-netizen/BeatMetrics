"""Plotly figure builders for BeatMetrics."""

from __future__ import annotations

import math
from typing import Any

import plotly.graph_objects as go

from src.dashboard import theme
from src.dashboard.data import fmt_int, fmt_pct


def year_coverage_figure(rows: list[tuple[int, int]], missing: int) -> go.Figure:
    years = [str(year) for year, _ in rows]
    counts = [count for _, count in rows]
    fig = go.Figure(go.Bar(
        x=years,
        y=counts,
        marker_color=theme.ACCENT,
        text=[fmt_int(count) for count in counts],
        textposition="outside",
        cliponaxis=False,
        hovertemplate="%{x}: %{y:,} tracks<extra></extra>",
    ))
    fig.update_layout(
        xaxis_title="Año de lanzamiento",
        yaxis_title="Tracks",
        yaxis_range=[0, max(counts, default=1) * 1.18],
        bargap=0.32,
    )
    if missing:
        fig.add_annotation(
            text=f"{fmt_int(missing)} tracks sin año",
            xref="paper", yref="paper", x=0.99, y=1.02,
            showarrow=False, font=dict(color=theme.MUTED, size=11),
        )
    return theme.apply_plotly_style(fig, height=360)


def term_bar_figure(rows: list[tuple[str, int]], top_n: int = 12) -> go.Figure:
    selected = rows[:top_n]
    terms = [term for term, _ in selected][::-1]
    counts = [count for _, count in selected][::-1]
    colors = [theme.term_color(term) for term in terms]
    fig = go.Figure(go.Bar(
        x=counts,
        y=terms,
        orientation="h",
        marker_color=colors,
        text=[fmt_int(count) for count in counts],
        textposition="outside",
        cliponaxis=False,
        hovertemplate="%{y}: %{x:,} tracks<extra></extra>",
    ))
    fig.update_layout(
        xaxis_title="Tracks",
        yaxis_title=None,
        xaxis_range=[0, max(counts, default=1) * 1.18],
        bargap=0.28,
    )
    return theme.apply_plotly_style(fig, height=400)


def sankey_figure(
    terms: list[str],
    years: list[int],
    links: list[dict[str, Any]],
) -> go.Figure:
    labels = terms + [str(year) for year in years]
    term_count = len(terms)
    node_colors = [theme.term_color(term) for term in terms] + [theme.MUTED] * len(years)
    node_x = [0.02] * term_count + [0.98] * len(years)
    node_y = []
    if term_count > 1:
        node_y += [0.92 - index * (0.84 / (term_count - 1)) for index in range(term_count)]
    elif term_count == 1:
        node_y.append(0.5)
    if len(years) > 1:
        node_y += [0.92 - index * (0.84 / (len(years) - 1)) for index in range(len(years))]
    elif len(years) == 1:
        node_y.append(0.5)

    source = []
    target = []
    value = []
    link_colors = []
    for link in links:
        if link["term"] not in terms or link["year"] not in years:
            continue
        source.append(terms.index(link["term"]))
        target.append(term_count + years.index(link["year"]))
        value.append(link["value"])
        link_colors.append(theme.rgba(theme.term_color(link["term"]), 0.28))

    fig = go.Figure(go.Sankey(
        arrangement="fixed",
        node=dict(
            label=labels,
            color=node_colors,
            x=node_x,
            y=node_y,
            pad=12,
            thickness=14,
            line=dict(color=theme.BORDER, width=1),
            hovertemplate="%{label}<extra></extra>",
        ),
        link=dict(
            source=source,
            target=target,
            value=value,
            color=link_colors,
        ),
        textfont=dict(color=theme.TEXT, size=11),
    ))
    fig.update_layout(margin=dict(l=8, r=8, t=20, b=8))
    return theme.apply_plotly_style(fig, height=480)


def artist_ranking_figure(rows: list[tuple[str, int]], top_n: int = 15) -> go.Figure:
    selected = rows[:top_n]
    names = [name for name, _ in selected][::-1]
    counts = [count for _, count in selected][::-1]
    fig = go.Figure(go.Bar(
        x=counts,
        y=names,
        orientation="h",
        marker_color=theme.ACCENT,
        text=[fmt_int(count) for count in counts],
        textposition="outside",
        cliponaxis=False,
        hovertemplate="%{y}: %{x:,} tracks<extra></extra>",
    ))
    fig.update_layout(
        xaxis_title="Tracks en el corpus",
        yaxis_title=None,
        xaxis_range=[0, max(counts, default=1) * 1.16],
        bargap=0.3,
    )
    return theme.apply_plotly_style(fig, height=430)


def lorenz_figure(concentration: dict[str, Any]) -> go.Figure:
    points = concentration["points"]
    fig = go.Figure()
    fig.add_trace(go.Scatter(
        x=[0, 1], y=[0, 1],
        mode="lines",
        line=dict(color=theme.BORDER, width=1, dash="dash"),
        name="Igualdad",
        hoverinfo="skip",
    ))
    fig.add_trace(go.Scatter(
        x=[point[0] for point in points],
        y=[point[1] for point in points],
        mode="lines",
        fill="tozeroy",
        fillcolor=theme.rgba(theme.ACCENT, 0.16),
        line=dict(color=theme.ACCENT, width=2.5),
        name="Concentración",
        hovertemplate="%{x:.0%} de artistas → %{y:.0%} de créditos<extra></extra>",
    ))
    fig.update_layout(
        xaxis_title="% acumulado de artistas",
        yaxis_title="% acumulado de créditos",
        showlegend=False,
        xaxis=dict(tickformat=".0%"),
        yaxis=dict(tickformat=".0%"),
    )
    fig.add_annotation(
        text=f"Gini {concentration['gini']:.2f} · top 10% = {fmt_pct(100 * concentration['top10'])}",
        xref="paper", yref="paper", x=0.02, y=0.97,
        showarrow=False, font=dict(color=theme.MUTED, size=11),
    )
    return theme.apply_plotly_style(fig, height=400)


def duration_hist_figure(summary: dict[str, Any]) -> go.Figure:
    fig = go.Figure(go.Histogram(
        x=summary["values"],
        nbinsx=36,
        marker_color=theme.ACCENT,
        opacity=0.88,
        hovertemplate="%{x:.1f} min: %{y} tracks<extra></extra>",
    ))
    if summary.get("median") is not None:
        fig.add_vline(
            x=summary["median"],
            line_width=1.5,
            line_dash="dot",
            line_color=theme.YELLOW,
            annotation_text=f"mediana {summary['median']:.2f} min",
            annotation_position="top right",
            annotation_font_color=theme.YELLOW,
        )
    fig.update_layout(
        xaxis_title="Duración en minutos (recortada a 15)",
        yaxis_title="Tracks",
        bargap=0.04,
    )
    return theme.apply_plotly_style(fig, height=380)


def duration_by_term_figure(rows: list[dict[str, Any]]) -> go.Figure:
    rows = rows[::-1]
    terms = [row["term"] for row in rows]
    medians = [row["median"] for row in rows]
    upper = [max(0.05, row["q3"] - row["median"]) for row in rows]
    lower = [max(0.05, row["median"] - row["q1"]) for row in rows]
    colors = [theme.term_color(term) for term in terms]
    fig = go.Figure(go.Bar(
        x=medians,
        y=terms,
        orientation="h",
        marker_color=colors,
        error_x=dict(
            type="data",
            symmetric=False,
            array=upper,
            arrayminus=lower,
            color=theme.TEXT_MUTED,
            thickness=1,
            width=4,
        ),
        text=[f"{row['median']:.1f} min · n={fmt_int(row['n'])}" for row in rows],
        textposition="outside",
        cliponaxis=False,
        hovertemplate="%{y}: mediana %{x:.2f} min<extra></extra>",
    ))
    fig.update_layout(
        xaxis_title="Duración mediana (min); barra = rango intercuartílico",
        yaxis_title=None,
        xaxis_range=[0, max(medians, default=1) * 1.5],
        bargap=0.3,
    )
    return theme.apply_plotly_style(fig, height=400)


def collaboration_figure(rows: list[tuple[str, int]]) -> go.Figure:
    labels = [label for label, _ in rows]
    counts = [count for _, count in rows]
    colors = [theme.ACCENT, theme.CYAN, theme.YELLOW, theme.GREEN, theme.PINK]
    fig = go.Figure(go.Bar(
        x=labels,
        y=counts,
        marker_color=colors[:len(labels)],
        text=[fmt_int(count) for count in counts],
        textposition="outside",
        cliponaxis=False,
        hovertemplate="%{x} artistas: %{y:,} tracks<extra></extra>",
    ))
    fig.update_layout(
        xaxis_title="Número de artistas acreditados",
        yaxis_title="Tracks",
        yaxis_range=[0, max(counts, default=1) * 1.18],
        bargap=0.3,
    )
    return theme.apply_plotly_style(fig, height=340)


def format_figure(rows: list[dict[str, Any]]) -> go.Figure:
    rows = rows[::-1]
    labels = [row["label"] for row in rows]
    counts = [row["count"] for row in rows]
    shares = [row["share"] for row in rows]
    fig = go.Figure(go.Bar(
        x=counts,
        y=labels,
        orientation="h",
        marker_color=theme.ACCENT,
        text=[f"{fmt_int(count)} · {fmt_pct(share)}" for count, share in zip(counts, shares)],
        textposition="outside",
        cliponaxis=False,
        hovertemplate="%{y}: %{x:,} títulos<extra></extra>",
    ))
    fig.update_layout(
        xaxis_title="Títulos que contienen el término",
        yaxis_title=None,
        xaxis_range=[0, max(counts, default=1) * 1.35],
        bargap=0.3,
    )
    return theme.apply_plotly_style(fig, height=360)


def words_figure(rows: list[tuple[str, int]]) -> go.Figure:
    rows = rows[::-1]
    words = [word for word, _ in rows]
    counts = [count for _, count in rows]
    fig = go.Figure(go.Bar(
        x=counts,
        y=words,
        orientation="h",
        marker_color=theme.ACCENT,
        text=[fmt_int(count) for count in counts],
        textposition="outside",
        cliponaxis=False,
        hovertemplate="%{y}: %{x:,}<extra></extra>",
    ))
    fig.update_layout(
        xaxis_title="Apariciones en títulos",
        yaxis_title=None,
        xaxis_range=[0, max(counts, default=1) * 1.25],
        bargap=0.28,
    )
    return theme.apply_plotly_style(fig, height=400)


def capture_figure(rows: list[tuple[str, int]]) -> go.Figure:
    dates = [row[0] for row in rows]
    counts = [row[1] for row in rows]
    rolling = []
    window = 7
    for index in range(len(counts)):
        start = max(0, index - window + 1)
        values = counts[start:index + 1]
        rolling.append(sum(values) / len(values))
    fig = go.Figure()
    fig.add_trace(go.Bar(
        x=dates,
        y=counts,
        name="Nuevos por día",
        marker_color=theme.rgba(theme.ACCENT, 0.55),
        hovertemplate="%{x}: %{y} tracks<extra></extra>",
    ))
    fig.add_trace(go.Scatter(
        x=dates,
        y=rolling,
        name="Media 7 días",
        mode="lines",
        line=dict(color=theme.CYAN, width=2),
        hovertemplate="%{x}: media %{y:.1f}<extra></extra>",
    ))
    fig.update_layout(
        xaxis_title=None,
        yaxis_title="Tracks nuevos",
        hovermode="x unified",
        showlegend=True,
        bargap=0.15,
        xaxis=dict(type="date"),
    )
    return theme.apply_plotly_style(fig, height=320, showlegend=True)


def status_figure(rows: list[tuple[str, int]]) -> go.Figure:
    labels = [theme.STATUS_LABELS.get(status, status) for status, _ in rows]
    counts = [count for _, count in rows]
    colors = [theme.STATUS_COLORS.get(status, theme.MUTED) for status, _ in rows]
    fig = go.Figure(go.Bar(
        x=labels,
        y=counts,
        marker_color=colors,
        text=[fmt_int(count) for count in counts],
        textposition="outside",
        cliponaxis=False,
        hovertemplate="%{x}: %{y} corridas<extra></extra>",
    ))
    fig.update_layout(
        xaxis_title=None,
        yaxis_title="Corridas",
        yaxis_range=[0, max(counts, default=1) * 1.2],
        bargap=0.35,
    )
    return theme.apply_plotly_style(fig, height=280)


def collaboration_arc_figure(graph: dict[str, Any]) -> go.Figure:
    """Arc diagram: artists on a baseline, arcs for shared tracks."""
    fig = go.Figure()
    max_weight = max((edge["weight"] for edge in graph["edges"]), default=1)
    max_height = 0.0

    fig.add_trace(go.Scatter(
        x=[0, 1],
        y=[0, 0],
        mode="lines",
        line=dict(color=theme.BORDER, width=1.5),
        hoverinfo="skip",
        showlegend=False,
    ))

    for edge in graph["edges"]:
        x1, x2 = edge["x1"], edge["x2"]
        if x1 > x2:
            x1, x2 = x2, x1
        span = x2 - x1
        height = 0.06 + 0.24 * (edge["weight"] / max_weight) + 0.30 * span
        max_height = max(max_height, height)
        mid = (x1 + x2) / 2
        half = span / 2
        points = 40
        xs = []
        ys = []
        for index in range(points + 1):
            angle = math.pi * index / points
            xs.append(mid - half * math.cos(angle))
            ys.append(height * math.sin(angle))
        width = 1.1 + 2.8 * (edge["weight"] / max_weight)
        alpha = 0.38 + 0.42 * (edge["weight"] / max_weight)
        fig.add_trace(go.Scatter(
            x=xs,
            y=ys,
            mode="lines",
            line=dict(color=f"rgba(255,255,255,{alpha:.2f})", width=width),
            text=[f"{edge['source']} + {edge['target']}: {edge['weight']} tracks"] + [None] * points,
            hoverinfo="text",
            showlegend=False,
        ))

    max_degree = max((node["degree"] for node in graph["nodes"]), default=1)
    sizes = [13 + 24 * math.sqrt(node["degree"] / max_degree) for node in graph["nodes"]]
    fig.add_trace(go.Scatter(
        x=[node["x"] for node in graph["nodes"]],
        y=[0] * len(graph["nodes"]),
        mode="markers",
        marker=dict(
            size=sizes,
            color=[node["color"] for node in graph["nodes"]],
            line=dict(color="rgba(255,255,255,0.92)", width=1.3),
        ),
        customdata=[[node["name"], node["degree"]] for node in graph["nodes"]],
        hovertemplate="<b>%{customdata[0]}</b><br>%{customdata[1]} co-credits<extra></extra>",
        showlegend=False,
    ))

    for index, node in enumerate(graph["nodes"]):
        label = node["name"]
        if len(label) > 26:
            label = label[:24] + "…"
        row = index % 2
        fig.add_annotation(
            x=node["x"],
            y=-0.07 - row * 0.11,
            text=label,
            showarrow=False,
            xanchor="center",
            yanchor="top",
            font=dict(color=theme.TEXT, size=9.5),
            bgcolor="rgba(11,7,16,0.55)",
            borderpad=1,
        )

    fig.update_layout(
        xaxis=dict(visible=False, range=[-0.04, 1.04]),
        yaxis=dict(visible=False, range=[-0.27, max_height + 0.10]),
        hovermode="closest",
        margin=dict(l=20, r=20, t=20, b=10),
    )
    return theme.apply_plotly_style(fig, height=560)


def word_network_figure(graph: dict[str, Any]) -> go.Figure:
    edges = graph["edges"]
    nodes = graph["nodes"]
    fig = go.Figure()

    # White edges, grouped by weight so the strongest bridges are visibly
    # thicker. A single translucent accent line disappears on the dark theme.
    for low, high, width, alpha in [
        (1, 2, 1.3, 0.55),
        (3, 4, 1.9, 0.70),
        (5, 9, 2.5, 0.85),
        (10, 10 ** 9, 3.3, 1.00),
    ]:
        subset = [edge for edge in edges if low <= edge["weight"] <= high]
        if not subset:
            continue
        edge_x: list[float | None] = []
        edge_y: list[float | None] = []
        edge_text: list[str | None] = []
        for edge in subset:
            edge_x += [edge["x"], edge["x2"], None]
            edge_y += [edge["y"], edge["y2"], None]
            edge_text += [
                f"{edge['source']} + {edge['target']}: {edge['weight']} tracks",
                None,
                None,
            ]
        fig.add_trace(go.Scatter(
            x=edge_x,
            y=edge_y,
            mode="lines",
            line=dict(color=f"rgba(255,255,255,{alpha})", width=width),
            text=edge_text,
            hoverinfo="text",
            showlegend=False,
        ))

    max_degree = max((node["degree"] for node in nodes), default=1)
    sizes = [15 + 34 * math.sqrt(node["degree"] / max_degree) for node in nodes]
    fig.add_trace(go.Scatter(
        x=[node["x"] for node in nodes],
        y=[node["y"] for node in nodes],
        mode="markers",
        marker=dict(
            size=sizes,
            color=[node["color"] for node in nodes],
            line=dict(color="rgba(255,255,255,0.9)", width=1.4),
            opacity=0.97,
        ),
        customdata=[[node["name"], node["degree"]] for node in nodes],
        hovertemplate="<b>%{customdata[0]}</b><br>%{customdata[1]} co-ocurrencias<extra></extra>",
        showlegend=False,
    ))

    # Labels are annotations, not marker text, so they can be offset outward
    # from each node and do not collide as easily as a single text trace.
    for node in nodes:
        dx = node["x"] - 0.5
        dy = node["y"] - 0.5
        if abs(dx) > abs(dy):
            xshift = 13 if dx >= 0 else -13
            yshift = 0
            xanchor = "left" if dx >= 0 else "right"
            yanchor = "middle"
        else:
            xshift = 0
            yshift = 13 if dy >= 0 else -13
            xanchor = "center"
            yanchor = "bottom" if dy >= 0 else "top"
        fig.add_annotation(
            x=node["x"],
            y=node["y"],
            text=node["name"],
            showarrow=False,
            xshift=xshift,
            yshift=yshift,
            xanchor=xanchor,
            yanchor=yanchor,
            font=dict(color=theme.TEXT, size=9.5),
            bgcolor="rgba(11,7,16,0.55)",
            borderpad=1,
        )

    fig.update_layout(
        xaxis=dict(visible=False, range=[-0.04, 1.04]),
        yaxis=dict(visible=False, range=[-0.06, 1.06]),
        hovermode="closest",
        margin=dict(l=18, r=18, t=24, b=18),
    )
    return theme.apply_plotly_style(fig, height=680)
