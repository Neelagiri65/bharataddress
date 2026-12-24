"""Score the working tree's parser on a held-out file kept outside the repository.

Usage (from the repository root)::

    python3 scripts/heldout/score.py /path/outside/repo/heldout.jsonl
    python3 scripts/heldout/score.py /path/outside/repo/heldout.jsonl \
        --json /path/outside/repo/result.json --check-baseline

The input is the JSON Lines file written by ``prepare.py``: one object per
line with ``raw`` (the address string), ``gold`` (the third party's labels) and
``meta.source_type``. The script refuses to run if the input, or the ``--json``
output, is inside the repository.

Only aggregates are printed: counts, precision, recall, F1 and intervals. No
address, no row and no label value is ever printed or written. Parser errors
are reported as exception type names and counts.

Standard library only. Rows in a native script are parsed with
``transliterate=True``, which needs the optional ``indic`` extra; without it
those rows are counted as errors and reported.

THIS SET IS NEVER USED FOR TUNING. See README.md beside this script.
"""
from __future__ import annotations

import argparse
import collections
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parents[1]
# Explicit paths, so the script also works under ``python -I``.
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(REPO_ROOT))

import scoring  # noqa: E402

# The measured baseline on the 4,566-row third-party set (main at 2eca753).
# (description, subset, field, track, metric, recorded value)
BASELINE = [
    ("pincode F1 (lenient), all rows", "all", "pincode", "lenient", "f1", 0.999),
    ("state F1 (canonical), all rows", "all", "state", "canonical", "f1", 0.986),
    ("district recall (lenient), registry rows", "mca", "district", "lenient", "recall", 0.909),
    ("district recall (lenient), bank rows", "bank", "district", "lenient", "recall", 0.022),
]
SOURCE_LABELS = {"mca": "registry rows (mca)", "bank": "bank rows (bank)"}


def is_native_script(text: str) -> bool:
    return any(
        0x0900 <= ord(c) <= 0x097F or 0x0980 <= ord(c) <= 0x09FF or 0x0B80 <= ord(c) <= 0x0D7F
        for c in text
    )


def load_rows(path: Path) -> list[dict]:
    rows = []
    with path.open(encoding="utf-8") as handle:
        for number, line in enumerate(handle, 1):
            if not line.strip():
                continue
            row = json.loads(line)
            if not isinstance(row.get("raw"), str) or not isinstance(row.get("gold"), dict):
                raise SystemExit(f"line {number}: expected an object with 'raw' and 'gold'")
            rows.append(row)
    return rows


def run_parser(rows: list[dict]) -> tuple[list[dict], collections.Counter]:
    import bharataddress
    from bharataddress import parse

    package_root = Path(bharataddress.__file__).resolve().parents[1]
    if package_root != REPO_ROOT:
        raise SystemExit(
            f"bharataddress was imported from {package_root}, not from this working tree. "
            "Run from the repository root without another copy installed."
        )
    preds, errors = [], collections.Counter()
    for row in rows:
        try:
            if is_native_script(row["raw"]):
                parsed = parse(row["raw"], transliterate=True)
            else:
                parsed = parse(row["raw"])
            preds.append(parsed.to_dict())
        except Exception as exc:  # noqa: BLE001 - report the type, never the row
            errors[type(exc).__name__] += 1
            preds.append({})
    return preds, errors


def show(title: str, result: dict) -> None:
    print(f"\n### {title} (n={result['n']})")
    for track in ("exact", "lenient", "canonical"):
        lines = [(f, d[track]) for f, d in result["fields"].items() if track in d]
        if not lines:
            continue
        print(f"  [{track}] field        supp  pred    TP    FP    FN      P      R     F1  F1 95% CI        R 95% CI")
        for field, x in lines:
            def fmt(v):
                return "  n/a" if v is None else f"{v:.3f}"
            print(
                f"    {field:<14} {x['support']:>5} {x['predicted']:>5} {x['tp']:>5} {x['fp']:>5} {x['fn']:>5}"
                f"  {fmt(x['precision'])}  {fmt(x['recall'])}  {fmt(x['f1'])}  {str(x['f1_ci']):<16} {x['recall_ci']}"
            )


def check_baseline(results: dict) -> bool:
    print("\n### Baseline check (recorded value must lie inside the bootstrap interval)")
    all_ok = True
    for description, subset, field, track, metric, recorded in BASELINE:
        if subset not in results:
            print(f"  MISSING  {description}: no rows with source_type '{subset}'")
            all_ok = False
            continue
        cell = results[subset]["fields"][field][track]
        low, high = cell[f"{metric}_ci"]
        ok = low is not None and low <= recorded <= high
        all_ok &= ok
        print(
            f"  {'OK      ' if ok else 'DIFFERS '} {description}: recorded {recorded:.3f}, "
            f"measured {cell[metric]:.3f}, interval [{low}, {high}]"
        )
    return all_ok


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("data", help="prepared JSON Lines file, outside the repository")
    ap.add_argument("--json", help="write aggregate results here (outside the repository)")
    ap.add_argument("--resamples", type=int, default=2000, help="bootstrap resamples (default 2000)")
    ap.add_argument("--seed", type=int, default=0, help="bootstrap seed (default 0)")
    ap.add_argument("--check-baseline", action="store_true",
                    help="exit 1 unless the recorded baseline lies inside the measured intervals")
    args = ap.parse_args(argv)

    data_path = scoring.refuse_if_inside_repo(args.data, "data")
    json_path = scoring.refuse_if_inside_repo(args.json, "--json output") if args.json else None

    rows = load_rows(data_path)
    preds, errors = run_parser(rows)
    print(f"rows: {len(rows)}   parser errors: {sum(errors.values())} {dict(errors) if errors else ''}")

    results = {"all": scoring.score_rows(rows, preds, args.resamples, args.seed)}
    show("all rows", results["all"])
    sources = collections.Counter((row.get("meta") or {}).get("source_type") for row in rows)
    for source in sorted(s for s in sources if s):
        keep = [i for i, row in enumerate(rows) if (row.get("meta") or {}).get("source_type") == source]
        results[source] = scoring.score_rows(
            [rows[i] for i in keep], [preds[i] for i in keep], args.resamples, args.seed
        )
        show(SOURCE_LABELS.get(source, f"source_type={source}"), results[source])

    ok = check_baseline(results)
    if json_path:
        json_path.write_text(
            json.dumps({"rows": len(rows), "parser_errors": dict(errors), "results": results}, indent=1),
            encoding="utf-8",
        )
        print(f"\nwrote aggregates to {json_path}")
    return 1 if (args.check_baseline and not ok) else 0


if __name__ == "__main__":
    raise SystemExit(main())
