"""Six-digit numbers that begin with 0 or 9, written where a pincode goes.

India Post allocates no civil pincode beginning with 0 or 9, so such a number
is not returned as the pincode unless it is a directory key. Since 0.6.0 two
are: the official file lists the Army Postal Service numbers 900056 and
900099 (the last test of this file). Written at the end of an address or after a
PIN label it is still what the writer meant as the pincode, so it is reported
in ``pincode_not_in_directory`` and kept out of the text fields, exactly as a
number such as ``499999`` is.

The rule under test (``preprocessor.find_pincode_candidates``): six contiguous
ASCII digits beginning with 0 or 9, touching no other digit and no letter, are
a candidate when the ordinary context checks pass and either

* a PIN / Pincode / Postal code label stands directly before them, or
* no group of digits stands directly before them and nothing follows them to
  the end of the address except punctuation, a state name and "India".

Every address below was written for this file. None is a real address.
"""
from __future__ import annotations

import pytest

from bharataddress import parse, pincode, validate
from bharataddress.preprocessor import extract_pincode, find_pincode_candidates

TEXT_FIELDS = ("building_number", "building_name", "landmark", "locality", "sub_locality", "city")


def _reported(result) -> list[str]:
    values: list[str] = []
    for issue in result.issues:
        if issue["code"] == "pincode_not_in_directory":
            values.extend(issue["values"])
    return values


# (identifier, address, the number that must be reported)
REPORTED = [
    ("nine-end", "Plot 9, MG Road, Pune 999999", "999999"),
    ("zero-end", "Plot 9, MG Road, Pune 012345", "012345"),
    ("nine-end-own-segment", "Plot 9, MG Road, Pune, 912345", "912345"),
    ("nine-end-full-stop", "Plot 9, MG Road, Pune 999999.", "999999"),
    ("nine-end-hyphen-before", "Plot 9, MG Road, Pune - 999999", "999999"),
    ("nine-end-no-comma", "Plot 9 MG Road Pune 999999", "999999"),
    ("nine-then-state", "Plot 9, MG Road, Pune 999999, Maharashtra", "999999"),
    ("nine-then-state-and-country", "Plot 9, MG Road, Pune 999999, Maharashtra, India", "999999"),
    ("nine-then-country", "Plot 9, MG Road, Pune 999999 India", "999999"),
    ("label-pin", "Camp, Pune, PIN 999999", "999999"),
    ("label-pin-colon", "Camp, Pune, PIN: 900001", "900001"),
    ("label-pincode", "Camp, Pune, Pincode 012345", "012345"),
    ("label-pin-code-dash", "Camp, Pune, Pin Code - 999999", "999999"),
    ("label-glued", "Camp, Pune, PIN999999", "999999"),
    ("label-mid-address", "PIN 999999, Camp, Pune", "999999"),
    ("label-then-phone", "Camp, Pune, PIN 999999, Mob 9876543210", "999999"),
]

# (identifier, address): the 0/9 number is not in pincode position.
NOT_CANDIDATES = [
    ("order-number", "Order 999999, Camp, Pune"),
    ("order-number-end", "Camp, Pune, Order No 999999"),
    ("flat-number", "Flat 900001, Camp, Pune"),
    ("flat-number-end", "Camp, Pune, Flat 900001"),
    ("amount", "Rs 900000 deposit, Camp, Pune"),
    ("amount-end", "Camp, Pune, Rs 900000"),
    ("amount-suffix-end", "Camp, Pune, deposit 900000/-"),
    ("mid-address-unlabelled", "Camp 999999, Pune, Maharashtra Road"),
    ("phone-two-groups", "Camp, Pune, 987654 3210"),
    ("phone-groups-end", "Camp, Pune, 98765 912345"),
    ("phone-std-code", "Camp, Pune, 020-912345"),
    ("phone-std-code-space", "Camp, Pune, 020 912345"),
    ("phone-ten-digits", "Camp, Pune, 9123456789"),
    ("longer-run-7", "Camp, Pune 9123456"),
    ("spaced", "Camp, Pune 999 999"),
    ("hyphenated", "Camp, Pune 999-999"),
    ("glued-to-word", "Camp, pune999999"),
    ("glued-letter-after", "Camp, Pune, 999999A"),
    ("identifier", "Camp, Pune, INV-2024-999999"),
    ("then-a-word", "Camp, Pune 999999 Deccan"),
]


def test_precondition_the_only_directory_keys_that_begin_with_zero_or_nine():
    # The postal file lists two Army Postal Service pincodes, 900056 and
    # 900099, and the directory rebuilt for 0.6.0 carries them. No number used
    # in this file is one of them.
    assert sorted(pin for pin, _ in pincode.iter_records() if pin[0] in "09") == ["900056", "900099"]
    for _, address, number in REPORTED:
        assert pincode.lookup(number) is None, address


@pytest.mark.parametrize("address,number", [(a, n) for _, a, n in REPORTED], ids=[i for i, _, _ in REPORTED])
def test_number_in_pincode_position_is_reported_and_never_returned(address, number):
    result = parse(address)
    assert result.pincode is None
    assert extract_pincode(address) is None
    assert _reported(result) == [number]


@pytest.mark.parametrize("address,number", [(a, n) for _, a, n in REPORTED], ids=[i for i, _, _ in REPORTED])
def test_reported_number_and_its_label_stay_out_of_the_text_fields(address, number):
    result = parse(address)
    for name in TEXT_FIELDS:
        value = getattr(result, name) or ""
        assert number not in value, (name, value)
        assert "pin" not in value.lower(), (name, value)


@pytest.mark.parametrize("address", [a for _, a in NOT_CANDIDATES], ids=[i for i, _ in NOT_CANDIDATES])
def test_number_elsewhere_is_not_a_candidate(address):
    result = parse(address)
    assert result.pincode is None
    assert _reported(result) == []
    assert [c["digits"] for c in find_pincode_candidates(address) if c["digits"][0] in "09"] == []


@pytest.mark.parametrize("number", ["999999", "012345", "900001"])
def test_same_fields_as_an_unknown_number_with_an_allocated_first_digit(number):
    reference = parse("Plot 9, MG Road, Pune 499999")
    result = parse(f"Plot 9, MG Road, Pune {number}")
    assert result.city == "Pune"
    for name in TEXT_FIELDS + ("district", "state", "pincode", "confidence"):
        assert getattr(result, name) == getattr(reference, name), name
    assert result.issues == [{"code": "pincode_not_in_directory", "values": [number]}]


@pytest.mark.parametrize("number", ["499999", "999999"])
def test_labelled_unknown_number_leaves_the_city_alone(number):
    # The label used to stay behind and become the city ("PIN").
    result = parse(f"Camp, Pune, PIN {number}")
    assert result.city == "Pune"
    assert result.locality == "Camp"
    assert result.state == "Maharashtra"


def test_number_after_a_real_pincode_is_reported_and_the_pincode_kept():
    result = parse("Regd office Mumbai 400021, deliver to Camp, Pune 999999")
    assert result.pincode == "400021"
    assert _reported(result) == ["999999"]


def test_real_pincode_after_a_labelled_number_wins_and_the_number_is_reported():
    result = parse("PIN 999999, Camp, Pune 411001")
    assert result.pincode == "411001"
    assert _reported(result) == ["999999"]


def test_candidate_entry_has_the_documented_keys():
    (candidate,) = find_pincode_candidates("Camp, Pune 999999")
    assert candidate == {
        "digits": "999999", "start": 11, "end": 17, "labelled": False, "plain": True, "valid": False,
    }


def test_validate_names_the_number():
    report = validate(parse("Plot 9, MG Road, Pune 999999"))
    assert any("999999" in text for text in report["issues"])
    assert report["is_deliverable"] is False


@pytest.mark.parametrize("number", ["900056", "900099"])
def test_the_two_army_postal_service_keys_are_returned_in_pincode_position(number):
    record = pincode.lookup(number)
    result = parse(f"Camp Office, {record['city']} {number}")
    assert result.pincode == number
    assert result.state == record["state"]
    assert _reported(result) == []
    # Not in pincode position: left alone, like any other number.
    assert parse(f"Order {number}, Camp, Pune").pincode is None
