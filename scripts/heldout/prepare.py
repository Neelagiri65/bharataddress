"""Turn the third-party gold file into the JSON Lines input for ``score.py``.

Usage::

    python3 scripts/heldout/prepare.py /outside/repo/gold_addresses.parquet /outside/repo/heldout.jsonl

Both paths must be outside the repository; the script refuses otherwise. You
fetch the parquet file yourself (see README.md). Its sha256 is checked against
the revision the baseline was measured on; pass ``--allow-other-revision`` to
prepare a different revision, in which case the recorded baseline no longer
applies.

Rows are deduplicated by address string, keeping the first copy. Each output
line holds ``id``, ``raw``, ``gold`` (the thirteen label fields) and
``meta.source_type``. Nothing is printed except counts.

Needs ``pyarrow`` (not a dependency of the package; install it in a scratch
virtual environment).
"""
from __future__ import annotations

import argparse
import collections
import hashlib
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import scoring  # noqa: E402

# gagan1985/indian-addresses-gold at revision 6398563, data/gold_addresses.parquet
EXPECTED_SHA256 = "50546b56730ff8304fb5fd2556f2102912e8eb76fb585fffd9ef703822845645"
EXPECTED_ROWS_AFTER_DEDUP = 4566
GOLD_FIELDS = [
    "houseNumber", "houseName", "poi", "street", "subsubLocality", "subLocality", "locality",
    "village", "subDistrict", "district", "city", "state", "pincode",
]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("parquet", help="gold_addresses.parquet, outside the repository")
    ap.add_argument("out", help="output JSON Lines file, outside the repository")
    ap.add_argument("--allow-other-revision", action="store_true",
                    help="continue when the file's sha256 is not the recorded one")
    args = ap.parse_args(argv)

    source = scoring.refuse_if_inside_repo(args.parquet, "input")
    out = scoring.refuse_if_inside_repo(args.out, "output")

    digest = hashlib.sha256(source.read_bytes()).hexdigest()
    if digest != EXPECTED_SHA256:
        message = f"sha256 {digest} is not the recorded revision ({EXPECTED_SHA256})"
        if not args.allow_other_revision:
            raise SystemExit(f"{message}.\nPass --allow-other-revision to continue; "
                             "the recorded baseline will not apply.")
        print(f"warning: {message}")

    try:
        import pyarrow.parquet as pq
    except ImportError:
        raise SystemExit("prepare.py needs pyarrow: pip install pyarrow (in a scratch environment)")

    table = pq.read_table(source).to_pylist()
    seen: set[str] = set()
    sources: collections.Counter = collections.Counter()
    written = 0
    with out.open("w", encoding="utf-8") as handle:
        for index, record in enumerate(table):
            raw = record["raw_address"]
            if raw in seen:
                continue
            seen.add(raw)
            row = {
                "id": f"g{index}",
                "raw": raw,
                "gold": {field: (record.get(field) or None) for field in GOLD_FIELDS},
                "meta": {"source_type": record.get("source_type")},
            }
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")
            sources[record.get("source_type")] += 1
            written += 1
    print(f"read {len(table)} rows, wrote {written} after deduplication, by source: {dict(sources)}")
    if digest == EXPECTED_SHA256 and written != EXPECTED_ROWS_AFTER_DEDUP:
        print(f"warning: expected {EXPECTED_ROWS_AFTER_DEDUP} rows after deduplication")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
