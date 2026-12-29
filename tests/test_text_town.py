"""A district-derived ``city`` is a fallback: a town the address names wins.

Most directory records cannot name a town, and their ``city`` is the district
name (``city_source`` ``"district"``). When the address itself names a town,
that town is the answer:

* ``city`` is the town the text names, ``pincode_city`` the record's value
  (always, for every pincode in the directory), ``stated_city`` the spelling
  in the text;
* only for ``city_source == "district"``: never for ``metro_map`` or
  ``head_office``, and never for a record without the key;
* a town is a whole segment (or the last words of the final segment) that is
  either a town of the record's own district in the directory (the ``city``
  or a ``city_aliases`` entry of a ``metro_map`` / ``head_office`` record of
  that district, or an entry of a record's ``towns``), or a city the gazetteer
  places in the record's state;
* the district itself, a former district, another name of the district, the
  state, a building, a landmark and a locality are never taken;
* a city of another state still raises ``pincode_city_mismatch`` and ``city``
  stays the record's.

The table is synthetic and exists only in memory. Its keys are six-digit
numbers that are not in the shipped directory and its place names are
invented, except ``Mysuru`` and ``Chennai``, which the gazetteer built from the
shipped directory places in Karnataka and Tamil Nadu.
"""
from __future__ import annotations

import copy
import csv

import pytest

from bharataddress import parse, parse_csv, pincode, states, validate


def _rec(pin, district, city, source, **extra):
    rec = {"pincode": pin, "district": district, "city": city, "state": "Karnataka",
           "offices": ["Fixture Office"]}
    if source:
        rec["city_source"] = source
    rec.update(extra)
    return rec


TABLE = {
    "499201": _rec("499201", "Testzilla", "Testzilla", "district",
                   former_districts=["Oldzilla"], city_aliases=["Testzila"]),
    "499202": _rec("499202", "Testzilla", "Samplekere", "head_office",
                   city_aliases=["Samplekeri"]),
    "499203": _rec("499203", "Testzilla", "Testzilla", "district",
                   towns=["Nadugrama", "Sample Road"]),
    "499204": _rec("499204", "Testzilla", "Bigcity", "metro_map"),
    "499205": _rec("499205", "Testzilla", "Testzilla", None),
    "499206": _rec("499206", "Elsezilla", "Elsezilla", "district"),
    # A post office of this pincode bears the name of a city of the state.
    "499207": dict(_rec("499207", "Elsezilla", "Elsezilla", "district"),
                   offices=["Mysuru", "Fixture Office"]),
}
TEXT_FIELDS = ("building_number", "building_name", "landmark", "locality", "sub_locality")


@pytest.fixture
def table(monkeypatch):
    real = pincode._table()
    assert not set(TABLE) & set(real)
    states.city_state("Bangalore")  # build the gazetteer from the shipped directory first
    patched = copy.deepcopy(TABLE)
    monkeypatch.setattr(pincode, "_table", lambda: patched)
    return patched


def _codes(result) -> list[str]:
    return [issue["code"] for issue in result.issues]


def _in_text_fields(result, name: str) -> bool:
    return any(name.lower() in (getattr(result, f) or "").lower() for f in TEXT_FIELDS)


def test_precondition_gazetteer():
    assert states.city_state("Mysuru") == "Karnataka"
    assert states.city_state("Chennai") == "Tamil Nadu"
    for name in ("Samplekere", "Samplekeri", "Nadugrama", "Testzilla", "Bigcity"):
        assert states.city_state(name) is None


# ------------------------------------------------------------- the town wins


def test_a_town_of_the_district_named_in_the_text_is_the_city(table):
    result = parse("12 Temple Street, Samplekere 499201")
    assert result.city == "Samplekere"
    assert result.pincode_city == "Testzilla"
    assert result.stated_city == "Samplekere"
    assert result.district == "Testzilla"
    assert result.state == "Karnataka"
    assert result.issues == []
    assert result.locality == "Temple Street"
    assert not _in_text_fields(result, "Samplekere")


@pytest.mark.parametrize("written", ["samplekere", "SAMPLEKERE", "Samplekere"])
def test_the_city_takes_the_directory_spelling_of_the_town(table, written):
    result = parse(f"12 Temple Street, {written} 499201")
    assert result.city == "Samplekere"
    assert result.stated_city.lower() == written.lower()
    assert not _in_text_fields(result, "samplekere")


def test_another_name_of_a_town_of_the_district_is_taken_as_written(table):
    result = parse("12 Temple Street, Samplekeri 499201")
    assert (result.city, result.pincode_city) == ("Samplekeri", "Testzilla")
    assert result.issues == []


def test_a_town_listed_in_a_records_towns_is_a_town_of_its_district(table):
    result = parse("12 Temple Street, Nadugrama 499201")
    assert (result.city, result.pincode_city) == ("Nadugrama", "Testzilla")
    assert not _in_text_fields(result, "Nadugrama")
    # On the record that lists it as well.
    assert parse("12 Temple Street, Nadugrama 499203").city == "Nadugrama"


def test_a_gazetteer_city_of_the_same_state_is_taken(table):
    result = parse("12 Temple Street, Mysuru 499206")
    assert (result.city, result.pincode_city, result.stated_city) == ("Mysuru", "Elsezilla", "Mysuru")
    assert result.issues == []
    assert not _in_text_fields(result, "Mysuru")


def test_the_town_written_before_the_district_and_the_state(table):
    result = parse("12 Temple Street, Samplekere, Testzilla, Karnataka 499201")
    assert (result.city, result.district, result.stated_state) == ("Samplekere", "Testzilla", "Karnataka")
    assert result.locality == "Temple Street"
    assert not _in_text_fields(result, "Samplekere")
    assert not _in_text_fields(result, "Testzilla")


def test_the_last_words_of_the_final_segment(table):
    result = parse("12 Temple Street, Hosa Badavane Samplekere 499201")
    assert result.city == "Samplekere"
    assert not _in_text_fields(result, "Samplekere")
    assert _in_text_fields(result, "Hosa Badavane")


@pytest.mark.parametrize("address", [
    "12 Temple Street, Samplekere Testzilla Karnataka 499201",
    "12 Temple Street, Samplekere Testzilla 499201",
    "12 TEMPLE STREET SAMPLEKERE TESTZILLA KARNATAKA 499201",
    "12 Temple Street, Hosa Badavane Samplekere Oldzilla 499201",
])
def test_the_district_written_after_the_town_in_one_segment_is_set_aside(table, address):
    result = parse(address)
    assert (result.city, result.pincode_city) == ("Samplekere", "Testzilla")
    assert result.stated_city.lower() == "samplekere"
    assert not _in_text_fields(result, "Samplekere")
    assert not _in_text_fields(result, "zilla")


def test_a_city_of_the_state_that_is_a_post_office_of_the_pincode_is_not_taken(table):
    # A village with the name of a city elsewhere in the state.
    result = parse("12 Temple Street, Mysuru 499207")
    assert (result.city, result.pincode_city) == ("Elsezilla", "Elsezilla")
    assert parse("12 Temple Street, Mysuru 499206").city == "Mysuru"


def test_a_post_office_name_that_ends_in_a_city_of_the_state_is_not_taken(table):
    table["499207"]["offices"].append("Chikka Mysuru")
    assert parse("12 Temple Street, Chikka Mysuru 499207").city == "Elsezilla"
    # The same words where no post office of the pincode has that name.
    assert parse("12 Temple Street, Chikka Mysuru 499206").city == "Mysuru"


def test_the_result_is_the_same_every_time(table):
    first = parse("12 Temple Street, Samplekere, Testzilla 499201").to_dict()
    assert all(parse("12 Temple Street, Samplekere, Testzilla 499201").to_dict() == first
               for _ in range(3))


# ------------------------------------------------------ nothing is promoted


@pytest.mark.parametrize("address", [
    "12 Temple Street, Hosa Badavane 499201",          # names no town
    "12 Temple Street, Sector 14 499201",              # a locality
    "12, MG Road 499201",                              # a street
    "12 Temple Street, Testzilla 499201",              # the district itself
    "12 Temple Street, Testzila 499201",               # another name of the district
    "12 Temple Street, Oldzilla 499201",               # a former district
    "12 Temple Street, Karnataka 499201",              # the state
    "Samplekere Towers, Temple Street 499201",         # a building name
    "12 Temple Street, Near Samplekere 499201",        # a landmark
    "12 Temple Street, Samplekere Road 499201",        # a street named after the town
    "12 Temple Street, Unknownpur 499201",             # not a town the directory knows
    "12, Sample Road, Testzilla 499201",               # a town entry that reads as a street
    "12 Temple Street, Mysuru, Testzilla 499201",      # a city of the state, not written last
    "12 Temple Street, Mysuru, Hosa Badavane 499201",  # the same, before a locality
    "Bank of Mysuru 499201",                           # part of another name
])
def test_the_district_stays_when_the_text_names_no_town(table, address):
    result = parse(address)
    assert result.city == "Testzilla"
    assert result.pincode_city == "Testzilla"
    assert result.issues == []


def test_no_town_leaves_every_field_as_it_was(table):
    with_key = parse("12 Temple Street, Hosa Badavane 499201").to_dict()
    without_key = parse("12 Temple Street, Hosa Badavane 499205").to_dict()
    for d in (with_key, without_key):
        for k in ("raw", "cleaned", "pincode", "former_districts"):
            d.pop(k)
    assert with_key == without_key


@pytest.mark.parametrize("pin,city", [("499204", "Bigcity"), ("499202", "Samplekere"),
                                      ("499205", "Testzilla")])
def test_only_a_district_derived_city_gives_way(table, pin, city):
    # metro_map, head_office, and a record without city_source.
    for town in ("Nadugrama", "Mysuru"):
        result = parse(f"12 Temple Street, {town} {pin}")
        assert result.city == city
        assert result.pincode_city == city


def test_a_town_of_another_district_that_the_gazetteer_does_not_know_is_not_taken(table):
    result = parse("12 Temple Street, Samplekere 499206")
    assert (result.city, result.pincode_city) == ("Elsezilla", "Elsezilla")


# ------------------------------------------------------------ contradictions


def test_a_city_of_another_state_still_raises_the_mismatch(table):
    result = parse("12 Temple Street, Chennai 499201")
    assert _codes(result) == ["pincode_city_mismatch"]
    assert result.city == "Testzilla"
    assert result.stated_city == "Chennai"
    assert result.issues[0]["from_pincode"] == "Testzilla"


def test_a_town_is_not_taken_when_the_stated_state_contradicts_the_pincode(table):
    result = parse("12 Temple Street, Samplekere, Kerala 499201")
    assert _codes(result) == ["pincode_state_mismatch"]
    assert result.city == "Testzilla"


def test_a_town_and_a_city_of_another_state_together(table):
    result = parse("12 Temple Street, Samplekere, Chennai 499201")
    assert _codes(result) == ["pincode_city_mismatch"]
    assert result.city == "Testzilla"


# ------------------------------------------------------ the rest of the API


def test_pincode_city_is_the_records_city_and_none_without_a_record(table):
    assert parse("12 Temple Street, Bigcity 499204").pincode_city == "Bigcity"
    assert parse("12 Temple Street, Samplekere").pincode_city is None
    assert "pincode_city" in parse("12 Temple Street, Samplekere 499201").to_dict()


def test_validate_does_not_call_the_texts_town_a_city_mismatch(table):
    for address in ("12 Temple Street, Samplekere 499201", "12 Temple Street, Mysuru 499206"):
        report = validate(parse(address))
        assert report["issues"] == []
        assert report["fields"]["city"] >= 0.8
    # A city that is neither a town of the district nor in the state is still one.
    from bharataddress import ParsedAddress

    built = ParsedAddress(raw="x", cleaned="x", pincode="499201", city="Unknownpur",
                          state="Karnataka")
    assert validate(built)["fields"]["city"] == 0.4


def test_parse_csv_has_a_column_for_the_records_city(table, tmp_path):
    src = tmp_path / "in.csv"
    with src.open("w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["address"])
        w.writerow(["12 Temple Street, Samplekere 499201"])
        w.writerow(["12 Temple Street"])
    with parse_csv(src).open("r", encoding="utf-8", newline="") as fh:
        reader = csv.DictReader(fh)
        rows = list(reader)
    assert reader.fieldnames[-5:] == [
        "parsed_pincode_city", "parsed_unverified_pincode", "parsed_stated_district",
        "parsed_street", "parsed_unplaced"]
    assert (rows[0]["parsed_city"], rows[0]["parsed_pincode_city"]) == ("Samplekere", "Testzilla")
    assert rows[1]["parsed_pincode_city"] == ""


def test_district_towns_lookup(table):
    towns = pincode.district_towns("Karnataka", "Testzilla")
    assert towns == {"samplekere": "Samplekere", "samplekeri": "Samplekeri",
                     "nadugrama": "Nadugrama", "sample road": "Sample Road",
                     "bigcity": "Bigcity"}
    assert pincode.district_towns("Karnataka", "Elsezilla") == {}
    assert pincode.district_towns("Kerala", "Testzilla") == {}


# ------------------------------------------- the gazetteer and head-office towns


def test_a_head_office_town_is_evidence_of_its_state_unless_another_state_has_the_name(table):
    table.update({
        # One pincode is enough for a town with a head office.
        "499211": _rec("499211", "Testzilla", "Lonekere", "head_office"),
        # A town listed in `towns`; a post office of another state bears the
        # name of the second one.
        "499212": _rec("499212", "Testzilla", "Testzilla", "district",
                       towns=["Townhalli", "Sharedpur"]),
        "499213": {"pincode": "499213", "district": "Farzilla", "city": "Farzilla",
                   "city_source": "district", "state": "Kerala", "offices": ["SHAREDPUR"]},
        # A district-derived city with few pincodes stays unknown, as before.
        "499214": _rec("499214", "Fewzilla", "Fewzilla", "district"),
    })
    index = states._city_index.__wrapped__()
    assert index["lonekere"] == "Karnataka"
    assert index["townhalli"] == "Karnataka"
    assert "sharedpur" not in index
    assert "fewzilla" not in index and "testzilla" not in index


def test_shipped_head_office_towns_are_known_again():
    # Towns the gazetteer knew before the directory was rebuilt and lost with it.
    assert states.city_state("Guwahati") == "Assam"
    assert states.city_state("Silchar") == "Assam"
    assert states.city_state("Tezpur") == "Assam"
    assert states.city_state("Agartala") == "Tripura"
    assert states.city_state("Shillong") == "Meghalaya"
    # A post office of another state bears the name: no evidence of a state,
    # but still a town of its own district.
    assert states.city_state("Bhuj") is None
    assert pincode.district_towns("Gujarat", "Kachchh")["bhuj"] == "Bhuj"


def test_shipped_town_named_in_the_text_is_the_city():
    result = parse("14 Hospital Road, Tarapur, Silchar, Assam 788003")
    assert (result.city, result.pincode_city, result.district) == ("Silchar", "Cachar", "Cachar")
    assert result.stated_city == "Silchar"
    assert result.issues == []
    assert not _in_text_fields(result, "Silchar")
    assert parse("14 Hospital Road, Bhuj 370001").city == "Bhuj"
    # Agartala in an Assam pincode: another state, the mismatch is raised.
    other = parse("14 Hospital Road, Agartala 788003")
    assert _codes(other) == ["pincode_city_mismatch"]
    assert other.city == "Cachar"


def test_shipped_guwahati_is_the_city_of_the_kamrup_metro_city_pincodes():
    record = pincode.lookup("781005")
    assert (record["city"], record["city_source"], record["district"]) == (
        "Guwahati", "metro_map", "Kamrup Metro")
    assert record["city_aliases"] == ["Gauhati"]
    result = parse("House 4, Zoo Road, Gauhati, Assam 781005")
    assert (result.city, result.pincode_city, result.stated_city) == ("Guwahati", "Guwahati", "Gauhati")
    assert result.issues == []
    # An outlying pincode of the district is outside the entry: the district
    # is the record's city, and the town in the text is taken.
    assert pincode.lookup("782402")["city_source"] == "district"
    outlying = parse("Main Road, Sonapur, Guwahati 782402")
    assert (outlying.city, outlying.pincode_city) == ("Guwahati", "Kamrup Metro")


def test_shipped_secunderabad_stays_in_stated_city():
    # A metro-map city is an answer, not a fallback, and Secunderabad is not
    # an alias of Hyderabad.
    record = pincode.lookup("500003")
    assert (record["city"], record["city_source"]) == ("Hyderabad", "metro_map")
    assert "city_aliases" not in record
    result = parse("12 SD Road, Secunderabad 500003")
    assert (result.city, result.pincode_city, result.stated_city) == (
        "Hyderabad", "Hyderabad", "Secunderabad")
    assert result.issues == []
