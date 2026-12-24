"""Data-provenance manifest for the files bundled in the wheel.

Every file under ``bharataddress/data/`` has an entry in a machine-readable
manifest, ``bharataddress/data/SOURCES.json``, saying where the file came from,
under what licence, when it was fetched and what its hash is. The manifest is
written by ``scripts/directory/package_manifest.py`` from the manifest of the
directory build (``docs/DIRECTORY_BUILD.md``). These were strict expected
failures until the rebuilt directory was packaged in 0.6.0; they are ordinary
regression tests now. When a data file changes, run that script again.

An entry may say that something is "not recorded". That is a statement about
the file's history, not a missing value: the test asks for a non-empty value
and a matching hash, and does not ask anyone to invent a source.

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

DATA_DIR = Path(__file__).resolve().parents[1] / "bharataddress" / "data"
MANIFEST = DATA_DIR / "SOURCES.json"
REQUIRED_KEYS = ("source_url", "licence", "retrieved", "sha256")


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
    # Report a missing manifest as an assertion failure rather than as a
    # FileNotFoundError.
    assert MANIFEST.is_file(), f"{MANIFEST.name} is missing from bharataddress/data/"
    return json.loads(MANIFEST.read_text(encoding="utf-8"))["files"]


def test_manifest_exists():
    assert MANIFEST.is_file()


def test_manifest_covers_every_bundled_data_file():
    entries = load_manifest()
    missing = [name for name in bundled_data_files() if name not in entries]
    assert not missing, f"bundled data files with no source entry: {missing}"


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


def test_manifest_lists_no_file_that_is_not_bundled():
    entries = load_manifest()
    stale = sorted(set(entries) - set(bundled_data_files()))
    assert not stale, f"manifest entries with no file: {stale}"


def test_bundled_data_files_baseline():
    """The bundled data files, apart from the manifest itself.

    Adding or removing a data file changes this list, which is the prompt to
    add or remove its manifest entry. The rebuild of 0.6.0 added no file:
    ``district_aliases.json`` is written by the build and not shipped, because
    nothing in the package reads it.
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
