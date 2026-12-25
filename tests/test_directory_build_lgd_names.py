"""District names follow the official Local Government Directory (LGD) list.

Every pairing of a name the postal directory prints with the LGD name is an
explicit, reviewed entry in scripts/directory/district_overlay.json; nothing
is matched by similarity. The directory and the LGD list used here are
SYNTHETIC: a few invented rows that reuse real district NAMES only.
"""
from __future__ import annotations

import csv
import re

import pytest

from test_directory_build import A, B, G, fixture_rows, gate, load, row, run_build

# (state, the name the postal directory prints, the LGD official English name)
PAIRS = [
    ("Andhra Pradesh", "Konaseema", "Dr. B.R. Ambedkar Konaseema"),
    ("Chhattisgarh", "Baloda Bazar", "Balodabazar-Bhatapara"),
    ("Chhattisgarh", "Balrampur", "Balrampur-Ramanujganj"),
    ("Chhattisgarh", "Dantewada", "Dakshin Bastar Dantewada"),
    ("Chhattisgarh", "Gaurella Pendra Marwahi", "Gaurela-Pendra-Marwahi"),
    ("Chhattisgarh", "Kabirdham", "Kabeerdham"),
    ("Chhattisgarh", "Kanker", "Uttar Bastar Kanker"),
    ("Gujarat", "Ahmadabad", "Ahmedabad"),
    ("Gujarat", "Dang", "Dangs"),
    ("Gujarat", "Dohad", "Dahod"),
    ("Himachal Pradesh", "Lahul and Spiti", "Lahaul and Spiti"),
    ("Karnataka", "Bagalkot", "Bagalkote"),
    ("Karnataka", "Vijaynagar", "Vijayanagar"),
    ("Madhya Pradesh", "East Nimar", "Khandwa (East Nimar)"),
    ("Madhya Pradesh", "Khargone", "Khargone (West Nimar)"),
    ("Madhya Pradesh", "Narsinghpur", "Narsimhapur"),
    ("Mizoram", "Saiha", "Siaha"),
    ("Punjab", "Firozepur", "Ferozepur"),
    ("Tamil Nadu", "Kanchipuram", "Kancheepuram"),
    ("Tamil Nadu", "Tuticorin", "Thoothukkudi"),
    ("Tamil Nadu", "Villupuram", "Viluppuram"),
    ("Uttar Pradesh", "Maharajganj", "Mahrajganj"),
    ("Uttar Pradesh", "Sant Kabeer Nagar", "Sant Kabir Nagar"),
    ("Uttar Pradesh", "Shravasti", "Shrawasti"),
    ("West Bengal", "24 Paraganas North", "North 24 Parganas"),
    ("West Bengal", "24 Paraganas South", "South 24 Parganas"),
    ("West Bengal", "Dinajpur Dakshin", "Dakshin Dinajpur"),
    ("West Bengal", "Dinajpur Uttar", "Uttar Dinajpur"),
    ("West Bengal", "Maldah", "Malda"),
    ("West Bengal", "Medinipur East", "Purba Medinipur"),
    ("West Bengal", "Medinipur West", "Paschim Medinipur"),
    # Second pass (2026-12-25): names that already resolved through an alias
    # or by key but did not follow the LGD spelling.
    ("Andhra Pradesh", "Anantapur", "Ananthapuramu"),
    ("Andhra Pradesh", "SPSR Nellore", "Sri Potti Sriramulu Nellore"),
    ("Andhra Pradesh", "Visakhapatanam", "Visakhapatnam"),
    ("Madhya Pradesh", "Agar Malwa", "Agar-Malwa"),
    ("Puducherry", "Pondicherry", "Puducherry"),
    ("Uttar Pradesh", "Barabanki", "Bara Banki"),
    ("Uttar Pradesh", "Kushi Nagar", "Kushinagar"),
    ("Uttar Pradesh", "Siddharth Nagar", "Siddharthnagar"),
    ("West Bengal", "Coochbehar", "Cooch Behar"),
]

# Left as they are on purpose. Casing is the table's own (lower-case "and",
# initials in capitals, no name in capitals throughout): the LGD list prints
# these with another casing only. (state, our name, the LGD list's string)
HOUSE_CASING = [
    ("Andhra Pradesh", "NTR", "Ntr"),
    ("Andaman and Nicobar Islands", "North and Middle Andaman", "North And Middle Andaman"),
    ("Dadra and Nagar Haveli and Daman and Diu", "Dadra and Nagar Haveli", "Dadra And Nagar Haveli"),
    ("Himachal Pradesh", "Lahaul and Spiti", "Lahaul And Spiti"),
    ("Madhya Pradesh", "Mauganj", "MAUGANJ"),
]

# Sourced renames that the LGD list does not carry yet: the new name stays
# canonical and the name the list still prints is its alias.
RENAMES_AHEAD_OF_LGD = [
    ("Assam", "Sribhumi", "Karimganj"),
    ("Karnataka", "Bengaluru South", "Ramanagara"),
    ("Maharashtra", "Ahilyanagar", "Ahmednagar"),
]

LGD_PAGE = "https://www.data.gov.in/resource/local-government-directory-lgd-districts"
LGD_SHA256 = "b8901c98350a4057d3371ce14228181e4bb12cc447f847490efee599a0e38b59"


def test_the_lgd_name_is_canonical_and_the_directory_spelling_an_alias():
    table = A.load_district_table()
    assert table.problems == []
    index = table.alias_index()
    for state, postal, lgd in PAIRS:
        assert lgd in table.reference[state], (state, lgd)
        assert postal not in table.reference[state], (state, postal)
        assert table.resolve(state, lgd) == lgd
        assert table.resolve(state, postal) == lgd, (state, postal)
        assert table.resolve(state, postal.upper()) == lgd
        assert index[state][postal] == lgd


def test_casing_is_the_tables_own_and_sourced_renames_stay():
    table = A.load_district_table()
    for state, ours, lgd in HOUSE_CASING:
        assert ours in table.reference[state] and lgd not in table.reference[state]
        assert table.resolve(state, lgd) == ours
        assert ours.lower() == lgd.lower()
    for state, ours, lgd in RENAMES_AHEAD_OF_LGD:
        assert ours in table.reference[state] and lgd not in table.reference[state]
        assert table.resolve(state, lgd) == ours
        (entry,) = [e for e in table.entries
                    if (e["state"], e["canonical"]) == (state, ours) and lgd in e["aliases"]]
        assert entry["kind"] == "rename" and entry["source"].startswith("http")


def test_every_name_of_the_reference_is_an_lgd_name_or_a_listed_exception():
    """After the two passes no canonical name with an 'lgd' pairing is left
    under the directory's spelling, and no entry keeps a bare reason where
    the canonical name is not what the directory prints."""
    table = A.load_district_table()
    for e in table.entries:
        if "rewrites_directory_label" in e:
            assert "reason" not in e and e["source"].startswith("http"), e
    for state, postal, lgd in PAIRS:
        for e in table.entries:
            if e["state"] == state:
                assert e["canonical"] != postal, e


def test_each_pairing_is_a_reviewed_entry_that_names_the_directory_label():
    table = A.load_district_table()
    by_canonical = {}
    for e in table.entries:
        by_canonical.setdefault((e["state"], e["canonical"]), []).append(e)
    for state, postal, lgd in PAIRS:
        entries = [e for e in by_canonical[(state, lgd)] if postal in e["aliases"]]
        assert len(entries) == 1, (state, lgd)
        e = entries[0]
        # The canonical name is not what the directory prints, so the entry
        # needs a dated source, never a bare reason.
        assert A.key(e["rewrites_directory_label"]) == A.key(postal), e
        assert e["source"].startswith("http") and e["evidence"] and e["retrieved"], e
        assert "reason" not in e
        # The LGD row that carries the name: its district code, the list's
        # page and the hash of the file it was read from.
        assert re.fullmatch(r"\d{1,3}", e["lgd"]["district_code"]), e
        assert e["lgd"]["page"] == LGD_PAGE and e["lgd"]["sha256"] == LGD_SHA256, e
        assert e["lgd"]["retrieved"] == "2026-12-24"
        if e["source"] == LGD_PAGE:
            # Only letters, spacing, punctuation or word order differ.
            assert e["kind"] == "spelling", e


def test_a_pure_spelling_pair_shares_its_words_with_the_lgd_name():
    """An entry that cites only the LGD list may differ from the LGD name in
    letters or word order, not in words added or replaced: those need a page."""
    table = A.load_district_table()

    def skeleton(name):
        # Consonant skeleton of each word, doubled letters collapsed.
        words = []
        for w in A.norm(name).split():
            s = re.sub(r"[AEIOUY]", "", w)
            words.append(re.sub(r"(.)\1+", r"\1", s))
        return words

    for e in table.entries:
        if e.get("source") != LGD_PAGE:
            continue
        canon = skeleton(e["canonical"])
        for alias in e["aliases"]:
            assert len(skeleton(alias)) <= len(canon) + 1, e
            assert A.key(alias)[0] in {w[0] for w in A.norm(e["canonical"]).split()}, e


def test_no_pairing_joins_two_districts():
    table = A.load_district_table()
    wb, cg = "West Bengal", "Chhattisgarh"
    # A bare name that two districts share resolves to neither.
    for bare in ("Medinipur", "Midnapore", "Dinajpur", "24 Parganas", "24 Paraganas"):
        assert table.resolve(wb, bare) is None, bare
    assert table.resolve(cg, "Bastar") == "Bastar"
    assert table.resolve(cg, "Dakshin Bastar Dantewada") != table.resolve(cg, "Uttar Bastar Kanker")
    assert table.resolve(cg, "Bastar") not in ("Dakshin Bastar Dantewada", "Uttar Bastar Kanker")
    # The same name in another state is another district.
    assert table.resolve("Uttar Pradesh", "Balrampur") == "Balrampur"
    assert table.resolve("Uttar Pradesh", "Balrampur-Ramanujganj") is None
    assert table.resolve("Bihar", "Maharajganj") is None
    # A parent and the district carved out of it stay apart.
    assert table.resolve("Karnataka", "Ballari") == "Ballari"
    assert table.resolve("Karnataka", "Vijayanagar") == "Vijayanagar"
    assert table.resolve("Andhra Pradesh", "East Godavari") == "East Godavari"
    assert table.resolve("Tamil Nadu", "Tirunelveli") == "Tirunelveli"
    assert table.resolve("Assam", "Kamrup") == "Kamrup"
    assert table.resolve("Assam", "Kamrup Metro") == "Kamrup Metro"
    assert table.resolve("Karnataka", "Bengaluru Urban") == "Bengaluru Urban"
    assert table.resolve("Karnataka", "Bengaluru Rural") == "Bengaluru Rural"
    # Every alias leads to one canonical name, and no two canonical names of
    # a state share a comparison key.
    for state, names in table.reference.items():
        assert len({A.key(n) for n in names}) == len(names), state
    for state, postal, lgd in PAIRS:
        others = [n for n in table.reference[state] if n != lgd]
        assert A.key(postal) not in {A.key(n) for n in others}


def test_lineage_follows_the_canonical_name():
    lineage = A.load_district_lineage()
    assert lineage.problems == []
    ap = "Andhra Pradesh"
    assert lineage.parents(ap, "Dr. B.R. Ambedkar Konaseema") == ["East Godavari"]
    assert lineage.parents(ap, "Konaseema") == []


# ------------------------------------------------------------- the build

def lgd_rows():
    """Rows built on the directory's old labels, one pincode per pair."""
    rows = []
    for i, (state, postal, _lgd) in enumerate(PAIRS):
        pin = f"{[k for k, v in A.PREFIX_STATES.items() if state in v][0]}{9000 + i:04d}"
        rows.append(row(pin, f"Sample {i} B.O", state.upper(), postal.upper(), "", ""))
    return rows


def write_lgd_list(path, table, drop=()):
    """A synthetic LGD district list: every canonical name of the tables."""
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["state_code", "state_name_english", "district_code", "district_name_english"])
        n = 0
        for state, names in sorted(table.reference.items()):
            for name in names:
                n += 1
                if (state, name) not in drop:
                    w.writerow(["0", state, str(n), name])
    return path


@pytest.fixture(scope="module")
def lgd_built(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("lgdnames")
    table = A.load_district_table()
    lgd = write_lgd_list(tmp / "lgd.csv", table)
    src, out, report = run_build(tmp, fixture_rows() + lgd_rows(), lgd_path=lgd)
    return {"tmp": tmp, "src": src, "out": out, "report": report, "table": table,
            "pincodes": load(out, "pincodes.json")}


def test_the_build_writes_the_lgd_name_for_the_directory_label(lgd_built):
    by_state = {}
    for r in lgd_built["pincodes"].values():
        by_state.setdefault(r["state"], set()).add(r["district"])
    for state, postal, lgd in PAIRS:
        assert lgd in by_state[state], (state, lgd)
        assert postal not in by_state[state], (state, postal)
    assert lgd_built["report"]["input"]["unresolved_district_labels"] == {}
    aliases = load(lgd_built["out"], "district_aliases.json")
    for state, postal, lgd in PAIRS:
        assert aliases[state][postal] == lgd


def test_the_directory_spelling_stays_reachable_as_a_city_alias(lgd_built):
    for r in lgd_built["pincodes"].values():
        if (r["state"], r["district"]) == ("Gujarat", "Dahod"):
            assert r["city"] == "Dahod" and "Dohad" in r["city_aliases"]
            break
    else:
        raise AssertionError("no Dahod record in the fixture")


def test_a_spelling_that_differs_only_in_spacing_or_punctuation_is_an_alias_too(lgd_built):
    """The parser compares names as written, without their case and extra
    spaces: `Barabanki` and `Bara Banki` are different strings to it, so the
    old spelling has to be on the record."""
    want = {("Uttar Pradesh", "Bara Banki"): "Barabanki",
            ("Uttar Pradesh", "Kushinagar"): "Kushi Nagar",
            ("Uttar Pradesh", "Siddharthnagar"): "Siddharth Nagar",
            ("West Bengal", "Cooch Behar"): "Coochbehar",
            ("Madhya Pradesh", "Agar-Malwa"): "Agar Malwa"}
    seen = set()
    for r in lgd_built["pincodes"].values():
        k = (r["state"], r["district"])
        if k in want:
            assert r["city"] == r["district"] and want[k] in r["city_aliases"], r
            seen.add(k)
    assert seen == set(want)


def test_a_name_that_differs_only_in_case_is_not_an_alias():
    import cities as C
    table = A.DistrictTable(
        {"districts": {"Andhra Pradesh": ["NTR"], "Uttar Pradesh": ["Kushinagar"]}},
        {"entries": [
            {"state": "Andhra Pradesh", "canonical": "NTR", "aliases": ["Ntr", "N T R"],
             "kind": "spelling", "reason": "synthetic"},
            {"state": "Uttar Pradesh", "canonical": "Kushinagar", "aliases": ["Kushi Nagar", "KUSHINAGAR"],
             "kind": "spelling", "reason": "synthetic"},
        ]})
    assert table.problems == []
    old = C.district_old_names(table)
    assert old[("Andhra Pradesh", "NTR")] == ["N T R"]
    assert old[("Uttar Pradesh", "Kushinagar")] == ["Kushi Nagar"]


def test_gate_5_passes_against_a_list_that_has_every_name(lgd_built):
    assert lgd_built["report"]["lgd"]["our_districts_not_in_lgd"] == []
    results = G.run_gates(lgd_built["out"], lgd_built["src"])
    assert gate(results, "districts")["status"] == "PASS", gate(results, "districts")


def test_gate_5_fails_when_the_list_lacks_a_name(lgd_built, tmp_path):
    lgd = write_lgd_list(tmp_path / "short.csv", lgd_built["table"],
                         drop={("Gujarat", "Ahmedabad")})
    src, out, report = run_build(tmp_path, fixture_rows() + lgd_rows(), lgd_path=lgd)
    assert report["lgd"]["our_districts_not_in_lgd"] == ["Gujarat / Ahmedabad"]
    results = G.run_gates(out, src)
    assert gate(results, "districts")["status"] == "FAIL"
    assert "Gujarat / Ahmedabad" in gate(results, "districts")["detail"]


def test_an_lgd_name_is_never_matched_by_similarity(lgd_built, tmp_path):
    """A list that spells a name one letter away is a mismatch, not a match."""
    path = tmp_path / "near.csv"
    lines = write_lgd_list(path, lgd_built["table"]).read_text(encoding="utf-8")
    path.write_text(lines.replace(",Ahmedabad\n", ",Ahmedabaad\n"), encoding="utf-8")
    report = B.check_lgd(lgd_built["pincodes"], path, lgd_built["table"])
    assert "Gujarat / Ahmedabad" in report["our_districts_not_in_lgd"]


# --------------------------------------------------- newer LGD districts

# Districts of the LGD list that no pincode of the postal directory votes
# for, with the parent(s) a fetched page states: (state, district, parents).
NEWER = [
    ("Arunachal Pradesh", "Kamle", ["Lower Subansiri", "Upper Subansiri"]),
    ("Arunachal Pradesh", "Kra Daadi", ["Kurung Kumey"]),
    ("Arunachal Pradesh", "Lower Dibang Valley", ["Dibang Valley"]),
    ("Arunachal Pradesh", "Siang", ["East Siang", "West Siang"]),
    ("Madhya Pradesh", "Maihar", ["Satna"]),
    ("Madhya Pradesh", "Mauganj", ["Rewa"]),
    ("Madhya Pradesh", "Pandhurna", ["Chhindwara"]),
    ("Manipur", "Kamjong", ["Ukhrul"]),
    ("Meghalaya", "Eastern West Khasi Hills", ["West Khasi Hills"]),
    ("Nagaland", "Noklak", ["Tuensang"]),
    ("Rajasthan", "Balotra", ["Barmer"]),
    ("Rajasthan", "Deeg", ["Bharatpur"]),
    ("Rajasthan", "Khairthal-Tijara", ["Alwar"]),
    ("Rajasthan", "Kotputli-Behror", ["Alwar", "Jaipur"]),
    ("Rajasthan", "Phalodi", ["Jodhpur"]),
    ("Rajasthan", "Salumbar", ["Udaipur"]),
    ("Sikkim", "Soreng", ["Gyalshing"]),
]


def test_newer_lgd_districts_are_related_to_their_parents_by_lineage_only():
    table = A.load_district_table()
    lineage = A.load_district_lineage()
    assert lineage.problems == []
    for state, district, parents in NEWER:
        assert table.resolve(state, district) == district, (state, district)
        assert lineage.parents(state, district) == parents, (state, district)
        for parent in parents:
            # A parent and its split child are never the same name.
            assert table.resolve(state, parent) == parent != district
            assert lineage.parents(state, parent) == [] or district not in lineage.parents(state, parent)
    index = table.alias_index()
    for state, district, parents in NEWER:
        for name in [district] + parents:
            assert name not in index.get(state, {}), (state, name)
    # The district the list calls "(Gramin)" is not the district it left.
    assert table.resolve("Rajasthan", "Jaipur (Gramin)") != "Jaipur"
    assert table.resolve("Rajasthan", "Jodhpur (Gramin)") != "Jodhpur"
    assert table.resolve("Meghalaya", "West Khasi Hills") == "West Khasi Hills"


def test_every_sourced_lineage_entry_has_its_evidence():
    lineage = A.load_district_lineage()
    for e in lineage.entries:
        assert e["source"].startswith("http") and e["evidence"] and e["retrieved"], e
    assert len(lineage.sourced()) == 14 + len(NEWER) and lineage.unverified() == []


def test_the_tuticorin_pairing_rests_on_a_page_that_names_the_district():
    """The page must say that the DISTRICT is known as Tuticorin district; a
    statement about the town or about the anglicised name is not enough."""
    table = A.load_district_table()
    (e,) = [e for e in table.entries
            if (e["state"], e["canonical"]) == ("Tamil Nadu", "Thoothukkudi")]
    assert e["aliases"] == ["Tuticorin"]
    assert "Tuticorin District" in e["evidence"] and "also known as" in e["evidence"]
    assert e["source"].startswith("https://") and e["retrieved"] == "2026-12-25"
    assert e["lgd"]["district_code"] == "594"
