"""Tests for the city rule of the directory build and for gate 11.

Same SYNTHETIC fixture as tests/test_directory_build.py (invented offices and
pincodes). No row of the real directory is in this repository.
"""
from __future__ import annotations

import json

import pytest

from test_directory_build import (A, B, G, fixture_rows, gate, load, row, run_build)

import cities as C  # noqa: E402  (scripts/directory is on sys.path through the import above)


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("city")
    src, out, report = run_build(tmp, fixture_rows())
    return {"src": src, "out": out, "report": report, "pincodes": load(out, "pincodes.json")}


def city(built, pin):
    r = built["pincodes"][pin]
    return r["city"], r["city_source"], r.get("city_aliases")


# ---------------------------------------------------------------- the tables

def test_metro_map_is_valid_and_every_entry_has_a_reason():
    table = A.load_district_table()
    metro = C.load_metro_map(table=table)
    assert metro.problems == []
    for e in metro.entries:
        assert len(e["reason"]) >= 20, e
        assert e["state"] in A.STATES
        for d in e["districts"]:
            assert table.resolve(e["state"], d) == d, (e["city"], d)
    cities = {e["city"] for e in metro.entries}
    assert {"Delhi", "Mumbai", "Bengaluru", "Chennai", "Kolkata", "Hyderabad", "Pune",
            "Ahmedabad"} <= cities
    old = {a for e in metro.entries for a in e.get("aliases", [])}
    assert {"Bangalore", "Bombay", "Madras", "Calcutta", "Gurgaon", "New Delhi"} <= old


def test_metro_map_rejects_bad_entries():
    table = A.load_district_table()

    def problems(entry):
        return C.MetroMap({"entries": [entry]}, table).problems

    good = {"city": "Mumbai", "state": "Maharashtra", "districts": ["Mumbai"],
            "reason": "a reason that is long enough to read"}
    assert problems(good) == []
    assert problems({**good, "districts": ["Bombay"]})          # an alias, not canonical
    assert problems({**good, "districts": ["Atlantis"]})        # unknown district
    assert problems({**good, "state": "Atlantis"})
    assert problems({**good, "reason": ""})
    assert problems({**good, "city": "North"})                  # a fragment is not a city
    assert problems({**good, "pincode_prefixes": ["4x"]})
    twice = C.MetroMap({"entries": [good, {**good, "city": "Bombay"}]}, table)
    assert twice.problems                                       # two answers for one district


def test_build_stops_on_an_inconsistent_metro_map(tmp_path):
    table = A.load_district_table()
    bad = C.MetroMap({"entries": [{"city": "Delhi", "state": "Delhi", "districts": ["Sotuh"],
                                   "reason": "typing error in the district name"}]}, table)
    with pytest.raises(SystemExit):
        run_build(tmp_path, fixture_rows(), metro=bad)


def test_most_specific_metro_entry_wins():
    table = A.load_district_table()
    metro = C.MetroMap({"entries": [
        {"city": "Wide", "state": "Telangana", "districts": ["Ranga Reddy"],
         "reason": "whole district, used only for this test"},
        {"city": "Narrow", "state": "Telangana", "districts": ["Ranga Reddy"],
         "pincode_prefixes": ["5009"], "reason": "one prefix, used only for this test"},
    ]}, table)
    assert metro.problems == []
    assert metro.lookup("Telangana", "Ranga Reddy", "500903")["city"] == "Narrow"
    assert metro.lookup("Telangana", "Ranga Reddy", "501902")["city"] == "Wide"
    assert metro.lookup("Telangana", "Hyderabad", "500901") is None


# ---------------------------------------------------------------- the three branches

def test_metro_map_branch(built):
    assert city(built, "110905") == ("Delhi", "metro_map", ["New Delhi"])   # district South West
    assert city(built, "110901") == ("Delhi", "metro_map", ["New Delhi"])   # district New Delhi
    assert city(built, "400902") == ("Mumbai", "metro_map", ["Bombay"])
    assert city(built, "560902") == ("Bengaluru", "metro_map", ["Bangalore"])
    assert city(built, "122901") == ("Gurugram", "metro_map", ["Gurgaon"])
    assert city(built, "600901") == ("Chennai", "metro_map", ["Madras"])
    assert city(built, "700901") == ("Kolkata", "metro_map", ["Calcutta"])
    assert built["pincodes"]["110905"]["district"] == "South West"          # district untouched


def test_hyderabad_split_uses_the_pincode_prefix(built):
    assert city(built, "500901")[:2] == ("Hyderabad", "metro_map")
    assert city(built, "500903")[:2] == ("Hyderabad", "metro_map")          # Ranga Reddy, 500
    assert city(built, "501902") == ("Ranga Reddy", "district", None)       # Ranga Reddy, 501
    assert built["pincodes"]["500903"]["district"] == "Ranga Reddy"


def test_head_office_branch(built):
    assert city(built, "534902") == ("Fixtureganj", "head_office", None)
    assert built["pincodes"]["534902"]["district"] == "West Godavari"
    # Capitals are not copied; the division qualifier "City" is ignored.
    assert city(built, "141902") == ("Fixturekot", "head_office", None)
    # The directory's own name for the town is kept; when the tables know it as
    # another name of the district, the district's name is the alias.
    assert city(built, "461903") == ("Hoshangabad", "head_office", ["Narmadapuram"])
    assert built["pincodes"]["461903"]["district"] == "Narmadapuram"
    # The head office carries the district's current name: the old names stay.
    assert city(built, "211903") == ("Prayagraj", "head_office", ["Allahabad"])


def test_other_offices_carrying_the_name_do_not_make_a_town_by_default(built):
    # The second guard is switched off (owner's decision): the division is not
    # named after this head office, so the pincode falls to the district.
    assert C.HEAD_OFFICE_CARRIER_GUARD is False
    assert city(built, "800902") == ("Patna", "district", None)
    assert city(built, "800903") == ("Patna", "district", None)
    offices = frozenset(map(A.norm, ["Sampleganj", "Sampleganj Bazaar", "East Sampleganj"]))
    assert C.head_office_town({("Sampleganj", "Patna Division")}, offices) is None
    # Guard (a) does not depend on the switch.
    assert C.head_office_town({("Sampleganj", "Sampleganj Division")}, offices) == "Sampleganj"


def test_second_guard_can_be_switched_back_on(tmp_path, monkeypatch):
    monkeypatch.setattr(C, "HEAD_OFFICE_CARRIER_GUARD", True)
    offices = frozenset(map(A.norm, ["Sampleganj", "Sampleganj Bazaar", "East Sampleganj"]))
    assert C.head_office_town({("Sampleganj", "Patna Division")}, offices) == "Sampleganj"
    one = frozenset(map(A.norm, ["Lonetown", "Lonetown Chowk"]))
    assert C.head_office_town({("Lonetown", "Jaipur Division")}, one) is None
    _, out, report = run_build(tmp_path, fixture_rows())
    p = load(out, "pincodes.json")
    assert (p["800902"]["city"], p["800902"]["city_source"]) == ("Sampleganj", "head_office")
    # The offices that carry the name are not themselves renamed.
    assert (p["800903"]["city"], p["800903"]["city_source"]) == ("Patna", "district")
    # One other office carries the name: below the threshold.
    assert (p["302902"]["city"], p["302902"]["city_source"]) == ("Jaipur", "district")
    assert report["city"]["sources"]["head_office"] == 5


def test_towns_lists_a_lone_head_office_that_is_not_the_city(built):
    # A head office whose division does not carry its name, alone under its
    # four-digit prefix: the city stays the district, the town is listed.
    assert city(built, "800902")[:2] == ("Patna", "district")
    assert built["pincodes"]["800902"]["towns"] == ["Sampleganj"]
    assert built["pincodes"]["302902"]["towns"] == ["Lonetown"]
    # Head offices that share the first four digits are offices of one town.
    for pin in ("534903", "534904"):
        assert "towns" not in built["pincodes"][pin]
    # The record's own city, or another name of it, is not repeated.
    for pin in ("534902", "461903", "211903", "141902"):
        assert "towns" not in built["pincodes"][pin]
    assert built["report"]["city"]["with_towns"] == 2
    assert built["report"]["city"]["distinct_town_names"] == 2


def test_head_office_towns_rule():
    alone = {"8009": {"Sampleganj"}}
    ho = {("Sampleganj", "Patna Division")}
    assert C.head_office_towns("800902", "Patna", "district", [], ho, alone) == ["Sampleganj"]
    assert C.head_office_towns("800902", "Patna", "head_office", [], ho, alone) == ["Sampleganj"]
    # Never inside a mapped metro.
    assert C.head_office_towns("800902", "Patna", "metro_map", [], ho, alone) == []
    # Not the city, not an alias of it.
    assert C.head_office_towns("800902", "Sampleganj", "head_office", [], ho, alone) == []
    assert C.head_office_towns("800902", "Patna", "district", ["SAMPLEGANJ"], ho, alone) == []
    # Another head office under the same four digits.
    shared = {"8009": {"Sampleganj", "Lohia Nagar"}}
    assert C.head_office_towns("800902", "Patna", "district", [], ho, shared) == []
    # A compass word or a two-letter name is not a town.
    assert C.head_office_towns("800902", "Patna", "district", [], {("North", "x")},
                               {"8009": {"North"}}) == []
    assert C.head_office_prefixes({"800902": ho, "800955": {("Lohia Nagar", "x")},
                                   "801001": {("Farpur", "y")}}) == {
        "8009": {"Sampleganj", "Lohia Nagar"}, "8010": {"Farpur"}}


def test_head_office_is_not_used_when_it_is_ambiguous(built):
    # Other offices carry the name, the division does not.
    assert city(built, "302902") == ("Jaipur", "district", None)
    # The division is named after another place: the head office is a neighbourhood.
    assert city(built, "534903") == ("West Godavari", "district", None)
    # Two head offices in one pincode.
    assert city(built, "534904") == ("West Godavari", "district", None)


def test_district_branch(built):
    assert city(built, "534905") == ("West Godavari", "district", None)     # branch offices only
    assert city(built, "141901") == ("Ludhiana", "district", None)          # a sub office is not a town
    # Old district names from the overlay travel with the district fallback.
    assert city(built, "211902") == ("Prayagraj", "district", ["Allahabad"])
    assert city(built, "431902")[2] == ["Aurangabad"]
    assert city(built, "824902") == ("Aurangabad", "district", None)        # Bihar: not renamed


def test_every_record_has_a_known_source_and_the_report_counts_them(built):
    p = built["pincodes"]
    assert {r["city_source"] for r in p.values()} == set(C.SOURCES)
    counts = built["report"]["city"]["sources"]
    assert sum(counts.values()) == len(p)
    assert counts["head_office"] == 4
    assert built["report"]["city"]["distinct_cities"] == len({(r["state"], r["city"]) for r in p.values()})
    assert all("city_aliases" not in r or r["city_aliases"] for r in p.values())


def test_no_head_office_column_means_no_head_office_branch(tmp_path):
    rows = [r[:5] + ["PO"] + r[6:] for r in fixture_rows()]   # no office is typed as a head office
    _, out, _ = run_build(tmp_path, rows)
    assert "head_office" not in {r["city_source"] for r in load(out, "pincodes.json").values()}


# ---------------------------------------------------------------- fragments

def test_fragment_detection():
    names = C.load_metro_map(table=A.load_district_table()).names()
    bad = ["North", "South", "East", "West", "Central", "North West", "South East", "Urban",
           "Rural", "Suburban", "north-west", "Mumbai Suburban", "Bengaluru Urban",
           "Bengaluru Rural", "Bangalore Rural", "South Delhi", "North West Delhi",
           "Kanpur Nagar", "Hyderabad City"]
    for name in bad:
        assert C.fragment_problem(name, names), name
    good = ["Delhi", "New Delhi", "Mumbai", "West Godavari", "North Goa", "Navi Mumbai",
            "Central Hope Town", "Shahdara", "Ranga Reddy", "Gandhinagar", "Eastgate"]
    for name in good:
        assert C.fragment_problem(name, names) is None, name


# ---------------------------------------------------------------- gate 11

def test_gate_city_names_passes_on_the_fixture(built):
    g = gate(G.run_gates(built["out"], built["src"]), "city-names")
    assert g["id"] == 11 and g["passed"], g
    assert "Bengaluru Rural" in g["detail"]          # allow-listed, and said so


def test_gate_city_names_fails_without_the_delhi_entries(tmp_path):
    table = A.load_district_table()
    data = json.loads(C.METRO_PATH.read_text(encoding="utf-8"))
    data["entries"] = [e for e in data["entries"] if e["city"] != "Delhi"]
    metro = C.MetroMap(data, table)
    src, out, _ = run_build(tmp_path, fixture_rows(), metro=metro)
    assert load(out, "pincodes.json")["110905"]["city"] == "South West"
    g = gate(G.run_gates(out, src, metro=metro), "city-names")
    assert not g["passed"] and "South West" in g["detail"]


def test_gate_city_names_fails_for_a_metro_district_name(tmp_path):
    table = A.load_district_table()
    data = json.loads(C.METRO_PATH.read_text(encoding="utf-8"))
    for e in data["entries"]:
        e["districts"] = [d for d in e["districts"] if d != "Mumbai Suburban"]
    metro = C.MetroMap(data, table)
    src, out, _ = run_build(tmp_path, fixture_rows(), metro=metro)
    g = gate(G.run_gates(out, src, metro=metro), "city-names")
    assert not g["passed"] and "Mumbai Suburban" in g["detail"]


def test_gate_city_names_allow_list_needs_a_reason(built):
    src, out = built["src"], built["out"]
    assert not gate(G.run_gates(out, src, city_allowlist={}), "city-names")["passed"]
    no_reason = {"Karnataka / Bengaluru Rural": {"reason": ""}}
    assert not gate(G.run_gates(out, src, city_allowlist=no_reason), "city-names")["passed"]
    other_state = {"Kerala / Bengaluru Rural": {"reason": "wrong state, must not count"}}
    assert not gate(G.run_gates(out, src, city_allowlist=other_state), "city-names")["passed"]
    ok = {"Karnataka / Bengaluru Rural": {"reason": "a district of its own, no town known"}}
    assert gate(G.run_gates(out, src, city_allowlist=ok), "city-names")["passed"]


def test_gate_city_names_catches_tampering(tmp_path):
    src, out, _ = run_build(tmp_path, fixture_rows())

    def write(fn):
        data = load(out, "pincodes.json")
        fn(data)
        (out / "pincodes.json").write_text(
            json.dumps(data, separators=(",", ":"), ensure_ascii=False), encoding="utf-8")

    write(lambda p: p["534902"].update(city_source="guess"))
    g = gate(G.run_gates(out, src), "city-names")
    assert not g["passed"] and "guess" in g["detail"]
    write(lambda p: p["534902"].update(city_source="head_office", city="Urban"))
    assert not gate(G.run_gates(out, src), "city-names")["passed"]
    # The allow-list covers the district fallback only.
    write(lambda p: p["534902"].update(city="Bengaluru Rural", city_source="head_office"))
    assert not gate(G.run_gates(out, src), "city-names")["passed"]
    write(lambda p: p["534902"].update(city="Fixtureganj", city_aliases=["East"]))
    assert not gate(G.run_gates(out, src), "city-names")["passed"]


def test_schema_and_null_gates_know_the_new_keys(tmp_path):
    src, out, _ = run_build(tmp_path, fixture_rows())
    results = G.run_gates(out, src)
    assert gate(results, "schema")["passed"] and gate(results, "no-nulls")["passed"]
    data = load(out, "pincodes.json")
    del data["534902"]["city_source"]
    data["110901"]["city_aliases"] = ["New Delhi", ""]
    data["800902"]["towns"] = []
    (out / "pincodes.json").write_text(json.dumps(data), encoding="utf-8")
    results = G.run_gates(out, src)
    assert not gate(results, "schema")["passed"]
    assert not gate(results, "no-nulls")["passed"]


def test_gates_check_towns(tmp_path):
    src, out, _ = run_build(tmp_path, fixture_rows())

    def write(change):
        data = load(out, "pincodes.json")
        change(data)
        (out / "pincodes.json").write_text(json.dumps(data), encoding="utf-8")

    assert gate(G.run_gates(out, src), "city-names")["passed"]
    write(lambda p: p["800902"].update(towns=["North"]))
    assert not gate(G.run_gates(out, src), "city-names")["passed"]
    write(lambda p: p["800902"].update(towns=["Sampleganj"]))
    assert gate(G.run_gates(out, src), "city-names")["passed"]
    # A town on a record whose city comes from the metro map.
    write(lambda p: p["500901"].update(towns=["Sampleganj"]))
    assert not gate(G.run_gates(out, src), "city-names")["passed"]
    write(lambda p: (p["500901"].pop("towns"), p["800902"].update(towns="Sampleganj")))
    assert not gate(G.run_gates(out, src), "schema")["passed"]


def test_guwahati_entry_covers_the_city_range_of_kamrup_metro_only():
    metro = C.load_metro_map()
    entry = metro.lookup("Assam", "Kamrup Metro", "781005")
    assert (entry["city"], entry["aliases"]) == ("Guwahati", ["Gauhati"])
    assert entry["source"].startswith("https://kamrupmetro.assam.gov.in/")
    assert metro.lookup("Assam", "Kamrup Metro", "782401") is None
    assert metro.lookup("Assam", "Kamrup", "781005") is None


def test_secunderabad_is_not_an_alias_of_hyderabad():
    metro = C.load_metro_map()
    for entry in metro.entries:
        if entry["city"] == "Hyderabad":
            assert "Secunderabad" not in (entry.get("aliases") or [])
