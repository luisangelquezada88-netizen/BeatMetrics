"""Pure tests for the analysis builder. No MongoDB required."""

from __future__ import annotations

import unittest
from datetime import datetime

from src.prepare_analysis_dataset import build_doc, build_documents, parse_search_query


class FakeCursor(list):
    pass


class FakeSource:
    def __init__(self, docs):
        self.docs = docs

    def find(self, *args, **kwargs):
        return FakeCursor(self.docs)


class AnalysisBuilderTests(unittest.TestCase):
    def test_parse_search_query(self):
        self.assertEqual(parse_search_query("melodic techno year:2023"), ("melodic techno", 2023))
        self.assertEqual(parse_search_query("techno"), ("techno", None))
        self.assertEqual(parse_search_query(None), (None, None))

    def test_build_doc_normalizes_year_only_and_string_artists(self):
        doc = build_doc({
            "_id": "abc",
            "spotify_track_id": "track-1",
            "track_name": "Track",
            "artist_names": "Solo Artist",
            "duration_ms": 240000,
            "release_date": "2023",
            "search_query": "techno year:2023",
        })
        self.assertEqual(doc["artist_names"], ["Solo Artist"])
        self.assertEqual(doc["artist_count"], 1)
        self.assertIsNone(doc["release_year"])
        self.assertIsNone(doc["release_date_parsed"])
        self.assertEqual(doc["search_term"], "techno")
        self.assertEqual(doc["search_year"], 2023)
        self.assertEqual(doc["source_curated_id"], "abc")
        self.assertEqual(doc["duration_min"], 4.0)

    def test_build_doc_handles_datetime_release_date(self):
        doc = build_doc({
            "spotify_track_id": "track-2",
            "artist_names": ["A", "B"],
            "release_date": datetime(2022, 5, 1),
        })
        self.assertEqual(doc["release_year"], 2022)
        self.assertEqual(doc["artist_count"], 2)
        self.assertEqual(doc["release_date_parsed"], datetime(2022, 5, 1))

    def test_build_documents_skips_missing_track_id(self):
        docs = build_documents(FakeSource([
            {"spotify_track_id": "ok", "track_name": "A"},
            {"spotify_track_id": None, "track_name": "B"},
        ]))
        self.assertEqual([doc["spotify_track_id"] for doc in docs], ["ok"])


if __name__ == "__main__":
    unittest.main()
