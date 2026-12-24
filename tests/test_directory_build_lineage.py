"""Tests for the district split lineage of the directory build.

Same SYNTHETIC fixture as tests/test_directory_build.py (invented offices and
pincodes). The lineage tables used to exercise the build are written here and
are not statements about real districts; only the first tests read the
reviewed table, scripts/directory/district_lineage.json.
"""
from __future__ import annotations

import json

import pytest

from test_directory_build import (A, B, G, fixture_rows, gate, load, row, run_build)


def lineage_of(entries, table=None):
    return A.DistrictLineage({"entries": entries}, table or A.load_district_table())


def entry(state, district, parents, source="https://example.invalid/synthetic", **kw):
    e = {"state": state, "district": district, "parents": parents, "year": 2001,
         "source": source}
    if source != A.UNVERIFIED:
        e.update(evidence="synthetic statement written for this test", retrieved="2026-01-02")
    e.update(kw)
    return e


def split_rows():
    rows = fixture_rows()
    # Two pincodes of districts that the synthetic lineage below calls new.
    rows.append(row("531902", "Hill Road S.O", "ANDHRA PRADESH", "ANAKAPALLI", 17.69, 83.00))
    rows.append(row("533902", "Forest Gate S.O", "ANDHRA PRADESH", "ALLURI SITHARAMA RAJU",
                    17.60, 82.00))
    rows.append(row("781902", "River Town S.O", "ASSAM", "KAMRUP METRO", 26.15, 91.75))
    return rows


SYNTHETIC = [
    entry("Andhra Pradesh", "Anakapalli", ["Visakhapatanam"]),
    entry("Andhra Pradesh", "Alluri Sitharama Raju", ["Visakhapatanam", "East Godavari"]),
    entry("Assam", "Kamrup Metro", ["Kamrup"], source=A.UNVERIFIED),
]


# ---------------------------------------------------------------- the table

def test_reviewed_table_is_consistent_and_every_entry_names_a_source():
    lineage = A.load_district_lineage()
    assert lineage.problems == []
    assert lineage.entries
    for e in lineage.entries:
        assert isinstance(e["source"], str) and e["source"].strip()
        assert isinstance(e["year"], int)
        assert e["parents"] and e["district"] not in e["parents"]
        if e["source"] != A.UNVERIFIED:
            assert e.get("evidence") and e.get("retrieved")


def test_reviewed_table_covers_the_required_splits():
    lineage = A.load_district_lineage()

    def parents(state, district):
        return lineage.parents(state, district, include_unverified=True)

    ap = "Andhra Pradesh"
    assert parents(ap, "Anakapalli") == ["Visakhapatanam"]
    assert parents(ap, "Alluri Sitharama Raju") == ["East Godavari", "Visakhapatanam"]
    assert parents(ap, "Sri Sathya Sai") == ["Anantapur"]
    assert parents(ap, "Kakinada") == ["East Godavari"]
    # Canonical since the LGD reconciliation: the official name of the district.
    assert parents(ap, "Dr. B.R. Ambedkar Konaseema") == ["East Godavari"]
    assert A.load_district_table().resolve(ap, "Konaseema") == "Dr. B.R. Ambedkar Konaseema"
    assert parents("Assam", "Kamrup Metro") == ["Kamrup"]
    # A parent is not its own child, and an old district that only gained
    # territory in a reorganisation is not listed as created by a split.
    assert parents("Assam", "Kamrup") == []
    assert parents(ap, "East Godavari") == []
    assert parents(ap, "Visakhapatanam") == []


def test_lookup_is_by_state_and_unverified_entries_are_withheld_by_default():
    lineage = lineage_of(SYNTHETIC)
    assert lineage.problems == []
    assert lineage.parents("Andhra Pradesh", "Anakapalli") == ["Visakhapatanam"]
    assert lineage.parents("Telangana", "Anakapalli") == []
    assert lineage.parents("Assam", "Kamrup Metro") == []
    assert lineage.parents("Assam", "Kamrup Metro", include_unverified=True) == ["Kamrup"]
    assert lineage.related("Andhra Pradesh", "Visakhapatanam", "Anakapalli")
    assert lineage.related("Andhra Pradesh", "Anakapalli", "Visakhapatanam")
    # Two children of one parent are not a parent and child.
    assert not lineage.related("Andhra Pradesh", "Anakapalli", "Alluri Sitharama Raju")
    assert not lineage.related("Assam", "Kamrup", "Kamrup Metro")
    assert lineage.related("Assam", "Kamrup", "Kamrup Metro", include_unverified=True)


@pytest.mark.parametrize("bad, word", [
    (entry("Andhra Pradesh", "Anakapalli", ["Vizag"]), "not a canonical"),
    (entry("Andhra Pradesh", "Anakapali", ["Visakhapatanam"]), "not a canonical"),
    (entry("Andhra Pradesh", "Anakapalli", ["Anakapalli"]), "its own parent"),
    (entry("Andhra Pradesh", "Anakapalli", []), "missing parents"),
    (entry("Andhra Pradesh", "Anakapalli", ["Visakhapatanam"], source=""), "missing source"),
    (entry("Andhra Pradesh", "Anakapalli", ["Visakhapatanam"], year="2022"), "year"),
    (entry("Andhra Pradesh", "Anakapalli", ["Visakhapatanam"], evidence=""), "evidence"),
    (entry("Andhra Pradesh", "Anakapalli", ["Visakhapatanam"], retrieved=""), "retrieved"),
])
def test_table_problems_are_reported(bad, word):
    problems = lineage_of([bad]).problems
    assert problems and any(word in p for p in problems), problems


def test_duplicate_entry_is_a_problem():
    twice = [entry("Andhra Pradesh", "Anakapalli", ["Visakhapatanam"])] * 2
    assert any("duplicate" in p for p in lineage_of(twice).problems)


def test_build_stops_on_an_inconsistent_table(tmp_path):
    bad = lineage_of([entry("Andhra Pradesh", "Anakapalli", ["Vizag"])])
    with pytest.raises(SystemExit):
        run_build(tmp_path, split_rows(), lineage=bad)


# ---------------------------------------------------------------- the build

@pytest.fixture(scope="module")
def built(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("lineage")
    lineage = lineage_of(SYNTHETIC)
    src, out, report = run_build(tmp, split_rows(), lineage=lineage)
    return {"src": src, "out": out, "report": report, "lineage": lineage,
            "pincodes": load(out, "pincodes.json")}


def test_former_districts_are_written_for_sourced_splits_only(built):
    p = built["pincodes"]
    assert p["531902"]["former_districts"] == ["Visakhapatanam"]
    assert p["533902"]["former_districts"] == ["East Godavari", "Visakhapatanam"]
    # The Assam entry is unverified: nothing is written for it.
    assert p["781902"]["district"] == "Kamrup Metro"
    assert "former_districts" not in p["781902"]
    # A parent district and an unrelated district carry no key at all.
    assert "former_districts" not in p["781901"]
    assert "former_districts" not in p["530901"]
    assert sum("former_districts" in r for r in p.values()) == 2


def test_existing_keys_and_their_order_are_unchanged(tmp_path, built):
    _, plain_out, _ = run_build(tmp_path, split_rows(), name="plain", lineage=lineage_of([]))
    plain = load(plain_out, "pincodes.json")
    assert not any("former_districts" in r for r in plain.values())
    for pin, rec in built["pincodes"].items():
        without = {k: v for k, v in rec.items() if k != "former_districts"}
        assert without == plain[pin]
        assert list(without) == list(plain[pin])
        if "former_districts" in rec:
            assert list(rec)[-1] == "former_districts"


def test_report_counts_what_was_written_and_what_was_withheld(built):
    info = built["report"]["lineage"]
    assert info["entries"] == 3
    assert info["entries_sourced"] == 2 and info["entries_unverified"] == 1
    assert info["records_with_former_districts"] == 2
    assert info["records_withheld_unverified"] == 1
    assert info["unverified"] == ["Assam / Kamrup Metro"]


def test_gates_accept_the_new_key_and_catch_a_bad_one(built, tmp_path):
    results = G.run_gates(built["out"], built["src"], lineage=built["lineage"])
    for name in ("schema", "no-nulls", "districts", "deterministic", "manifest"):
        assert gate(results, name)["passed"], gate(results, name)

    src, out, _ = run_build(tmp_path, split_rows(), lineage=built["lineage"])

    def write(fn):
        data = load(out, "pincodes.json")
        fn(data)
        (out / "pincodes.json").write_text(json.dumps(data), encoding="utf-8")

    def run():
        return G.run_gates(out, src, lineage=built["lineage"])

    write(lambda p: p["531902"].update(former_districts=[]))
    assert not gate(run(), "schema")["passed"]
    write(lambda p: p["531902"].update(former_districts=["Visakhapatanam", None]))
    results = run()
    assert not gate(results, "schema")["passed"] and not gate(results, "no-nulls")["passed"]
    write(lambda p: p["531902"].update(former_districts="Visakhapatanam"))
    assert not gate(run(), "schema")["passed"]
    # A name that is not a canonical district of the record's state.
    write(lambda p: p["531902"].update(former_districts=["Vizag"]))
    assert not gate(run(), "districts")["passed"]
    # A parent that the lineage table does not give for that district.
    write(lambda p: p["531902"].update(former_districts=["Guntur"]))
    assert not gate(run(), "districts")["passed"]
    # A parent written from an unverified entry.
    write(lambda p: (p["531902"].update(former_districts=["Visakhapatanam"]),
                     p["781902"].update(former_districts=["Kamrup"])))
    assert not gate(run(), "districts")["passed"]


def test_gate_districts_fails_on_an_inconsistent_lineage_table(built):
    bad = lineage_of([entry("Andhra Pradesh", "Anakapalli", ["Vizag"])])
    g = gate(G.run_gates(built["out"], built["src"], lineage=bad), "districts")
    assert not g["passed"] and "lineage" in g["detail"]


def test_manifest_describes_the_new_key(built):
    manifest = load(built["out"], "SOURCES.json")
    assert "former_districts" in manifest["files"]["pincodes.json"]["description"]
    assert "district_lineage.json" in manifest["modifications"]
