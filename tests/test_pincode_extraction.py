"""Pincode extraction: every written form, and what must not be taken as one.

The rule under test: six digits are a pincode only if they are a key of the
embedded directory, they may be written contiguously, as two groups of three
(``122 001``), hyphenated (``122-001``), after a ``PIN`` / ``Pincode`` /
``Pin code`` label, or glued to a neighbouring word (``bangalore560001``), and
they are never part of a longer run of digits.

When more than one directory-valid candidate is present the last one in the
address wins, labelled or not, and the others are recorded in an issue.

Every address below was written for this file. None is a real address.
"""
from __future__ import annotations

import pytest

from bharataddress import parse, pincode, validate
from bharataddress.preprocessor import extract_pincode, preprocess

# Directory keys used below, and six-digit numbers that are not keys. Both
# facts are checked by the two precondition tests at the bottom.
KEYS = ["122001", "560001", "400001", "110001", "600001", "411001", "700001", "500032", "302001",
        "400021", "560066", "201301"]
NOT_KEYS = ["499999", "250000", "812345", "876543", "345678", "123456", "654321", "599999", "222222"]

# (identifier, address, expected pincode or None)
CASES = [
    # --- contiguous (must not regress) ---
    ("contiguous-end", "Sector 31, Gurgaon 122001", "122001"),
    ("contiguous-comma", "MG Road, Bangalore, 560001", "560001"),
    ("contiguous-hyphen-before", "Fort, Mumbai-400001", "400001"),
    ("contiguous-hyphen-spaced", "Fort, Mumbai - 400001", "400001"),
    ("contiguous-middle", "Anna Salai, Chennai 600001, Tamil Nadu", "600001"),
    ("contiguous-start", "411001 Pune, Camp Area", "411001"),
    ("contiguous-full-stop", "Sector 31, Gurgaon 122001.", "122001"),
    ("contiguous-trailing-comma", "Sector 31, Gurgaon 122001,", "122001"),
    ("contiguous-brackets", "Sector 31, Gurgaon (122001)", "122001"),
    ("contiguous-newline", "Sector 31\nGurgaon\n122001", "122001"),
    ("contiguous-upper-no-comma", "FLAT 4 MG ROAD BANGALORE 560001", "560001"),
    ("contiguous-india-after", "Park Street, Kolkata 700001, India", "700001"),
    ("contiguous-fullwidth-digits", "Sector 31, Gurgaon １２２００１", "122001"),
    # --- two groups of three ---
    ("spaced-end", "Sector 31, Gurgaon 122 001", "122001"),
    ("spaced-comma", "MG Road, Bangalore, 560 001", "560001"),
    ("spaced-middle", "Anna Salai, Chennai 600 001, Tamil Nadu", "600001"),
    ("spaced-full-stop", "Fort, Mumbai 400 001.", "400001"),
    ("spaced-two-spaces", "Fort, Mumbai 400  001", "400001"),
    ("spaced-upper-no-comma", "FLAT 4 MG ROAD BANGALORE 560 001", "560001"),
    ("spaced-after-hyphen", "Camp, Pune - 411 001", "411001"),
    ("spaced-after-sector-number", "Plot 5 Sector 31 Gurgaon 122 001", "122001"),
    ("spaced-directly-after-sector-number", "Plot 5 Gurgaon Sector 31 122 001", "122001"),
    ("spaced-india-after", "Park Street, Kolkata 700 001, India", "700001"),
    ("spaced-nbsp", "Fort, Mumbai 400\u00a0001", "400001"),
    # --- hyphenated ---
    ("hyphen-end", "Sector 31, Gurgaon 122-001", "122001"),
    ("hyphen-comma", "MG Road, Bangalore, 560-001", "560001"),
    ("hyphen-middle", "Anna Salai, Chennai 600-001, Tamil Nadu", "600001"),
    ("hyphen-full-stop", "Fort, Mumbai 400-001.", "400001"),
    ("hyphen-upper-no-comma", "FLAT 4 MG ROAD BANGALORE 560-001", "560001"),
    # --- labelled ---
    ("label-pin", "Sector 31, Gurgaon, PIN 122001", "122001"),
    ("label-pin-colon", "Sector 31, Gurgaon, PIN: 122001", "122001"),
    ("label-pin-hyphen", "Sector 31, Gurgaon, Pin-122001", "122001"),
    ("label-pin-glued", "Sector 31, Gurgaon, PIN122001", "122001"),
    ("label-pincode", "MG Road, Bangalore, Pincode 560001", "560001"),
    ("label-pincode-colon", "MG Road, Bangalore, pincode: 560001", "560001"),
    ("label-pin-code", "MG Road, Bangalore, Pin Code 560001", "560001"),
    ("label-pin-code-dash", "MG Road, Bangalore, PIN CODE - 560001", "560001"),
    ("label-pin-no", "Fort, Mumbai, Pin No. 400001", "400001"),
    ("label-pin-spaced", "Fort, Mumbai, PIN 400 001", "400001"),
    ("label-pincode-hyphenated", "Fort, Mumbai, Pincode: 400-001", "400001"),
    ("label-pin-dot", "Fort, Mumbai, Pin. 400001", "400001"),
    ("label-mixed-case", "Fort, Mumbai, pIn CoDe 400001", "400001"),
    ("label-postal-code", "Fort, Mumbai, Postal Code 400001", "400001"),
    # --- glued to a neighbouring word ---
    ("glued-lower", "MG Road, bangalore560001", "560001"),
    ("glued-title", "Sector 31, Gurgaon122001", "122001"),
    ("glued-upper", "FORT, MUMBAI400001", "400001"),
    ("glued-word-after", "MG Road, Bangalore 560001Karnataka", "560001"),
    ("glued-state-code", "Sector 62, Noida, UP201301", "201301"),
    ("glued-state-code-lower", "Camp, Pune, mh411001", "411001"),
    # Digits with a word glued on both sides are an identifier, not a pincode.
    ("glued-both-sides", "MG Road, Bangalore560001Karnataka", None),
    ("glued-both-sides-token", "Building560001Road", None),
    ("glued-no-comma", "Flat 4 MG Road bangalore560001", "560001"),
    ("glued-full-stop", "Sector 31, Gurgaon122001.", "122001"),
    # --- phone numbers ---
    ("phone-10-digit-only", "Sector 31, Gurgaon, 9812200123", None),
    ("phone-10-digit-starting-like-a-pin", "Sector 31, Gurgaon, 1220019876", None),
    ("phone-12-digit-with-country-code", "Sector 31, Gurgaon, 911220019876", None),
    ("phone-after-pincode", "Sector 31, Gurgaon 122001, 9876543210", "122001"),
    ("phone-before-pincode", "9876543210, Sector 31, Gurgaon 122001", "122001"),
    ("phone-labelled-after", "Sector 31, Gurgaon 122001 Ph 9876543210", "122001"),
    ("phone-labelled-before", "Mob: 9876543210, Sector 31, Gurgaon 122001", "122001"),
    ("phone-labelled-then-pincode-no-comma", "Camp, Pune, Mob 9876543210 411001", "411001"),
    ("phone-labelled-then-spaced-pincode", "Camp, Pune, Mob: 9876543210 411 001", "411001"),
    ("phone-in-three-groups", "Camp, Pune, 987 654 3210", None),
    ("phone-groups-holding-a-key", "Camp, Pune, 9841 110 001", None),
    ("phone-3-3-4-starting-with-a-key", "Camp, Pune, 411 001 2345", None),
    ("phone-std-code-and-six-digits", "Camp, Pune, 020-411001", None),
    ("phone-std-code-space-six-digits", "Camp, Pune, 020 411001", None),
    ("phone-plus-91", "Camp, Pune, +91 98765 43210", None),
    ("phone-plus-91-after-spaced-pin", "Camp, Pune 411 001, +91 9876543210", "411001"),
    ("phone-landline-after-pin", "Fort, Mumbai 400001, 022-22665544", "400001"),
    # --- six digits that are not in the directory ---
    ("not-key-end", "12 Main Road, Somewhere, Pune 499999", None),
    ("not-key-amount", "Plot 5, Rs 250000 deposit, Wakad, Pune", None),
    ("not-key-spaced", "Camp, Pune 499 999", None),
    ("not-key-hyphenated", "Camp, Pune 499-999", None),
    ("not-key-labelled", "Camp, Pune, PIN 499999", None),
    ("not-key-glued", "Camp, pune499999", None),
    ("not-key-leading-zero", "Camp, Pune 012345", None),
    ("not-key-leading-nine", "Camp, Pune 912345", None),
    ("not-key-before-a-key", "Unit 345678, Camp, Pune 411001", "411001"),
    ("not-key-after-a-key", "Camp, Pune 411001, ref 345678", "411001"),
    # --- order numbers, flat numbers and other identifiers that ARE keys ---
    ("order-number-key", "Order 560001, Camp, Pune 411001", "411001"),
    ("order-number-key-after", "Camp, Pune 411001, Order No 560001", "411001"),
    ("order-id-short-prefix", "AB560001, Camp, Pune", None),
    ("order-id-alphanumeric", "Camp, Pune, X9Z560001", None),
    ("order-id-hyphenated-run", "Camp, Pune, INV-2024-560001", None),
    ("flat-number-key", "Flat 400001, Camp, Pune", None),
    ("flat-number-key-then-pin", "Flat No 400001, Camp, Pune 411001", "411001"),
    ("amount-key", "Rs 110001 deposit, Camp, Pune", None),
    ("amount-key-suffix", "Deposit 110001/-, Camp, Pune", None),
    ("longer-run-7", "Camp, Pune 4110011", None),
    ("longer-run-8", "Camp, Pune 14110010", None),
    ("letter-suffix-flat", "Camp, Pune, 411001A", None),
    # --- two directory-valid candidates ---
    ("two-last-wins", "Regd office Nariman Point, Mumbai 400021, deliver to Whitefield, Bangalore 560066", "560066"),
    ("two-last-wins-over-a-label", "PIN 400021, Nariman Point, Mumbai, near old depot 560066", "560066"),
    ("two-same-value", "Mumbai 400021, Nariman Point, 400021", "400021"),
    ("two-mixed-forms", "Mumbai 400 021, then Bangalore 560-066", "560066"),
]


@pytest.mark.parametrize("address,expected", [(a, e) for _, a, e in CASES], ids=[i for i, _, _ in CASES])
def test_pincode_extraction(address, expected):
    assert parse(address).pincode == expected


def test_table_has_at_least_sixty_cases_with_unique_identifiers():
    identifiers = [i for i, _, _ in CASES]
    assert len(CASES) >= 60
    assert len(set(identifiers)) == len(identifiers)


@pytest.mark.parametrize("address,expected", [(a, e) for _, a, e in CASES], ids=[i for i, _, _ in CASES])
def test_extract_pincode_and_preprocess_agree_with_parse(address, expected):
    assert preprocess(address)[1] == expected
    assert extract_pincode(address) == expected


@pytest.mark.parametrize("address,expected", [(a, e) for _, a, e in CASES], ids=[i for i, _, _ in CASES])
def test_a_returned_pincode_is_always_a_directory_key(address, expected):
    found = parse(address).pincode
    assert found is None or pincode.lookup(found) is not None


# --- what the other written forms leave behind -----------------------------


@pytest.mark.parametrize(
    "address",
    [
        "Sector 31, Gurgaon 122 001",
        "Sector 31, Gurgaon 122-001",
        "Sector 31, Gurgaon122001",
        "Sector 31, Gurgaon, PIN: 122001",
        "Sector 31, Gurgaon, Pin Code - 122 001",
    ],
)
def test_other_forms_give_the_same_fields_as_the_contiguous_form(address):
    reference = parse("Sector 31, Gurgaon 122001")
    result = parse(address)
    for name in ("pincode", "city", "district", "state", "locality", "sub_locality", "building_name"):
        assert getattr(result, name) == getattr(reference, name), name


@pytest.mark.parametrize(
    "address",
    ["Fort, Mumbai 400 001", "Fort, Mumbai 400-001", "Fort, MUMBAI400001", "Fort, Mumbai, PIN 400001"],
)
def test_no_digits_and_no_label_leak_into_a_text_field(address):
    result = parse(address)
    for name in ("city", "locality", "sub_locality", "building_name", "building_number", "landmark"):
        value = getattr(result, name) or ""
        assert "001" not in value and "400" not in value, (name, value)
        assert "pin" not in value.lower(), (name, value)


# --- more than one candidate ------------------------------------------------


def _issue(result, code):
    return [i for i in result.issues if i["code"] == code]


def test_two_candidates_record_the_one_not_used():
    result = parse("Regd office Nariman Point, Mumbai 400021, deliver to Whitefield, Bangalore 560066")
    assert result.pincode == "560066"
    assert _issue(result, "multiple_pincodes") == [
        {"code": "multiple_pincodes", "used": "560066", "others": ["400021"]}
    ]


def test_the_last_candidate_wins_over_a_labelled_one_and_the_label_is_recorded():
    # Chosen behaviour: position decides, a label does not. The labelled
    # number is still listed, so the caller can see there was a choice.
    result = parse("PIN 400021, Nariman Point, Mumbai, near old depot 560066")
    assert result.pincode == "560066"
    assert _issue(result, "multiple_pincodes")[0]["others"] == ["400021"]


def test_the_same_pincode_twice_is_not_an_issue():
    assert parse("Mumbai 400021, Nariman Point, 400021").issues == []


def test_one_candidate_is_not_an_issue():
    assert parse("Sector 31, Gurgaon 122001").issues == []


def test_two_candidates_lower_the_confidence():
    one = parse("Nariman Point, Mumbai 400021")
    two = parse("Nariman Point, Mumbai 400021, 560066")
    assert two.confidence < one.confidence


def test_validate_reports_the_other_candidates():
    report = validate(parse("Nariman Point, Mumbai 400021, deliver to Bangalore 560066"))
    assert any("400021" in text and "560066" in text for text in report["issues"])
    assert report["issue_details"][0]["code"] == "multiple_pincodes"


# --- six digits that are not a directory key -------------------------------


def test_six_digits_not_in_the_directory_are_reported_not_returned():
    result = parse("12 Main Road, Somewhere, Pune 499999")
    assert result.pincode is None
    assert _issue(result, "pincode_not_in_directory") == [
        {"code": "pincode_not_in_directory", "values": ["499999"]}
    ]


def test_validate_names_the_number_that_is_not_in_the_directory():
    report = validate(parse("12 Main Road, Somewhere, Pune 499999"))
    assert any("499999" in text and "not in India Post directory" in text for text in report["issues"])


def test_a_number_not_in_the_directory_after_the_pincode_is_reported():
    # The last six-digit number is the likelier pincode, and it is unknown.
    result = parse("Regd office Mumbai 400021, deliver to Camp, Pune 499999")
    assert result.pincode == "400021"
    assert _issue(result, "pincode_not_in_directory")[0]["values"] == ["499999"]


def test_a_number_not_in_the_directory_before_the_pincode_is_ignored():
    assert parse("Unit 345678, Camp, Pune 411001").issues == []


def test_issues_are_json_serialisable_and_in_to_dict():
    import json

    data = parse("Mumbai 400021, deliver to Bangalore 560066").to_dict()
    assert json.loads(json.dumps(data))["issues"][0]["code"] == "multiple_pincodes"


# --- preconditions ----------------------------------------------------------


@pytest.mark.parametrize("number", KEYS)
def test_precondition_keys_are_directory_keys(number):
    assert pincode.lookup(number) is not None


@pytest.mark.parametrize("number", NOT_KEYS)
def test_precondition_not_keys_are_absent_from_the_directory(number):
    assert pincode.lookup(number) is None


def test_precondition_every_number_in_the_table_is_classified():
    """A six-digit number used in CASES is listed in KEYS or NOT_KEYS, or is one
    of the few written out here because it starts with 0 or 9 or sits inside a
    longer run."""
    import re

    longer_or_out_of_range = {"012345", "912345"}
    for _, address, _ in CASES:
        folded = address.replace("\u00a0", " ")
        for a, b in re.findall(r"(?<![0-9])([0-9]{3})[ -]?([0-9]{3})(?![0-9])", folded):
            number = a + b
            if number in longer_or_out_of_range:
                continue
            assert number in KEYS or number in NOT_KEYS or pincode.lookup(number) is None, number
