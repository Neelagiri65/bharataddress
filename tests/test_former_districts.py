"""Optional ``former_districts`` key on a pincode record.

A rebuilt directory may say that the district of a record was created by a
split, and name the district or districts it was part of before (record
district ``Anakapalli``, ``former_districts`` ``["Visakhapatanam"]``). People
still write the old district in an address. A record without the key must
behave exactly as it did before the key existed. The directory shipped since
0.6.0 has the key on the records of districts with a sourced split
(``tests/test_directory_baseline.py`` counts them).

When ``former_districts`` is present:

* ``district`` is the record's current district; the list is returned in
  ``ParsedAddress.former_districts`` and in ``to_dict()``;
* a whole segment of the address that is one of the former districts is not a
  locality: it lands in no text field and is not taken as the city;
* nothing is added to ``issues``;
* ``pincode.lookup`` and ``pincode.iter_records`` return the key as stored.

The table below is synthetic and exists only in memory. Its keys are six-digit
numbers that are not in the shipped directory, and the former-district names
are ones the parser has no other reason to drop: ``Vizagapatam`` and ``Old
Parent Zilla`` are not names in the shipped directory. (Until 0.6.0 the first
name was ``Visakhapatanam``; the rebuilt directory has that as a district and
a city, so the gazetteer knows it and it no longer isolates the key.)
"""
from __future__ import annotations

import copy
import csv

import pytest

from bharataddress import ParsedAddress, parse, parse_csv, pincode, states, validate

FORMER = ["Vizagapatam", "Old Parent Zilla"]
TABLE = {
    "499101": {"pincode": "499101", "district": "Anakapalli", "city": "Kasimkota",
               "state": "Andhra Pradesh", "offices": ["Kasimkota"], "former_districts": list(FORMER)},
    # The same record without the optional key.
    "499102": {"pincode": "499102", "district": "Anakapalli", "city": "Kasimkota",
               "state": "Andhra Pradesh", "offices": ["Kasimkota"]},
    # The key is present and empty.
    "499103": {"pincode": "499103", "district": "Anakapalli", "city": "Kasimkota",
               "state": "Andhra Pradesh", "offices": ["Kasimkota"], "former_districts": []},
    # No city on the record: the city is guessed from the text.
    "499104": {"pincode": "499104", "district": "Anakapalli", "city": "",
               "state": "Andhra Pradesh", "offices": [], "former_districts": list(FORMER)},
    # A value that is not a list is ignored.
    "499105": {"pincode": "499105", "district": "Anakapalli", "city": "Kasimkota",
               "state": "Andhra Pradesh", "offices": ["Kasimkota"], "former_districts": "Vizagapatam"},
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


def _text_values(result) -> list[str]:
    return [getattr(result, name) or "" for name in TEXT_FIELDS]


# ----------------------------------------------------------------- the field


def test_the_field_is_last_and_empty_by_default():
    # Last when it was added; the others were appended after it since.
    tail = ["former_districts", "pincode_city", "unverified_pincode", "stated_district",
            "street", "unplaced"]
    assert list(ParsedAddress.__dataclass_fields__)[-6:] == tail
    assert ParsedAddress(raw="x", cleaned="x").former_districts == []
    assert list(ParsedAddress(raw="x", cleaned="x").to_dict())[-6:] == tail


def test_no_pincode_gives_an_empty_list():
    result = parse("12 Lake Road, Vizagapatam")
    assert result.former_districts == []
    assert result.to_dict()["former_districts"] == []


def test_a_shipped_record_gives_an_empty_list():
    result = parse("Sector 31, Gurgaon 122001")
    assert result.former_districts == []
    assert result.to_dict()["former_districts"] == []


# ---------------------------------------------------------------- absent key


def test_precondition_the_gazetteer_does_not_know_the_names():
    for name in FORMER:
        assert states.city_state(name) is None


@pytest.mark.parametrize("pin", ["499102", "499103", "499105"])
@pytest.mark.parametrize("name", FORMER)
def test_without_the_key_the_name_is_an_ordinary_segment_as_before(table, pin, name):
    result = parse(f"12 Lake Road, {name} {pin}")
    assert result.former_districts == []
    assert result.district == "Anakapalli"
    assert name in _text_values(result)


# --------------------------------------------------------------- with the key


def test_district_is_the_records_and_the_former_districts_are_returned(table):
    result = parse("12 Lake Road, Kasimkota 499101")
    assert result.district == "Anakapalli"
    assert result.former_districts == FORMER
    assert result.to_dict()["former_districts"] == FORMER
    assert result.to_dict()["district"] == "Anakapalli"


def test_the_returned_list_is_a_copy(table):
    result = parse("12 Lake Road, Kasimkota 499101")
    result.former_districts.append("changed")
    assert table["499101"]["former_districts"] == FORMER
    assert parse("12 Lake Road, Kasimkota 499101").former_districts == FORMER


@pytest.mark.parametrize(
    "written",
    ["Vizagapatam", "vizagapatam", "VIZAGAPATAM", " Vizagapatam ",
     "Old Parent Zilla", "old  parent zilla"],
)
def test_a_former_district_written_as_a_segment_is_not_a_locality(table, written):
    result = parse(f"12 Lake Road, {written}, Kasimkota 499101")
    folded = " ".join(written.lower().split())
    for name, value in zip(TEXT_FIELDS, _text_values(result)):
        assert folded not in " ".join(value.lower().split()), name
    assert result.city == "Kasimkota"
    assert result.district == "Anakapalli"
    assert result.issues == []


def test_a_former_district_at_the_end_is_not_a_locality(table):
    result = parse("12 Lake Road, Vizagapatam 499101")
    assert all("Vizagapatam" not in value for value in _text_values(result))
    assert result.city == "Kasimkota"
    assert result.stated_city is None
    assert result.issues == []


def test_the_rest_of_the_address_is_read_as_it_is_without_the_former_district(table):
    with_name = parse("12 Lake Road, Vizagapatam, Kasimkota 499101")
    without = parse("12 Lake Road, Kasimkota 499101")
    for name in TEXT_FIELDS + ("city", "district", "state", "pincode", "confidence"):
        assert getattr(with_name, name) == getattr(without, name), name


def test_a_former_district_is_not_taken_as_the_city_when_the_record_has_none(table):
    result = parse("12 Lake Road, Chinna Palem, Vizagapatam 499104")
    assert result.city.lower() == "chinna palem"  # the preprocessor decides the capitals
    assert all("Vizagapatam" not in value for value in _text_values(result))
    assert result.district == "Anakapalli"

    only = parse("12 Lake Road, Vizagapatam 499104")
    assert only.city != "Vizagapatam"
    assert all("Vizagapatam" not in value for value in _text_values(only))


def test_only_a_whole_segment_is_dropped(table):
    result = parse("12, Vizagapatam Road, Kasimkota 499101")
    assert any("Vizagapatam Road" in value for value in _text_values(result))


def test_validate_reports_nothing_for_a_former_district(table):
    assert validate(parse("12 Lake Road, Vizagapatam 499101"))["issue_details"] == []


def test_output_is_the_same_on_every_call(table):
    first = parse("12 Lake Road, Vizagapatam 499101").to_dict()
    assert all(parse("12 Lake Road, Vizagapatam 499101").to_dict() == first for _ in range(3))


# ------------------------------------------------------------- pass-through


def test_lookup_returns_the_optional_key(table):
    assert pincode.lookup("499101")["former_districts"] == FORMER
    assert "former_districts" not in pincode.lookup("499102")


def test_iter_records_returns_the_optional_key_as_a_copy(table):
    records = dict(pincode.iter_records())
    assert records == TABLE
    records["499101"]["former_districts"].append("changed")
    assert table["499101"]["former_districts"] == FORMER


def test_the_record_type_declares_the_key():
    assert "former_districts" in pincode.PincodeRecord.__annotations__


# -------------------------------------------------------------------- batch


def test_parse_csv_appends_one_trailing_column(table, tmp_path):
    src = tmp_path / "in.csv"
    with src.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(["id", "address"])
        writer.writerow(["1", "12 Lake Road, Kasimkota 499101"])
        writer.writerow(["2", "12 Lake Road, Kasimkota 499102"])
        writer.writerow(["3", ""])
    with parse_csv(src).open("r", encoding="utf-8", newline="") as fh:
        reader = csv.DictReader(fh)
        rows = list(reader)
        header = reader.fieldnames
    assert header[-6:] == ["parsed_former_districts", "parsed_pincode_city",
                           "parsed_unverified_pincode", "parsed_stated_district",
                           "parsed_street", "parsed_unplaced"]
    assert header.count("parsed_former_districts") == 1
    assert [row["parsed_former_districts"] for row in rows] == ["Vizagapatam;Old Parent Zilla", "", ""]
    assert rows[0]["parsed_district"] == "Anakapalli"


# ------------------------------------------------- the shipped directory, 0.6.0


def test_shipped_record_of_a_split_district_returns_its_parent():
    record = pincode.lookup("531001")
    assert (record["district"], record["former_districts"]) == ("Anakapalli", ["Visakhapatnam"])
    result = parse("12 Lake Road, Anakapalle 531001")
    assert result.district == "Anakapalli"
    assert result.former_districts == ["Visakhapatnam"]


@pytest.mark.parametrize("written", ["Visakhapatanam", "Visakhapatnam", "Vizag"])
def test_shipped_former_district_written_in_the_address(written):
    # On the shipped table the parent district is also a city the gazetteer
    # knows, in the same state, so it is recorded as the stated city. It is
    # still not a locality, the district stays the current one and no issue
    # is raised.
    result = parse(f"12 Lake Road, {written} 531001")
    assert result.district == "Anakapalli"
    assert result.city == "Anakapalle"
    assert result.stated_city == written
    assert result.locality == "Lake Road"
    assert all(written not in value for value in _text_values(result))
    assert result.issues == []


# The former district is listed under its canonical (LGD) name. Its other
# names, old spelling included, name the same district and are read the same
# way: (written, pincode, the record's district and city).
@pytest.mark.parametrize("written, pin, district", [
    ("Anantapur", "515101", "Sri Sathya Sai"),
    ("Ananthapuramu", "515101", "Sri Sathya Sai"),
    ("Nellore", "517101", "Tirupati"),
    ("SPSR Nellore", "517101", "Tirupati"),
    ("Sri Potti Sriramulu Nellore", "517101", "Tirupati"),
    ("Chittoor", "517101", "Tirupati"),
])
def test_shipped_former_district_under_another_of_its_names(written, pin, district):
    record = pincode.lookup(pin)
    assert record["district"] == district and record["city_source"] == "district"
    result = parse(f"12 Lake Road, {written} {pin}")
    assert result.district == district
    assert result.city == record["city"] == result.pincode_city
    assert result.locality == "Lake Road"
    assert result.issues == []
