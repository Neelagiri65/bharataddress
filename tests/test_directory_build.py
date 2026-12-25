"""Tests for scripts/directory/build.py and scripts/directory/gates.py.

The input is a small SYNTHETIC directory written below: invented office
names, invented pincodes, rounded coordinates. No row of the real India Post
directory is in this repository. Everything runs in a temporary directory.
"""
from __future__ import annotations

import csv
import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts" / "directory"
sys.path.insert(0, str(SCRIPTS))

import aliases as A  # noqa: E402
import build as B  # noqa: E402
import gates as G  # noqa: E402

HEADER = ["circlename", "regionname", "divisionname", "officename", "pincode",
          "officetype", "delivery", "district", "statename", "latitude", "longitude"]

# One plain pincode per state or union territory: (pincode, state label as the
# directory prints it, district label, latitude, longitude).
PLAIN = [
    ("744901", "ANDAMAN AND NICOBAR ISLANDS", "NICOBARS", 9.2, 92.8),
    ("530901", "ANDHRA PRADESH", "GUNTUR", 16.3, 80.4),
    ("791901", "ARUNACHAL PRADESH", "TAWANG", 27.6, 91.9),
    ("781901", "ASSAM", "KAMRUP", 26.2, 91.7),
    ("800901", "BIHAR", "PATNA", 25.6, 85.1),
    ("160901", "CHANDIGARH", "CHANDIGARH", 30.7, 76.8),
    ("495901", "Chattisgarh", "BILASPUR", 22.1, 82.1),
    ("396901", "THE DADRA AND NAGAR HAVELI AND DAMAN AND DIU", "DADRA AND NAGAR HAVELI", 20.3, 73.0),
    ("110901", "DELHI", "NEW DELHI", 28.6, 77.2),
    ("403901", "GOA", "NORTH GOA", 15.5, 73.8),
    ("380901", "GUJARAT", "SURAT", 21.2, 72.8),
    ("122901", "HARYANA", "GURUGRAM", 28.4, 77.0),
    ("174901", "HIMACHAL PRADESH", "BILASPUR", 31.3, 76.8),
    ("180901", "JAMMU AND KASHMIR", "JAMMU", 32.7, 74.9),
    ("834901", "JHARKHAND", "RANCHI", 23.4, 85.3),
    ("570901", "KARNATAKA", "MYSURU", 12.3, 76.6),
    ("695901", "KERALA", "KOLLAM", 8.9, 76.6),
    ("194901", "LADAKH", "LEH LADAKH", 34.2, 77.6),
    ("682901", "LAKSHADWEEP", "LAKSHADWEEP DISTRICT", 10.6, 72.6),
    ("462901", "MADHYA PRADESH", "BHOPAL", 23.3, 77.4),
    ("411901", "MAHARASHTRA", "PUNE", 18.5, 73.9),
    ("795901", "MANIPUR", "THOUBAL", 24.6, 94.0),
    ("793901", "MEGHALAYA", "RI BHOI", 25.9, 91.9),
    ("796901", "MIZORAM", "AIZAWL", 23.7, 92.7),
    ("797901", "NAGALAND", "KOHIMA", 25.7, 94.1),
    ("751901", "Orissa", "PURI", 19.8, 85.8),
    ("605901", "Pondicherry", "PONDICHERRY", 11.9, 79.8),
    ("141901", "PUNJAB", "LUDHIANA", 30.9, 75.9),
    ("302901", "RAJASTHAN", "JAIPUR", 26.9, 75.8),
    ("737901", "SIKKIM", "EAST DISTRICT", 27.3, 88.6),
    ("600901", "TAMIL NADU", "CHENNAI", 13.1, 80.3),
    ("500901", "TELANGANA", "HYDERABAD", 17.4, 78.5),
    ("799901", "TRIPURA", "West Tripura", 23.8, 91.3),
    ("226901", "UTTAR PRADESH", "LUCKNOW", 26.8, 80.9),
    ("248901", "Uttaranchal", "DEHRADUN", 30.3, 78.0),
    ("700901", "WEST BENGAL", "KOLKATA", 22.6, 88.4),
]


def row(pin, name, state, district, lat="", lon="", delivery="Delivery", kind="BO",
        division="Fixture Division"):
    return ["Fixture Circle", "Fixture Region", division, name, pin, kind,
            delivery, district, state, str(lat), str(lon)]


def fixture_rows() -> list[list[str]]:
    rows = []
    for pin, state, district, lat, lon in PLAIN:
        rows.append(row(pin, f"Fixture {pin} S.O", state, district, lat, lon, kind="PO"))
        rows.append(row(pin, f"Sample {pin} B.O", state, district, lat + 0.02, lon + 0.02))
    # Multi-district pincode. The FIRST row is the minority district, so a
    # first-row-wins build would answer Bengaluru Rural.
    rows.append(row("560902", "Edge Village B.O", "KARNATAKA", "BENGALURU RURAL", 13.10, 77.60))
    rows.append(row("560902", "Outer Village B.O", "KARNATAKA", "BENGALURU RURAL", 13.11, 77.61))
    for i in range(3):
        rows.append(row("560902", f"City Block {i} S.O", "KARNATAKA", "BENGALURU URBAN",
                        12.97 + i / 100, 77.59))
    # Two-state pincode: nine offices in Puducherry, one across the border.
    for i in range(9):
        rows.append(row("605902", f"Enclave {i} B.O", "PUDUCHERRY", "PONDICHERRY", 11.93, 79.82))
    rows.append(row("605902", "Border Hamlet B.O", "TAMIL NADU", "VILLUPURAM", 11.94, 79.80))
    # Pre-2014 label: Hyderabad still printed under Andhra Pradesh.
    rows.append(row("500902", "Old Label S.O", "ANDHRA PRADESH", "HYDERABAD", 17.41, 78.48))
    rows.append(row("500902", "Old Label East B.O", "ANDHRA PRADESH", "HYDERABAD", 17.42, 78.49))
    # Ladakh district still printed under Jammu & Kashmir.
    rows.append(row("194902", "High Pass B.O", "JAMMU & KASHMIR", "KARGIL", 34.50, 76.10))
    # Renamed districts, and the same name in another state that is NOT renamed.
    rows.append(row("431902", "Caves Road S.O", "MAHARASHTRA", "AURANGABAD", 19.88, 75.34))
    rows.append(row("824902", "River Bank S.O", "BIHAR", "AURANGABAD", 24.75, 84.37))
    rows.append(row("461902", "Ghat Road S.O", "MADHYA PRADESH", "HOSHANGABAD", 22.75, 77.72))
    rows.append(row("211902", "Confluence S.O", "UTTAR PRADESH", "ALLAHABAD", 25.44, 81.85))
    # Old union-territory label from before the 2020 merger.
    rows.append(row("396902", "Sea Face S.O", "DAMAN & DIU", "DAMAN", 20.41, 72.85))
    # Junk rows: a "Null" state and district, and an "NA" pair, inside a good pincode.
    rows.append(row("800901", "Ghost B.O", "Null", "Null", 25.61, 85.11))
    rows.append(row("800901", "Blank B.O", "NA", "NA", "NA", "NA"))
    # Coordinates: outside India, transposed, far from the other offices, unparseable.
    rows.append(row("302901", "Far Away B.O", "RAJASTHAN", "JAIPUR", 51.5, -0.1))
    rows.append(row("302901", "Swapped B.O", "RAJASTHAN", "JAIPUR", 75.8, 26.9))
    rows.append(row("411901", "Wrong Pin B.O", "MAHARASHTRA", "PUNE", 20.9, 78.9))
    rows.append(row("411901", "Typo B.O", "MAHARASHTRA", "PUNE", "18°31'", "73.9"))
    # Duplicate offices: the same office three times must be one name and one vote.
    rows.append(row("226902", "Twin S.O", "UTTAR PRADESH", "UNNAO", 26.55, 80.49))
    rows.append(row("226902", "Twin SO", "UTTAR PRADESH", "UNNAO", 26.55, 80.49))
    rows.append(row("226902", "Twin S.O", "UTTAR PRADESH", "UNNAO", 26.55, 80.49))
    rows.append(row("226902", "First B.O", "UTTAR PRADESH", "LUCKNOW", 26.80, 80.90))
    rows.append(row("226902", "Second B.O", "UTTAR PRADESH", "LUCKNOW", 26.81, 80.91))
    # Delivery offices outvote non-delivery ones, whatever their number.
    rows.append(row("600902", "Counter One S.O", "TAMIL NADU", "CHENNAI", 13.08, 80.27, "Non Delivery"))
    rows.append(row("600902", "Counter Two S.O", "TAMIL NADU", "CHENNAI", 13.08, 80.27, "Non Delivery"))
    rows.append(row("600902", "Beat Office S.O", "TAMIL NADU", "THIRUVALLUR", 13.12, 80.25))
    # A pincode with no delivery office at all still gets an answer.
    rows.append(row("700902", "Counter Only S.O", "WEST BENGAL", "HOWRAH", 22.59, 88.31, "Non Delivery"))
    rows.extend(city_rows())
    # Malformed pincodes are skipped.
    rows.append(row("12345", "Short Pin B.O", "DELHI", "NEW DELHI", 28.6, 77.2))
    rows.append(row("012345", "Zero Pin B.O", "DELHI", "NEW DELHI", 28.6, 77.2))
    return rows


def city_rows() -> list[list[str]]:
    """Rows for the city rule (tests/test_directory_build_city.py). All invented."""
    rows = []
    # Metro map: a Delhi district that is a compass word, Mumbai Suburban, and
    # the Hyderabad split (prefix 500 of a neighbouring district is the city,
    # prefix 501 of the same district is not).
    rows.append(row("110905", "Ring Market S.O", "DELHI", "SOUTH WEST", 28.58, 77.07, kind="PO"))
    rows.append(row("400902", "Creek Side S.O", "MAHARASHTRA", "MUMBAI SUBURBAN", 19.12, 72.85,
                    kind="PO"))
    rows.append(row("500903", "Tech Park S.O", "TELANGANA", "RANGA REDDY", 17.44, 78.36, kind="PO"))
    rows.append(row("501902", "Far Mandal S.O", "TELANGANA", "RANGA REDDY", 17.20, 78.10, kind="PO"))
    rows.append(row("501902", "Far Mandal East B.O", "TELANGANA", "RANGA REDDY", 17.21, 78.11))
    # A small town: its head office gives its name to the postal division.
    rows.append(row("534902", "Fixtureganj H.O", "ANDHRA PRADESH", "WEST GODAVARI", 16.54, 81.52,
                    kind="HO", division="Fixtureganj Division"))
    rows.append(row("534902", "Fixtureganj Bazaar S.O", "ANDHRA PRADESH", "WEST GODAVARI",
                    16.54, 81.53, "Non Delivery", kind="PO", division="Fixtureganj Division"))
    # A head office named after a neighbourhood: the division carries another name.
    rows.append(row("534903", "Market Yard H.O", "ANDHRA PRADESH", "WEST GODAVARI", 16.71, 81.10,
                    kind="HO", division="Fixtureganj Division"))
    # Two head offices in one pincode: no single town.
    rows.append(row("534904", "Samplepur H.O", "ANDHRA PRADESH", "WEST GODAVARI", 16.60, 81.40,
                    kind="HO", division="Samplepur Division"))
    rows.append(row("534904", "Samplepur Fort H.O", "ANDHRA PRADESH", "WEST GODAVARI", 16.60,
                    81.41, kind="HO", division="Samplepur Division"))
    # A head office that still carries the old name of a renamed district.
    rows.append(row("461903", "Hoshangabad H.O", "MADHYA PRADESH", "HOSHANGABAD", 22.75, 77.72,
                    kind="HO", division="Hoshangabad Division"))
    # A head office that carries the district's current name: old names still travel.
    rows.append(row("211903", "Prayagraj H.O", "UTTAR PRADESH", "ALLAHABAD", 25.45, 81.84,
                    kind="HO", division="Prayagraj Division"))
    # A head office printed in capitals, with a qualifier in the division name.
    rows.append(row("141902", "FIXTUREKOT HO", "PUNJAB", "LUDHIANA", 30.70, 76.20,
                    kind="HO", division="Fixturekot City Division"))
    # A head office whose division is named after the district, but whose name
    # two other offices of the district carry. With the second guard off (the
    # default) the pincode answers with the district; with it on, the town.
    rows.append(row("800902", "Sampleganj H.O", "BIHAR", "PATNA", 25.40, 85.30, kind="HO"))
    rows.append(row("800903", "Sampleganj Bazaar S.O", "BIHAR", "PATNA", 25.41, 85.31, kind="PO"))
    rows.append(row("800903", "East Sampleganj B.O", "BIHAR", "PATNA", 25.42, 85.32))
    # Only one other office carries the name: not enough.
    rows.append(row("302902", "Lonetown H.O", "RAJASTHAN", "JAIPUR", 26.80, 75.70, kind="HO"))
    rows.append(row("302903", "Lonetown Chowk S.O", "RAJASTHAN", "JAIPUR", 26.81, 75.71, kind="PO"))
    # A rural pincode with branch offices only: no town can be named.
    rows.append(row("534905", "Canal Hamlet B.O", "ANDHRA PRADESH", "WEST GODAVARI", 16.80, 81.30))
    rows.append(row("534905", "Palm Grove B.O", "ANDHRA PRADESH", "WEST GODAVARI", 16.81, 81.31))
    # A district whose name is a metro name plus "Rural" (allow-listed with a reason).
    rows.append(row("562902", "Silk Farm S.O", "KARNATAKA", "BENGALURU RURAL", 13.25, 77.55,
                    kind="PO"))
    return rows


def write_csv(path: Path, rows) -> Path:
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(HEADER)
        w.writerows(rows)
    return path


def run_build(tmp_path: Path, rows, name="out", **kw):
    src = write_csv(tmp_path / f"{name}.csv", rows)
    out = tmp_path / name
    report = B.build(src, out, retrieved="2026-01-02", obtained_via="synthetic fixture", **kw)
    return src, out, report


def load(out: Path, name: str):
    return json.loads((out / name).read_text(encoding="utf-8"))


def gate(results, name):
    return next(r for r in results if r["name"] == name)


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("directory")
    src, out, report = run_build(tmp, fixture_rows())
    return {"src": src, "out": out, "report": report,
            "pincodes": load(out, "pincodes.json"), "localities": load(out, "localities.json")}


# ---------------------------------------------------------------- tables

def test_alias_tables_are_consistent():
    table = A.load_district_table()
    assert table.problems == []
    assert len(A.STATES) == 36 and len(set(A.STATES)) == 36
    assert set(table.reference) == set(A.STATES)
    for e in table.entries:
        if "source" in e:
            assert e["source"].startswith("http"), e
            assert e["retrieved"] and e["evidence"], e
        else:
            # Another spelling of the name the directory prints, with a reason.
            assert e["reason"].strip() and e["kind"] in ("spelling", "alias"), e
            assert "rewrites_directory_label" not in e, e


def _overlay(*entries):
    reference = json.loads(A.REFERENCE_PATH.read_text(encoding="utf-8"))
    return A.DistrictTable(reference, {"entries": list(entries)})


def test_overlay_entry_needs_a_source_or_a_reason():
    base = {"state": "Assam", "canonical": "Kamrup Metro", "aliases": ["Kamrup Metropolitan"],
            "kind": "spelling"}
    assert _overlay({**base, "reason": "longer form of the same name"}).problems == []
    assert any("source" in p for p in _overlay(base).problems)
    # A reason does not replace the dated source of an entry that changes
    # the name the directory prints.
    rewrite = {**base, "reason": "x", "rewrites_directory_label": "KAMRUP METRO"}
    assert any("source" in p for p in _overlay(rewrite).problems)
    assert any("source" in p for p in _overlay({**base, "kind": "rename", "reason": "x"}).problems)


def test_an_alias_never_merges_two_districts():
    merge = {"state": "Assam", "canonical": "Kamrup Metro", "aliases": ["Kamrup"],
             "kind": "alias", "reason": "wrong on purpose"}
    assert any("already resolves" in p for p in _overlay(merge).problems)
    table = A.load_district_table()
    canon = {(s, A.key(n)): n for s, names in table.reference.items() for n in names}
    for e in table.entries:
        for alias in e["aliases"]:
            assert canon.get((e["state"], A.key(alias)), e["canonical"]) == e["canonical"], e


def test_spellings_found_missing_by_the_district_recall_diagnosis():
    table = A.load_district_table()
    an, ap = "Andaman and Nicobar Islands", "Andhra Pradesh"
    assert table.resolve(an, "South Andaman") == "South Andamans"
    # Since the second LGD pass the LGD name is canonical and the
    # directory's spelling the alias.
    assert table.resolve(ap, "Visakhapatnam") == "Visakhapatnam"
    assert table.resolve(ap, "Visakhapatanam") == "Visakhapatnam"
    for spelling in ("Alluri Seetharama Raju", "Alluri Sitarama Raju", "Alluri Seetarama Raju",
                     "ALLURI SITHARAMARAJU", "Alluri seetharamaraju"):
        assert table.resolve(ap, spelling) == "Alluri Sitharama Raju", spelling
    assert table.resolve(ap, "Ananthapuramu") == "Ananthapuramu"
    assert table.resolve(ap, "Anantapur") == "Ananthapuramu"
    assert table.resolve(ap, "ANANTHAPURAMU(D)") == "Ananthapuramu"
    assert table.resolve(ap, "Ananthapuramu (D)") == "Ananthapuramu"
    # Not known outside its own state.
    assert table.resolve("Telangana", "Visakhapatnam") is None
    # Kamrup and Kamrup Metro are different districts: related through the
    # lineage table only, never through an alias.
    assert table.resolve("Assam", "Kamrup") == "Kamrup"
    assert table.resolve("Assam", "Kamrup Metro") == "Kamrup Metro"
    assert table.resolve("Assam", "Kamrup Metropolitan") == "Kamrup Metro"
    index = table.alias_index()
    assert "Kamrup" not in index["Assam"] and "Kamrup Metro" not in index["Assam"]
    for e in table.entries:
        if e["state"] == "Assam" and e["canonical"] in ("Kamrup", "Kamrup Metro"):
            assert A.key("Kamrup") not in {A.key(a) for a in e["aliases"]}
            assert A.key("Kamrup Metro") not in {A.key(a) for a in e["aliases"]}


def test_alias_file_of_the_build_carries_the_new_spellings(built):
    index = load(built["out"], "district_aliases.json")
    assert index["Andaman and Nicobar Islands"]["South Andaman"] == "South Andamans"
    ap = index["Andhra Pradesh"]
    assert ap["Visakhapatanam"] == "Visakhapatnam"
    assert ap["Anantapur"] == "Ananthapuramu" and ap["Ananthapuramu (D)"] == "Ananthapuramu"
    assert ap["Alluri Seetharama Raju"] == "Alluri Sitharama Raju"
    assert ap["Alluri Sitarama Raju"] == "Alluri Sitharama Raju"
    assert index["Assam"]["Kamrup Metropolitan"] == "Kamrup Metro"


def test_a_written_form_is_not_offered_as_a_city_name():
    import cities as C
    old = C.district_old_names(A.load_district_table())
    names = old[("Andhra Pradesh", "Ananthapuramu")]
    assert "Anantapur" in names and "Ananthapuramu (D)" not in names
    assert old[("Andhra Pradesh", "Visakhapatnam")] == ["Visakhapatanam"]


def test_state_aliases():
    assert A.canonical_state("ORISSA") == "Odisha"
    assert A.canonical_state("Chattisgarh") == "Chhattisgarh"
    assert A.canonical_state("Daman & Diu") == "Dadra and Nagar Haveli and Daman and Diu"
    assert A.canonical_state("LADAKH") == "Ladakh"
    assert A.canonical_state("Null") is None and A.canonical_state("NA") is None
    assert A.canonical_state("Atlantis") is None


def test_district_lookup_is_by_state():
    table = A.load_district_table()
    assert table.resolve("Maharashtra", "AURANGABAD") == "Chhatrapati Sambhajinagar"
    assert table.resolve("Bihar", "AURANGABAD") == "Aurangabad"
    assert table.resolve("Karnataka", "Bangalore") == "Bengaluru Urban"
    assert table.resolve("Haryana", "Gurgaon") == "Gurugram"
    assert table.resolve("Kerala", "Gurgaon") is None
    assert table.resolve("Himachal Pradesh", "Bilaspur") == "Bilaspur"
    assert table.resolve("Chhattisgarh", "Bilaspur") == "Bilaspur"


# ---------------------------------------------------------------- build

def test_majority_vote_not_first_row(built):
    rec = built["pincodes"]["560902"]
    assert rec["district"] == "Bengaluru Urban" and rec["state"] == "Karnataka"
    assert rec["districts"] == [
        {"district": "Bengaluru Urban", "state": "Karnataka", "offices": 3},
        {"district": "Bengaluru Rural", "state": "Karnataka", "offices": 2},
    ]
    assert rec["ambiguous"] is True


def test_single_district_pincode_has_no_extra_keys(built):
    rec = built["pincodes"]["110901"]
    assert "districts" not in rec and "ambiguous" not in rec
    assert list(rec)[:7] == ["pincode", "district", "city", "city_source", "city_aliases",
                             "state", "offices"]


def test_two_state_pincode_is_ambiguous_even_with_a_clear_majority(built):
    rec = built["pincodes"]["605902"]
    assert rec["state"] == "Puducherry" and rec["district"] == "Puducherry"
    assert rec["ambiguous"] is True
    assert {d["state"] for d in rec["districts"]} == {"Puducherry", "Tamil Nadu"}
    assert rec["districts"][0]["offices"] == 9


def test_pre_2014_telangana_label_is_moved(built):
    rec = built["pincodes"]["500902"]
    assert (rec["state"], rec["district"]) == ("Telangana", "Hyderabad")
    assert built["report"]["input"]["rows_moved_to_successor_state"] == 3


def test_ladakh_is_separate(built):
    assert built["pincodes"]["194901"]["state"] == "Ladakh"
    assert built["pincodes"]["194902"]["state"] == "Ladakh"
    assert built["pincodes"]["194902"]["district"] == "Kargil"
    assert built["pincodes"]["180901"]["state"] == "Jammu and Kashmir"


def test_renamed_districts_and_alias_file(built):
    p = built["pincodes"]
    assert p["431902"]["district"] == "Chhatrapati Sambhajinagar"
    assert p["824902"]["district"] == "Aurangabad" and p["824902"]["state"] == "Bihar"
    assert p["461902"]["district"] == "Narmadapuram"
    assert p["211902"]["district"] == "Prayagraj"
    assert p["737901"]["district"] == "Gangtok"
    index = load(built["out"], "district_aliases.json")
    assert index["Maharashtra"]["Aurangabad"] == "Chhatrapati Sambhajinagar"
    assert index["Uttar Pradesh"]["Allahabad"] == "Prayagraj"
    assert index["Karnataka"]["Bangalore"] == "Bengaluru Urban"
    assert "Bihar" not in index


def test_state_names_are_normalised(built):
    p = built["pincodes"]
    assert p["751901"]["state"] == "Odisha"
    assert p["248901"]["state"] == "Uttarakhand"
    assert p["396902"]["state"] == "Dadra and Nagar Haveli and Daman and Diu"
    assert p["396901"]["state"] == "Dadra and Nagar Haveli and Daman and Diu"
    assert {r["state"] for r in p.values()} == set(A.STATES)


def test_junk_rows_do_not_vote(built):
    rec = built["pincodes"]["800901"]
    assert (rec["state"], rec["district"]) == ("Bihar", "Patna")
    assert "districts" not in rec
    assert built["report"]["input"]["rows_junk_state_or_district"] == 2
    text = (built["out"] / "pincodes.json").read_text(encoding="utf-8")
    assert '"Null"' not in text and "null" not in text and '"NA"' not in text


def test_all_junk_pincode_is_dropped(tmp_path):
    rows = fixture_rows() + [row("110902", "Nobody B.O", "NA", "NA", 28.6, 77.2)]
    _, out, report = run_build(tmp_path, rows)
    assert "110902" not in load(out, "pincodes.json")
    assert report["input"]["dropped_pincodes"] == ["110902"]


def test_centroid_is_the_median_of_accepted_points(built):
    p, counts = built["pincodes"], built["report"]["input"]
    # Jaipur: the point outside India and the transposed point are rejected.
    assert (p["302901"]["latitude"], p["302901"]["longitude"]) == (26.91, 75.81)
    assert counts["coord_outside"] == 1 and counts["coord_transposed"] == 1
    # Pune: the office 400 km away and the unparseable value are rejected.
    assert (p["411901"]["latitude"], p["411901"]["longitude"]) == (18.51, 73.91)
    assert counts["coord_unparseable"] == 1
    for rec in p.values():
        assert B.in_box(rec["latitude"], rec["longitude"], A.INDIA_BOX)


def test_far_office_is_dropped_by_the_spread_rule():
    counts = B.collections.Counter()
    c, _ = B.centroid([(18.50, 73.90), (18.52, 73.92), (18.51, 73.91), (20.9, 78.9)], None, counts)
    assert c == (18.51, 73.91)
    assert counts["coord_rejected_far_from_other_offices"] == 1
    # Two offices that disagree give no answer on their own ...
    c, left = B.centroid([(18.5, 73.9), (20.9, 78.9)], None, counts)
    assert c is None and len(left) == 2
    # ... until neighbouring pincodes settle it.
    near = [(18.4, 73.8), (18.6, 74.0), (18.5, 73.7)]
    assert B.centroid_from_neighbours(left, near, counts) == (18.5, 73.9)
    assert B.centroid_from_neighbours(left, near[:1], counts) is None


def test_centroid_far_from_its_sorting_district_is_withheld_or_recomputed(tmp_path):
    rows = fixture_rows() + [
        row("411903", "Hill Road S.O", "MAHARASHTRA", "PUNE", 18.52, 73.86),
        row("411904", "Camp S.O", "MAHARASHTRA", "PUNE", 18.51, 73.88),
        # One office, 600 km from every other 411 pincode: no centroid.
        row("411905", "Lone S.O", "MAHARASHTRA", "PUNE", 21.1, 79.1),
        # Two of three offices are 600 km away; the one in the district is kept.
        row("411906", "Stray One B.O", "MAHARASHTRA", "PUNE", 21.1, 79.1),
        row("411906", "Stray Two B.O", "MAHARASHTRA", "PUNE", 21.11, 79.11),
        row("411906", "Home B.O", "MAHARASHTRA", "PUNE", 18.55, 73.95),
    ]
    _, out, report = run_build(tmp_path, rows)
    p = load(out, "pincodes.json")
    assert "latitude" not in p["411905"] and "longitude" not in p["411905"]
    assert (p["411906"]["latitude"], p["411906"]["longitude"]) == (18.55, 73.95)
    assert report["input"]["pincodes_no_centroid_far_from_sorting_district"] == 1


def test_state_extent_rejects_a_point_in_the_wrong_state():
    counts = B.collections.Counter()
    extent = (15.0, 22.0, 72.0, 81.0)
    c, _ = B.centroid([(18.5, 73.9), (28.6, 77.2)], extent, counts)
    assert c == (18.5, 73.9)
    assert counts["coord_rejected_outside_state_extent"] == 1


def test_duplicate_offices_count_once(built):
    rec = built["pincodes"]["226902"]
    assert rec["offices"] == ["First", "Second", "Twin"]
    # Unnao has one distinct office, Lucknow two: Lucknow wins.
    assert rec["district"] == "Lucknow"
    assert rec["districts"][0] == {"district": "Lucknow", "state": "Uttar Pradesh", "offices": 2}
    assert built["localities"]["226902"] == ["first", "second", "twin"]


def test_delivery_offices_decide(built):
    assert built["pincodes"]["600902"]["district"] == "Thiruvallur"
    assert built["pincodes"]["700902"]["district"] == "Howrah"
    assert built["report"]["input"]["pincodes_vote_fell_back_to_non_delivery_offices"] == 1


def test_malformed_pincodes_are_skipped(built):
    assert "12345" not in built["pincodes"] and "012345" not in built["pincodes"]
    assert built["report"]["input"]["rows_bad_pincode"] == 2


def test_localities_schema(built):
    loc = built["localities"]
    assert set(loc) == set(built["pincodes"])
    for names in loc.values():
        assert names == sorted(set(names)) and all(n == n.lower() for n in names)
    assert loc["110901"] == ["fixture 110901", "sample 110901"]


def test_manifest(built):
    m = load(built["out"], "SOURCES.json")
    src = m["sources"][0]
    assert src["retrieved"] == "2026-01-02" and src["obtained_via"] == "synthetic fixture"
    assert src["input_sha256"] == B.sha256_file(built["src"])
    assert src["input_rows"] == len(fixture_rows())
    assert "Government Open Data License - India" in src["attribution"]
    # The statement names the official publication and never invents a year.
    assert B.OFFICIAL_URL in src["attribution"]
    assert "year of publication not recorded" in src["attribution"]
    dated = B.attribution("2026-11-26", "2026-12-24")
    assert ", 2026, " in dated and ", 26/11, " in dated
    assert set(m["files"]) == set(B.DATA_FILES)
    for name, entry in m["files"].items():
        assert entry["sha256"] == B.sha256_file(built["out"] / name)
        assert entry["build_script_version"] == B.BUILD_VERSION
    assert str(built["out"]) not in json.dumps(m)


def test_unknown_district_is_reported_not_swallowed(tmp_path):
    rows = fixture_rows() + [row("110903", "Nowhere B.O", "DELHI", "ZZ UNKNOWN", 28.6, 77.2)]
    _, out, report = run_build(tmp_path, rows)
    assert report["input"]["unresolved_district_labels"] == {"Delhi / ZZ UNKNOWN": 1}


def test_overrides_are_validated_and_applied(tmp_path):
    good = {"110901": {"state": "Haryana", "district": "Gurugram", "reason": "test",
                       "source": "test", "reviewed": "2026-01-02"}}
    _, out, report = run_build(tmp_path, fixture_rows(), overrides=good)
    assert load(out, "pincodes.json")["110901"]["district"] == "Gurugram"
    assert report["input"]["pincodes_overridden"] == 1
    bad = {"110901": {"state": "Haryana", "district": "Gurgaon", "reason": "x",
                      "source": "x", "reviewed": "x"}}
    with pytest.raises(SystemExit):
        run_build(tmp_path, fixture_rows(), name="bad", overrides=bad)


def _unverified_rows():
    # Invented pincodes: three neighbours with the same first four digits in
    # Telangana and one whose only office is labelled with another state.
    return fixture_rows() + [
        row("504901", "Sample One B.O", "TELANGANA", "ADILABAD", 19.6, 78.5),
        row("504902", "Sample Two B.O", "TELANGANA", "ADILABAD", 19.6, 78.5),
        row("504903", "Sample Three B.O", "TELANGANA", "NIRMAL", 19.1, 78.3),
        row("504946", "Sample Four B.O", "ANDHRA PRADESH", "PRAKASAM", 19.5, 78.6),
    ]


def test_an_override_without_a_verified_district_uses_the_fallback_and_is_reported(tmp_path):
    entry = {"state": "Telangana", "district_unverified": True, "reason": "test",
             "source": "test", "reviewed": "2026-01-02"}
    _, out, report = run_build(tmp_path, _unverified_rows(), overrides={"504946": entry})
    rec = load(out, "pincodes.json")["504946"]
    # The state is the reviewed one; the district is the plurality district
    # of the neighbouring pincodes (same first four digits) in that state.
    assert rec["state"] == "Telangana" and rec["district"] == "Adilabad"
    assert rec["ambiguous"] is True
    assert report["input"]["pincodes_overridden"] == 1
    assert report["input"]["overrides_district_unverified"] == {
        "504946": {"state": "Telangana", "district": "Adilabad", "prefix": "5049",
                   "neighbours": {"Adilabad": 2, "Nirmal": 1}}}
    import io
    text = io.StringIO()
    B.print_report(report, out=text)
    assert "district unverified" in text.getvalue() and "504946" in text.getvalue()
    # A verified override is not listed there and is not flagged.
    good = {"504946": {"state": "Telangana", "district": "Nirmal", "reason": "test",
                       "source": "test", "reviewed": "2026-01-02"}}
    _, out2, report2 = run_build(tmp_path, _unverified_rows(), name="good", overrides=good)
    assert load(out2, "pincodes.json")["504946"]["district"] == "Nirmal"
    assert "ambiguous" not in load(out2, "pincodes.json")["504946"]
    assert report2["input"]["overrides_district_unverified"] == {}


def test_the_fallback_breaks_ties_alphabetically_and_widens_to_three_digits(tmp_path):
    entry = {"state": "Telangana", "district_unverified": True, "reason": "test",
             "source": "test", "reviewed": "2026-01-02"}
    rows = [r for r in _unverified_rows() if r[4] != "504902"]
    _, out, report = run_build(tmp_path, rows, overrides={"504946": entry})
    assert load(out, "pincodes.json")["504946"]["district"] == "Adilabad"
    # No neighbour shares four digits: the first three decide.
    rows = [["504846" if c == "504946" else c for c in r] for r in _unverified_rows()]
    _, out, report = run_build(tmp_path, rows, name="wide", overrides={"504846": entry})
    assert load(out, "pincodes.json")["504846"]["district"] == "Adilabad"
    assert report["input"]["overrides_district_unverified"]["504846"]["prefix"] == "504"
    # Neighbours of another state do not vote; with none left the build stops.
    lonely = {**entry, "state": "Kerala"}
    with pytest.raises(SystemExit):
        run_build(tmp_path, _unverified_rows(), name="lonely", overrides={"504946": lonely})


def test_an_override_names_a_district_or_says_it_is_unverified_never_both(tmp_path):
    base = {"state": "Telangana", "reason": "x", "source": "x", "reviewed": "x"}
    for bad in (base,
                {**base, "district": "Adilabad", "district_unverified": True},
                {**base, "district_unverified": "yes"},
                {**base, "district_unverified": False}):
        with pytest.raises(SystemExit):
            run_build(tmp_path, _unverified_rows(), name="bad", overrides={"504946": bad})


def test_the_committed_overrides_are_complete():
    table = A.load_district_table()
    overrides = A.load_overrides()
    assert set(overrides) == {"246761", "334002", "384316", "504346", "612906", "799001"}
    # 246761 is the one entry that corrects the district inside the right state.
    assert (overrides["246761"]["state"], overrides["246761"]["district"]) == ("Uttar Pradesh", "Bijnor")
    for pin, o in overrides.items():
        assert o["state"] in A.STATES and not A.prefix_violation(pin, o["state"]), pin
        assert o["reason"].strip() and o["source"].strip() and o["reviewed"], pin
        assert o["state_evidence"].strip() and o["district_evidence"].strip(), pin
        if o.get("district_unverified"):
            assert "district" not in o, pin
        else:
            assert table.resolve(o["state"], o["district"]) == o["district"], pin
    assert [p for p, o in overrides.items() if o.get("district_unverified")] == ["504346"]


def test_refuses_to_write_inside_the_repository(tmp_path):
    with pytest.raises(SystemExit):
        B.resolve_out_dir(str(ROOT / "bharataddress" / "data"), write_package=False)
    with pytest.raises(SystemExit):
        B.resolve_out_dir(str(ROOT / "scratch-output"), write_package=False)
    assert B.resolve_out_dir(str(tmp_path), write_package=False) == tmp_path.resolve()
    assert B.resolve_out_dir(None, write_package=True) == B.PACKAGE_DATA


# ---------------------------------------------------------------- gates

def test_all_gates_pass_on_the_fixture(built):
    # Gate 12 needs a pincode-to-district reference; here a synthetic one that
    # repeats the table (tests/test_directory_build_lgd_gate.py covers the gate).
    reference = {pin: [{"district": r["district"], "state": r["state"]}]
                 for pin, r in built["pincodes"].items()}
    results = G.run_gates(built["out"], built["src"], lgd_pincode_districts=reference)
    assert [r["name"] for r in results] == [
        "key-count", "states", "no-nulls", "prefix-rule", "districts", "india-box",
        "centroids", "schema", "manifest", "deterministic", "city-names", "lgd-agreement"]
    assert all(r["passed"] for r in results), [r for r in results if not r["passed"]]
    assert G.release_ready(results)


def test_gate_key_count_fails_when_too_many_pincodes_drop(tmp_path):
    rows = fixture_rows() + [row(f"1109{i:02d}", "Nobody B.O", "NA", "NA") for i in range(10, 13)]
    src, out, _ = run_build(tmp_path, rows)
    assert not gate(G.run_gates(out, src), "key-count")["passed"]


def test_gate_states_fails_when_a_state_is_missing(tmp_path):
    rows = [r for r in fixture_rows() if r[8] != "GOA"]
    src, out, _ = run_build(tmp_path, rows)
    g = gate(G.run_gates(out, src), "states")
    assert not g["passed"] and "Goa" in g["detail"]


def test_gate_prefix_rule_needs_an_allow_list_entry(tmp_path):
    rows = fixture_rows() + [row("110904", "Misfiled S.O", "KERALA", "KOLLAM", 8.9, 76.6)]
    src, out, _ = run_build(tmp_path, rows)
    assert not gate(G.run_gates(out, src), "prefix-rule")["passed"]
    allow = {"110904": {"state": "Kerala", "reason": "test entry"}}
    assert gate(G.run_gates(out, src, allowlist=allow), "prefix-rule")["passed"]
    wrong = {"110904": {"state": "Goa", "reason": "test entry"}}
    assert not gate(G.run_gates(out, src, allowlist=wrong), "prefix-rule")["passed"]


def test_gate_districts_fails_on_an_unknown_label(tmp_path):
    rows = fixture_rows() + [row("110903", "Nowhere B.O", "DELHI", "ZZ UNKNOWN", 28.6, 77.2)]
    src, out, _ = run_build(tmp_path, rows)
    g = gate(G.run_gates(out, src), "districts")
    assert not g["passed"] and "Zz Unknown" in g["detail"]


def test_gate_centroids_fails_below_99_percent(tmp_path):
    rows = [r[:9] + ["NA", "NA"] if r[4] in ("110901", "403901") else r for r in fixture_rows()]
    src, out, _ = run_build(tmp_path, rows)
    assert not gate(G.run_gates(out, src), "centroids")["passed"]


def _mutate(out: Path, name: str, fn):
    data = load(out, name)
    fn(data)
    (out / name).write_text(json.dumps(data, separators=(",", ":"), ensure_ascii=False),
                            encoding="utf-8")


def test_gates_catch_a_tampered_output(tmp_path):
    src, out, _ = run_build(tmp_path, fixture_rows())

    def tamper(p):
        p["110901"]["city"] = None            # gate 3
        p["403901"]["latitude"] = 51.5        # gate 6
        del p["160901"]["state"]              # gate 8
        p["226901"]["extra"] = 1              # gate 8
    _mutate(out, "pincodes.json", tamper)
    results = G.run_gates(out, src)
    for name in ("no-nulls", "india-box", "schema", "manifest", "deterministic"):
        assert not gate(results, name)["passed"], name


def test_gate_manifest_fails_for_another_input(tmp_path):
    src, out, _ = run_build(tmp_path, fixture_rows())
    other = write_csv(tmp_path / "other.csv", fixture_rows()[:-1])
    assert not gate(G.run_gates(out, other), "manifest")["passed"]


def test_gate_schema_compares_with_a_shipped_table(tmp_path):
    src, out, _ = run_build(tmp_path, fixture_rows())
    shipped = tmp_path / "shipped.json"
    shipped.write_text(json.dumps({"110001": {
        "pincode": "110001", "district": "d", "city": "c", "state": "s", "offices": ["o"],
        "latitude": 1.5, "longitude": 2.5}}), encoding="utf-8")
    assert gate(G.run_gates(out, src, baseline_path=shipped), "schema")["passed"]
    shipped.write_text(json.dumps({"110001": {"pincode": "110001", "taluk": "t"}}), encoding="utf-8")
    g = gate(G.run_gates(out, src, baseline_path=shipped), "schema")
    assert not g["passed"] and "taluk" in g["detail"]


# ---------------------------------------------------------------- command line

def _cli(script, *args):
    return subprocess.run([sys.executable, str(SCRIPTS / script), *map(str, args)],
                          capture_output=True, text=True)


def test_command_line_round_trip(tmp_path):
    src = write_csv(tmp_path / "in.csv", fixture_rows())
    out = tmp_path / "cli"
    r = _cli("build.py", "--input", src, "--out-dir", out, "--retrieved", "2026-01-02",
             "--baseline", "none")
    assert r.returncode == 0, r.stderr
    assert "== build report ==" in r.stdout and "centroids" in r.stdout
    # Without an LGD pincode-to-district reference gate 12 is skipped, and a
    # skipped gate is not a pass: the exit status is 2, not 0.
    r = _cli("gates.py", "--out-dir", out, "--input", src, "--baseline", "none")
    assert r.returncode == 2, r.stdout + r.stderr
    assert "11 of 12 gates passed, 0 failed, 1 skipped" in r.stdout
    assert "NOT RELEASE-READY" in r.stdout

    # Any failing gate makes the command exit non-zero.
    (out / "localities.json").write_text("{}", encoding="utf-8")
    r = _cli("gates.py", "--out-dir", out, "--input", src, "--baseline", "none")
    assert r.returncode == 1 and "FAIL" in r.stdout


def test_command_line_refuses_the_repository(tmp_path):
    src = write_csv(tmp_path / "in.csv", fixture_rows())
    r = _cli("build.py", "--input", src, "--out-dir", ROOT / "tests" / "scratch-out",
             "--retrieved", "2026-01-02", "--baseline", "none")
    assert r.returncode != 0 and "refusing" in r.stderr
    assert not (ROOT / "tests" / "scratch-out").exists()
    r = _cli("build.py", "--input", src, "--out-dir", tmp_path / "x", "--retrieved", "yesterday")
    assert r.returncode != 0


def test_header_spelling_variants_are_accepted(tmp_path):
    rows = fixture_rows()
    path = tmp_path / "official.csv"
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["CircleName", "RegionName", "DivisionName", "OfficeName", "Pincode",
                    "OfficeType", "Delivery", "District Name", "StateName", "Latitude", "Longitude"])
        w.writerows(rows)
    out = tmp_path / "official"
    B.build(path, out, retrieved="2026-01-02", snapshot="2025-12-30")
    results = G.run_gates(out, path)
    assert all(r["passed"] for r in results[:11]), [r for r in results if not r["passed"]]
    assert results[11]["status"] == "SKIPPED"
