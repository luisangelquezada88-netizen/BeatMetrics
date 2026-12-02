"""Pure tests for the dashboard data layer. No MongoDB, no pandas."""

from __future__ import annotations

import unittest

from src.dashboard.data import (
    apply_filters,
    artist_concentration,
    build_collaboration_arcs,
    build_word_graph,
    collaboration_pairs,
    duration_by_term,
    format_counts,
    percentile,
    quality_summary,
    term_year_links,
    tokenize_text,
    top_words,
    word_pairs,
    year_counts,
)


def make_track(
    *,
    track_id: str = "t1",
    track_name: str = "Track",
    album_name: str = "Album",
    artists: list[str] | None = None,
    artist_ids: list[str] | None = None,
    year: int | None = 2023,
    term: str = "techno",
    duration: float | None = 4.0,
    explicit: bool = False,
    release_date: str = "2023-01-01",
    popularity=None,
    preview=None,
) -> dict:
    artists = artists or ["Artist"]
    return {
        "track_id": track_id,
        "track_name": track_name,
        "album_name": album_name,
        "album_id": "a1",
        "artist_names": artists,
        "artist_ids": artist_ids or [f"id-{name}" for name in artists],
        "artist_count": len(artists),
        "duration_min": duration,
        "explicit": explicit,
        "release_date": release_date,
        "release_year": year,
        "search_query": f"{term} year:{year}",
        "search_term": term,
        "search_year": year,
        "spotify_url": f"https://open.spotify.com/track/{track_id}",
        "source_curated_id": "",
        "popularity": popularity,
        "preview_url": preview,
        "captured_at": None,
        "captured_date": None,
        "date_precision": "year" if len(release_date) == 4 else "day",
        "is_collab": len(artists) > 1,
    }


class DataLayerTests(unittest.TestCase):
    def test_tokenize_excludes_format_and_genres_are_handled_by_top_words(self):
        tokens = tokenize_text("Extended Remix of Techno Love")
        self.assertNotIn("extended", tokens)
        self.assertNotIn("remix", tokens)
        self.assertIn("techno", tokens)
        self.assertIn("love", tokens)

    def test_top_words_excludes_search_terms(self):
        tracks = [
            make_track(track_id="1", track_name="Techno Love", term="techno"),
            make_track(track_id="2", track_name="House Love", term="house"),
        ]
        words = dict(top_words(tracks, limit=10))
        self.assertNotIn("techno", words)
        self.assertNotIn("house", words)
        self.assertEqual(words["love"], 2)

    def test_filters_year_term_collab_and_explicit(self):
        tracks = [
            make_track(track_id="1", year=2023, term="techno", artists=["A"]),
            make_track(track_id="2", year=2024, term="house", artists=["A", "B"], explicit=True),
            make_track(track_id="3", year=None, term="techno", artists=["C"]),
        ]
        filters = {
            "year_min": 2023,
            "year_max": 2024,
            "all_years": False,
            "terms": ["techno"],
            "artist": "",
            "collab": "all",
            "explicit_only": False,
        }
        result = apply_filters(tracks, filters)
        self.assertEqual([track["track_id"] for track in result], ["1"])

        filters["terms"] = ["techno", "house"]
        filters["collab"] = "collab"
        result = apply_filters(tracks, filters)
        self.assertEqual([track["track_id"] for track in result], ["2"])

        filters["collab"] = "all"
        filters["explicit_only"] = True
        result = apply_filters(tracks, filters)
        self.assertEqual([track["track_id"] for track in result], ["2"])

    def test_empty_term_selection_returns_no_rows(self):
        tracks = [make_track()]
        filters = {"terms": [], "all_years": True, "collab": "all"}
        self.assertEqual(apply_filters(tracks, filters), [])

    def test_year_counts_and_term_year_links(self):
        tracks = [
            make_track(track_id="1", year=2023, term="techno"),
            make_track(track_id="2", year=2023, term="techno"),
            make_track(track_id="3", year=None, term="house"),
        ]
        years, missing = year_counts(tracks)
        self.assertEqual(years, [(2023, 2)])
        self.assertEqual(missing, 1)
        terms, years, links = term_year_links(tracks, top_terms=2)
        self.assertEqual(terms, ["techno", "house"])
        self.assertEqual(years, [2023])
        self.assertEqual(links[0]["value"], 2)

    def test_word_pairs_and_graph(self):
        tracks = [
            make_track(track_id="1", track_name="Cosmic Journey", album_name="Cosmic Journey"),
            make_track(track_id="2", track_name="Cosmic Journey", album_name="Cosmic Journey"),
            make_track(track_id="3", track_name="Dream Journey", album_name="Dream Journey"),
        ]
        pairs = word_pairs(tracks, min_tracks=1)
        self.assertIn(("cosmic", "journey", 2), pairs)
        self.assertIn(("dream", "journey", 1), pairs)

        graph = build_word_graph(pairs, top_nodes=3)
        self.assertIsNotNone(graph)
        self.assertEqual(graph["n_nodes"], 3)
        self.assertGreaterEqual(graph["n_edges"], 2)
        self.assertTrue(all(0 <= node["x"] <= 1 for node in graph["nodes"]))

    def test_word_graph_excludes_requested_terms_and_artist_names(self):
        tracks = [
            make_track(
                track_id="1",
                track_name="Trance House Techno Mix Vol Essential Reguetón Reggaeton Guarachas",
                album_name="Trance House",
                artists=["Armin van Buuren"],
            )
        ]
        self.assertEqual(word_pairs(tracks, min_tracks=1), [])

    def test_collaboration_pairs_and_arc_data(self):
        tracks = [
            make_track(track_id="1", artists=["A", "B"]),
            make_track(track_id="2", artists=["A", "B"]),
            make_track(track_id="3", artists=["B", "C"]),
            make_track(track_id="4", artists=["B", "C"]),
        ]
        pairs = collaboration_pairs(tracks, min_tracks=2)
        self.assertIn(("A", "B", 2), pairs)
        self.assertIn(("B", "C", 2), pairs)

        arcs = build_collaboration_arcs(tracks, top_artists=3, min_tracks=2)
        self.assertIsNotNone(arcs)
        self.assertEqual(arcs["n_nodes"], 3)
        self.assertEqual(arcs["n_edges"], 2)
        self.assertTrue(all(0 <= node["x"] <= 1 for node in arcs["nodes"]))
        self.assertTrue(all(edge["weight"] == 2 for edge in arcs["edges"]))

    def test_concentration_and_percentile(self):
        tracks = [
            make_track(track_id=str(index), artists=[f"A{index}"])
            for index in range(4)
        ]
        concentration = artist_concentration(tracks)
        self.assertAlmostEqual(concentration["gini"], 0.0, places=6)
        self.assertAlmostEqual(concentration["top10"], 0.25, places=6)
        self.assertEqual(percentile([1, 2, 3, 4], 0.5), 2.5)

    def test_duration_by_term(self):
        tracks = [
            make_track(track_id="1", term="techno", duration=4.0),
            make_track(track_id="2", term="techno", duration=6.0),
            make_track(track_id="3", term="house", duration=3.0),
        ]
        rows = duration_by_term(tracks, top_n=2)
        self.assertEqual(rows[0]["term"], "techno")
        self.assertEqual(rows[0]["n"], 2)
        self.assertEqual(rows[0]["median"], 5.0)

    def test_format_counts(self):
        tracks = [
            make_track(track_id="1", track_name="Song (Extended Remix) feat. X"),
            make_track(track_id="2", track_name="Plain Song"),
        ]
        counts = {row["label"]: row["count"] for row in format_counts(tracks)}
        self.assertEqual(counts["Remix"], 1)
        self.assertEqual(counts["Extended"], 1)
        self.assertEqual(counts["Feat."], 1)

    def test_quality_summary_marks_stale_and_year_only(self):
        tracks = [
            make_track(track_id="1", track_name="Same", artists=["A"], release_date="2023"),
            make_track(track_id="2", track_name="Same", artists=["A"], release_date="2023-01-01"),
        ]
        quality = quality_summary(tracks, curated_count=3, runs=[])
        self.assertEqual(quality["stale"], 1)
        self.assertEqual(quality["year_only"], 1)
        self.assertEqual(quality["duplicate_groups"], 1)
        self.assertEqual(quality["duplicate_extra"], 1)


if __name__ == "__main__":
    unittest.main()
