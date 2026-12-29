"""``street``, ``unplaced`` and the labels a house number is read after.

All addresses are written for this file.
"""
from __future__ import annotations

import csv

import pytest

from bharataddress import parse, parse_csv


@pytest.mark.parametrize("address, street", [
    ("12 Hill Road, Bandra, Mumbai 400050", "Hill Road"),
    ("Flat 4, Rose Apartments, Church Street, Bengaluru 560001", "Church Street"),
    ("5 Sarat Bose Rd, Kolkata 700020", "Sarat Bose road"),
    ("Shop 3, Senapati Bapat Marg Dadar West, Mumbai 400028", "Senapati Bapat marg"),
    ("House 7, 5th Cross, Malleswaram, Bengaluru 560003", "5th Cross"),
    ("9, 100 Feet Road, Indiranagar, Bengaluru 560038", "100 Feet Road"),
    ("Plot 8, Road No 12, Banjara Hills, Hyderabad 500034", "Road No 12"),
    ("Plot 8, Main Road, Pune 411001", "Main Road"),
    ("2nd Floor Rose Tower MG Road, Pune 411001", "MG Road"),
    ("Unit 2, Off Linking Road, Mumbai 400050", "Linking Road"),
    ("Plot 4, NH 48, Gurgaon 122001", "NH 48"),
    # A named road is preferred to a numbered cross.
    ("House 7, 5th Cross, Temple Road, Bengaluru 560003", "Temple Road"),
])
def test_street(address, street):
    assert parse(address).street == street


@pytest.mark.parametrize("address", [
    "Flat 4, Indiranagar, Bengaluru 560038",
    "Near Station Road, Camp, Pune 411001",       # a landmark, not the address's street
    "Shop 4 near Hill Road, Camp, Pune 411001",
    "Red Cross Bhavan, Camp, Pune 411001",
    "City Path Lab, Camp, Pune 411001",
    "Road, Camp, Pune 411001",
    "",
])
def test_no_street(address):
    assert parse(address).street is None


def test_street_does_not_move_the_locality():
    r = parse("12 MG Road, Pune 411001")
    assert (r.street, r.locality) == ("MG Road", "MG Road")


@pytest.mark.parametrize("written, number", [
    ("D.No. 5-3-2", "5-3-2"), ("D No 12", "12"), ("Door No: 14/2", "14/2"), ("No 9", "9"),
    ("No. 9A", "9A"), ("Survey No 45/2", "45/2"), ("S.No. 12/3", "12/3"), ("Sy No 88", "88"),
    ("Gat No 110", "110"), ("Khasra No 21", "21"), ("CTS No 77", "77"), ("P.No 6", "6"),
    ("New No 17", "17"), ("Building No 3", "3"), ("Site No 40", "40"), ("SCO 21", "21"),
    ("SCF 8", "8"), ("MIG 14", "14"), ("A/12", "A/12"), ("B 7", "B 7"), ("C - 21", "C - 21"),
])
def test_labelled_number(written, number):
    r = parse(f"{written}, Rose Garden, Pune 411001")
    assert r.building_number == number
    assert number not in (r.locality or "") and number not in (r.sub_locality or "")


def test_labelled_number_after_a_name():
    r = parse("Rose Clinic, Door No 14, Station Road, Pune 411001")
    assert (r.building_number, r.street) == ("14", "Station Road")


@pytest.mark.parametrize("address", [
    "Sector 12, Pune 411001", "Road No 5, Pune 411001", "Ward No 7, Pune 411001",
    "Phase 2, Pune 411001", "NH 48, Pune 411001", "Gate No 3, Pune 411001",
])
def test_other_numbered_things_are_not_a_house_number(address):
    assert parse(address).building_number is None


def test_what_has_no_field_is_listed_not_lost():
    r = parse("Flat 4, Rose Apartments, Lily Point, Fern Corner, Moss End, Oak View, Pune 411001")
    placed = {r.building_name, r.locality, r.sub_locality}
    for part in ("Rose Apartments", "Lily Point", "Fern Corner", "Moss End", "Oak View"):
        assert (part in placed) != (part in r.unplaced), part
    assert r.unplaced == [p for p in ("Lily Point", "Fern Corner", "Moss End", "Oak View") if p in r.unplaced]


def test_unplaced_is_empty_when_everything_has_a_field():
    assert parse("Sector 31, Gurgaon 122001").unplaced == []
    assert parse("").unplaced == []


def test_batch_columns(tmp_path):
    src = tmp_path / "in.csv"
    with src.open("w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["address"])
        w.writerow(["Flat 4, Rose Apartments, Hill Road, Lily Point, Fern Corner, Moss End, Pune 411001"])
        w.writerow(["Pune"])
    with parse_csv(src).open(encoding="utf-8", newline="") as fh:
        reader = csv.DictReader(fh)
        rows = list(reader)
    assert reader.fieldnames[-2:] == ["parsed_street", "parsed_unplaced"]
    assert rows[0]["parsed_street"] == "Hill Road"
    assert rows[0]["parsed_unplaced"].count(";") == len(parse(rows[0]["address"]).unplaced) - 1
    assert (rows[1]["parsed_street"], rows[1]["parsed_unplaced"]) == ("", "")
