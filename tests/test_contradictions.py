"""A pincode that contradicts the state or city written in the address.

What is tested:

* ``parse()`` reads the state and the city from the text independently of the
  pincode and keeps both readings: ``stated_state`` / ``stated_city`` hold what
  the text says, ``state`` / ``city`` / ``district`` hold what the pincode says.
* When they name different states, a structured issue is raised
  (``pincode_state_mismatch``, ``pincode_city_mismatch``), the confidence is
  halved, and ``validate()`` reports it. Nothing is overwritten silently.
* Old names, spellings, codes and the two successor pairs (Andhra Pradesh and
  Telangana; Jammu and Kashmir and Ladakh) are not contradictions.

The library does not decide which of the two is right. ``state`` keeps the
pincode's value so that existing callers see the same field as before; the
caller must check ``issues``.

Every address below was written for this file. None is a real address.
"""
from __future__ import annotations

import json

import pytest

from bharataddress import ParsedAddress, is_deliverable, parse, validate


def codes(result):
    return [issue["code"] for issue in result.issues]


def issue(result, code):
    return next(i for i in result.issues if i["code"] == code)


# --- a state that contradicts the pincode -----------------------------------

# (address, stated state, pincode, state of the pincode, city of the pincode)
STATE_CONTRADICTIONS = [
    ("12 MG Road, Indiranagar, Bangalore, Karnataka 110001", "Karnataka", "110001", "Delhi", "New Delhi"),
    ("Flat 4, Anna Salai, Chennai, Tamil Nadu 400001", "Tamil Nadu", "400001", "Maharashtra", "Mumbai"),
    ("Flat 4, Lake Lane, Sometown, Kerala 560001", "Kerala", "560001", "Karnataka", "Bangalore"),
    ("Flat 4, Lake Lane, Sometown 560001, Kerala", "Kerala", "560001", "Karnataka", "Bangalore"),
    ("Flat 4, Lake Lane, Sometown Kerala - 560 001", "Kerala", "560001", "Karnataka", "Bangalore"),
    ("FLAT 4, LAKE LANE, SOMETOWN, KERALA, PIN 560001", "Kerala", "560001", "Karnataka", "Bangalore"),
    ("Flat 4, Lake Lane, Sometown, KL 560001", "Kerala", "560001", "Karnataka", "Bangalore"),
    ("Flat 4, Lake Lane, Sometown, Orissa 560001", "Odisha", "560001", "Karnataka", "Bangalore"),
    ("Flat 4, Lake Lane, Sometown, Kerala, India 560001", "Kerala", "560001", "Karnataka", "Bangalore"),
]


@pytest.mark.parametrize("address,stated,pin,pin_state,pin_city", STATE_CONTRADICTIONS)
def test_state_contradiction_raises_a_structured_issue(address, stated, pin, pin_state, pin_city):
    result = parse(address)
    assert issue(result, "pincode_state_mismatch") == {
        "code": "pincode_state_mismatch",
        "pincode": pin,
        "stated": stated,
        "from_pincode": pin_state,
    }


@pytest.mark.parametrize("address,stated,pin,pin_state,pin_city", STATE_CONTRADICTIONS)
def test_both_readings_are_kept(address, stated, pin, pin_state, pin_city):
    result = parse(address)
    assert result.stated_state == stated
    # Existing fields keep the pincode's values, as before 0.6.0.
    assert (result.pincode, result.state, result.city) == (pin, pin_state, pin_city)


@pytest.mark.parametrize("address,stated,pin,pin_state,pin_city", STATE_CONTRADICTIONS)
def test_contradiction_halves_the_confidence(address, stated, pin, pin_state, pin_city):
    result = parse(address)
    consistent = parse(address.replace(stated, pin_state) if stated in address else "Flat 4, Lake Lane, Sometown 560001")
    assert result.confidence <= 0.5
    assert result.confidence < consistent.confidence


@pytest.mark.parametrize("address,stated,pin,pin_state,pin_city", STATE_CONTRADICTIONS)
def test_stated_state_does_not_leak_into_another_field(address, stated, pin, pin_state, pin_city):
    result = parse(address)
    for name in ("locality", "sub_locality", "building_name", "landmark"):
        value = (getattr(result, name) or "").lower()
        assert stated.lower() not in value and value not in ("kl", "kerala", "orissa", "india"), (name, value)


# --- a city that contradicts the pincode ------------------------------------


def test_city_of_another_state_raises_a_city_issue():
    result = parse("12 MG Road, Bangalore 110001")
    assert codes(result) == ["pincode_city_mismatch"]
    assert issue(result, "pincode_city_mismatch") == {
        "code": "pincode_city_mismatch",
        "pincode": "110001",
        "stated": "Bangalore",
        "stated_city_state": "Karnataka",
        "from_pincode": "New Delhi",
        "pincode_state": "Delhi",
    }
    assert result.stated_city == "Bangalore"
    assert result.stated_state is None
    assert (result.city, result.state) == ("New Delhi", "Delhi")
    assert result.confidence <= 0.5


def test_city_and_state_both_contradicting_raise_both_issues():
    result = parse("12 MG Road, Indiranagar, Bangalore, Karnataka 110001")
    assert codes(result) == ["pincode_state_mismatch", "pincode_city_mismatch"]
    assert result.stated_city == "Bangalore"


def test_city_written_without_a_comma_before_the_pincode():
    assert codes(parse("12 MG Road Indiranagar Bangalore 110001")) == ["pincode_city_mismatch"]


def test_other_name_of_a_city_is_read():
    assert codes(parse("12 Lake Lane, Bengaluru 110001")) == ["pincode_city_mismatch"]


def test_city_in_the_same_state_as_the_pincode_is_not_flagged():
    # Chosen limit: only a difference of state is flagged. Pune written with a
    # Mumbai pincode is not; both are in Maharashtra.
    result = parse("12 Lake Lane, Pune 400001")
    assert result.issues == []
    assert result.stated_city == "Pune"
    assert result.city == "Mumbai"


def test_city_name_shared_by_several_states_is_never_evidence():
    assert parse("12 Lake Lane, Bilaspur 560001").issues == []
    assert parse("12 Lake Lane, Aurangabad 560001").issues == []


def test_city_is_not_flagged_when_the_written_state_agrees_with_the_pincode():
    # Chosen behaviour: a written state that agrees with the pincode settles it.
    result = parse("12 Lake Lane, Chennai, Karnataka 560001")
    assert result.issues == []
    assert (result.stated_city, result.stated_state) == ("Chennai", "Karnataka")


def test_city_name_inside_another_name_is_not_read():
    for address in (
        "12 Lake Lane, Bank of Baroda, Sometown 560001",
        "12 Mysore Road, Sometown 110001",
        "Near Hotel Mumbai, Lake Lane, Sometown 110001",
        "Bombay Stores, Lake Lane, Sometown 110001",
    ):
        result = parse(address)
        assert result.issues == [], address
        assert result.stated_city is None, address


# --- no contradiction --------------------------------------------------------

CONSISTENT = [
    "12 MG Road, Bangalore, Karnataka 560001",
    "12 MG Road, Bangalore 560001",
    "12 MG Road, Bengaluru, KA 560001",
    "Flat 4, Anna Salai, Chennai, TN 600001",
    "Flat 4, Anna Salai, Chennai, Tamilnadu - 600 001",
    "Station Road, Cuttack, Orissa 753001",  # directory says Odisha
    "Station Road, Cuttack, Odisha 753001",
    "Beach Road, Pondicherry 605001",  # directory says Pondicherry
    "Beach Road, Puducherry 605001",
    "Abids, Hyderabad, Andhra Pradesh 500001",  # one state until 2014
    "Abids, Hyderabad, Telangana 500001",
    "Main Bazaar, Leh, Ladakh 194101",  # directory says Jammu & Kashmir
    "Main Bazaar, Leh, Jammu and Kashmir 194101",
    "Aberdeen Bazaar, Port Blair, Andaman and Nicobar Islands 744101",  # directory says Andaman Nicobar
    "Near Bus Stand, Bilaspur, Himachal Pradesh 174001",
    "House 4, Sector 17, Chandigarh 160017",
    "Connaught Place, New Delhi, Delhi 110001",
    "Connaught Place, Delhi 110001",
    "Sector 31, Gurgaon 122001",
    "Sector 31, Gurgaon, Haryana, India 122001",
    "12 Goa Colony, Bangalore 560001",
    "4 Punjab Road, Bangalore 560001",
    "Kerala House, Lake Lane, New Delhi 110001",
    "Near Bank of Maharashtra, MG Road, Bangalore 560001",
]


@pytest.mark.parametrize("address", CONSISTENT)
def test_consistent_address_raises_nothing(address):
    result = parse(address)
    assert result.issues == []
    assert validate(result)["issues"] == []


def test_no_pincode_means_no_contradiction_issue():
    result = parse("MG Road, Bangalore, Kerala")
    assert result.issues == []
    assert (result.stated_state, result.stated_city, result.state) == ("Kerala", "Bangalore", "Kerala")


def test_stated_fields_are_none_when_the_text_names_neither():
    result = parse("Flat 4, Lake Lane, Sometown 560001")
    assert result.stated_state is None and result.stated_city is None


def test_stated_state_is_filled_when_consistent():
    result = parse("12 MG Road, Bangalore, Karnataka 560001")
    assert (result.stated_state, result.stated_city) == ("Karnataka", "Bangalore")


# --- validate() --------------------------------------------------------------


@pytest.mark.parametrize("address,stated,pin,pin_state,pin_city", STATE_CONTRADICTIONS)
def test_validate_reports_the_state_mismatch(address, stated, pin, pin_state, pin_city):
    report = validate(parse(address))
    assert any(
        text.startswith("pincode_state_mismatch") and stated in text and pin_state in text and pin in text
        for text in report["issues"]
    )
    assert report["issue_details"][0]["code"] == "pincode_state_mismatch"
    assert report["fields"]["state"] < 1.0


def test_validate_reports_the_city_mismatch():
    report = validate(parse("12 MG Road, Bangalore 110001"))
    assert any(text.startswith("pincode_city_mismatch") for text in report["issues"])
    assert report["fields"]["city"] < 1.0
    assert report["fields"]["state"] < 1.0


def test_validate_lowers_the_overall_score():
    assert (
        validate(parse("12 MG Road, Bangalore, Karnataka 110001"))["overall"]
        < validate(parse("12 MG Road, Bangalore, Karnataka 560001"))["overall"]
    )


def test_validate_finds_the_mismatch_on_a_hand_built_result():
    # No issues list supplied: validate() compares the stated state with the
    # directory record itself.
    built = ParsedAddress(
        raw="x", cleaned="x", pincode="110001", city="New Delhi", state="Delhi", stated_state="Karnataka"
    )
    report = validate(built)
    assert [i["code"] for i in report["issue_details"]] == ["pincode_state_mismatch"]
    assert report["fields"]["state"] < 1.0


def test_validate_does_not_report_a_mismatch_twice():
    report = validate(parse("12 MG Road, Indiranagar, Bangalore, Karnataka 110001"))
    assert [i["code"] for i in report["issue_details"]] == ["pincode_state_mismatch", "pincode_city_mismatch"]
    assert len(report["issues"]) == 2


def test_validate_keeps_its_existing_keys():
    report = validate(parse("12 MG Road, Bangalore, Karnataka 560001"))
    assert {"fields", "issues", "is_deliverable", "overall"} <= set(report)
    assert all(isinstance(text, str) for text in report["issues"])


def test_is_deliverable_does_not_look_at_contradictions():
    # Documented: is_deliverable is a completeness check. A contradiction is
    # reported through issues, not through this boolean.
    result = parse("12 MG Road, Bangalore, Karnataka 110001")
    assert is_deliverable(result) is True
    assert result.issues


# --- shape and compatibility -------------------------------------------------


def test_new_fields_are_in_to_dict_and_serialisable():
    data = parse("12 MG Road, Bangalore, Karnataka 110001").to_dict()
    again = json.loads(json.dumps(data))
    assert again["stated_state"] == "Karnataka"
    assert again["stated_city"] == "Bangalore"
    assert again["issues"][0]["code"] == "pincode_state_mismatch"
    assert again["state"] == "Delhi"


def test_existing_fields_keep_their_names_and_order():
    names = list(ParsedAddress.__dataclass_fields__)
    assert names[:16] == [
        "raw", "cleaned", "building_number", "building_name", "landmark", "locality",
        "sub_locality", "city", "district", "state", "pincode", "digipin", "latitude",
        "longitude", "confidence", "components_found",
    ]
    assert set(names[16:]) == {"issues", "stated_state", "stated_city"}


def test_a_result_built_the_old_way_still_works():
    built = ParsedAddress(raw="x", cleaned="x", pincode="122001", city="Gurgaon", state="Haryana")
    assert built.issues == [] and built.stated_state is None and built.stated_city is None
    assert validate(built)["issues"] == []


def test_parse_is_deterministic():
    address = "12 MG Road, Indiranagar, Bangalore, Karnataka 110001"
    assert parse(address).to_dict() == parse(address).to_dict()
