"""Measured state of the embedded pincode directory.

These are plain passing tests. Each one records a measured property of
``bharataddress/data/pincodes.json`` as an exact value, so that the directory
cannot change by accident and a rebuild shows up as a diff in this file,
number by number.

The values are those of the directory rebuilt for 0.6.0 from the official
India Post file (``docs/DIRECTORY_BUILD.md``, section 12). Each test keeps, in
a comment, the value of the table it replaced and the target that was written
down before the rebuild, so the effect of the rebuild can be read here. When
the directory is rebuilt again, update each expected value in the same commit
as the data file and explain a value that moves the wrong way.

Every number was computed from the file itself (sha256 below), not copied from
the build report. The rules used for counting (alias table, first-two-digit
table) are written out in this file so the count can be reproduced by reading
it.

Not pinned here because it needs an external reference that is not bundled:
agreement with a pincode-level LGD reference (build gate 12, not yet run).

Run with: ``PYTHONPATH=. python3 -m pytest tests/test_directory_baseline.py -q``
"""
from __future__ import annotations

import collections
import difflib
import hashlib
import json
import re
from pathlib import Path

import pytest

DIRECTORY = Path(__file__).resolve().parents[1] / "bharataddress" / "data" / "pincodes.json"


@pytest.fixture(scope="module")
def directory() -> dict[str, dict]:
    return json.loads(DIRECTORY.read_text(encoding="utf-8"))


# --------------------------------------------------------------------------
# Counting rules
# --------------------------------------------------------------------------

JUNK = {"", "NA", "NULL", "NONE", "N/A"}


def norm(value: str | None) -> str:
    text = (value or "").upper().replace("&", " AND ")
    text = re.sub(r"[^A-Z0-9 ]", " ", text)
    return re.sub(r"\s+", " ", text).strip()


# Spelling variants of state names, mapped to one name each.
STATE_ALIAS = {
    "CHATTISGARH": "CHHATTISGARH",
    "PONDICHERRY": "PUDUCHERRY",
    "ANDAMAN NICOBAR": "ANDAMAN AND NICOBAR ISLANDS",
    "ANDAMAN AND NICOBAR": "ANDAMAN AND NICOBAR ISLANDS",
    "LAKSHDWEEP": "LAKSHADWEEP",
    "ORISSA": "ODISHA",
    "UTTARANCHAL": "UTTARAKHAND",
    "NEW DELHI": "DELHI",
    "NCT OF DELHI": "DELHI",
}
DNHDD = "THE DADRA AND NAGAR HAVELI AND DAMAN AND DIU"
# The two union territories merged in 2020.
UT_MERGE = {
    "DADRA AND NAGAR HAVELI": DNHDD,
    "DAMAN AND DIU": DNHDD,
    "DADRA AND NAGAR HAVELI AND DAMAN AND DIU": DNHDD,
}


def canonical_state(value: str | None) -> str:
    name = norm(value)
    name = STATE_ALIAS.get(name, name)
    return UT_MERGE.get(name, name)


def _prefix_table() -> dict[str, set[str]]:
    """First two digits of a pincode -> states that may carry them."""
    table: dict[str, set[str]] = {}

    def add(prefixes, states):
        for prefix in prefixes:
            table["%02d" % prefix] = set(states)

    add([11], ["DELHI"])
    add([12, 13], ["HARYANA"])
    add([14, 15], ["PUNJAB"])
    add([16], ["CHANDIGARH", "PUNJAB", "HARYANA"])
    add([17], ["HIMACHAL PRADESH"])
    add([18, 19], ["JAMMU AND KASHMIR", "LADAKH"])
    add(range(20, 29), ["UTTAR PRADESH", "UTTARAKHAND"])
    add(range(30, 35), ["RAJASTHAN"])
    add(range(36, 40), ["GUJARAT", DNHDD])
    add(range(40, 45), ["MAHARASHTRA", "GOA"])
    add(range(45, 49), ["MADHYA PRADESH"])
    add([49], ["CHHATTISGARH"])
    add([50], ["TELANGANA"])
    add([51, 52, 53], ["ANDHRA PRADESH", "PUDUCHERRY"])
    add(range(56, 60), ["KARNATAKA"])
    add(range(60, 67), ["TAMIL NADU", "PUDUCHERRY"])
    add([67, 68, 69], ["KERALA", "LAKSHADWEEP", "PUDUCHERRY"])
    add(range(70, 75), ["WEST BENGAL", "SIKKIM", "ANDAMAN AND NICOBAR ISLANDS"])
    add([75, 76, 77], ["ODISHA"])
    add([78], ["ASSAM"])
    add(
        [79],
        ["ARUNACHAL PRADESH", "MANIPUR", "MEGHALAYA", "MIZORAM", "NAGALAND", "TRIPURA", "ASSAM"],
    )
    add(range(80, 86), ["BIHAR", "JHARKHAND"])
    return table


PREFIX_TABLE = _prefix_table()


def prefix_violations(directory: dict[str, dict]) -> collections.Counter:
    """Count records whose state is not allowed for the pincode's first two digits.

    Records with a junk state are skipped (they are counted separately). A
    prefix with no entry in the table counts as a violation.
    """
    found: collections.Counter = collections.Counter()
    for pin, record in directory.items():
        state = canonical_state(record["state"])
        if state in JUNK:
            continue
        allowed = PREFIX_TABLE.get(pin[:2])
        if allowed is None:
            found[(pin[:2], "UNASSIGNED PREFIX")] += 1
        elif state not in allowed:
            found[(pin[:2], state)] += 1
    return found


def similarity(a: str, b: str) -> float:
    """Spelling similarity that ignores spaces and word order."""
    plain = difflib.SequenceMatcher(None, a.replace(" ", ""), b.replace(" ", "")).ratio()
    sorted_words = difflib.SequenceMatcher(
        None, "".join(sorted(a.split())), "".join(sorted(b.split()))
    ).ratio()
    return max(plain, sorted_words)


# --------------------------------------------------------------------------
# The file
# --------------------------------------------------------------------------


def test_file_identity():
    raw = DIRECTORY.read_bytes()
    # Before the rebuild: 5d2620c6...5345f1a, 4,274,555 bytes. The new hash is
    # the one in bharataddress/data/SOURCES.json.
    assert hashlib.sha256(raw).hexdigest() == (
        "b12ae4f13355fb1e2a18cb235ba884da313677109da54ec7ea0b77e856b58b73"
    )
    # Target was about 4.55 MB with office names. It is larger: the official
    # file lists 165,457 offices on these pincodes, where the old table had 57,384.
    assert len(raw) == 5_634_512


def test_key_count(directory):
    # Before: 26,711. Target: within 2% of the official file's 19,586
    # pincodes. 100 of those are left out (no usable state or district).
    # Against the old table: 18,971 keys kept, 7,740 removed, 515 added.
    assert len(directory) == 19_486


def test_keys_are_well_formed(directory):
    # Unchanged (0 and 0).
    assert sum(1 for pin in directory if not re.fullmatch(r"[1-9]\d{5}", pin)) == 0
    assert sum(1 for pin, record in directory.items() if record.get("pincode") != pin) == 0


def test_keys_by_first_digit(directory):
    # Before: 2195, 2387, 3015, 3291, 5238, 5010, 3784, 1791 and no zone 9.
    # Every zone shrank, as the target said. The target also said zone 9
    # stays absent; it does not: the official file lists two Army Postal
    # Service pincodes, 900056 and 900099, and the build keeps them.
    assert dict(sorted(collections.Counter(pin[0] for pin in directory).items())) == {
        "1": 1641,
        "2": 1967,
        "3": 2033,
        "4": 2745,
        "5": 3289,
        "6": 3504,
        "7": 3035,
        "8": 1270,
        "9": 2,
    }
    assert sorted(pin for pin in directory if pin[0] == "9") == ["900056", "900099"]


def test_record_shape(directory):
    # Before: two shapes, the seven keys below with and without the centroid.
    # Now every record has the first six keys; the others are optional.
    keys = collections.Counter(key for record in directory.values() for key in record)
    assert dict(sorted(keys.items())) == {
        "ambiguous": 920,
        "city": 19_486,
        "city_aliases": 3_111,
        "city_source": 19_486,
        "district": 19_486,
        "districts": 1_173,
        "former_districts": 542,
        "latitude": 19_353,
        "longitude": 19_353,
        "offices": 19_486,
        "pincode": 19_486,
        "state": 19_486,
        "towns": 189,
    }
    assert collections.Counter(record["city_source"] for record in directory.values()) == {
        "district": 18_323,
        "metro_map": 825,
        "head_office": 338,
    }
    assert all(record["ambiguous"] is True for record in directory.values() if "ambiguous" in record)


def test_the_five_overridden_pincodes(directory):
    # Mislabelled in the official file; corrected by scripts/directory/pincode_overrides.json.
    # The district of 504346 is a placeholder (plurality of its neighbours), flagged ambiguous.
    # A sixth, 246761 (Dhampur), is corrected in its district only: Aligarh to Bijnor.
    assert {
        pin: (directory[pin]["state"], directory[pin]["district"], directory[pin].get("ambiguous", False))
        for pin in ("246761", "334002", "384316", "504346", "612906", "799001")
    } == {
        "246761": ("Uttar Pradesh", "Bijnor", False),
        "334002": ("Rajasthan", "Bikaner", False),
        "384316": ("Gujarat", "Mahesana", False),
        "504346": ("Telangana", "Adilabad", True),
        "612906": ("Tamil Nadu", "Ariyalur", False),
        "799001": ("Tripura", "West Tripura", False),
    }


# --------------------------------------------------------------------------
# State labels
# --------------------------------------------------------------------------


def test_distinct_state_strings(directory):
    states = {record["state"] for record in directory.values()}
    # Before: 39 strings ("Null", "Chattisgarh" beside "Chhattisgarh",
    # "Andaman Nicobar", "Jammu & Kashmir", "Lakshdweep", "Pondicherry", the
    # two former union territories). Target: exactly the 36 states and union
    # territories. Met.
    assert len(states) == 36
    assert sorted(states) == [
        "Andaman and Nicobar Islands",
        "Andhra Pradesh",
        "Arunachal Pradesh",
        "Assam",
        "Bihar",
        "Chandigarh",
        "Chhattisgarh",
        "Dadra and Nagar Haveli and Daman and Diu",
        "Delhi",
        "Goa",
        "Gujarat",
        "Haryana",
        "Himachal Pradesh",
        "Jammu and Kashmir",
        "Jharkhand",
        "Karnataka",
        "Kerala",
        "Ladakh",
        "Lakshadweep",
        "Madhya Pradesh",
        "Maharashtra",
        "Manipur",
        "Meghalaya",
        "Mizoram",
        "Nagaland",
        "Odisha",
        "Puducherry",
        "Punjab",
        "Rajasthan",
        "Sikkim",
        "Tamil Nadu",
        "Telangana",
        "Tripura",
        "Uttar Pradesh",
        "Uttarakhand",
        "West Bengal",
    ]


def test_distinct_states_after_alias_and_merger(directory):
    states = {canonical_state(record["state"]) for record in directory.values()} - JUNK
    # Before: 35, Ladakh missing. Target: 36. Met.
    assert len(states) == 36
    assert "LADAKH" in states


def test_literal_null_records(directory):
    # Before: 4 in every field. Target: 0. Met.
    for field in ("state", "district", "city"):
        assert sum(1 for record in directory.values() if record[field] == "Null") == 0
    assert sum(1 for record in directory.values() if norm(record["state"]) in JUNK) == 0


def test_superseded_state_labels(directory):
    counts = collections.Counter(record["state"] for record in directory.values())
    # Before: 22, 42, 4, 4, 1 and 26. Target: 0 for every label. Met.
    assert {
        label: counts[label]
        for label in (
            "Andaman Nicobar",
            "Chattisgarh",
            "Dadra & Nagar Haveli",
            "Daman & Diu",
            "Lakshdweep",
            "Pondicherry",
        )
    } == {
        "Andaman Nicobar": 0,
        "Chattisgarh": 0,
        "Dadra & Nagar Haveli": 0,
        "Daman & Diu": 0,
        "Lakshdweep": 0,
        "Pondicherry": 0,
    }
    # The names that replaced them, and Ladakh (0 before) with its own pincodes.
    assert {
        label: counts[label]
        for label in (
            "Andaman and Nicobar Islands",
            "Dadra and Nagar Haveli and Daman and Diu",
            "Ladakh",
            "Lakshadweep",
            "Puducherry",
        )
    } == {
        "Andaman and Nicobar Islands": 22,
        "Dadra and Nagar Haveli and Daman and Diu": 8,
        "Ladakh": 14,
        "Lakshadweep": 9,
        "Puducherry": 27,
    }


# --------------------------------------------------------------------------
# Pincode prefix against state
# --------------------------------------------------------------------------


def test_first_two_digit_prefix_violations(directory):
    found = prefix_violations(directory)
    # Before: 329 (318 of them prefix 50 labelled Andhra Pradesh). Target: at
    # most 10, each on an allow-list. Met: 781131 (a border pincode labelled
    # Meghalaya) and the two Army Postal Service pincodes, all three in
    # scripts/directory/prefix_allowlist.json.
    assert sum(found.values()) == 3
    assert dict(found) == {
        ("78", "MEGHALAYA"): 1,
        ("90", "UNASSIGNED PREFIX"): 2,
    }


def test_telangana_range_labelled_andhra_pradesh(directory):
    # Before: 318. Target: 0. Met.
    assert (
        sum(
            1
            for pin, record in directory.items()
            if pin.startswith("50") and record["state"] == "Andhra Pradesh"
        )
        == 0
    )


def test_three_digit_prefix_state_coherence(directory):
    states_by_prefix: dict[str, set[str]] = collections.defaultdict(set)
    for pin, record in directory.items():
        states_by_prefix[pin[:3]].add(record["state"])
    spread = collections.Counter(min(len(states), 3) for states in states_by_prefix.values())
    # Before: 415 prefixes, {1: 371, 2: 40, 3: 4}. Target: none with three or
    # more state strings and far fewer with two. Met.
    assert len(states_by_prefix) == 405
    assert dict(spread) == {1: 388, 2: 17}


# --------------------------------------------------------------------------
# District labels
# --------------------------------------------------------------------------


def test_distinct_district_labels(directory):
    # Before: 724 (state, district) labels, 696 names. Every label now
    # resolves through the build's name tables, and none is absent from the
    # official LGD district list (785 districts; 40 of them have no pincode
    # voting for them in the postal file).
    assert len({(record["state"], record["district"]) for record in directory.values()}) == 745
    assert len({record["district"] for record in directory.values()}) == 742


def test_same_state_near_duplicate_district_labels(directory):
    by_state: dict[str, set[str]] = collections.defaultdict(set)
    for record in directory.values():
        by_state[canonical_state(record["state"])].add(norm(record["district"]))
    pairs = sorted(
        (state, a, b)
        for state, names in by_state.items()
        for a in names
        for b in names
        if a < b and similarity(a, b) >= 0.85
    )
    # Before: 76 pairs, most of them two spellings of one district. Target: 0
    # real duplicates. Met: the 17 pairs left are different districts with
    # similar names, listed here in place of an allow-list.
    assert pairs == [
        ("ANDHRA PRADESH", "EAST GODAVARI", "WEST GODAVARI"),
        ("ARUNACHAL PRADESH", "EAST KAMENG", "WEST KAMENG"),
        ("ARUNACHAL PRADESH", "EAST SIANG", "WEST SIANG"),
        ("ASSAM", "KARBI ANGLONG", "WEST KARBI ANGLONG"),
        ("DELHI", "NORTH EAST", "NORTH WEST"),
        ("DELHI", "SOUTH EAST", "SOUTH WEST"),
        ("JHARKHAND", "EAST SINGHBUM", "WEST SINGHBHUM"),
        ("KARNATAKA", "BENGALURU RURAL", "BENGALURU URBAN"),
        ("MANIPUR", "IMPHAL EAST", "IMPHAL WEST"),
        ("MEGHALAYA", "EAST GARO HILLS", "WEST GARO HILLS"),
        ("MEGHALAYA", "EAST JAINTIA HILLS", "WEST JAINTIA HILLS"),
        ("MEGHALAYA", "EAST KHASI HILLS", "WEST KHASI HILLS"),
        ("MEGHALAYA", "NORTH GARO HILLS", "SOUTH GARO HILLS"),
        ("MEGHALAYA", "SOUTH GARO HILLS", "SOUTH WEST GARO HILLS"),
        ("TAMIL NADU", "THIRUVALLUR", "THIRUVARUR"),
        ("TELANGANA", "RANGA REDDY", "SANGAREDDY"),
        ("WEST BENGAL", "NORTH 24 PARGANAS", "SOUTH 24 PARGANAS"),
    ]


# --------------------------------------------------------------------------
# Centroids and offices
# --------------------------------------------------------------------------


def test_centroid_coverage(directory):
    with_centroid = sum(
        1 for record in directory.values() if "latitude" in record and "longitude" in record
    )
    half = sum(1 for record in directory.values() if ("latitude" in record) != ("longitude" in record))
    # Before: 16,459 of 26,711 (61.6%). Target: about 99.9% of keys. Now
    # 19,353 of 19,486 (99.32%): above the build's 99% floor, below the
    # target. 133 pincodes have no centroid because the file's coordinates
    # for them were missing, rejected or in disagreement.
    assert with_centroid == 19_353
    assert half == 0


def test_centroids_inside_india_bounding_box(directory):
    outside = sum(
        1
        for record in directory.values()
        if "latitude" in record
        and not (6 <= record["latitude"] <= 37.5 and 68 <= record["longitude"] <= 97.5)
    )
    # Unchanged: 0. The build also rejects points outside the extent of the
    # pincode's own state before it takes the median.
    assert outside == 0


def test_office_names(directory):
    # Before: 57,384 office names and 2,581 distinct cities (many of them
    # post-office areas). Office names are kept. `city` is now a metro, a
    # head-office town or the district, so there are far fewer distinct values.
    assert sum(1 for record in directory.values() if not record["offices"]) == 0
    assert sum(len(record["offices"]) for record in directory.values()) == 165_457
    # 824 and 827 since nine more district names follow the LGD list: a
    # head-office town that kept the directory's name (Pondicherry, Anantapur)
    # now stands beside its district's LGD name (Puducherry, Ananthapuramu).
    assert len({record["city"] for record in directory.values()}) == 824
    assert len({(record["state"], record["city"]) for record in directory.values()}) == 827
