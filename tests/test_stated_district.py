"""``ParsedAddress.stated_district``: the district the address itself names.

Read from the text only; ``district`` stays the pincode's and no issue is
raised. Addresses are synthetic.
"""
from __future__ import annotations

import pytest

from bharataddress import parse


@pytest.mark.parametrize("address, expected", [
    ("12 MG Road, Dist Pune, Maharashtra 411001", "Pune"),
    ("Village Rampur, Tehsil Sadar, Distt. Lucknow, UP 226001", "Lucknow"),
    ("House 5, Baramati, Pune District, Maharashtra 413102", "Pune"),
    ("4 Station Road, Mysore Dist 570001", "Mysore"),
    ("X Street, Dist: Thane", "Thane"),
    # A glued PIN label and the next part of the address are not the name.
    ("4 Station Road, Dist Punepin 411001", "Pune"),
    ("4 Station Road, Dist Pune Pin Code 411001", "Pune"),
    ("4 Station Road, Dist Pune State Maharashtra 411001", "Pune"),
    ("4 Station Road, Dist Pune Taluk Haveli 411001", "Pune"),
    # A district the directory does not know, marked as one.
    ("4 Station Road, Dist Oldname, Pune 411001", "Oldname"),
])
def test_marked_as_a_district(address, expected):
    assert parse(address).stated_district == expected


@pytest.mark.parametrize("address, expected", [
    ("5 GS Road, Guwahati, Kamrup, Assam 781005", "Kamrup"),
    ("5 Club Road, Silchar, Cachar, Assam 788001", "Cachar"),
    ("Flat 1, Wakad, Pune, Pune 411057", "Pune"),
    # No known pincode: the city is one the gazetteer knows.
    ("7 Main Road, Noida, Gautam Buddha Nagar, UP 499999", "Gautam Buddha Nagar"),
])
def test_unmarked_but_written_after_the_city(address, expected):
    assert parse(address).stated_district == expected


@pytest.mark.parametrize("address", [
    # One name that is both a city and a district is read as the city.
    "Sector 31, Gurgaon 122001",
    "Flat 1, Wakad, Pune 411057",
    "9 Temple Road, Vijayanagar, Mysuru 570001",
    # Buildings and offices named after a district.
    "Near District Court, Camp, Pune 411001",
    "District Hospital, Camp, Pune 411001",
    "District Collector Office, Pune 411001",
    # A Delhi district is a bare compass word.
    "4 Main Road, Delhi, West 110001",
    "",
])
def test_not_guessed(address):
    assert parse(address).stated_district is None


def test_a_different_district_is_kept_beside_the_pincodes_and_raises_nothing():
    r = parse("12 MG Road, Dist Nashik, Maharashtra 411001")
    assert (r.stated_district, r.district) == ("Nashik", "Pune")
    assert not [i for i in r.issues if "district" in i["code"]]


def test_in_to_dict():
    assert parse("Camp, Dist Pune 411001").to_dict()["stated_district"] == "Pune"


@pytest.mark.parametrize("address, city, locality", [
    ("12 Main Road, Kalyan, Dist Thane", "Kalyan", "Main Road"),
    ("12 Main Road, Rampur, Thane District, Maharashtra", "Rampur", "Main Road"),
    ("4 Hill Road, Pune, Dist Pune", "Pune", "Hill Road"),
    ("X Street, Dist: Thane", "Thane", "X Street"),
    ("4 Hill Road, Dist Oldname", "Oldname", "Hill Road"),
    # An unknown name beside it is a locality, not guessed to be the city.
    ("Camp, Dist Nashik 499999", "Nashik", "Camp"),
    # Not marked districts: unchanged.
    ("4 Hill Road, Pune", "Pune", "Hill Road"),
    ("District Hospital, Pune", "Pune", "District Hospital"),
])
def test_without_a_pincode_a_marked_district_is_not_the_city(address, city, locality):
    result = parse(address)
    assert (result.city, result.locality) == (city, locality)
