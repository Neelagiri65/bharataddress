"""SQLite cache for online geocoding lookups.

Lazy: the cache file is not created until ``put`` is called for the first
time. Honours ``XDG_CACHE_HOME``; defaults to ``~/.cache/bharataddress/``.

Used only by ``geocoder.geocode_online()``. The query text (address
fragments) is stored in plain text.

A definitive "no result" answer from the service is cached for
``_NEGATIVE_TTL_SECONDS`` so that queries that will never resolve are not
sent again. Such a row carries ``NO_RESULT_SOURCE``. A failed lookup (no
connection, timeout, HTTP error) is not an answer and is never written here.
Versions up to 0.4.1 did write failures, as rows without coordinates under
the source ``nominatim``; those rows cannot be told apart from real "no
result" answers, so ``get`` treats every one of them as a miss.

Single-writer / single-process. Not safe for concurrent writers.
"""
from __future__ import annotations

import os
import sqlite3
import time
from pathlib import Path

_NEGATIVE_TTL_SECONDS = 30 * 24 * 60 * 60  # 30 days
NO_RESULT_SOURCE = "nominatim:no-result"

_SCHEMA = """
CREATE TABLE IF NOT EXISTS geocode (
    query  TEXT PRIMARY KEY,
    lat    REAL,
    lng    REAL,
    source TEXT,
    ts     INTEGER NOT NULL
)
"""


def default_path() -> Path:
    base = os.environ.get("XDG_CACHE_HOME") or os.path.expanduser("~/.cache")
    return Path(base) / "bharataddress" / "geocode.sqlite"


def _connect(path: Path) -> sqlite3.Connection:
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path))
    conn.execute(_SCHEMA)
    return conn


def get(query: str, *, path: Path | None = None) -> tuple[float, float] | None | str:
    """Return ``(lat, lng)`` if cached positive, ``"miss"`` if not cached or
    expired, ``None`` if a definitive "no result" is cached and still valid.

    A row without coordinates counts as "no result" only if it carries
    ``NO_RESULT_SOURCE``; any other such row is a miss.
    """
    p = path or default_path()
    if not p.exists():
        return "miss"
    conn = _connect(p)
    try:
        row = conn.execute(
            "SELECT lat, lng, ts, source FROM geocode WHERE query = ?", (query,)
        ).fetchone()
    finally:
        conn.close()
    if row is None:
        return "miss"
    lat, lng, ts, source = row
    if lat is None or lng is None:
        if source != NO_RESULT_SOURCE:
            return "miss"
        if int(time.time()) - int(ts) > _NEGATIVE_TTL_SECONDS:
            return "miss"
        return None
    return (float(lat), float(lng))


def put(
    query: str,
    lat: float | None,
    lng: float | None,
    source: str,
    *,
    path: Path | None = None,
) -> None:
    p = path or default_path()
    conn = _connect(p)
    try:
        conn.execute(
            "INSERT OR REPLACE INTO geocode(query, lat, lng, source, ts) VALUES (?, ?, ?, ?, ?)",
            (query, lat, lng, source, int(time.time())),
        )
        conn.commit()
    finally:
        conn.close()
