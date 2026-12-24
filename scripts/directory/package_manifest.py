"""Write ``bharataddress/data/SOURCES.json`` from a build's ``SOURCES.json``.

The build (``build.py``) writes a manifest for the files it produces. The
package ships more data files than that, and does not ship every file the
build writes. This script turns the build's manifest into the packaged one:

- entries of the build's manifest are kept, unchanged, for the files that are
  in ``bharataddress/data/``; an entry whose file is not shipped
  (``district_aliases.json``: nothing in the package reads it) is left out;
- ``source_url`` in those entries is the official page, as the build wrote it;
- every other file under ``bharataddress/data/`` gets an entry from
  ``AUTHORED`` below, with its current SHA-256 and size;
- ``--lgd-districts`` adds the district list the name tables were reconciled
  with to ``sources`` (file name, rows, SHA-256);
- ``packaged_from`` records the SHA-256 of the build manifest this one was
  made from.

It reads local files only and refuses to run when a shipped file's hash
differs from the build's manifest. Standard library only.

    python3 -I scripts/directory/package_manifest.py \
        --build-manifest /path/outside/repo/directory-out/SOURCES.json \
        --lgd-districts /path/outside/repo/lgd_districts.csv --lgd-retrieved 2026-12-24

Run it again whenever a file under ``bharataddress/data/`` changes;
``tests/test_packaging_manifest.py`` fails until the hashes match.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
DATA_DIR = REPO / "bharataddress" / "data"
MANIFEST = DATA_DIR / "SOURCES.json"

REPOSITORY_URL = "https://github.com/Neelagiri65/bharataddress"
LGD_NAME = "Local Government Directory (LGD) - Districts"
LGD_URL = "https://www.data.gov.in/resource/local-government-directory-lgd-districts"
LGD_PUBLISHER = "Ministry of Panchayati Raj, Government of India"

# Files the build does not produce. DATA_LICENSES.md says they were written by
# the bharataddress authors; no external source and no retrieval date is
# recorded for any of them, and this table does not invent one. The date is
# that of the commit that added the file to the repository.
AUTHORED = {
    "abbreviations.json": "2026-04-06",
    "vernacular_mappings.json": "2026-04-06",
    "state_languages.json": "2026-04-09",
    "mappings/bn.json": "2026-04-09",
    "mappings/common.json": "2026-04-09",
    "mappings/hi.json": "2026-04-09",
    "mappings/kn.json": "2026-04-09",
    "mappings/ml.json": "2026-04-09",
    "mappings/ta.json": "2026-04-09",
    "mappings/te.json": "2026-04-09",
}


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def bundled() -> list[str]:
    return sorted(
        p.relative_to(DATA_DIR).as_posix()
        for p in DATA_DIR.rglob("*.json")
        if p != MANIFEST
    )


def authored_entry(name: str) -> dict:
    path = DATA_DIR / name
    return {
        "description": "lookup table written for this package",
        "source": "bharataddress authors",
        "source_url": REPOSITORY_URL,
        "provenance": "written by the bharataddress authors, according to DATA_LICENSES.md; "
                      "external source: not recorded",
        "retrieved": f"not recorded (not downloaded; first committed {AUTHORED[name]})",
        "licence": "MIT",
        "bytes": path.stat().st_size,
        "sha256": sha256_file(path),
    }


def lgd_source(path: Path, retrieved: str) -> dict:
    with path.open(encoding="utf-8-sig", newline="") as fh:
        rows = sum(1 for _ in csv.reader(fh)) - 1
    return {
        "name": LGD_NAME,
        "publisher": LGD_PUBLISHER,
        "official_url": LGD_URL,
        "url": LGD_URL,
        "obtained_via": "direct download from the URL above",
        "retrieved": retrieved,
        "snapshot": None,
        "input_file": path.name,
        "input_rows": rows,
        "input_sha256": sha256_file(path),
        "licence": "Government Open Data License - India (GODL-India)",
        "licence_url": "https://www.data.gov.in/Godl",
        "used_for": "district names in pincodes.json: canonical names were reconciled with this "
                    "list through scripts/directory/district_overlay.json; no row of the list is "
                    "shipped",
        "attribution": f"{LGD_PUBLISHER}, year of publication not recorded, {LGD_NAME}, "
                       "Open Government Data (OGD) Platform India, date of publication not "
                       f"recorded (retrieved {retrieved}), {LGD_URL}. Published under Government "
                       "Open Data License - India: https://www.data.gov.in/Godl",
    }


def package_manifest(build_manifest: Path, lgd: Path | None, lgd_retrieved: str | None) -> dict:
    built = json.loads(build_manifest.read_text(encoding="utf-8"))
    names = bundled()
    unknown = [n for n in names if n not in built["files"] and n not in AUTHORED]
    if unknown:
        raise SystemExit(f"no manifest rule for bundled file(s): {unknown}; add them to AUTHORED "
                         "only if their origin is known")
    files = {}
    for name in names:
        if name in built["files"]:
            entry = built["files"][name]
            if entry["sha256"] != sha256_file(DATA_DIR / name):
                raise SystemExit(f"{name}: the packaged file is not the file of this build")
            files[name] = entry
        else:
            files[name] = authored_entry(name)
    out = {k: v for k, v in built.items() if k != "files"}
    out["sources"] = list(built["sources"])
    if lgd is not None:
        out["sources"].append(lgd_source(lgd, lgd_retrieved))
    out["packaged_from"] = {
        "build_manifest_sha256": sha256_file(build_manifest),
        "written_by": "scripts/directory/package_manifest.py",
        "not_shipped": sorted(set(built["files"]) - set(names)),
        "note": "entries for files the build does not produce were added by that script",
    }
    out["files"] = files
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--build-manifest", required=True, type=Path,
                    help="SOURCES.json written by build.py, outside the repository")
    ap.add_argument("--lgd-districts", type=Path,
                    help="the LGD district list given to build.py --lgd-districts")
    ap.add_argument("--lgd-retrieved", help="download date of that list, YYYY-MM-DD")
    args = ap.parse_args(argv)
    if args.lgd_districts and not args.lgd_retrieved:
        raise SystemExit("--lgd-retrieved is required with --lgd-districts")
    manifest = package_manifest(args.build_manifest, args.lgd_districts, args.lgd_retrieved)
    MANIFEST.write_bytes((json.dumps(manifest, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))
    print(f"wrote {MANIFEST.relative_to(REPO)}: {len(manifest['files'])} files, "
          f"{len(manifest['sources'])} sources")
    return 0


if __name__ == "__main__":
    sys.exit(main())
