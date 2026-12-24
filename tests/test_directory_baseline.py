"""Baseline of the embedded pincode directory as it stands today.

These are plain passing tests. Each one records a measured property of
``bharataddress/data/pincodes.json`` as an exact value, with a comment naming
the target after the Phase 2 rebuild. They do not say the numbers are good:
several are known to be bad. They exist so that the rebuild's effect shows up
as a diff in this file, number by number, and so that nobody changes the
directory by accident.

When the directory is rebuilt, every value here is expected to change. Update
each expected value in the same commit as the new data file, and check it
against the target in the comment. A value that moves away from its target
needs an explanation in that commit.

Every number was computed from the file itself (sha256 below), not copied from
a report. The rules used for counting (alias table, first-two-digit table) are
written out in this file so the count can be reproduced by reading it.

Not pinned here because it needs an external reference that is not bundled:
agreement with the current India Post file and with the LGD district list.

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
    # Target after rebuild: a new hash, recorded in the source manifest.
    assert hashlib.sha256(raw).hexdigest() == (
        "5d2620c6ffcb010268b41461e5ffe8ffdbcabf40bff1138c308c0fa215345f1a"
    )
    # Target after rebuild: about 4.55 MB with office names, 1.71 MB without.
    assert len(raw) == 4_274_555


def test_key_count(directory):
    # Target after rebuild: within 2% of the official file's pincode count
    # (about 19,486). Roughly 7,700 of today's keys are no longer listed.
    assert len(directory) == 26_711


def test_keys_are_well_formed(directory):
    # Target after rebuild: unchanged (0 and 0).
    assert sum(1 for pin in directory if not re.fullmatch(r"[1-9]\d{5}", pin)) == 0
    assert sum(1 for pin, record in directory.items() if record.get("pincode") != pin) == 0


def test_keys_by_first_digit(directory):
    # Target after rebuild: every zone shrinks; zone 9 (Army Post Office) stays absent.
    assert dict(sorted(collections.Counter(pin[0] for pin in directory).items())) == {
        "1": 2195,
        "2": 2387,
        "3": 3015,
        "4": 3291,
        "5": 5238,
        "6": 5010,
        "7": 3784,
        "8": 1791,
    }


def test_record_shape(directory):
    shapes = collections.Counter(tuple(sorted(record)) for record in directory.values())
    # Target after rebuild: a `districts` list and an ambiguity flag appear on
    # multi-district pincodes; whether `offices` stays is a maintainer decision.
    assert shapes == {
        ("city", "district", "latitude", "longitude", "offices", "pincode", "state"): 16_459,
        ("city", "district", "offices", "pincode", "state"): 10_252,
    }


# --------------------------------------------------------------------------
# State labels
# --------------------------------------------------------------------------


def test_distinct_state_strings(directory):
    states = {record["state"] for record in directory.values()}
    # Target after rebuild: exactly the 36 LGD states and union territories.
    assert len(states) == 39
    assert sorted(states) == [
        "Andaman & Nicobar Islands",
        "Andaman Nicobar",
        "Andhra Pradesh",
        "Arunachal Pradesh",
        "Assam",
        "Bihar",
        "Chandigarh",
        "Chattisgarh",
        "Chhattisgarh",
        "Dadra & Nagar Haveli",
        "Daman & Diu",
        "Delhi",
        "Goa",
        "Gujarat",
        "Haryana",
        "Himachal Pradesh",
        "Jammu & Kashmir",
        "Jharkhand",
        "Karnataka",
        "Kerala",
        "Lakshdweep",
        "Madhya Pradesh",
        "Maharashtra",
        "Manipur",
        "Meghalaya",
        "Mizoram",
        "Nagaland",
        "Null",
        "Odisha",
        "Pondicherry",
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
    # Target after rebuild: 36. Today 35: Ladakh is missing.
    assert len(states) == 35
    assert "LADAKH" not in states


def test_literal_null_records(directory):
    # Target after rebuild: 0 in every field.
    for field in ("state", "district", "city"):
        assert sum(1 for record in directory.values() if record[field] == "Null") == 4
    assert sum(1 for record in directory.values() if norm(record["state"]) in JUNK) == 4


def test_superseded_state_labels(directory):
    counts = collections.Counter(record["state"] for record in directory.values())
    # Target after rebuild: 0 for every label below (each is a duplicate
    # spelling or a territory that no longer exists under that name).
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
        "Andaman Nicobar": 22,
        "Chattisgarh": 42,
        "Dadra & Nagar Haveli": 4,
        "Daman & Diu": 4,
        "Lakshdweep": 1,
        "Pondicherry": 26,
    }
    # Target after rebuild: Ladakh present with its own pincodes.
    assert counts["Ladakh"] == 0


# --------------------------------------------------------------------------
# Pincode prefix against state
# --------------------------------------------------------------------------


def test_first_two_digit_prefix_violations(directory):
    found = prefix_violations(directory)
    # Target after rebuild: at most 10, each on an allow-list.
    assert sum(found.values()) == 329
    assert dict(found) == {
        ("50", "ANDHRA PRADESH"): 318,
        ("46", "CHHATTISGARH"): 5,
        ("49", "HIMACHAL PRADESH"): 3,
        ("47", "BIHAR"): 1,
        ("48", "CHHATTISGARH"): 1,
        ("75", "WEST BENGAL"): 1,
    }


def test_telangana_range_labelled_andhra_pradesh(directory):
    # Target after rebuild: 0. Prefix 50 is Telangana.
    assert (
        sum(
            1
            for pin, record in directory.items()
            if pin.startswith("50") and record["state"] == "Andhra Pradesh"
        )
        == 318
    )


def test_three_digit_prefix_state_coherence(directory):
    states_by_prefix: dict[str, set[str]] = collections.defaultdict(set)
    for pin, record in directory.items():
        states_by_prefix[pin[:3]].add(record["state"])
    spread = collections.Counter(min(len(states), 3) for states in states_by_prefix.values())
    # Target after rebuild: no prefix with three or more state strings, and far
    # fewer with two (most of today's 40 are duplicate spellings or stale labels).
    assert len(states_by_prefix) == 415
    assert dict(spread) == {1: 371, 2: 40, 3: 4}


# --------------------------------------------------------------------------
# District labels
# --------------------------------------------------------------------------


def test_distinct_district_labels(directory):
    # Target after rebuild: every (state, district) label resolves to an LGD
    # district code through an explicit alias table. LGD lists 790 districts.
    assert len({(record["state"], record["district"]) for record in directory.values()}) == 724
    assert len({record["district"] for record in directory.values()}) == 696


def test_same_state_near_duplicate_district_labels(directory):
    by_state: dict[str, set[str]] = collections.defaultdict(set)
    for record in directory.values():
        by_state[canonical_state(record["state"])].add(norm(record["district"]))
    pairs = [
        (state, a, b)
        for state, names in by_state.items()
        for a in names
        for b in names
        if a < b and similarity(a, b) >= 0.85
    ]
    # Target after rebuild: 0 real duplicates. A few of today's pairs are
    # distinct districts with similar names; those go on an allow-list.
    assert len(pairs) == 76


# --------------------------------------------------------------------------
# Centroids and offices
# --------------------------------------------------------------------------


def test_centroid_coverage(directory):
    with_centroid = sum(
        1 for record in directory.values() if "latitude" in record and "longitude" in record
    )
    half = sum(1 for record in directory.values() if ("latitude" in record) != ("longitude" in record))
    # Target after rebuild: about 99.9% of keys (61.6% today).
    assert with_centroid == 16_459
    assert half == 0


def test_centroids_inside_india_bounding_box(directory):
    outside = sum(
        1
        for record in directory.values()
        if "latitude" in record
        and not (6 <= record["latitude"] <= 37.5 and 68 <= record["longitude"] <= 97.5)
    )
    # Target after rebuild: still 0, and tightened to the bounding box of the
    # record's own state.
    assert outside == 0


def test_office_names(directory):
    # Target after rebuild: a maintainer decision (dropping office names cuts
    # the file by about 62%). If kept, no record without an office.
    assert sum(1 for record in directory.values() if not record["offices"]) == 0
    assert sum(len(record["offices"]) for record in directory.values()) == 57_384
    assert len({record["city"] for record in directory.values()}) == 2_581
