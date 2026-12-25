"""Rebuild the pincode directory from ONE public input file.

Input: the India Post "All India Pincode Directory" CSV (optionally gzipped),
one row per post office, with the columns

    circlename, regionname, divisionname, officename, pincode, officetype,
    delivery, district, statename, latitude, longitude

Output, written to --out-dir:

    pincodes.json          pincode -> record (same schema as today, keys added:
                           city_source, city_aliases, towns, districts,
                           ambiguous, former_districts)
    localities.json        pincode -> sorted lower-case office names
    district_aliases.json  state -> {old or variant district name -> canonical}
    SOURCES.json           provenance manifest for the three files above
    BUILD_REPORT.json      the numbers printed at the end of the run

Rules (see docs/DIRECTORY_BUILD.md):

  * state and district are chosen by MAJORITY VOTE over the delivery offices
    of a pincode, never by first row;
  * state names are normalised to the 36 current states and union territories;
  * districts resolve through the closed reference list and the alias and
    rename overlay in this directory, always keyed by (state, district);
  * `city` comes from the metro map, else from the pincode's head office when
    its postal division carries its name, else it is the district name;
    `city_source` says which (scripts/directory/cities.py); `towns` lists
    the towns whose head office sits at the pincode and that are not its city;
  * `former_districts` lists the district(s) the record's district was carved
    out of, for the sourced entries of district_lineage.json only;
  * centroids are the per-pincode median of the directory's own office
    coordinates, after rejecting points outside India, outside the pincode's
    state extent or far from the pincode's other offices.

Standard library only. The script never touches the network and reads nothing
except the files named on the command line and the tables beside it.

Usage:
    python3 scripts/directory/build.py --input pincode.csv \
        --retrieved 2026-12-24 --out-dir /some/dir/outside/the/repo
"""
from __future__ import annotations

import argparse
import collections
import csv
import difflib
import gzip
import hashlib
import io
import json
import math
import re
import statistics
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import aliases as A  # noqa: E402
import cities as C  # noqa: E402

BUILD_SCRIPT = "scripts/directory/build.py"
BUILD_VERSION = "1.5.1"
REPO_ROOT = Path(__file__).resolve().parents[2]
PACKAGE_DATA = REPO_ROOT / "bharataddress" / "data"

OFFICIAL_NAME = "All India Pincode Directory till last month"
OFFICIAL_URL = "https://www.data.gov.in/resource/all-india-pincode-directory-till-last-month"
LICENCE_NAME = "Government Open Data License - India (GODL-India)"
LICENCE_URL = "https://www.data.gov.in/Godl"

DATA_FILES = ("pincodes.json", "localities.json", "district_aliases.json")
REQUIRED_COLUMNS = ("officename", "pincode", "delivery", "district", "statename",
                    "latitude", "longitude")
COLUMN_ALIASES = {"districtname": "district", "state": "statename",
                  "circle": "circlename"}

# Centroid settings.
MAX_SPREAD_KM = 50.0      # an office further than this from the median is dropped
NEIGHBOUR_KM = 100.0      # used only when a pincode's own offices disagree
NEIGHBOUR_MIN_N = 3
NEIGHBOUR_REJECT_KM = 200.0  # a centroid this far from its sorting district is not trusted
EXTENT_MARGIN_DEG = 0.5   # padding added around a state's extent
EXTENT_TRIM_MIN_N = 100   # below this many pincodes, use min/max instead of fences
EXTENT_FENCE = 3.0        # Tukey "far out" fence multiplier
AMBIGUOUS_SHARE = 0.9

_OFFICE_SUFFIX = re.compile(r"\s+(?:B\.?\s?O|S\.?\s?O|H\.?\s?O|G\.?\s?P\.?\s?O|P\.?\s?O)\.?\s*$",
                            re.IGNORECASE)


# --------------------------------------------------------------------------
# helpers

def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def dump_json(obj) -> bytes:
    return json.dumps(obj, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def display_label(label: str) -> str:
    """Readable form of a label that did not resolve (it fails a gate anyway)."""
    s = re.sub(r"\s+", " ", (label or "").strip())
    return s.title().replace(" And ", " and ") if s.upper() == s else s


def clean_office_name(name: str) -> str:
    s = re.sub(r"\s+", " ", (name or "").strip())
    stripped = _OFFICE_SUFFIX.sub("", s).strip()
    return stripped or s


def haversine_km(lat1, lon1, lat2, lon2) -> float:
    r = math.radians
    h = (math.sin(r(lat2 - lat1) / 2) ** 2
         + math.cos(r(lat1)) * math.cos(r(lat2)) * math.sin(r(lon2 - lon1) / 2) ** 2)
    return 2 * 6371.0 * math.asin(math.sqrt(h))


def in_box(lat: float, lon: float, box) -> bool:
    return box[0] <= lat <= box[1] and box[2] <= lon <= box[3]


def parse_coord(lat_text: str, lon_text: str):
    """(lat, lon, status). status: ok | missing | unparseable | transposed | outside."""
    lt, ln = (lat_text or "").strip(), (lon_text or "").strip()
    if A.is_junk(lt) or A.is_junk(ln):
        return None, None, "missing"
    try:
        lat, lon = float(lt), float(ln)
    except ValueError:
        return None, None, "unparseable"
    if not (math.isfinite(lat) and math.isfinite(lon)):
        return None, None, "unparseable"
    if in_box(lat, lon, A.INDIA_BOX):
        return lat, lon, "ok"
    if in_box(lon, lat, A.INDIA_BOX):
        return None, None, "transposed"  # rejected, counted separately
    return None, None, "outside"


def open_text(path: Path):
    if str(path).endswith(".gz"):
        return io.TextIOWrapper(gzip.open(path, "rb"), encoding="utf-8-sig",
                                errors="replace", newline="")
    return open(path, encoding="utf-8-sig", errors="replace", newline="")


def normalise_header(header) -> list[str]:
    """Column names in lower case without punctuation, with known synonyms mapped."""
    out = []
    for h in header:
        k = re.sub(r"[^a-z]", "", h.lower())
        out.append(COLUMN_ALIASES.get(k, k))
    return out


def _top(counter) -> str:
    """Most common key; ties broken by the key itself, never by input order."""
    return min(counter.items(), key=lambda kv: (-kv[1], kv[0]))[0]


def percentile(sorted_values, q: float) -> float:
    return sorted_values[int(q * (len(sorted_values) - 1))]


# --------------------------------------------------------------------------
# reading

def read_directory(path: Path, table: A.DistrictTable):
    """Read the input once. Returns (pins, stats).

    pins[pincode] = {"rows": [(state, district, is_delivery)], "offices": set,
                     "coords": [(lat, lon)], "n": int,
                     "head_offices": {(cleaned name, division name)}}

    The office type and division columns are optional: without them no
    head office is seen and the city rule has one step fewer.
    """
    stats = collections.Counter()
    unresolved_states = collections.Counter()
    unresolved_districts = collections.Counter()
    pins: dict[str, dict] = {}
    with open_text(path) as f:
        reader = csv.reader(f)
        try:
            header = next(reader)
        except StopIteration:
            raise SystemExit(f"{path}: empty input")
        cols = normalise_header(header)
        missing = [c for c in REQUIRED_COLUMNS if c not in cols]
        if missing:
            raise SystemExit(f"{path}: missing column(s) {missing}; found {header}")
        ix = {c: cols.index(c) for c in REQUIRED_COLUMNS}
        width = max(ix.values()) + 1
        type_ix = cols.index("officetype") if "officetype" in cols else None
        division_ix = cols.index("divisionname") if "divisionname" in cols else None
        stats["head_office_columns_present"] = int(type_ix is not None and division_ix is not None)
        for raw in reader:
            if not raw or all(not c.strip() for c in raw):
                continue
            stats["rows"] += 1
            if len(raw) < width:
                stats["rows_short"] += 1
                continue
            pin = raw[ix["pincode"]].strip()
            if not (len(pin) == 6 and pin.isdigit() and pin[0] != "0"):
                stats["rows_bad_pincode"] += 1
                continue
            e = pins.get(pin)
            if e is None:
                e = pins[pin] = {"rows": [], "offices": set(), "coords": [], "n": 0,
                                 "seen": set(), "head_offices": set()}
            e["n"] += 1
            office = clean_office_name(raw[ix["officename"]])
            if office and not A.is_junk(office):
                e["offices"].add(office)
            delivery = A.norm(raw[ix["delivery"]]) == "DELIVERY"
            if (type_ix is not None and division_ix is not None
                    and len(raw) > max(type_ix, division_ix)
                    and A.norm(raw[type_ix]) == "HO"):
                stats["rows_head_office"] += 1
                e["head_offices"].add((C.clean_head_office(raw[ix["officename"]]),
                                       raw[division_ix].strip()))
            stats["rows_delivery" if delivery else "rows_non_delivery"] += 1

            lat, lon, cstat = parse_coord(raw[ix["latitude"]], raw[ix["longitude"]])
            stats["coord_" + cstat] += 1
            if cstat == "ok":
                e["coords"].append((lat, lon))

            state_raw, district_raw = raw[ix["statename"]], raw[ix["district"]]
            if A.is_junk(state_raw) or A.is_junk(district_raw):
                stats["rows_junk_state_or_district"] += 1
                continue
            state = A.canonical_state(state_raw)
            if state is None:
                unresolved_states[A.norm(state_raw)] += 1
                continue
            district = table.resolve(state, district_raw)
            if district is None:
                for successor in A.STATE_SUCCESSORS.get(state, ()):
                    moved = table.resolve(successor, district_raw)
                    if moved is not None:
                        state, district = successor, moved
                        stats["rows_moved_to_successor_state"] += 1
                        break
            if district is None:
                unresolved_districts[f"{state} / {A.norm(district_raw)}"] += 1
                district = display_label(district_raw)
            # The same office listed twice must not vote twice.
            vote_key = (office.lower(), state, district, delivery)
            if vote_key in e["seen"]:
                stats["rows_duplicate_office"] += 1
                continue
            e["seen"].add(vote_key)
            e["rows"].append((state, district, delivery))
    stats_out = dict(sorted(stats.items()))
    stats_out["unresolved_state_labels"] = dict(sorted(unresolved_states.items()))
    stats_out["unresolved_district_labels"] = dict(sorted(unresolved_districts.items()))
    return pins, stats_out


# --------------------------------------------------------------------------
# voting and centroids

def vote(rows):
    """Majority vote. Returns None when no row is usable."""
    delivery_rows = [r for r in rows if r[2]]
    used = delivery_rows or rows
    if not used:
        return None
    pairs = collections.Counter((s, d) for s, d, _ in used)
    states = collections.Counter()
    for (s, _d), n in pairs.items():
        states[s] += n
    state = _top(states)
    district = _top(collections.Counter({d: n for (s, d), n in pairs.items() if s == state}))
    total = sum(pairs.values())
    share = pairs[(state, district)] / total
    listing = [{"district": d, "state": s, "offices": n}
               for (s, d), n in sorted(pairs.items(), key=lambda kv: (-kv[1], kv[0]))]
    return {
        "state": state, "district": district, "share": share,
        "n_states": len(states), "listing": listing,
        "fallback": not delivery_rows,
        "ambiguous": share < AMBIGUOUS_SHARE or len(states) > 1,
    }


def state_extents(pins, winners) -> dict[str, tuple]:
    """Bounding box per state, derived from the input's own coordinates.

    Office coordinates are noisy (several per cent sit in the wrong state, and
    some placeholder values repeat), so the box is built from per-pincode
    medians and, where a state has enough pincodes, from Tukey fences
    (quartiles widened by three times the interquartile range) rather than from
    the minimum and maximum. Small states and territories keep minimum and
    maximum because several are made of scattered enclaves. A margin is added.
    """
    by_state: dict[str, list] = collections.defaultdict(list)
    for pin, e in pins.items():
        w = winners.get(pin)
        if w and w["n_states"] == 1 and e["coords"]:
            by_state[w["state"]].append((statistics.median(p[0] for p in e["coords"]),
                                         statistics.median(p[1] for p in e["coords"])))
    out = {}
    for state, pts in by_state.items():
        box = []
        for axis in (0, 1):
            vals = sorted(p[axis] for p in pts)
            lo, hi = vals[0], vals[-1]
            if len(vals) >= EXTENT_TRIM_MIN_N:
                q1, q3 = percentile(vals, 0.25), percentile(vals, 0.75)
                lo = max(lo, q1 - EXTENT_FENCE * (q3 - q1))
                hi = min(hi, q3 + EXTENT_FENCE * (q3 - q1))
            box += [lo - EXTENT_MARGIN_DEG, hi + EXTENT_MARGIN_DEG]
        out[state] = tuple(box)
    return out


def centroid(coords, extent, counts):
    """(median of the accepted points or None, points left after the extent check)."""
    pts = coords
    if extent is not None:
        kept = [p for p in pts if in_box(p[0], p[1], extent)]
        counts["coord_rejected_outside_state_extent"] += len(pts) - len(kept)
        pts = kept
    if not pts:
        return None, pts
    lat, lon = statistics.median(p[0] for p in pts), statistics.median(p[1] for p in pts)
    near = [p for p in pts if haversine_km(lat, lon, p[0], p[1]) <= MAX_SPREAD_KM]
    if not near:
        return None, pts  # the offices disagree; see centroid_from_neighbours
    counts["coord_rejected_far_from_other_offices"] += len(pts) - len(near)
    if len(near) != len(pts):
        lat = statistics.median(p[0] for p in near)
        lon = statistics.median(p[1] for p in near)
    return (round(lat, 5), round(lon, 5)), pts


def centroid_from_neighbours(pts, neighbours, counts):
    """Settle a pincode whose own offices disagree.

    `neighbours` holds the centroids already accepted for pincodes with the
    same first three digits (one sorting district). The points within
    NEIGHBOUR_KM of the median of those centroids are kept.
    """
    if len(neighbours) < NEIGHBOUR_MIN_N:
        return None
    lat = statistics.median(p[0] for p in neighbours)
    lon = statistics.median(p[1] for p in neighbours)
    near = [p for p in pts if haversine_km(lat, lon, p[0], p[1]) <= NEIGHBOUR_KM]
    counts["coord_rejected_far_from_other_offices"] += len(pts) - len(near)
    if not near:
        return None
    return (round(statistics.median(p[0] for p in near), 5),
            round(statistics.median(p[1] for p in near), 5))


# --------------------------------------------------------------------------
# build

def override_fallback_district(pin: str, state: str, votes: dict, skip) -> tuple[str, str, dict]:
    """District for an override whose district could not be verified.

    The plurality district among the other pincodes that share the first
    four digits and that the vote placed in `state` (one vote per pincode,
    ties broken alphabetically); the first three digits when no pincode
    shares four. `votes` holds the winners before any override, and the
    overridden pincodes (`skip`) do not vote. Returns (district, prefix,
    {district: pincodes}). This is a placeholder, not evidence: the record is
    flagged `ambiguous` and listed in the build report.
    """
    for width in (4, 3):
        tally = collections.Counter(
            w["district"] for other, w in votes.items()
            if w is not None and other not in skip and other[:width] == pin[:width]
            and w["state"] == state)
        if tally:
            return _top(tally), pin[:width], dict(sorted(tally.items()))
    raise SystemExit(f"pincode_overrides.json: {pin}: district_unverified is set and no "
                     f"neighbouring pincode with prefix {pin[:3]} is in {state}")


def apply_overrides(winners: dict, overrides: dict, table: A.DistrictTable) -> tuple[int, dict]:
    """Apply the reviewed corrections. Returns (applied, unverified).

    An entry gives `state`, `reason`, `source`, `reviewed` and either a
    canonical `district` or `"district_unverified": true` (never both): the
    district then comes from override_fallback_district().
    """
    applied = 0
    unverified: dict[str, dict] = {}
    before = {pin: (None if w is None else {"state": w["state"], "district": w["district"]})
              for pin, w in winners.items()}
    for pin, o in sorted(overrides.items()):
        missing = [f for f in ("state", "reason", "source", "reviewed") if not o.get(f)]
        flag = o.get("district_unverified", False)
        if missing or o["state"] not in A.STATES or type(flag) is not bool:
            raise SystemExit(f"pincode_overrides.json: {pin}: incomplete entry or a name "
                             f"that is not canonical (missing {missing})")
        if flag == ("district" in o):
            raise SystemExit(f"pincode_overrides.json: {pin}: give a canonical 'district' or "
                             "'district_unverified': true, not both and not neither")
        if not flag and table.resolve(o["state"], o["district"]) != o["district"]:
            raise SystemExit(f"pincode_overrides.json: {pin}: incomplete entry or a name "
                             f"that is not canonical (missing {missing})")
        w = winners.get(pin)
        if w is None:
            continue
        if flag:
            district, prefix, tally = override_fallback_district(pin, o["state"], before,
                                                                 overrides)
            unverified[pin] = {"state": o["state"], "district": district, "prefix": prefix,
                               "neighbours": tally}
            w["ambiguous"] = True
        else:
            district = o["district"]
        w["state"], w["district"] = o["state"], district
        applied += 1
    return applied, unverified


def build_tables(input_path: Path, table: A.DistrictTable, overrides: dict | None = None,
                 metro: C.MetroMap | None = None, lineage: A.DistrictLineage | None = None):
    lineage = lineage or A.load_district_lineage(table=table)
    if lineage.problems:
        raise SystemExit("district_lineage.json is inconsistent:\n  "
                         + "\n  ".join(lineage.problems))
    metro = metro or C.load_metro_map(table=table)
    if metro.problems:
        raise SystemExit("metro_cities.json is inconsistent:\n  " + "\n  ".join(metro.problems))
    old_names = C.district_old_names(table)
    pins, stats = read_directory(input_path, table)
    winners = {pin: vote(e["rows"]) for pin, e in pins.items()}
    n_overridden, unverified_overrides = apply_overrides(winners, overrides or {}, table)
    extents = state_extents(pins, winners)
    counts = collections.Counter()
    pincodes: dict[str, dict] = {}
    localities: dict[str, list] = {}
    dropped = []
    centroids: dict[str, tuple] = {}
    undecided: dict[str, list] = {}
    # Office names per district, for the head-office step of the city rule.
    district_offices: dict[tuple[str, str], set] = collections.defaultdict(set)
    for pin, e in pins.items():
        w = winners[pin]
        if w is not None:
            district_offices[(w["state"], w["district"])].update(A.norm(o) for o in e["offices"])
    ho_prefixes = C.head_office_prefixes({pin: e["head_offices"] for pin, e in pins.items()})
    for pin in sorted(pins):
        e, w = pins[pin], winners[pin]
        if w is None:
            dropped.append(pin)
            continue
        offices = sorted(e["offices"])
        city, city_source, city_aliases = C.choose_city(
            pin, w["state"], w["district"], e["head_offices"], metro, table, old_names,
            district_offices[(w["state"], w["district"])])
        rec = {"pincode": pin, "district": w["district"], "city": city,
               "city_source": city_source}
        if city_aliases:
            rec["city_aliases"] = city_aliases
        towns = C.head_office_towns(pin, city, city_source, city_aliases, e["head_offices"],
                                    ho_prefixes)
        if towns:
            rec["towns"] = towns
            counts["records_with_towns"] += 1
        rec["state"] = w["state"]
        rec["offices"] = offices
        counts["city_source_" + city_source] += 1
        c, left = centroid(e["coords"], extents.get(w["state"]), counts)
        if c is not None:
            centroids[pin] = c
        elif left:
            undecided[pin] = left
        if len(w["listing"]) > 1:
            rec["districts"] = w["listing"]
        if w["ambiguous"]:
            rec["ambiguous"] = True
        # Parents of a district created by a split. Sourced entries only; an
        # unverified entry is counted and nothing is written for it.
        former = lineage.parents(w["state"], w["district"])
        if former:
            rec["former_districts"] = former
            counts["lineage_records_with_former_districts"] += 1
        elif lineage.parents(w["state"], w["district"], include_unverified=True):
            counts["lineage_records_withheld_unverified"] += 1
        pincodes[pin] = rec
        names = sorted({o.lower() for o in offices})
        if names:
            localities[pin] = names
        counts["pincodes_vote_fell_back_to_non_delivery_offices"] += w["fallback"]
        counts["pincodes_multi_district"] += len(w["listing"]) > 1
        counts["pincodes_multi_state"] += w["n_states"] > 1
        counts["pincodes_top_share_below_0_9"] += w["share"] < AMBIGUOUS_SHARE
        counts["pincodes_ambiguous"] += w["ambiguous"]
    by_prefix: dict[str, list] = collections.defaultdict(list)
    for pin, c in centroids.items():
        by_prefix[pin[:3]].append(c)
    for pin, left in undecided.items():
        c = centroid_from_neighbours(left, by_prefix.get(pin[:3], ()), counts)
        if c is None:
            counts["pincodes_no_centroid_offices_disagree"] += 1
        else:
            counts["pincodes_centroid_settled_by_neighbouring_pincodes"] += 1
            centroids[pin] = c
    # Last check: a centroid far from the rest of its sorting district is
    # recomputed from the offices that do sit there, or withheld.
    region = {k: (statistics.median(c[0] for c in v), statistics.median(c[1] for c in v))
              for k, v in sorted(by_prefix.items()) if len(v) >= NEIGHBOUR_MIN_N}
    for pin in sorted(centroids):
        mid = region.get(pin[:3])
        if mid is None or haversine_km(*mid, *centroids[pin]) <= NEIGHBOUR_REJECT_KM:
            continue
        own = [p for p in pins[pin]["coords"]
               if haversine_km(*mid, p[0], p[1]) <= NEIGHBOUR_KM]
        if own:
            counts["pincodes_centroid_settled_by_neighbouring_pincodes"] += 1
            centroids[pin] = (round(statistics.median(p[0] for p in own), 5),
                              round(statistics.median(p[1] for p in own), 5))
        else:
            counts["pincodes_no_centroid_far_from_sorting_district"] += 1
            del centroids[pin]
    for pin, rec in pincodes.items():
        if pin in centroids:
            # Rebuild the record so that the key order stays stable.
            extra = {k: rec.pop(k) for k in ("districts", "ambiguous", "former_districts")
                     if k in rec}
            rec["latitude"], rec["longitude"] = centroids[pin]
            rec.update(extra)
    stats["input_distinct_pincodes"] = len(pins)
    stats["pincodes_overridden"] = n_overridden
    stats["overrides_district_unverified"] = unverified_overrides
    stats["dropped_no_usable_state_or_district"] = len(dropped)
    stats["dropped_pincodes"] = dropped
    stats.update(sorted(counts.items()))
    return pincodes, localities, stats


def attribution(snapshot: str | None, retrieved: str) -> str:
    """The GODL-India attribution statement, in the licence's own template.

    It always names the official publication. The year and the day/month are
    those of the snapshot when its date is known; they are never guessed from
    the download date.
    """
    if snapshot:
        year, day_month = snapshot[:4], f"{snapshot[8:10]}/{snapshot[5:7]}"
    else:
        year = "year of publication not recorded"
        day_month = f"date of publication not recorded (retrieved {retrieved})"
    return ("Department of Posts, Ministry of Communications, Government of India, "
            f"{year}, {OFFICIAL_NAME}, Open Government Data (OGD) Platform India, "
            f"{day_month}, {OFFICIAL_URL}. Published under Government Open Data License - "
            f"India: {LICENCE_URL}")


def compare_with_baseline(pincodes: dict, baseline: dict, table: A.DistrictTable) -> dict:
    old_keys, new_keys = set(baseline), set(pincodes)
    shared = sorted(old_keys & new_keys)
    state_cls = collections.Counter()
    state_pairs = collections.Counter()
    dist_cls = collections.Counter()
    for pin in shared:
        old, new = baseline[pin], pincodes[pin]
        o_state = A.canonical_state(old.get("state"))
        if old.get("state") == new["state"]:
            state_cls["same"] += 1
        elif o_state == new["state"]:
            state_cls["label_only"] += 1
        else:
            state_cls["junk_to_state" if o_state is None else "different_state"] += 1
            state_pairs[f"{old.get('state')} -> {new['state']}"] += 1
        o_d, n_d = old.get("district") or "", new["district"]
        listed = {A.key(x["district"]) for x in new.get("districts", [])}
        resolved = {table.resolve(s, o_d) for s in {new["state"], o_state} if s}
        if A.is_junk(o_d):
            dist_cls["old_value_junk"] += 1
        elif A.key(o_d) == A.key(n_d):
            dist_cls["same"] += 1
        elif n_d in resolved:
            dist_cls["rename_or_alias"] += 1
        elif A.key(o_d) in listed or (resolved - {None}) & {x["district"] for x in new.get("districts", [])}:
            dist_cls["old_is_minority_district_of_multi_district_pincode"] += 1
        elif difflib.SequenceMatcher(None, A.key(o_d), A.key(n_d)).ratio() >= 0.8:
            dist_cls["spelling_variant"] += 1
        else:
            dist_cls["different_district"] += 1
    city_changed = sum(1 for pin in shared
                       if A.key(baseline[pin].get("city")) != A.key(pincodes[pin]["city"]))
    city_cls = collections.Counter()
    for pin in shared:
        old_city, new = baseline[pin].get("city"), pincodes[pin]
        if A.is_junk(old_city) or A.key(old_city) == "":
            city_cls["old_value_junk"] += 1
        elif A.key(old_city) == A.key(new["city"]):
            city_cls["same"] += 1
        elif A.key(old_city) in {A.key(a) for a in new.get("city_aliases", [])}:
            city_cls["old_name_is_now_an_alias"] += 1
        elif table.resolve(new["state"], old_city) == new["district"]:
            city_cls["old_value_is_the_district_under_another_name"] += 1
        else:
            city_cls["different"] += 1
    old_cent = sum(1 for v in baseline.values() if v.get("latitude") is not None)
    return {
        "baseline_keys": len(baseline),
        "shared": len(shared),
        "added": len(new_keys - old_keys),
        "removed": len(old_keys - new_keys),
        "added_sample": sorted(new_keys - old_keys)[:10],
        "removed_sample": sorted(old_keys - new_keys)[:10],
        "state_changes": dict(sorted(state_cls.items())),
        "state_change_pairs_top": dict(state_pairs.most_common(15)),
        "district_changes": dict(sorted(dist_cls.items())),
        "city_changed": city_changed,
        "city_changes": dict(sorted(city_cls.items())),
        "baseline_distinct_state_labels": len({v.get("state") for v in baseline.values()}),
        "baseline_centroids": old_cent,
    }


def check_lgd(pincodes: dict, lgd_path: Path, table: A.DistrictTable) -> dict:
    """Compare canonical districts with a Local Government Directory list.

    The file is a CSV with a state-name column and a district-name column
    (any header containing "state" and "name", and "district" and "name");
    a district-code column is optional. Alias entries apply to LGD names too.
    """
    with open_text(lgd_path) as f:
        reader = csv.DictReader(f)
        fields = reader.fieldnames or []

        def pick(word, also):
            for h in fields:
                low = h.lower()
                if word in low and also in low:
                    return h
            raise SystemExit(f"{lgd_path}: no column with {word!r} and {also!r} in {fields}")

        s_col, d_col = pick("state", "name"), pick("district", "name")
        lgd = set()
        unknown_state = 0
        for row in reader:
            state = A.canonical_state(row[s_col])
            if state is None:
                unknown_state += 1
                continue
            canon = table.resolve(state, row[d_col])
            lgd.add((state, canon if canon else "?" + A.key(row[d_col])))
    ours = {(r["state"], r["district"]) for r in pincodes.values()}
    return {
        "lgd_districts": len(lgd),
        "lgd_rows_with_unknown_state": unknown_state,
        "our_districts": len(ours),
        "our_districts_not_in_lgd": sorted(f"{s} / {d}" for s, d in ours - lgd),
        "lgd_districts_not_in_ours": sorted(f"{s} / {d.lstrip('?')}" for s, d in lgd - ours),
    }


def build(input_path: Path, out_dir: Path, *, retrieved: str,
          source_name: str = OFFICIAL_NAME, source_url: str = OFFICIAL_URL,
          obtained_via: str | None = None, snapshot: str | None = None,
          baseline_path: Path | None = None, lgd_path: Path | None = None,
          table: A.DistrictTable | None = None,
          overrides: dict | None = None,
          metro: C.MetroMap | None = None,
          lineage: A.DistrictLineage | None = None) -> dict:
    """Run the build and write every output file. Returns the build report."""
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", retrieved or ""):
        raise SystemExit("--retrieved must be an ISO date, YYYY-MM-DD")
    if snapshot and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", snapshot):
        raise SystemExit("--snapshot must be an ISO date, YYYY-MM-DD")
    table = table or A.load_district_table()
    if table.problems:
        raise SystemExit("alias tables are inconsistent:\n  " + "\n  ".join(table.problems))
    input_path, out_dir = Path(input_path), Path(out_dir)
    baseline = None
    if baseline_path is not None and Path(baseline_path).exists():
        baseline = json.loads(Path(baseline_path).read_text(encoding="utf-8"))

    if overrides is None:
        overrides = A.load_overrides()
    lineage = lineage or A.load_district_lineage(table=table)
    pincodes, localities, stats = build_tables(input_path, table, overrides, metro, lineage)
    alias_index = table.alias_index()

    out_dir.mkdir(parents=True, exist_ok=True)
    payloads = {
        "pincodes.json": dump_json(pincodes),
        "localities.json": dump_json(localities),
        "district_aliases.json": dump_json(alias_index),
    }
    for name, data in payloads.items():
        (out_dir / name).write_bytes(data)

    with_centroid = sum(1 for r in pincodes.values() if "latitude" in r)
    attribution_text = attribution(snapshot, retrieved)
    source = {
        "name": source_name,
        "publisher": "Department of Posts, Ministry of Communications, Government of India",
        "official_url": OFFICIAL_URL,
        "url": source_url,
        "obtained_via": obtained_via or "direct download from the URL above",
        "retrieved": retrieved,
        "snapshot": snapshot,
        "input_file": input_path.name,
        "input_rows": stats.get("rows", 0),
        "input_distinct_pincodes": stats["input_distinct_pincodes"],
        "input_sha256": sha256_file(input_path),
        "licence": LICENCE_NAME,
        "licence_url": LICENCE_URL,
        "attribution": attribution_text,
    }
    described = {
        "pincodes.json": "pincode -> state, district, city, city_source, city_aliases, towns, "
                         "offices, latitude, longitude, districts, ambiguous, "
                         "former_districts",
        "localities.json": "pincode -> sorted lower-case post office names",
        "district_aliases.json": "state -> {old or variant district name -> canonical name}; "
                                 "names from the directory, mapping from "
                                 "scripts/directory/district_overlay.json",
    }
    manifest = {
        "manifest_version": 1,
        "build_script": BUILD_SCRIPT,
        "build_script_version": BUILD_VERSION,
        "sources": [source],
        "files": {
            name: {
                "description": described[name],
                "source": source_name,
                "source_url": source_url,
                "retrieved": retrieved,
                "input_rows": source["input_rows"],
                "input_sha256": source["input_sha256"],
                "licence": LICENCE_NAME,
                "attribution": attribution_text,
                "build_script_version": BUILD_VERSION,
                "bytes": len(payloads[name]),
                "sha256": hashlib.sha256(payloads[name]).hexdigest(),
            } for name in DATA_FILES
        },
        "modifications": "Records merged per pincode; state and district chosen by majority "
                         "vote over delivery offices; state and district names normalised "
                         "through scripts/directory/aliases.py and the JSON tables beside it; "
                         "city taken from scripts/directory/metro_cities.json, else from the "
                         "pincode's head office when its postal division carries its name, "
                         "else set to the district name (city_source says which); "
                         "towns lists head-office towns that are not the record's city; "
                         "former_districts added from the sourced entries of "
                         "scripts/directory/district_lineage.json (the district or districts "
                         "the record's district was carved out of); "
                         "coordinates are the per-pincode median of office coordinates.",
    }
    (out_dir / "SOURCES.json").write_bytes(
        json.dumps(manifest, indent=2, ensure_ascii=False).encode("utf-8") + b"\n")

    report = {
        "build_script_version": BUILD_VERSION,
        "input": stats,
        "keys": len(pincodes),
        "distinct_states": len({r["state"] for r in pincodes.values()}),
        "distinct_districts": len({(r["state"], r["district"]) for r in pincodes.values()}),
        "city": {
            "sources": {src: sum(1 for r in pincodes.values() if r["city_source"] == src)
                        for src in C.SOURCES},
            "distinct_cities": len({(r["state"], r["city"]) for r in pincodes.values()}),
            "distinct_city_names": len({r["city"] for r in pincodes.values()}),
            "with_aliases": sum(1 for r in pincodes.values() if r.get("city_aliases")),
            "with_towns": sum(1 for r in pincodes.values() if r.get("towns")),
            "distinct_town_names": len({t for r in pincodes.values() for t in r.get("towns", [])}),
            "city_equals_district": sum(1 for r in pincodes.values()
                                        if A.key(r["city"]) == A.key(r["district"])),
        },
        "lineage": {
            "entries": len(lineage.entries),
            "entries_sourced": len(lineage.sourced()),
            "entries_unverified": len(lineage.unverified()),
            "records_with_former_districts": stats.get(
                "lineage_records_with_former_districts", 0),
            "records_withheld_unverified": stats.get(
                "lineage_records_withheld_unverified", 0),
            "unverified": [f"{s} / {d}" for s, d in lineage.unverified()],
        },
        "centroids": with_centroid,
        "centroid_coverage": round(with_centroid / len(pincodes), 5) if pincodes else 0.0,
        "prefix_violations": {p: r["state"] for p, r in pincodes.items()
                              if A.prefix_violation(p, r["state"])},
        "office_names": sum(len(r["offices"]) for r in pincodes.values()),
        "file_bytes": {name: len(data) for name, data in payloads.items()},
        "file_bytes_gzip": {name: len(gzip.compress(data, mtime=0))
                            for name, data in payloads.items()},
        "baseline": compare_with_baseline(pincodes, baseline, table) if baseline else None,
        "lgd": check_lgd(pincodes, lgd_path, table) if lgd_path else None,
    }
    (out_dir / "BUILD_REPORT.json").write_bytes(
        json.dumps(report, indent=2, ensure_ascii=False).encode("utf-8") + b"\n")
    return report


def print_report(report: dict, out=sys.stdout) -> None:
    p = lambda *a: print(*a, file=out)  # noqa: E731
    i = report["input"]
    p("== build report ==")
    p(f"input rows {i.get('rows', 0):,}; distinct pincodes {i['input_distinct_pincodes']:,}; "
      f"delivery rows {i.get('rows_delivery', 0):,}; non-delivery {i.get('rows_non_delivery', 0):,}; "
      f"rows with junk state or district {i.get('rows_junk_state_or_district', 0):,}; "
      f"duplicate office rows {i.get('rows_duplicate_office', 0):,}")
    p(f"keys written {report['keys']:,}; dropped (no usable state or district) "
      f"{i['dropped_no_usable_state_or_district']:,}; vote fell back to non-delivery offices "
      f"{i.get('pincodes_vote_fell_back_to_non_delivery_offices', 0):,}")
    p(f"states {report['distinct_states']}; districts {report['distinct_districts']}; "
      f"rows moved to a successor state {i.get('rows_moved_to_successor_state', 0):,}; "
      f"pincodes overridden {i.get('pincodes_overridden', 0)}")
    for pin, u in sorted(i.get("overrides_district_unverified", {}).items()):
        p(f"  override {pin}: district unverified; {u['state']} / {u['district']} is the "
          f"plurality of the neighbouring pincodes with prefix {u['prefix']} {u['neighbours']}")
    c = report["city"]
    p(f"city: {c['sources']}; distinct (state, city) {c['distinct_cities']:,}; distinct names "
      f"{c['distinct_city_names']:,}; with aliases {c['with_aliases']:,}; equal to the district "
      f"{c['city_equals_district']:,}; records with towns {c['with_towns']:,} "
      f"({c['distinct_town_names']:,} names); head-office rows {i.get('rows_head_office', 0):,}")
    ln = report["lineage"]
    p(f"lineage: {ln['entries']} entries, {ln['entries_sourced']} sourced, "
      f"{ln['entries_unverified']} unverified; records given former_districts "
      f"{ln['records_with_former_districts']:,}; records withheld because the entry is "
      f"unverified {ln['records_withheld_unverified']:,}")
    p(f"unresolved state labels {len(i['unresolved_state_labels'])}: {i['unresolved_state_labels']}")
    p(f"unresolved district labels {len(i['unresolved_district_labels'])}: "
      f"{i['unresolved_district_labels']}")
    p(f"ambiguity: multi-district {i.get('pincodes_multi_district', 0):,}; multi-state "
      f"{i.get('pincodes_multi_state', 0):,}; top share < 0.9 "
      f"{i.get('pincodes_top_share_below_0_9', 0):,}; flagged ambiguous "
      f"{i.get('pincodes_ambiguous', 0):,}")
    p(f"coordinates: ok {i.get('coord_ok', 0):,}; missing {i.get('coord_missing', 0):,}; "
      f"unparseable {i.get('coord_unparseable', 0):,}; transposed (rejected) "
      f"{i.get('coord_transposed', 0):,}; outside India {i.get('coord_outside', 0):,}; "
      f"outside state extent {i.get('coord_rejected_outside_state_extent', 0):,}; far from other "
      f"offices {i.get('coord_rejected_far_from_other_offices', 0):,}")
    p(f"centroids {report['centroids']:,} of {report['keys']:,} "
      f"({100 * report['centroid_coverage']:.2f}%); settled by neighbouring pincodes "
      f"{i.get('pincodes_centroid_settled_by_neighbouring_pincodes', 0):,}; offices disagree, "
      f"no centroid {i.get('pincodes_no_centroid_offices_disagree', 0):,}; far from the sorting "
      f"district, no centroid {i.get('pincodes_no_centroid_far_from_sorting_district', 0):,}")
    p(f"prefix-rule violations {len(report['prefix_violations'])}: {report['prefix_violations']}")
    for name, size in report["file_bytes"].items():
        p(f"  {name}: {size:,} bytes ({report['file_bytes_gzip'][name]:,} gzipped)")
    b = report["baseline"]
    if b:
        p(f"against the shipped table ({b['baseline_keys']:,} keys, "
          f"{b['baseline_distinct_state_labels']} state labels, {b['baseline_centroids']:,} centroids): "
          f"shared {b['shared']:,}; added {b['added']:,}; removed {b['removed']:,}")
        p(f"  state on shared keys: {b['state_changes']}")
        p(f"  top state changes: {b['state_change_pairs_top']}")
        p(f"  district on shared keys: {b['district_changes']}")
        p(f"  city differs on {b['city_changed']:,} shared keys: {b['city_changes']}")
    else:
        p("no baseline table compared")
    lg = report["lgd"]
    if lg:
        p(f"LGD list: {lg['lgd_districts']} districts; ours not in LGD "
          f"{len(lg['our_districts_not_in_lgd'])}; LGD not in ours "
          f"{len(lg['lgd_districts_not_in_ours'])}")


def resolve_out_dir(out_dir: str | None, write_package: bool) -> Path:
    if write_package:
        target = Path(out_dir).resolve() if out_dir else PACKAGE_DATA
        return target
    if not out_dir:
        raise SystemExit("--out-dir is required (or pass --write-package)")
    target = Path(out_dir).resolve()
    root = REPO_ROOT.resolve()
    if target == root or root in target.parents:
        raise SystemExit(f"refusing to write inside the repository ({target}). Choose a "
                         "directory outside it, or pass --write-package to replace the "
                         "packaged data deliberately.")
    return target


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--input", required=True, help="directory CSV (.csv or .csv.gz)")
    ap.add_argument("--out-dir", help="output directory, outside the repository")
    ap.add_argument("--write-package", action="store_true",
                    help="allow writing inside the repository (default target: bharataddress/data)")
    ap.add_argument("--retrieved", required=True, help="date the input was downloaded, YYYY-MM-DD")
    ap.add_argument("--source-name", default=OFFICIAL_NAME)
    ap.add_argument("--source-url", default=OFFICIAL_URL,
                    help="where this copy was downloaded from (a mirror's URL, if a mirror)")
    ap.add_argument("--obtained-via", help="say so here if the file came through a mirror")
    ap.add_argument("--snapshot", help="publication date of the snapshot, YYYY-MM-DD, if the "
                                       "download page states one; used in the attribution line")
    ap.add_argument("--baseline", default=str(PACKAGE_DATA / "pincodes.json"),
                    help="shipped pincodes.json to diff against ('none' to skip)")
    ap.add_argument("--lgd-districts", help="optional LGD district list (CSV) to compare with")
    args = ap.parse_args(argv)
    out_dir = resolve_out_dir(args.out_dir, args.write_package)
    report = build(
        Path(args.input), out_dir, retrieved=args.retrieved,
        source_name=args.source_name, source_url=args.source_url,
        obtained_via=args.obtained_via, snapshot=args.snapshot,
        baseline_path=None if args.baseline == "none" else Path(args.baseline),
        lgd_path=Path(args.lgd_districts) if args.lgd_districts else None,
    )
    print_report(report)
    print(f"wrote {', '.join(DATA_FILES)}, SOURCES.json, BUILD_REPORT.json to {out_dir}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
