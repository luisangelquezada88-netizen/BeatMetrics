"""Data access and pure analytics helpers for the BeatMetrics dashboard.

The dashboard deliberately avoids pandas: the local Windows Application Control
policy blocks the compiled NumPy/pandas DLLs, and Streamlit's dataframe command
imports NumPy lazily. Keeping this layer in the standard library lets the app be
verified locally while remaining fully compatible with Streamlit Cloud.
"""

from __future__ import annotations

import math
import os
import random
import re
import statistics
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta, timezone
from itertools import combinations
from typing import Any, Iterable

import networkx as nx
import streamlit as st
from bson import ObjectId
from pymongo import MongoClient

from src.config import get_project_config
from src.dashboard.theme import CATEGORICAL, MUTED, TERM_COLORS

STOPWORDS = {
    "the", "a", "an", "and", "or", "of", "to", "in", "on", "for", "with", "by",
    "from", "at", "de", "la", "el", "y", "o", "del", "los", "las", "un", "una",
    "en", "mix", "remix", "remixes", "remixed", "edit", "version", "original",
    "radio", "club", "feat", "ft", "live", "official", "vol", "volume", "best",
    "presents", "present", "series", "compilation", "edition", "deluxe",
    "remaster", "remastered", "bonus", "track", "album", "ep", "single", "part",
    "pt", "extended", "instrumental", "bootleg", "vip", "mixed", "only", "full",
    "top", "uponly", "vocal", "focus", "talking", "cut", "episode", "music",
    "all", "this", "that", "with", "from", "your", "you", "can", "will", "are",
}

FORMAT_PATTERNS = {
    "Remix": r"\bremix(es|ed)?\b",
    "Extended": r"\bextended\b",
    "Original": r"\boriginal\b",
    "Radio edit": r"\bradio (edit|version|mix)\b",
    "Feat.": r"\b(feat|ft)\.?\b",
    "Live": r"\blive\b",
    "Instrumental": r"\binstrumental\b",
    "Bootleg": r"\bbootleg\b",
}

# Words the user explicitly asked to keep out of the word graph. Search terms,
# formats, artist names and pure numbers are filtered dynamically as well.
WORD_GRAPH_EXCLUDED = {
    # Requested genre/format noise.
    "trance", "vol", "essential", "essentials", "house", "mix", "mixes", "techno",
    "reguetón", "regueton", "reggaeton", "reggaetón", "guaracha", "guarachas",
    "asot", "remix", "remixes", "extended", "original", "radio",
    "edit", "version", "feat", "ft", "live", "official",
    "mastered", "remastered", "hits", "anthems", "soundtrack", "sampler",
    "anniversary", "weekender", "wve", "rework", "selected",
    # Generic lyric/function words that dominated the first word graph.
    "come", "has", "here", "let", "around", "want", "wanna", "hold", "stay",
    "give", "better", "when", "where", "welcome", "always", "close", "tonight",
    "leave", "look", "lose", "find", "every", "closer", "moving", "yourself",
    "ready", "ground", "floor", "have", "stop", "alone", "turn", "take", "make",
    "know", "feel", "down", "back", "out", "one", "life", "love", "night",
    "time", "into", "over", "under", "again", "still", "just", "like", "need",
    "never", "what", "with", "from", "exclusive", "highlights", "superordinate",
    "incl", "defected", "parigo",
}


# --------------------------------------------------------------------------- #
# Loading
# --------------------------------------------------------------------------- #

def _as_int(value: Any) -> int | None:
    try:
        if value is None:
            return None
        return int(value)
    except (TypeError, ValueError):
        return None


def _as_float(value: Any) -> float | None:
    try:
        if value is None:
            return None
        number = float(value)
        return number if math.isfinite(number) else None
    except (TypeError, ValueError):
        return None


def _captured_at(source_curated_id: Any) -> datetime | None:
    """Approximate first-insert time from the curated document ObjectId.

    ReplaceOne keeps the original _id when a track is updated, so this is the
    first time the track landed in the lake, not the last time it was seen.
    """
    try:
        return ObjectId(str(source_curated_id)).generation_time.astimezone(timezone.utc)
    except Exception:
        return None


def _secret(name: str) -> str | None:
    try:
        value = st.secrets.get(name)
    except Exception:
        return None
    return str(value) if value else None


@st.cache_resource(show_spinner=False)
def get_dashboard_db():
    """MongoDB handle for the dashboard with explicit, short timeouts.

    Environment variables are the normal path (local .env / Streamlit Cloud).
    st.secrets is a fallback for deployments where the secret is only present
    in the TOML secret store. We never fall back to localhost on the Cloud: that
    would leave the UI waiting for an unreachable server.
    """
    config = get_project_config()
    uri = (
        os.getenv("MONGO_URI")
        or os.getenv("MONGODB_URI")
        or _secret("MONGO_URI")
        or _secret("MONGODB_URI")
    )
    if not uri:
        raise RuntimeError(
            "Falta MONGO_URI. Configúralo en .env o en los Secrets de Streamlit."
        )
    db_name = (
        os.getenv("MONGO_DB_NAME")
        or os.getenv("MONGODB_DB")
        or _secret("MONGO_DB_NAME")
        or _secret("MONGODB_DB")
        or config["mongo_db_name"]
    )
    client = MongoClient(
        uri,
        serverSelectionTimeoutMS=6000,
        connectTimeoutMS=6000,
        socketTimeoutMS=20000,
        maxPoolSize=5,
    )
    return client[db_name]


@st.cache_data(ttl=3600, show_spinner="Cargando catálogo…", persist="disk")
def load_tracks() -> list[dict[str, Any]]:
    projection = {
        "_id": 0,
        "spotify_track_id": 1,
        "track_name": 1,
        "album_name": 1,
        "artist_ids": 1,
        "artist_names": 1,
        "artist_count": 1,
        "duration_min": 1,
        "explicit": 1,
        "release_date": 1,
        "release_year": 1,
        "search_term": 1,
        "spotify_url": 1,
        "source_curated_id": 1,
        "popularity": 1,
        "preview_url": 1,
    }
    docs = list(
        get_dashboard_db()["analysis_tracks"].find(
            {}, projection, batch_size=5000, max_time_ms=60000
        )
    )
    tracks: list[dict[str, Any]] = []
    for doc in docs:
        names = [str(name) for name in (doc.get("artist_names") or []) if name]
        ids = [str(artist_id) for artist_id in (doc.get("artist_ids") or []) if artist_id]
        release_date = str(doc.get("release_date") or "")
        year = _as_int(doc.get("release_year"))
        duration = _as_float(doc.get("duration_min"))
        term = str(doc.get("search_term") or "sin término")
        captured = _captured_at(doc.get("source_curated_id"))
        tracks.append({
            "track_id": doc.get("spotify_track_id"),
            "track_name": str(doc.get("track_name") or "Sin título"),
            "album_name": str(doc.get("album_name") or "Sin álbum"),
            "artist_ids": ids,
            "artist_names": names,
            "artist_count": _as_int(doc.get("artist_count")) or len(names),
            "duration_min": duration,
            "explicit": bool(doc.get("explicit")),
            "release_date": release_date,
            "release_year": year,
            "search_term": term,
            "spotify_url": doc.get("spotify_url"),
            "source_curated_id": str(doc.get("source_curated_id") or ""),
            "popularity": doc.get("popularity"),
            "preview_url": doc.get("preview_url"),
            "captured_at": captured,
            "captured_date": captured.date().isoformat() if captured else None,
            "date_precision": (
                "day" if len(release_date) >= 10 else
                "year" if len(release_date) == 4 else "none"
            ),
            "is_collab": (_as_int(doc.get("artist_count")) or len(names)) > 1,
        })
    return tracks


@st.cache_data(ttl=3600, show_spinner=False)
def load_runs() -> list[dict[str, Any]]:
    docs = get_dashboard_db()["ingestion_runs"].find(
        {},
        {
            "_id": 0,
            "run_started_at": 1,
            "run_finished_at": 1,
            "mode": 1,
            "status": 1,
            "stop_reason": 1,
            "total_requests": 1,
            "total_tracks_transformed": 1,
            "total_inserted_new": 1,
            "total_matched_existing": 1,
            "http_429_count": 1,
            "popularity_stats": 1,
        },
        max_time_ms=15000,
    ).sort("run_started_at", -1).limit(200)
    return list(docs)


@st.cache_data(ttl=600, show_spinner=False)
def collection_counts() -> dict[str, int | bool]:
    db = get_dashboard_db()
    names = set(db.list_collection_names())
    return {
        "curated": db["curated_tracks"].estimated_document_count(),
        "analysis": db["analysis_tracks"].estimated_document_count(),
        "runs": db["ingestion_runs"].estimated_document_count(),
        "raw_exists": "raw_search_results" in names,
    }


# --------------------------------------------------------------------------- #
# Filtering
# --------------------------------------------------------------------------- #

def filter_options(tracks: Iterable[dict[str, Any]]) -> dict[str, Any]:
    tracks = list(tracks)
    years = sorted({t["release_year"] for t in tracks if t["release_year"] is not None})
    terms = sorted({t["search_term"] for t in tracks})
    return {
        "years": years,
        "year_min": years[0] if years else None,
        "year_max": years[-1] if years else None,
        "terms": terms,
    }


def apply_filters(tracks: Iterable[dict[str, Any]], filters: dict[str, Any]) -> list[dict[str, Any]]:
    tracks = list(tracks)
    year_min = filters.get("year_min")
    year_max = filters.get("year_max")
    all_years = filters.get("all_years", True)
    selected_terms = set(filters.get("terms") or [])
    artist_query = (filters.get("artist") or "").strip().lower()
    collab = filters.get("collab", "all")
    explicit_only = bool(filters.get("explicit_only"))

    out: list[dict[str, Any]] = []
    for track in tracks:
        year = track.get("release_year")
        if year is None:
            if not all_years:
                continue
        elif year_min is not None and year_max is not None and not (year_min <= year <= year_max):
            continue
        if selected_terms and track.get("search_term") not in selected_terms:
            continue
        if not selected_terms and filters.get("terms") is not None:
            # An empty multiselect means "sin resultados", not "todos".
            continue
        if artist_query:
            names = " ".join(track.get("artist_names") or []).lower()
            if artist_query not in names:
                continue
        if collab == "solo" and track.get("artist_count", 0) > 1:
            continue
        if collab == "collab" and track.get("artist_count", 0) <= 1:
            continue
        if explicit_only and not track.get("explicit"):
            continue
        out.append(track)
    return out


# --------------------------------------------------------------------------- #
# Aggregations
# --------------------------------------------------------------------------- #

def kpis(tracks: list[dict[str, Any]], all_tracks: list[dict[str, Any]]) -> dict[str, Any]:
    durations = [t["duration_min"] for t in tracks if t.get("duration_min") is not None]
    artist_ids = {artist_id for t in tracks for artist_id in (t.get("artist_ids") or [])}
    if not artist_ids:
        artist_ids = {name for t in tracks for name in (t.get("artist_names") or [])}
    collab = sum(1 for t in tracks if t.get("artist_count", 0) > 1)
    daily = capture_daily(all_tracks)
    spark = [count for _, count in daily[-14:]] if daily else []
    return {
        "tracks": len(tracks),
        "artists": len(artist_ids),
        "collab": collab,
        "collab_pct": (100 * collab / len(tracks)) if tracks else 0.0,
        "median_duration": statistics.median(durations) if durations else None,
        "spark": spark,
    }


def year_counts(tracks: Iterable[dict[str, Any]]) -> tuple[list[tuple[int, int]], int]:
    counter = Counter(t["release_year"] for t in tracks if t.get("release_year") is not None)
    missing = sum(1 for t in tracks if t.get("release_year") is None)
    return sorted(counter.items()), missing


def term_counts(tracks: Iterable[dict[str, Any]]) -> list[tuple[str, int]]:
    counter = Counter(t.get("search_term") or "sin término" for t in tracks)
    return counter.most_common()


def term_year_links(
    tracks: Iterable[dict[str, Any]], top_terms: int = 12
) -> tuple[list[str], list[int], list[dict[str, Any]]]:
    tracks = list(tracks)
    terms = [term for term, _ in term_counts(tracks)[:top_terms]]
    years = sorted({t["release_year"] for t in tracks if t.get("release_year") is not None})
    counts = Counter(
        (t.get("search_term"), t.get("release_year"))
        for t in tracks
        if t.get("search_term") in terms and t.get("release_year") is not None
    )
    links = [
        {"term": term, "year": year, "value": value}
        for (term, year), value in counts.items()
    ]
    links.sort(key=lambda item: item["value"], reverse=True)
    return terms, years, links


def artist_counts(tracks: Iterable[dict[str, Any]]) -> list[tuple[str, int]]:
    counter = Counter()
    for track in tracks:
        for name in set(track.get("artist_names") or []):
            if name:
                counter[name] += 1
    return counter.most_common()


def artist_concentration(tracks: Iterable[dict[str, Any]]) -> dict[str, Any]:
    counts = sorted(count for _, count in artist_counts(tracks))
    total = sum(counts)
    if not counts or total == 0:
        return {"points": [(0.0, 0.0)], "gini": 0.0, "top1": 0.0, "top10": 0.0}
    n = len(counts)
    cumulative = 0
    points = [(0.0, 0.0)]
    for index, count in enumerate(counts, start=1):
        cumulative += count
        points.append((index / n, cumulative / total))
    gini = 1 - 2 * sum(
        (points[i][1] + points[i + 1][1]) / 2 * (points[i + 1][0] - points[i][0])
        for i in range(len(points) - 1)
    )
    top1 = counts[-1] / total
    top10 = sum(counts[-max(1, n // 10):]) / total
    return {"points": points, "gini": gini, "top1": top1, "top10": top10}


def collaboration_pairs(
    tracks: Iterable[dict[str, Any]], min_tracks: int = 2
) -> list[tuple[str, str, int]]:
    """Artist pairs that share a track, counted by distinct track."""
    counter = Counter()
    for track in tracks:
        names = sorted({name for name in (track.get("artist_names") or []) if name})
        for a, b in combinations(names, 2):
            counter[(a, b)] += 1
    return [
        (a, b, weight)
        for (a, b), weight in counter.items()
        if weight >= min_tracks
    ]


def build_collaboration_arcs(
    tracks: Iterable[dict[str, Any]],
    top_artists: int = 20,
    min_tracks: int = 2,
) -> dict[str, Any] | None:
    tracks = list(tracks)
    pairs = collaboration_pairs(tracks, min_tracks=min_tracks)
    graph = nx.Graph()
    for a, b, weight in pairs:
        graph.add_edge(a, b, weight=weight)
    if graph.number_of_edges() == 0:
        return None

    weighted_degree = {
        node: sum(data["weight"] for _, _, data in graph.edges(node, data=True))
        for node in graph.nodes
    }
    selected = sorted(weighted_degree, key=weighted_degree.get, reverse=True)[:top_artists]
    subgraph = graph.subgraph(selected).copy()
    subgraph.remove_nodes_from([node for node in subgraph.nodes if subgraph.degree(node) == 0])
    if subgraph.number_of_edges() == 0:
        return None

    try:
        communities = list(nx.algorithms.community.greedy_modularity_communities(
            subgraph, weight="weight"
        ))
    except Exception:
        communities = [set(subgraph.nodes)]
    community_of = {
        node: index for index, community in enumerate(communities) for node in community
    }
    order = sorted(
        subgraph.nodes,
        key=lambda node: (community_of.get(node, 999), -weighted_degree[node], node),
    )
    count = len(order)
    positions = {
        node: (index / (count - 1) if count > 1 else 0.5)
        for index, node in enumerate(order)
    }
    nodes = [
        {
            "name": node,
            "x": positions[node],
            "degree": weighted_degree[node],
            "color": CATEGORICAL[community_of.get(node, 0) % len(CATEGORICAL)],
        }
        for node in order
    ]
    edges = []
    for a, b, data in subgraph.edges(data=True):
        edges.append({
            "source": a,
            "target": b,
            "weight": data["weight"],
            "x1": positions[a],
            "x2": positions[b],
        })
    edges.sort(key=lambda edge: edge["weight"], reverse=True)
    return {
        "nodes": nodes,
        "edges": edges,
        "n_nodes": len(nodes),
        "n_edges": len(edges),
        "n_communities": len(communities),
        "pairs_total": len(pairs),
    }


def word_pairs(
    tracks: Iterable[dict[str, Any]], min_tracks: int = 2
) -> list[tuple[str, str, int]]:
    """Co-occurring words in a track's title and album, counted by track.

    Excludes search terms, format words, artist-name tokens, pure numbers and
    the explicit list requested for the dashboard. Pair weight is the number of
    distinct tracks where the two words appear together.
    """
    tracks = list(tracks)
    search_tokens = {
        token
        for track in tracks
        for token in tokenize_text(track.get("search_term") or "")
    }
    artist_tokens = {
        token
        for track in tracks
        for name in (track.get("artist_names") or [])
        for token in tokenize_text(name)
    }
    excluded = WORD_GRAPH_EXCLUDED | search_tokens | artist_tokens
    counter = Counter()
    for track in tracks:
        tokens = [
            token
            for field in ("track_name", "album_name")
            for token in tokenize_text(track.get(field) or "")
            if token not in excluded and not token.isdigit()
        ]
        unique = sorted(set(tokens))
        for a, b in combinations(unique, 2):
            counter[(a, b)] += 1
    return [
        (a, b, weight)
        for (a, b), weight in counter.items()
        if weight >= min_tracks
    ]


def _force_layout(graph: nx.Graph, iterations: int = 180) -> dict[str, tuple[float, float]]:
    """Deterministic Fruchterman–Reingold layout without NumPy.

    The graphs shown here have at most ~80 nodes, so the O(n²) repulsion is
    cheap. The layout is deliberately spread out: overlapping nodes hide the
    edges and labels that make the network readable.
    """
    nodes = list(graph.nodes)
    count = len(nodes)
    if count == 1:
        return {nodes[0]: (0.5, 0.5)}

    randomizer = random.Random(42)
    positions = {
        node: [randomizer.uniform(-0.85, 0.85), randomizer.uniform(-0.85, 0.85)]
        for node in nodes
    }
    area = 5.5
    k = math.sqrt(area / count)
    for step in range(iterations):
        displacement = {node: [0.0, 0.0] for node in nodes}
        for i, left in enumerate(nodes):
            lx, ly = positions[left]
            for right in nodes[i + 1:]:
                rx, ry = positions[right]
                dx, dy = lx - rx, ly - ry
                distance = math.hypot(dx, dy) or 0.001
                force = (k * k) / distance * 1.25
                ux, uy = dx / distance, dy / distance
                displacement[left][0] += ux * force
                displacement[left][1] += uy * force
                displacement[right][0] -= ux * force
                displacement[right][1] -= uy * force

        for a, b, data in graph.edges(data=True):
            ax, ay = positions[a]
            bx, by = positions[b]
            dx, dy = ax - bx, ay - by
            distance = math.hypot(dx, dy) or 0.001
            weight = 0.55 + 0.45 * math.log1p(float(data.get("weight", 1)))
            force = (distance * distance) / k * weight
            ux, uy = dx / distance, dy / distance
            displacement[a][0] -= ux * force
            displacement[a][1] -= uy * force
            displacement[b][0] += ux * force
            displacement[b][1] += uy * force

        temperature = 0.38 * (1 - step / iterations) + 0.005
        for node in nodes:
            dx, dy = displacement[node]
            length = math.hypot(dx, dy) or 0.001
            move = min(length, temperature)
            positions[node][0] += dx / length * move
            positions[node][1] += dy / length * move

    return {node: (value[0], value[1]) for node, value in positions.items()}


def _separate_positions(
    positions: dict[str, tuple[float, float]], min_distance: float = 0.105
) -> dict[str, tuple[float, float]]:
    """Push overlapping nodes apart in normalized [0, 1] coordinates."""
    nodes = list(positions)
    values = {node: [positions[node][0], positions[node][1]] for node in nodes}
    for _ in range(80):
        moved = False
        for i, left in enumerate(nodes):
            for right in nodes[i + 1:]:
                lx, ly = values[left]
                rx, ry = values[right]
                dx, dy = lx - rx, ly - ry
                distance = math.hypot(dx, dy) or 0.001
                if distance >= min_distance:
                    continue
                push = (min_distance - distance) / 2 + 0.001
                ux, uy = dx / distance, dy / distance
                values[left][0] += ux * push
                values[left][1] += uy * push
                values[right][0] -= ux * push
                values[right][1] -= uy * push
                moved = True
        for node in nodes:
            values[node][0] = max(0.015, min(0.985, values[node][0]))
            values[node][1] = max(0.015, min(0.985, values[node][1]))
        if not moved:
            break
    return {node: (value[0], value[1]) for node, value in values.items()}


def build_word_graph(
    pairs: list[tuple[str, str, int]],
    top_nodes: int = 40,
    seed_edges: int = 8,
) -> dict[str, Any] | None:
    graph = nx.Graph()
    for a, b, weight in pairs:
        graph.add_edge(a, b, weight=weight)
    if graph.number_of_edges() == 0:
        return None

    weighted_degree = {
        node: sum(data["weight"] for _, _, data in graph.edges(node, data=True))
        for node in graph.nodes
    }
    edge_weights = {
        tuple(sorted((a, b))): data["weight"]
        for a, b, data in graph.edges(data=True)
    }
    neighbors: dict[str, list[tuple[str, int]]] = defaultdict(list)
    for (a, b), weight in edge_weights.items():
        neighbors[a].append((b, weight))
        neighbors[b].append((a, weight))

    # Start from the strongest bridges, then expand to their strongest
    # neighbours. This produces a connected, reference-style network instead of
    # a set of isolated top-degree words.
    selected: list[str] = []
    seen: set[str] = set()
    for (a, b), _ in sorted(edge_weights.items(), key=lambda item: item[1], reverse=True)[:seed_edges]:
        for node in (a, b):
            if node not in seen:
                seen.add(node)
                selected.append(node)

    for seed in list(selected):
        for neighbor, _ in sorted(neighbors[seed], key=lambda item: item[1], reverse=True):
            if len(selected) >= top_nodes:
                break
            if neighbor not in seen:
                seen.add(neighbor)
                selected.append(neighbor)

    for node, _ in sorted(weighted_degree.items(), key=lambda item: item[1], reverse=True):
        if len(selected) >= top_nodes:
            break
        if node not in seen:
            seen.add(node)
            selected.append(node)

    selected_set = set(selected)
    subgraph = nx.Graph()
    for (a, b), weight in edge_weights.items():
        if a in selected_set and b in selected_set:
            subgraph.add_edge(a, b, weight=weight)
    subgraph.remove_nodes_from([node for node in subgraph.nodes if subgraph.degree(node) == 0])
    if subgraph.number_of_edges() == 0:
        return None

    while nx.number_connected_components(subgraph) > 1:
        components = list(nx.connected_components(subgraph))
        component_of = {
            node: index for index, component in enumerate(components) for node in component
        }
        bridges = [
            (weight, a, b)
            for (a, b), weight in edge_weights.items()
            if a in selected_set and b in selected_set
            and component_of.get(a) is not None
            and component_of.get(b) is not None
            and component_of[a] != component_of[b]
        ]
        if not bridges:
            break
        weight, a, b = max(bridges)
        subgraph.add_edge(a, b, weight=weight)

    try:
        communities = list(nx.algorithms.community.greedy_modularity_communities(
            subgraph, weight="weight"
        ))
    except Exception:
        communities = [set(subgraph.nodes)]
    community_map = {}
    for index, community in enumerate(communities):
        for node in community:
            community_map[node] = CATEGORICAL[index % len(CATEGORICAL)]

    # A small deterministic force layout in pure Python. NetworkX's
    # spring_layout imports NumPy, which is blocked by the local Windows policy.
    positions = _force_layout(subgraph, iterations=180)
    xs = [positions[node][0] for node in subgraph.nodes]
    ys = [positions[node][1] for node in subgraph.nodes]
    x_min, x_max = min(xs), max(xs)
    y_min, y_max = min(ys), max(ys)
    x_range = x_max - x_min or 1.0
    y_range = y_max - y_min or 1.0
    positions = {
        node: (0.04 + 0.92 * (x - x_min) / x_range,
               0.04 + 0.92 * (y - y_min) / y_range)
        for node, (x, y) in positions.items()
    }
    positions = _separate_positions(positions, min_distance=0.105)

    nodes = [
        {
            "name": node,
            "degree": weighted_degree[node],
            "color": community_map.get(node, MUTED),
            "x": positions[node][0],
            "y": positions[node][1],
        }
        for node in subgraph.nodes
    ]
    edges = [
        {
            "source": a,
            "target": b,
            "weight": data["weight"],
            "x": positions[a][0],
            "y": positions[a][1],
            "x2": positions[b][0],
            "y2": positions[b][1],
        }
        for a, b, data in subgraph.edges(data=True)
    ]
    nodes.sort(key=lambda item: item["degree"], reverse=True)
    edges.sort(key=lambda item: item["weight"], reverse=True)
    return {
        "nodes": nodes,
        "edges": edges,
        "n_nodes": len(nodes),
        "n_edges": len(edges),
        "n_communities": len(communities),
    }


def duration_summary(tracks: Iterable[dict[str, Any]], cap: float = 15.0) -> dict[str, Any]:
    values = [t["duration_min"] for t in tracks if t.get("duration_min") is not None]
    if not values:
        return {"values": [], "outliers": 0, "median": None, "p90": None}
    values_sorted = sorted(values)
    return {
        "values": [min(value, cap) for value in values],
        "outliers": sum(1 for value in values if value > cap),
        "median": statistics.median(values),
        "p90": percentile(values_sorted, 0.9),
        "cap": cap,
    }


def duration_by_term(tracks: Iterable[dict[str, Any]], top_n: int = 10) -> list[dict[str, Any]]:
    grouped: dict[str, list[float]] = defaultdict(list)
    for track in tracks:
        if track.get("duration_min") is not None:
            grouped[track.get("search_term") or "sin término"].append(track["duration_min"])
    terms = sorted(grouped, key=lambda term: len(grouped[term]), reverse=True)[:top_n]
    rows = []
    for term in terms:
        values = sorted(grouped[term])
        if not values:
            continue
        median = statistics.median(values)
        rows.append({
            "term": term,
            "n": len(values),
            "median": median,
            "q1": percentile(values, 0.25),
            "q3": percentile(values, 0.75),
        })
    return rows


def collaboration_distribution(tracks: Iterable[dict[str, Any]]) -> list[tuple[str, int]]:
    counter = Counter()
    for track in tracks:
        count = track.get("artist_count") or 1
        counter[str(min(count, 5)) if count < 5 else "5+"] += 1
    order = ["1", "2", "3", "4", "5+"]
    return [(label, counter.get(label, 0)) for label in order]


def format_counts(tracks: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    tracks = list(tracks)
    rows = []
    for label, pattern in FORMAT_PATTERNS.items():
        count = sum(
            1 for track in tracks
            if re.search(pattern, track.get("track_name") or "", flags=re.IGNORECASE)
        )
        rows.append({
            "label": label,
            "count": count,
            "share": (100 * count / len(tracks)) if tracks else 0.0,
        })
    return sorted(rows, key=lambda row: row["count"], reverse=True)


def tokenize_text(text: str) -> list[str]:
    value = str(text or "").lower()
    return [
        token for token in re.findall(r"[a-záéíóúñü0-9]+", value)
        if len(token) > 2 and token not in STOPWORDS
    ]


def top_words(tracks: Iterable[dict[str, Any]], limit: int = 18) -> list[tuple[str, int]]:
    tracks = list(tracks)
    search_tokens = {
        token
        for track in tracks
        for token in tokenize_text(track.get("search_term") or "")
    }
    counter = Counter()
    for track in tracks:
        for token in tokenize_text(track.get("track_name") or ""):
            if token not in search_tokens:
                counter[token] += 1
    return counter.most_common(limit)


def capture_daily(tracks: Iterable[dict[str, Any]]) -> list[tuple[str, int]]:
    counter = Counter(t["captured_date"] for t in tracks if t.get("captured_date"))
    if not counter:
        return []
    start = min(date.fromisoformat(day) for day in counter)
    end = max(date.fromisoformat(day) for day in counter)
    rows = []
    current = start
    while current <= end:
        day = current.isoformat()
        rows.append((day, counter.get(day, 0)))
        current += timedelta(days=1)
    return rows


def status_counts(runs: Iterable[dict[str, Any]]) -> list[tuple[str, int]]:
    counter = Counter(run.get("status") or "unknown" for run in runs)
    return counter.most_common()


def quality_summary(
    tracks: list[dict[str, Any]],
    curated_count: int,
    runs: list[dict[str, Any]],
) -> dict[str, Any]:
    duplicate_groups = Counter()
    artist_norm = defaultdict(set)
    for track in tracks:
        primary = (track.get("artist_names") or [""])[0]
        key = (normalize_title(track.get("track_name") or ""), primary.lower().strip())
        duplicate_groups[key] += 1
        for name in track.get("artist_names") or []:
            artist_norm[normalize_title(name)].add(name)
    duplicates = [count for count in duplicate_groups.values() if count > 1]
    collisions = [names for names in artist_norm.values() if len(names) > 1]
    return {
        "analyzed": len(tracks),
        "curated": curated_count,
        "stale": max(0, curated_count - len(tracks)),
        "missing_year": sum(1 for t in tracks if t.get("release_year") is None),
        "year_only": sum(1 for t in tracks if t.get("date_precision") == "year"),
        "duplicate_groups": len(duplicates),
        "duplicate_extra": sum(count - 1 for count in duplicates),
        "duration_outliers": sum(
            1 for t in tracks
            if t.get("duration_min") is not None
            and (t["duration_min"] < 0.5 or t["duration_min"] > 20)
        ),
        "popularity_null": sum(1 for t in tracks if t.get("popularity") is None),
        "preview_null": sum(1 for t in tracks if not t.get("preview_url")),
        "artist_name_collisions": len(collisions),
        "runs": len(runs),
        "last_capture": max(
            (t["captured_at"] for t in tracks if t.get("captured_at")),
            default=None,
        ),
    }


# --------------------------------------------------------------------------- #
# Small utilities
# --------------------------------------------------------------------------- #

def percentile(values: list[float], fraction: float) -> float:
    if not values:
        return 0.0
    if len(values) == 1:
        return values[0]
    position = (len(values) - 1) * fraction
    lower = math.floor(position)
    upper = math.ceil(position)
    if lower == upper:
        return values[lower]
    weight = position - lower
    return values[lower] * (1 - weight) + values[upper] * weight


def normalize_title(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", str(value or "").lower())


def fmt_int(value: Any) -> str:
    if value is None:
        return "—"
    return f"{int(value):,}".replace(",", ".")


def fmt_pct(value: Any, decimals: int = 1) -> str:
    if value is None:
        return "—"
    return f"{value:.{decimals}f}".replace(".", ",") + "%"


def fmt_min(value: Any) -> str:
    if value is None:
        return "—"
    return f"{value:.2f}".replace(".", ",") + " min"


def fmt_date(value: Any) -> str:
    if isinstance(value, datetime):
        return value.strftime("%Y-%m-%d %H:%M UTC")
    if isinstance(value, str):
        return value[:16].replace("T", " ")
    return "—"


def term_color(term: str) -> str:
    return TERM_COLORS.get(term, MUTED)
