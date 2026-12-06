"""Build the dashboard's analysis layer safely.

The old implementation deleted ``analysis_tracks`` and then inserted every
document in one request. A transient Mongo reconnect during that insert left the
dashboard without data and failed the ingestion workflow. The new flow writes to
a staging collection in small, retried batches and only swaps it into place when
the copy is complete.
"""

from __future__ import annotations

import re
import time
from datetime import datetime
from typing import Any

from pymongo import ReplaceOne
from pymongo.errors import (
    AutoReconnect,
    BulkWriteError,
    ConnectionFailure,
    NetworkTimeout,
)

from src.logger import get_logger
from src.mongo import get_collection

logger = get_logger(__name__)

TARGET_COLLECTION = "analysis_tracks"
STAGING_COLLECTION = "analysis_tracks_staging"
BATCH_SIZE = 2000
MAX_RETRIES = 4
RETRYABLE_ERRORS = (AutoReconnect, ConnectionFailure, NetworkTimeout)


def parse_search_query(search_query: str | None) -> tuple[str | None, int | None]:
    term = None
    year = None
    if search_query:
        match = re.search(r"^(.*?)\s+year:(\d{4})$", str(search_query).strip())
        if match:
            term = match.group(1).strip() or None
            year = int(match.group(2))
        else:
            term = str(search_query).strip() or None
    return term, year


def _artist_names(value: Any) -> list[str]:
    if not value:
        return []
    if isinstance(value, str):
        return [value]
    return [str(name) for name in value if name]


def build_doc(doc: dict[str, Any]) -> dict[str, Any]:
    artist_names = _artist_names(doc.get("artist_names"))
    release_date = doc.get("release_date")
    release_year = None
    release_date_parsed = None

    if isinstance(release_date, datetime):
        release_date_parsed = release_date
        release_year = release_date.year
    elif release_date:
        release_text = str(release_date).strip()
        try:
            release_date_parsed = datetime.strptime(release_text, "%Y-%m-%d")
            release_year = release_date_parsed.year
        except (TypeError, ValueError):
            # Spotify can return a year-only release date, e.g. "2023".
            release_date_parsed = None

    search_term, search_year = parse_search_query(doc.get("search_query"))
    duration_ms = doc.get("duration_ms")

    return {
        "spotify_track_id": doc.get("spotify_track_id"),
        "spotify_uri": doc.get("spotify_uri"),
        "spotify_url": doc.get("spotify_url"),
        "track_name": doc.get("track_name"),
        "album_name": doc.get("album_name"),
        "album_id": doc.get("album_id"),
        "artist_ids": doc.get("artist_ids") or [],
        "artist_names": artist_names,
        "artist_count": len(artist_names),
        "duration_ms": duration_ms,
        "duration_min": round(duration_ms / 60000, 2) if isinstance(duration_ms, (int, float)) else None,
        "explicit": bool(doc.get("explicit")) if doc.get("explicit") is not None else None,
        "popularity": doc.get("popularity"),
        "popularity_filled": doc.get("popularity") if doc.get("popularity") is not None else 0,
        "preview_url": doc.get("preview_url"),
        "has_preview": bool(doc.get("preview_url")),
        "release_date": release_date,
        "release_date_parsed": release_date_parsed,
        "release_year": release_year,
        "search_query": doc.get("search_query"),
        "search_term": search_term,
        "search_year": search_year,
        "source_curated_id": str(doc.get("_id")) if doc.get("_id") is not None else None,
    }


def build_documents(source) -> list[dict[str, Any]]:
    last_error: Exception | None = None
    for attempt in range(1, MAX_RETRIES + 1):
        try:
            docs = [build_doc(doc) for doc in source.find({}, batch_size=5000)]
            return [doc for doc in docs if doc.get("spotify_track_id")]
        except RETRYABLE_ERRORS as error:
            last_error = error
            if attempt < MAX_RETRIES:
                wait = 2 ** (attempt - 1)
                logger.warning(
                    "Lectura de curated_tracks interrumpida (intento %s/%s): %s. Reintento en %ss",
                    attempt, MAX_RETRIES, type(error).__name__, wait,
                )
                time.sleep(wait)
    raise last_error or RuntimeError("No se pudo leer curated_tracks")


def _insert_batches(collection, docs: list[dict[str, Any]]) -> None:
    total = len(docs)
    for start in range(0, total, BATCH_SIZE):
        batch = docs[start:start + BATCH_SIZE]
        last_error: Exception | None = None
        for attempt in range(1, MAX_RETRIES + 1):
            try:
                # ReplaceOne is idempotent: a reconnect can leave a batch
                # partially written, and retrying it must not duplicate docs.
                operations = [
                    ReplaceOne({"spotify_track_id": doc["spotify_track_id"]}, doc, upsert=True)
                    for doc in batch
                ]
                collection.bulk_write(operations, ordered=False)
                logger.info("Staging: %s/%s documentos insertados", min(start + len(batch), total), total)
                last_error = None
                break
            except RETRYABLE_ERRORS as error:
                last_error = error
                if attempt == MAX_RETRIES:
                    break
                wait = 2 ** (attempt - 1)
                logger.warning(
                    "Staging: error transitorio en lote %s (intento %s/%s): %s. Reintento en %ss",
                    start // BATCH_SIZE + 1, attempt, MAX_RETRIES, type(error).__name__, wait,
                )
                time.sleep(wait)
            except BulkWriteError:
                # A write error is deterministic; do not retry a partially
                # written batch and never touch the live collection.
                raise
        if last_error is not None:
            raise last_error


def _swap_staging_into_place(staging, target) -> None:
    """Atomically replace the target using MongoDB's $out.

    Mongo writes $out results to a temporary collection and renames it into
    place at the end. If the aggregation fails, the previous target collection
    remains intact and the dashboard keeps serving the last good snapshot.
    """
    logger.info("Intercambiando %s en %s", STAGING_COLLECTION, TARGET_COLLECTION)
    last_error: Exception | None = None
    for attempt in range(1, MAX_RETRIES + 1):
        try:
            list(staging.aggregate([{"$out": TARGET_COLLECTION}], allowDiskUse=True))
            last_error = None
            break
        except RETRYABLE_ERRORS as error:
            last_error = error
            if attempt < MAX_RETRIES:
                wait = 2 ** (attempt - 1)
                logger.warning(
                    "Swap interrumpido (intento %s/%s): %s. Reintento en %ss",
                    attempt, MAX_RETRIES, type(error).__name__, wait,
                )
                time.sleep(wait)
    if last_error is not None:
        raise last_error

    for index_name in ("popularity", "release_year"):
        for attempt in range(1, MAX_RETRIES + 1):
            try:
                target.create_index(index_name)
                break
            except RETRYABLE_ERRORS as error:
                if attempt == MAX_RETRIES:
                    raise
                time.sleep(2 ** (attempt - 1))


def main() -> None:
    source = get_collection("curated_tracks")
    staging = get_collection(STAGING_COLLECTION)
    target = get_collection(TARGET_COLLECTION)

    source_count = source.count_documents({})
    if source_count == 0:
        raise RuntimeError("curated_tracks está vacío; no se reconstruye analysis_tracks.")

    logger.info("Construyendo analysis_tracks desde %s documentos de curated_tracks", source_count)
    staging.drop()
    docs = build_documents(source)
    if not docs:
        raise RuntimeError("No se generaron documentos analíticos.")

    ids = [doc["spotify_track_id"] for doc in docs]
    if len(ids) != len(set(ids)):
        raise RuntimeError("Hay spotify_track_id duplicados en la capa curada; se aborta el swap.")
    if len(docs) != source_count:
        logger.warning(
            "curated_tracks cambió durante la lectura: esperados=%s, construidos=%s",
            source_count, len(docs),
        )

    staging.create_index("spotify_track_id", unique=True)
    _insert_batches(staging, docs)
    staged_count = staging.count_documents({})
    if staged_count != len(docs):
        raise RuntimeError(f"Staging incompleto: {staged_count}/{len(docs)} documentos.")

    _swap_staging_into_place(staging, target)
    final_count = target.count_documents({})
    if final_count != len(docs):
        raise RuntimeError(f"Swap incompleto: {final_count}/{len(docs)} documentos en {TARGET_COLLECTION}.")

    staging.drop()
    logger.info("analysis_tracks reconstruido: %s documentos", final_count)
    print(f"analysis_tracks: {final_count}")


if __name__ == "__main__":
    main()
