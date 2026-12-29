"""``ParsedAddress.unverified_pincode``: a pincode the directory does not hold.

``pincode`` keeps its contract (a directory key or ``None``) and the issue is
still raised. The new field only carries the number that was written.
Addresses are synthetic.
"""
from __future__ import annotations

import pytest

from bharataddress import is_deliverable, parse, pincode

UNKNOWN = "499999"


def test_the_number_used_here_is_not_in_the_directory():
    assert not pincode.is_valid(UNKNOWN)


@pytest.mark.parametrize("written", [
    "499999", "499 999", "499-999", "PIN: 499999", "Pincode 499 999",
])
def test_a_written_pincode_that_is_unknown_is_kept_apart(written):
    r = parse(f"12 Main Road, Somewhere, Pune {written}")
    assert r.pincode is None
    assert r.unverified_pincode == UNKNOWN
    assert r.issues == [{"code": "pincode_not_in_directory", "values": [UNKNOWN]}]
    assert not is_deliverable(r)


def test_nothing_is_looked_up_from_it():
    r = parse("12 Main Road, Somewhere 499999")
    assert (r.district, r.state, r.pincode_city, r.latitude) == (None, None, None, None)


def test_none_when_the_pincode_is_known():
    assert parse("Sector 31, Gurgaon 122001").unverified_pincode is None


def test_none_when_a_known_pincode_was_chosen_beside_an_unknown_one():
    r = parse("Sector 31, Gurgaon 122001, PIN 499999")
    assert r.pincode == "122001"
    assert r.unverified_pincode is None
    assert {"code": "pincode_not_in_directory", "values": [UNKNOWN]} in r.issues


@pytest.mark.parametrize("placeholder", ["000000", "999999", "012345"])
def test_numbers_that_cannot_be_a_pincode_are_only_reported(placeholder):
    r = parse(f"Plot 9, MG Road, Pune {placeholder}")
    assert r.unverified_pincode is None
    assert r.issues == [{"code": "pincode_not_in_directory", "values": [placeholder]}]


def test_the_last_of_several_is_used():
    assert parse("Main Road 488888, Pune 499999").unverified_pincode == UNKNOWN


@pytest.mark.parametrize("address", ["", "12 Main Road, Pune", "Flat 400001, Camp, Pune"])
def test_none_without_a_candidate(address):
    assert parse(address).unverified_pincode is None


def test_in_to_dict():
    assert parse("Pune 499999").to_dict()["unverified_pincode"] == UNKNOWN
