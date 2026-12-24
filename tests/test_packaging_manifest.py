"""Data-provenance manifest for the files bundled in the wheel.

Every file under ``bharataddress/data/`` should have an entry in a
machine-readable manifest, ``bharataddress/data/SOURCES.json``, saying where the
file came from, under what licence, when it was fetched and what its hash is.
The manifest does not exist yet. It is written by the Phase 2 directory
rebuild, and data files must not change before then, so the manifest checks
below are ``xfail(strict=True)``: they assert the correct state, fail today,
and will fail loudly once the manifest lands until the marker is removed.

Expected manifest shape (one entry per bundled file, keyed by the path
relative to ``bharataddress/data/``)::

    {
      "files": {
        "pincodes.json": {
          "source_url": "...",
          "licence": "...",
          "retrieved": "YYYY-MM-DD",
          "sha256": "..."
        }
      }
    }

Run with: ``PYTHONPATH=. python3 -m pytest tests/test_packaging_manifest.py -q -rxX``
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

DATA_DIR = Path(__file__).resolve().parents[1] / "bharataddress" / "data"
MANIFEST = DATA_DIR / "SOURCES.json"
REQUIRED_KEYS = ("source_url", "licence", "retrieved", "sha256")
MANIFEST_REASON = (
    "Provenance: bharataddress/data/SOURCES.json does not exist. "
    "Baseline: 0 of 12 bundled data files have a source entry. "
    "The Phase 2 directory rebuild writes the manifest (plan step 2.1, build gate 9)."
)


def bundled_data_files() -> list[str]:
    """Data files that ship in the wheel, relative to the data directory."""
    return sorted(
        path.relative_to(DATA_DIR).as_posix()
        for path in DATA_DIR.rglob("*")
        if path.is_file()
        and path != MANIFEST
        and "__pycache__" not in path.parts
        and path.suffix != ".py"
        and not path.name.startswith(".")
    )


def load_manifest() -> dict:
    # A missing manifest is the known defect, so report it as an assertion
    # failure rather than as a FileNotFoundError.
    assert MANIFEST.is_file(), f"{MANIFEST.name} is missing from bharataddress/data/"
    return json.loads(MANIFEST.read_text(encoding="utf-8"))["files"]


@pytest.mark.xfail(strict=True, raises=AssertionError, raises=AssertionError, reason=MANIFEST_REASON)
def test_manifest_exists():
    assert MANIFEST.is_file()


@pytest.mark.xfail(strict=True, raises=AssertionError, raises=AssertionError, reason=MANIFEST_REASON)
def test_manifest_covers_every_bundled_data_file():
    entries = load_manifest()
    missing = [name for name in bundled_data_files() if name not in entries]
    assert not missing, f"bundled data files with no source entry: {missing}"


@pytest.mark.xfail(strict=True, raises=AssertionError, raises=AssertionError, reason=MANIFEST_REASON)
def test_manifest_entries_are_complete_and_hashes_match():
    entries = load_manifest()
    problems = []
    for name in bundled_data_files():
        entry = entries.get(name, {})
        absent = [key for key in REQUIRED_KEYS if not entry.get(key)]
        if absent:
            problems.append(f"{name}: missing {absent}")
        elif entry["sha256"] != hashlib.sha256((DATA_DIR / name).read_bytes()).hexdigest():
            problems.append(f"{name}: sha256 does not match the file")
    assert not problems, problems


@pytest.mark.xfail(strict=True, raises=AssertionError, raises=AssertionError, reason=MANIFEST_REASON)
def test_manifest_lists_no_file_that_is_not_bundled():
    entries = load_manifest()
    stale = sorted(set(entries) - set(bundled_data_files()))
    assert not stale, f"manifest entries with no file: {stale}"


def test_bundled_data_files_baseline():
    """Plain test: the bundled data files today.

    Adding or removing a data file changes this list, which is the prompt to
    add or remove its manifest entry. Target after the rebuild: the same list
    plus whatever the rebuild adds, every one with a manifest entry.
    """
    assert bundled_data_files() == [
        "abbreviations.json",
        "localities.json",
        "mappings/bn.json",
        "mappings/common.json",
        "mappings/hi.json",
        "mappings/kn.json",
        "mappings/ml.json",
        "mappings/ta.json",
        "mappings/te.json",
        "pincodes.json",
        "state_languages.json",
        "vernacular_mappings.json",
    ]
