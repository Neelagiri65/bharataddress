"""The eleven build gates for the pincode directory. Standard library only.

    python3 scripts/directory/gates.py --out-dir DIR --input pincode.csv

Exit status is 0 when every gate passes and 1 otherwise. A failing gate means
the output must not be shipped; it is never a warning.

 1 key-count      keys within 2% of the distinct pincodes in the input
 2 states         state labels are exactly the 36 current states and UTs
 3 no-nulls       no null, empty or junk ("NA", "Null") value anywhere
 4 prefix-rule    at most 10 first-two-digit violations, each allow-listed
 5 districts      every district resolves through the alias table
 6 india-box      every pincode is well formed and no centroid leaves India
 7 centroids      at least 99% of keys carry a centroid
 8 schema         backward compatible with the shipped files
 9 manifest       SOURCES.json is complete and its hashes match
10 deterministic  a second run produces byte-identical files
11 city-names     no city is a bare compass or administrative fragment
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import aliases as A  # noqa: E402
import build as B  # noqa: E402
import cities as C  # noqa: E402

KEY_COUNT_TOLERANCE = 0.02
MAX_PREFIX_VIOLATIONS = 10
MIN_CENTROID_COVERAGE = 0.99

REQUIRED_KEYS = {"pincode": str, "district": str, "city": str, "city_source": str,
                 "state": str, "offices": list}
OPTIONAL_KEYS = {"latitude": float, "longitude": float, "districts": list, "ambiguous": bool,
                 "city_aliases": list, "former_districts": list}
MANIFEST_FILE_FIELDS = ("source", "source_url", "retrieved", "input_rows", "input_sha256",
                        "licence", "attribution", "build_script_version", "bytes", "sha256")
MANIFEST_SOURCE_FIELDS = ("name", "url", "retrieved", "input_rows", "input_sha256",
                          "licence", "licence_url", "attribution")


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _few(items, n=5) -> str:
    items = list(items)
    return ", ".join(map(str, items[:n])) + (f" (+{len(items) - n} more)" if len(items) > n else "")


def distinct_input_pincodes(input_path: Path) -> int:
    import csv
    seen = set()
    with B.open_text(input_path) as f:
        reader = csv.reader(f)
        i = B.normalise_header(next(reader)).index("pincode")
        for row in reader:
            if len(row) > i:
                p = row[i].strip()
                if len(p) == 6 and p.isdigit() and p[0] != "0":
                    seen.add(p)
    return len(seen)


def gate_key_count(pincodes, input_path):
    n_in = distinct_input_pincodes(input_path)
    n_out = len(pincodes)
    ok = n_in > 0 and abs(n_out - n_in) <= KEY_COUNT_TOLERANCE * n_in
    return ok, f"{n_out:,} keys against {n_in:,} distinct input pincodes " \
               f"({100 * (n_in - n_out) / max(n_in, 1):.2f}% dropped; limit 2%)"


def gate_states(pincodes):
    seen = {r.get("state") for r in pincodes.values()}
    for r in pincodes.values():
        seen.update(x.get("state") for x in r.get("districts", []))
    extra, missing = seen - set(A.STATES), set(A.STATES) - seen
    ok = not extra and not missing
    detail = f"{len(seen)} distinct state labels"
    if extra:
        detail += f"; not allowed: {sorted(map(str, extra))}"
    if missing:
        detail += f"; missing: {sorted(missing)}"
    return ok, detail


def _bad_value(v) -> bool:
    return v is None or (isinstance(v, str) and A.is_junk(v))


def gate_no_nulls(pincodes, localities, alias_index):
    bad = []
    for pin, r in pincodes.items():
        for k, v in r.items():
            if _bad_value(v):
                bad.append(f"{pin}.{k}")
            elif k == "offices":
                if not v or any(_bad_value(o) for o in v):
                    bad.append(f"{pin}.offices")
            elif k == "districts":
                if any(_bad_value(x) for d in v for x in d.values()):
                    bad.append(f"{pin}.districts")
            elif k in ("city_aliases", "former_districts"):
                if not v or any(_bad_value(x) for x in v):
                    bad.append(f"{pin}.{k}")
    for pin, names in localities.items():
        if not names or any(_bad_value(n) for n in names):
            bad.append(f"localities.{pin}")
    for state, m in alias_index.items():
        if any(_bad_value(x) for kv in m.items() for x in kv):
            bad.append(f"district_aliases.{state}")
    return not bad, f"{len(bad)} null, empty or junk values" + (f": {_few(bad)}" if bad else "")


def gate_prefix_rule(pincodes, allowlist):
    violations = {p: r["state"] for p, r in pincodes.items()
                  if A.prefix_violation(p, r["state"])}
    unlisted = [f"{p} ({s})" for p, s in sorted(violations.items())
                if not (allowlist.get(p, {}).get("reason") and allowlist[p].get("state") == s)]
    ok = len(violations) <= MAX_PREFIX_VIOLATIONS and not unlisted
    detail = f"{len(violations)} violations (limit {MAX_PREFIX_VIOLATIONS}); " \
             f"{len(unlisted)} not allow-listed"
    if unlisted:
        detail += f": {_few(unlisted, 10)}"
    return ok, detail


def gate_districts(pincodes, table, report, lineage=None):
    bad = set()
    wrong_former = []
    for pin, r in pincodes.items():
        pairs = [(r.get("state"), r.get("district"))]
        pairs += [(x.get("state"), x.get("district")) for x in r.get("districts", [])]
        former = r.get("former_districts")
        if isinstance(former, list):
            pairs += [(r.get("state"), d) for d in former]
        for s, d in pairs:
            if table.resolve(s, d) != d:
                bad.add(f"{s} / {d}")
        # former_districts must be exactly what the sourced lineage entries say.
        if lineage is not None and (former or []) != lineage.parents(r.get("state"),
                                                                     r.get("district")):
            wrong_former.append(pin)
    problems = list(table.problems)
    if lineage is not None:
        problems += lineage.problems
    if wrong_former:
        problems.append("former_districts differs from the sourced lineage entries on "
                        f"{len(wrong_former)} records: {_few(wrong_former)}")
    if report:
        unresolved = report["input"].get("unresolved_district_labels", {})
        unresolved_states = report["input"].get("unresolved_state_labels", {})
        problems += [f"input district label not in the table: {k}" for k in unresolved]
        problems += [f"input state label not in the table: {k}" for k in unresolved_states]
        lgd = report.get("lgd")
        if lgd:
            problems += [f"not in the supplied LGD list: {k}" for k in lgd["our_districts_not_in_lgd"]]
    ok = not bad and not problems
    n = len({(r["state"], r["district"]) for r in pincodes.values()})
    detail = f"{n} districts; {len(bad)} do not resolve"
    if bad:
        detail += f": {_few(sorted(bad))}"
    if problems:
        detail += f"; {len(problems)} table problems: {_few(problems)}"
    return ok, detail


def gate_india_box(pincodes):
    bad = []
    for pin, r in pincodes.items():
        if not (len(pin) == 6 and pin.isdigit() and pin[0] != "0"):
            bad.append(f"{pin} (malformed)")
        lat, lon = r.get("latitude"), r.get("longitude")
        if isinstance(lat, (int, float)) and isinstance(lon, (int, float)) \
                and not B.in_box(lat, lon, A.INDIA_BOX):
            bad.append(f"{pin} ({lat}, {lon})")
    return not bad, f"{len(bad)} outside India's box" + (f": {_few(bad)}" if bad else "")


def gate_centroids(pincodes):
    n = sum(1 for r in pincodes.values() if "latitude" in r and "longitude" in r)
    cov = n / len(pincodes) if pincodes else 0.0
    return cov >= MIN_CENTROID_COVERAGE, \
        f"{n:,} of {len(pincodes):,} keys carry a centroid ({100 * cov:.2f}%; minimum 99%)"


def gate_schema(pincodes, localities, baseline):
    bad = []
    allowed = set(REQUIRED_KEYS) | set(OPTIONAL_KEYS)
    for pin, r in pincodes.items():
        if not isinstance(r, dict):
            bad.append(f"{pin}: not an object")
            continue
        for k, t in REQUIRED_KEYS.items():
            if not isinstance(r.get(k), t):
                bad.append(f"{pin}.{k}: missing or not {t.__name__}")
        for k in r:
            if k not in allowed:
                bad.append(f"{pin}.{k}: unknown key")
            elif k in OPTIONAL_KEYS and type(r[k]) is not OPTIONAL_KEYS[k]:
                bad.append(f"{pin}.{k}: not {OPTIONAL_KEYS[k].__name__}")
        if r.get("pincode") != pin:
            bad.append(f"{pin}: 'pincode' field differs from the key")
        if ("latitude" in r) != ("longitude" in r):
            bad.append(f"{pin}: latitude without longitude")
        if isinstance(r.get("offices"), list) and not all(isinstance(o, str) for o in r["offices"]):
            bad.append(f"{pin}.offices: non-string")
        for k in ("city_aliases", "former_districts"):
            if k in r and not (isinstance(r[k], list) and r[k]
                               and all(isinstance(a, str) for a in r[k])):
                bad.append(f"{pin}.{k}: not a non-empty list of strings")
        for x in r.get("districts", []) if isinstance(r.get("districts"), list) else []:
            if not (isinstance(x, dict) and isinstance(x.get("district"), str)
                    and isinstance(x.get("state"), str) and type(x.get("offices")) is int):
                bad.append(f"{pin}.districts: malformed entry")
    for pin, names in localities.items():
        if pin not in pincodes:
            bad.append(f"localities.{pin}: not a pincode key")
        if not (isinstance(names, list) and all(isinstance(n, str) and n == n.lower() for n in names)
                and names == sorted(set(names))):
            bad.append(f"localities.{pin}: not a sorted list of unique lower-case names")
    compared = "no shipped table compared"
    if baseline is not None:
        old_types: dict[str, set] = {}
        for r in baseline.values():
            for k, v in r.items():
                if v is not None:
                    old_types.setdefault(k, set()).add(type(v))
        new_types: dict[str, set] = {}
        for r in pincodes.values():
            for k, v in r.items():
                new_types.setdefault(k, set()).add(type(v))
        for k, types in sorted(old_types.items()):
            if k not in new_types:
                bad.append(f"key {k!r} of the shipped table is gone")
            elif not new_types[k] <= types:
                bad.append(f"key {k!r} changed type")
        compared = f"shipped keys {sorted(old_types)} all present with the same types"
    return not bad, (compared if not bad else f"{len(bad)} problems: {_few(bad)}")


def gate_manifest(out_dir: Path, input_path: Path):
    bad = []
    path = out_dir / "SOURCES.json"
    if not path.exists():
        return False, "SOURCES.json is missing"
    m = json.loads(path.read_text(encoding="utf-8"))
    for f in ("build_script", "build_script_version", "sources", "files"):
        if not m.get(f):
            bad.append(f"missing {f}")
    input_sha = _sha(input_path)
    for src in m.get("sources") or []:
        for f in MANIFEST_SOURCE_FIELDS:
            if src.get(f) in (None, "", 0):
                bad.append(f"source: missing {f}")
        if src.get("input_sha256") != input_sha:
            bad.append("source: input_sha256 does not match the input file")
    files = m.get("files") or {}
    on_disk = {p.name for p in out_dir.glob("*.json")} - {"SOURCES.json", "BUILD_REPORT.json"}
    for name in sorted(on_disk - set(files)):
        bad.append(f"{name}: data file without a manifest entry")
    for name in B.DATA_FILES:
        entry = files.get(name)
        if entry is None:
            bad.append(f"{name}: no manifest entry")
            continue
        for f in MANIFEST_FILE_FIELDS:
            if entry.get(f) in (None, "", 0):
                bad.append(f"{name}: missing {f}")
        target = out_dir / name
        if not target.exists():
            bad.append(f"{name}: file missing")
        elif entry.get("sha256") != _sha(target) or entry.get("bytes") != target.stat().st_size:
            bad.append(f"{name}: sha256 or size does not match the file")
        if entry.get("input_sha256") != input_sha:
            bad.append(f"{name}: input_sha256 does not match the input file")
    return not bad, (f"{len(B.DATA_FILES)} data files covered, hashes match"
                     if not bad else f"{len(bad)} problems: {_few(bad)}")


def gate_city_names(pincodes, metro, allowlist):
    """No city may be a compass or administrative fragment.

    Fails for a city (or a city alias) made only of such words ("North",
    "South East", "Urban"), for a city that is a metro name with such a word
    before or after it ("Mumbai Suburban", "South Delhi"), and for a
    city_source outside cities.SOURCES. A value of the second kind passes when
    'State / City' is in city_allowlist.json with a reason and the record's
    city_source is 'district'; a bare fragment never passes.
    """
    names = metro.names()
    bad: dict[str, int] = {}
    allowed: dict[str, int] = {}
    for pin, r in pincodes.items():
        src, state, city = r.get("city_source"), r.get("state"), r.get("city")
        if src not in C.SOURCES:
            bad[f"city_source {src!r}"] = bad.get(f"city_source {src!r}", 0) + 1
        why = C.fragment_problem(city if isinstance(city, str) else None, names)
        if why:
            label = f"{state} / {city}"
            entry = allowlist.get(label) or {}
            reason = entry.get("reason")
            if (not C.is_bare_fragment(city) and src == "district"
                    and isinstance(reason, str) and reason.strip()):
                allowed[label] = allowed.get(label, 0) + 1
            else:
                bad[label] = bad.get(label, 0) + 1
        for a in r.get("city_aliases") or []:
            if not isinstance(a, str) or C.is_bare_fragment(a):
                bad[f"{state} / alias {a!r}"] = bad.get(f"{state} / alias {a!r}", 0) + 1
    detail = (f"{len({(r.get('state'), r.get('city')) for r in pincodes.values()}):,} distinct "
              f"cities; {sum(bad.values())} records with a fragment for a city")
    if bad:
        detail += ": " + _few([f"{k} ({n})" for k, n in sorted(bad.items())], 12)
    if allowed:
        detail += "; allow-listed with a reason: " + _few(
            [f"{k} ({n})" for k, n in sorted(allowed.items())], 12)
    return not bad, detail


def gate_deterministic(out_dir: Path, input_path: Path, table, overrides, metro, lineage=None):
    m = json.loads((out_dir / "SOURCES.json").read_text(encoding="utf-8"))
    src = m["sources"][0]
    differing = []
    with tempfile.TemporaryDirectory() as tmp:
        B.build(input_path, Path(tmp), retrieved=src["retrieved"], source_name=src["name"],
                source_url=src["url"], obtained_via=src["obtained_via"],
                snapshot=src.get("snapshot"), table=table, overrides=overrides, metro=metro,
                lineage=lineage)
        for name in B.DATA_FILES + ("SOURCES.json",):
            if (Path(tmp) / name).read_bytes() != (out_dir / name).read_bytes():
                differing.append(name)
    return not differing, ("second run is byte-identical" if not differing
                           else f"differs on a second run: {differing}")


def run_gates(out_dir, input_path, *, baseline_path=None, table=None, allowlist=None,
              overrides=None, metro=None, city_allowlist=None, lineage=None) -> list[dict]:
    """Run all eleven gates. Returns [{"id", "name", "passed", "detail"}, ...]."""
    out_dir, input_path = Path(out_dir), Path(input_path)
    table = table or A.load_district_table()
    allowlist = A.load_prefix_allowlist() if allowlist is None else allowlist
    overrides = A.load_overrides() if overrides is None else overrides
    metro = C.load_metro_map(table=table) if metro is None else metro
    city_allowlist = C.load_city_allowlist() if city_allowlist is None else city_allowlist
    lineage = A.load_district_lineage(table=table) if lineage is None else lineage

    def load(name):
        return json.loads((out_dir / name).read_text(encoding="utf-8"))

    pincodes, localities = load("pincodes.json"), load("localities.json")
    alias_index = load("district_aliases.json")
    report = load("BUILD_REPORT.json") if (out_dir / "BUILD_REPORT.json").exists() else None
    baseline = None
    if baseline_path is not None and Path(baseline_path).exists():
        baseline = json.loads(Path(baseline_path).read_text(encoding="utf-8"))
    checks = [
        ("key-count", lambda: gate_key_count(pincodes, input_path)),
        ("states", lambda: gate_states(pincodes)),
        ("no-nulls", lambda: gate_no_nulls(pincodes, localities, alias_index)),
        ("prefix-rule", lambda: gate_prefix_rule(pincodes, allowlist)),
        ("districts", lambda: gate_districts(pincodes, table, report, lineage)),
        ("india-box", lambda: gate_india_box(pincodes)),
        ("centroids", lambda: gate_centroids(pincodes)),
        ("schema", lambda: gate_schema(pincodes, localities, baseline)),
        ("manifest", lambda: gate_manifest(out_dir, input_path)),
        ("deterministic", lambda: gate_deterministic(out_dir, input_path, table, overrides,
                                                     metro, lineage)),
        ("city-names", lambda: gate_city_names(pincodes, metro, city_allowlist)),
    ]
    results = []
    for i, (name, fn) in enumerate(checks, 1):
        try:
            ok, detail = fn()
        except (Exception, SystemExit) as exc:  # a gate that cannot run has failed
            ok, detail = False, f"could not run: {type(exc).__name__}: {exc}"
        results.append({"id": i, "name": name, "passed": bool(ok), "detail": detail})
    return results


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Run the eleven directory build gates.")
    ap.add_argument("--out-dir", required=True, help="directory written by build.py")
    ap.add_argument("--input", required=True, help="the input file the build read")
    ap.add_argument("--baseline", default=str(B.PACKAGE_DATA / "pincodes.json"),
                    help="shipped pincodes.json for the schema gate ('none' to skip)")
    args = ap.parse_args(argv)
    results = run_gates(args.out_dir, args.input,
                        baseline_path=None if args.baseline == "none" else args.baseline)
    for r in results:
        print(f"{'PASS' if r['passed'] else 'FAIL'}  gate {r['id']:>2} {r['name']:<14} {r['detail']}")
    failed = [r for r in results if not r["passed"]]
    print(f"{len(results) - len(failed)} of {len(results)} gates passed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
