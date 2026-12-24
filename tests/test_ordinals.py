"""Ordinals are not abbreviations.

``st`` and ``rd`` are street and road abbreviations, but glued to a digit they
are ordinal suffixes: ``3RD CROSS`` is the third cross, not ``3road CROSS``.
The first four tests were strict-xfail known-defect tests until the fix; the
rest pin the genuine abbreviations, which must expand exactly as they did
before the fix.

Every address below was written for this file. None is a real address.

Run with: ``PYTHONPATH=. python3 -m pytest tests/test_ordinals.py -q``
"""
from __future__ import annotations

import re

import pytest

from bharataddress import parse
from bharataddress.preprocessor import expand_abbreviations

ORDINAL_ADDRESSES = [
    "12, 3RD CROSS, 1ST MAIN, Indiranagar, Bangalore 560038",
    "12, 3rd cross, 1st main, Indiranagar, Bangalore 560038",
]
# A digit glued to "road" or "street" is the corruption: "3RD" -> "3road".
CORRUPTED_ORDINAL = re.compile(r"\d(?:road|street)\b", re.IGNORECASE)
OUTPUT_FIELDS = ("building_number", "building_name", "landmark", "locality", "sub_locality", "city")


@pytest.mark.parametrize("address", ORDINAL_ADDRESSES, ids=["upper", "lower"])
def test_ordinals_survive_in_cleaned_text(address):
    cleaned = parse(address).cleaned
    assert not CORRUPTED_ORDINAL.search(cleaned), cleaned


@pytest.mark.parametrize("address", ORDINAL_ADDRESSES, ids=["upper", "lower"])
def test_ordinals_survive_in_output_fields(address):
    result = parse(address)
    fields = " | ".join(str(getattr(result, name) or "") for name in OUTPUT_FIELDS)
    assert not CORRUPTED_ORDINAL.search(fields), fields


def test_ordinals_reach_the_expected_fields():
    # Before the fix the locality was the corrupted "1street MAIN" and the real
    # locality was lost. Only one sub-locality is kept, so "1ST MAIN" stays in
    # `cleaned` and is in no field: that is the parser's existing behaviour for
    # two sub-locality segments, and is not changed here.
    upper = parse(ORDINAL_ADDRESSES[0])
    assert (upper.sub_locality, upper.locality) == ("3RD CROSS", "Indiranagar")
    assert "1ST MAIN" in upper.cleaned
    lower = parse(ORDINAL_ADDRESSES[1])
    assert (lower.sub_locality, lower.locality) == ("3rd cross", "Indiranagar")
    assert "1st main" in lower.cleaned


@pytest.mark.parametrize(
    "ordinal",
    ["1ST", "1st", "1St", "3RD", "3rd", "21ST", "21st", "23RD", "23rd", "101ST", "103rd",
     "2ND", "2nd", "22ND", "4TH", "4th", "11TH", "13th"],
)
@pytest.mark.parametrize("following", ["", " CROSS", " Main", " floor", " STAGE", " Block", " Road"])
def test_ordinal_token_is_left_alone(ordinal, following):
    text = f"12, {ordinal}{following}, Somewhere"
    assert expand_abbreviations(text) == text


@pytest.mark.parametrize("text", ["3RD. CROSS", "1st. main", "3RD, 1ST", "(3RD)", "No.3RD", "A-1ST"])
def test_ordinal_next_to_punctuation_is_left_alone(text):
    assert expand_abbreviations(text) == text


# (input, expansion). The right-hand side is the output measured BEFORE the
# ordinal fix: these must not change.
GENUINE_ABBREVIATIONS = [
    ("MG Rd, Bangalore 560001", "MG road, Bangalore 560001"),
    ("MG RD., Pune 411001", "MG road, Pune 411001"),
    ("12 Main rd, Pune 411001", "12 Main road, Pune 411001"),
    ("14 Park St, Kolkata 700016", "14 Park street, Kolkata 700016"),
    ("St. Mary's Road, Chennai 600018", "street Mary's Road, Chennai 600018"),
    ("St Thomas Mount, Chennai 600016", "street Thomas Mount, Chennai 600016"),
    ("5 St. Johns Rd, Bangalore 560042", "5 street Johns road, Bangalore 560042"),
    ("12 Rd No 3, Banjara Hills, Hyderabad 500034", "12 road No 3, Banjara Hills, Hyderabad 500034"),
    ("Rd no 12, Banjara Hills, Hyderabad 500034", "road no 12, Banjara Hills, Hyderabad 500034"),
    # A space between the digit and the token: not an ordinal, still expanded.
    ("3 RD Cross, Bangalore 560001", "3 road Cross, Bangalore 560001"),
    ("H.No 3rd/4, 2nd St, Chennai 600001", "house number 3rd/4, 2nd street, Chennai 600001"),
]


@pytest.mark.parametrize("text,expected", GENUINE_ABBREVIATIONS)
def test_genuine_abbreviation_still_expands(text, expected):
    assert expand_abbreviations(text) == expected


# Ordinals and abbreviations in the same string.
MIXED = [
    ("3RD Cross, MG Rd, Bangalore 560001", "3RD Cross, MG road, Bangalore 560001"),
    ("3RD. Cross, MG Rd, Bangalore 560001", "3RD. Cross, MG road, Bangalore 560001"),
    ("Flat 1ST FLOOR, 22nd Rd, Park St, Kolkata 700016",
     "Flat 1ST FLOOR, 22nd road, Park street, Kolkata 700016"),
    ("21ST Main, 23RD Cross, 2ND Stage, 4TH Block, St. Johns Rd",
     "21ST Main, 23RD Cross, 2ND Stage, 4TH Block, street Johns road"),
    ("1st St, 3rd Rd", "1st street, 3rd road"),
    ("H.No. 4, 1ST Cross, Nr. 3RD Main Rd", "house number 4, 1ST Cross, near 3RD Main road"),
]


@pytest.mark.parametrize("text,expected", MIXED)
def test_mixed_ordinals_and_abbreviations(text, expected):
    assert expand_abbreviations(text) == expected


def test_abbreviation_expansion_reaches_parse_output_unchanged():
    result = parse("14, MG Rd, Indiranagar, Bangalore 560038")
    assert "MG road" in result.cleaned
    result = parse("14, 3RD Cross, MG Rd, Indiranagar, Bangalore 560038")
    assert "3RD Cross" in result.cleaned and "MG road" in result.cleaned
