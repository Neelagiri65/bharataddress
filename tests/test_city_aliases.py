"""Optional ``city_aliases`` / ``city_source`` keys on a pincode record.

A rebuilt directory may give a record a list of other names for its city
(record city ``Bengaluru``, aliases ``["Bangalore"]``) and say where the city
name came from. A record without them must behave exactly as it did before
the keys existed. The directory shipped since 0.6.0 has both; the tests at the
end of this file use it.

When ``city_aliases`` is present:

* a city written in the address that is one of the aliases agrees with the
  pincode: no ``pincode_city_mismatch``;
* ``city`` is the record's ``city``; the spelling in the address is kept in
  ``stated_city``;
* the alias does not land in ``locality`` or another text field;
* ``pincode.lookup`` and ``pincode.iter_records`` return the keys as stored.

The table below is synthetic and exists only in memory. Its keys are six-digit
numbers that are not in the shipped directory. The records put a well-known
city of one state beside a pincode of another state on purpose: that is the
only arrangement in which the alias decides the outcome.
"""
from __future__ import annotations

import copy

import pytest

from bharataddress import parse, pincode, states, validate

TABLE = {
    # Record city in Tamil Nadu; "Bangalore" is a Karnataka city in the gazetteer.
    "499001": {"pincode": "499001", "district": "Krishnagiri", "city": "Hosur", "state": "Tamil Nadu",
               "offices": ["Hosur"], "city_aliases": ["Bangalore", "Silicon Town"],
               "city_source": "synthetic"},
    # The same record without the optional keys.
    "499002": {"pincode": "499002", "district": "Krishnagiri", "city": "Hosur", "state": "Tamil Nadu",
               "offices": ["Hosur"]},
    # The key is present and empty.
    "499003": {"pincode": "499003", "district": "Krishnagiri", "city": "Hosur", "state": "Tamil Nadu",
               "offices": ["Hosur"], "city_aliases": []},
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


# ---------------------------------------------------------------- absent keys


def test_precondition_the_gazetteer_puts_the_alias_in_another_state():
    assert states.city_state("Bangalore") == "Karnataka"
    assert states.city_state("Silicon Town") is None


@pytest.mark.parametrize("pin", ["499002", "499003"])
def test_without_aliases_the_city_mismatch_is_raised_as_before(table, pin):
    result = parse(f"MG Road, Bangalore {pin}")
    assert _codes(result) == ["pincode_city_mismatch"]
    assert result.city == "Hosur"
    assert result.stated_city == "Bangalore"


@pytest.mark.parametrize("pin", ["499002", "499003"])
def test_without_aliases_an_unknown_name_is_an_ordinary_segment_as_before(table, pin):
    result = parse(f"12 Lake Road, Silicon Town {pin}")
    assert result.stated_city is None
    assert "Silicon Town" in [getattr(result, name) for name in TEXT_FIELDS]


# --------------------------------------------------------------- with aliases


@pytest.mark.parametrize("written", ["Bangalore", "bangalore", "BANGALORE", " Bangalore "])
def test_an_alias_agrees_with_the_pincode(table, written):
    result = parse(f"MG Road, {written} 499001")
    assert result.issues == []
    assert result.pincode == "499001"


def test_city_is_the_records_city_and_stated_city_is_the_spelling_in_the_text(table):
    result = parse("MG Road, bangalore, 499001")
    assert result.city == "Hosur"
    assert result.stated_city == "bangalore"
    assert result.state == "Tamil Nadu"


def test_an_alias_agrees_with_the_same_confidence_as_the_records_own_city(table):
    assert parse("MG Road, Bangalore 499001").confidence == parse("MG Road, Hosur 499001").confidence


def test_an_alias_the_gazetteer_does_not_know_is_the_stated_city_and_no_text_field(table):
    result = parse("12 Lake Road, Silicon Town 499001")
    assert result.city == "Hosur"
    assert result.stated_city == "Silicon Town"
    assert result.issues == []
    for name in TEXT_FIELDS:
        assert "Silicon" not in (getattr(result, name) or ""), name


def test_a_city_that_is_not_an_alias_still_contradicts(table):
    result = parse("MG Road, Mumbai 499001")
    assert _codes(result) == ["pincode_city_mismatch"]
    assert result.stated_city == "Mumbai"


def test_a_stated_state_that_disagrees_is_still_reported_beside_an_alias(table):
    result = parse("MG Road, Bangalore, Karnataka 499001")
    assert _codes(result) == ["pincode_state_mismatch"]


def test_an_alias_counts_as_the_agreeing_city_for_a_territory_used_as_an_area_name(table):
    # "Gurgaon, Delhi" with a Haryana pincode raises nothing, because Gurgaon
    # agrees with the pincode. An alias agrees in the same way.
    assert parse("MG Road, Silicon Town, Delhi 499001").issues == []
    assert _codes(parse("MG Road, Delhi 499001")) == ["pincode_state_mismatch"]


def test_validate_sees_the_alias_too(table):
    report = validate(parse("MG Road, Bangalore 499001"))
    assert report["issue_details"] == []
    assert _codes(parse("MG Road, Bangalore 499002")) == ["pincode_city_mismatch"]


def test_output_is_the_same_on_every_call(table):
    first = parse("12 Lake Road, Silicon Town 499001").to_dict()
    assert all(parse("12 Lake Road, Silicon Town 499001").to_dict() == first for _ in range(3))


# ------------------------------------------------------------- pass-through


def test_lookup_returns_the_optional_keys(table):
    record = pincode.lookup("499001")
    assert record["city_aliases"] == ["Bangalore", "Silicon Town"]
    assert record["city_source"] == "synthetic"
    assert "city_aliases" not in pincode.lookup("499002")
    assert "city_source" not in pincode.lookup("499002")


def test_iter_records_returns_the_optional_keys_as_copies(table):
    records = dict(pincode.iter_records())
    assert records == TABLE
    records["499001"]["city_aliases"].append("changed")
    assert table["499001"]["city_aliases"] == ["Bangalore", "Silicon Town"]
    assert records["499001"]["city_aliases"] is not table["499001"]["city_aliases"]


# ------------------------------------------------- the shipped directory, 0.6.0


def test_shipped_bengaluru_record_has_the_old_name_as_an_alias():
    record = pincode.lookup("560001")
    assert record["city"] == "Bengaluru"
    assert record["city_aliases"] == ["Bangalore"]
    assert record["city_source"] == "metro_map"


@pytest.mark.parametrize("written", ["Bangalore", "bangalore", "BANGALORE", "Bengaluru"])
def test_shipped_old_city_name_agrees_with_the_pincode(written):
    result = parse(f"#42, Brigade Road, {written} 560001")
    assert result.city == "Bengaluru"
    assert result.stated_city.lower() == written.lower()
    assert result.issues == []
    assert result.locality == "Brigade Road"
    assert validate(result)["issues"] == []


@pytest.mark.parametrize(
    "address,city",
    [("Sector 31, Gurgaon 122001", "Gurugram"), ("Connaught Place, New Delhi 110001", "Delhi")],
)
def test_shipped_aliases_of_other_cities(address, city):
    result = parse(address)
    assert result.city == city
    assert result.issues == []


def test_old_name_of_a_shipped_city_is_still_evidence_of_its_state():
    assert states.city_state("Bangalore") == "Karnataka"
    assert states.city_state("Gurgaon") == "Haryana"
    assert [i["code"] for i in parse("12 MG Road, Bangalore 110001").issues] == ["pincode_city_mismatch"]


def test_alias_shared_with_another_state_is_not_evidence():
    # "Aurangabad" is the city of Bihar pincodes and an alias of Chhatrapati
    # Sambhajinagar in Maharashtra.
    assert states.city_state("Aurangabad") is None


def test_validate_accepts_an_alias_as_the_city_of_a_result_built_by_hand():
    from bharataddress import ParsedAddress

    built = ParsedAddress(raw="x", cleaned="x", pincode="122001", city="Gurgaon", state="Haryana")
    report = validate(built)
    assert report["issues"] == []
    assert report["fields"]["city"] == 1.0
    other = ParsedAddress(raw="x", cleaned="x", pincode="122001", city="Faridabad", state="Haryana")
    assert validate(other)["fields"]["city"] == 0.4


# The five district names that the LGD list spells with other spacing or
# punctuation: the old spelling is still a known city of the same state, and
# still contradicts a pincode of another state.
@pytest.mark.parametrize("old, new, state, pin", [
    ("Barabanki", "Bara Banki", "Uttar Pradesh", "225001"),
    ("Kushi Nagar", "Kushinagar", "Uttar Pradesh", "274401"),
    ("Siddharth Nagar", "Siddharthnagar", "Uttar Pradesh", "272207"),
    ("Coochbehar", "Cooch Behar", "West Bengal", "736101"),
    ("Agar Malwa", "Agar-Malwa", "Madhya Pradesh", "465441"),
])
def test_shipped_old_spacing_of_a_district_name_is_still_read(old, new, state, pin):
    assert states.city_state(old) == state == states.city_state(new)
    for written in (old, new):
        result = parse(f"5 MG Road, {written} {pin}")
        assert (result.city, result.stated_city, result.issues) == (new, written, [])
        assert result.locality == "MG Road"
        wrong = parse(f"5 MG Road, {written} 110001")
        assert wrong.stated_city == written
        assert [issue["code"] for issue in wrong.issues] == ["pincode_city_mismatch"]
        # With no pincode the state comes from the city, except where the
        # segment reads as a locality ("... Nagar"), as before the respelling.
        if not written.endswith(" Nagar"):
            assert parse(f"5 MG Road, {written}").state == state
