"""Verify the dashboard's analysis layer after a rebuild.

Read-only. Fails the workflow if the analysis collection is empty, out of sync
with curated_tracks, or missing the indexes the dashboard expects.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.mongo import close_mongo_client, get_collection


REQUIRED_INDEXES = {"popularity_1", "release_year_1"}


def main() -> None:
    curated = get_collection("curated_tracks")
    analysis = get_collection("analysis_tracks")

    curated_count = curated.count_documents({})
    analysis_count = analysis.count_documents({})
    indexes = set(analysis.index_information().keys())

    print(f"curated_tracks: {curated_count}")
    print(f"analysis_tracks: {analysis_count}")
    print(f"analysis indexes: {sorted(indexes)}")

    if analysis_count == 0:
        raise RuntimeError("analysis_tracks está vacío.")
    if curated_count != analysis_count:
        raise RuntimeError(
            f"analysis_tracks ({analysis_count}) no coincide con curated_tracks ({curated_count})."
        )
    missing = REQUIRED_INDEXES - indexes
    if missing:
        raise RuntimeError(f"Faltan índices en analysis_tracks: {sorted(missing)}.")

    print("analysis layer OK")


if __name__ == "__main__":
    try:
        main()
    finally:
        close_mongo_client()
