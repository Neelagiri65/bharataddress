"""parse() derives a DIGIPIN from caller-supplied coordinates only.

A pincode centroid is the middle of a postal area that can span kilometres. A
ten-character DIGIPIN names a cell of about 3.8 m. Emitting one from the
other states a precision that is not there, so ``parse()`` no longer does it.
The centroid-derived code is available from one explicitly named function.

No test here touches the network.
"""
from __future__ import annotations

import csv

import pytest

from bharataddress import digipin, geocoder, parse, parse_batch, parse_csv, pincode

# Written for this file; pincodes chosen because the directory holds a centroid.
WITH_CENTROID = [
    "Plot 88, Basheer Bagh, Hyderabad 500001",
    "Flat 302, Raheja Atlantis, Sector 31, Gurgaon 122001",
    "MG Road, Bangalore 560001",
]


@pytest.mark.parametrize("address", WITH_CENTROID)
def test_parse_does_not_emit_a_digipin_without_coordinates(address):
    result = parse(address)
    assert pincode.coordinates(result.pincode) is not None  # precondition
    assert result.digipin is None
    assert result.to_dict()["digipin"] is None


@pytest.mark.parametrize("address", WITH_CENTROID)
def test_parse_still_reports_the_centroid_as_latitude_and_longitude(address):
    result = parse(address)
    assert (result.latitude, result.longitude) == pincode.coordinates(result.pincode)


@pytest.mark.parametrize("address", WITH_CENTROID)
def test_parse_emits_the_digipin_of_the_supplied_coordinates(address):
    result = parse(address, latlng=(17.3850, 78.4867))
    assert result.digipin == digipin.encode(17.3850, 78.4867)


def test_parse_with_coordinates_outside_the_bounding_box_emits_none():
    assert parse(WITH_CENTROID[0], latlng=(0.0, 0.0)).digipin is None


def test_parse_with_coordinates_needs_no_pincode():
    result = parse("14 Lake View Road, Some Unknown Place", latlng=(17.3850, 78.4867))
    assert result.pincode is None
    assert result.digipin == "422594J546"


def test_batch_helpers_leave_digipin_empty(tmp_path):
    assert [r.digipin for r in parse_batch(WITH_CENTROID)] == [None, None, None]

    source = tmp_path / "in.csv"
    with source.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(["address"])
        writer.writerows([a] for a in WITH_CENTROID)
    with parse_csv(source).open(encoding="utf-8", newline="") as fh:
        rows = list(csv.DictReader(fh))
    assert [row["parsed_digipin"] for row in rows] == ["", "", ""]
    assert all(row["parsed_pincode"] for row in rows)


# --------------------------------------------------------------------------
# The explicit function
# --------------------------------------------------------------------------


@pytest.mark.parametrize("pin", ["500001", "122001", "560001"])
def test_explicit_function_encodes_the_centroid(pin):
    lat, lng = pincode.coordinates(pin)
    code = geocoder.digipin_for_pincode_centroid(pin)
    assert code == digipin.encode(lat, lng)
    assert len(code) == 10


def test_explicit_function_is_deterministic_and_pinned():
    # The centroid of 500001 in the directory rebuilt for 0.6.0 (17.38799 N,
    # 78.47652 E, the median of the postal file's office coordinates). The
    # earlier table had another point for it, which encoded to 4225C78M77.
    assert pincode.coordinates("500001") == (17.38799, 78.47652)
    assert geocoder.digipin_for_pincode_centroid("500001") == "4225C6878P"


@pytest.mark.parametrize("pin", ["000000", "999999", "", None, "12345", "abcdef"])
def test_explicit_function_returns_none_without_a_centroid(pin):
    assert geocoder.digipin_for_pincode_centroid(pin) is None


def test_explicit_function_states_the_precision_caveat():
    doc = geocoder.digipin_for_pincode_centroid.__doc__ or ""
    assert "centroid" in doc
    assert "not the address" in doc
