"""DIGIPIN v2.0.0 (May 2026 standards revision): format rules and vectors.

Source: https://github.com/INDIAPOST-gov/digipin at commit
``a15339e8fdea93b13ae0d7336e567c9ae6ceac8e`` (default branch, read
2026-12-24). The ``v2.0.0`` tag points at ``1f8be44900af67a3580eb5636db0dba82c6cdbdd``;
``README.md``, ``src/digipin.js``, ``docs/DIGIPIN_Technical_Document.md`` and
``swagger.yaml`` are byte-identical at both commits.

Rules taken from the upstream README ("DIGIPIN Representation Guidelines") and
section 2 of the technical document:

* canonical form: ten continuous characters from ``23456789CFJKLMPT``;
* hyphens and other punctuation are not permitted;
* for display only, spaces may be used in a 3-4-3 grouping.

This library additionally accepts, on input only, the hyphenated 3-3-4 form it
emitted before this revision, and the same 3-3-4 grouping written with single
spaces, because section 6 of the technical document prints its own example
that way (``39J 49L L8T4``). It emits neither.

No test here touches the network.
"""
from __future__ import annotations

import pytest

from bharataddress import digipin
from bharataddress.digipin import MAX_LAT, MAX_LON, MIN_LAT, MIN_LON

# --------------------------------------------------------------------------
# Official upstream vectors
# --------------------------------------------------------------------------

# README.md, "Encode Coordinates to DIGIPIN": request and response.
README_ENCODE = (13.11179621, 80.20264269, "4T396F42L7")
# README.md, "Decode DIGIPIN to Coordinates": upstream returns strings
# formatted with toFixed(6).
README_DECODE = ("4P3JK852C9", "12.971601", "77.594584")
# docs/DIGIPIN_Technical_Document.md, section 6: Dak Bhawan. The document
# prints the code as "39J 49L L8T4"; the characters are what is asserted here.
DAK_BHAWAN = (28.622788, 77.213033, "39J49LL8T4")
# README.md, representation table.
TABLE_CANONICAL = "C4P8K63M4M"  # "Approved"
TABLE_DISPLAY = "C4P 8K63 M4M"  # "Acceptable Display Format"
TABLE_HYPHENATED = "C4P-8K6-3M4M"  # "Hyphens are not permitted"


@pytest.mark.parametrize("lat,lng,expected", [README_ENCODE, DAK_BHAWAN])
def test_official_encode_vectors(lat, lng, expected):
    assert digipin.encode(lat, lng) == expected


def test_official_decode_vector():
    code, lat, lng = README_DECODE
    got_lat, got_lng = digipin.decode(code)
    assert f"{got_lat:.6f}" == lat
    assert f"{got_lng:.6f}" == lng


def test_official_display_form_is_3_4_3_with_spaces():
    assert digipin.format_display(TABLE_CANONICAL) == TABLE_DISPLAY


def test_official_display_form_decodes_like_the_canonical_form():
    assert digipin.decode(TABLE_DISPLAY) == digipin.decode(TABLE_CANONICAL)
    assert digipin.validate(TABLE_DISPLAY) is True


def test_hyphenated_form_is_accepted_on_input_and_never_emitted():
    assert digipin.decode(TABLE_HYPHENATED) == digipin.decode(TABLE_CANONICAL)
    assert digipin.canonical(TABLE_HYPHENATED) == TABLE_CANONICAL
    assert digipin.format_display(TABLE_HYPHENATED) == TABLE_DISPLAY


# --------------------------------------------------------------------------
# encode(): canonical output
# --------------------------------------------------------------------------


def test_encode_returns_ten_characters_of_the_approved_set():
    code = digipin.encode(28.6129, 77.2295)
    assert len(code) == 10
    assert set(code) <= set("23456789CFJKLMPT")
    assert code == code.upper()


def test_alphabet_is_the_approved_character_set():
    assert {c for row in digipin.DIGIPIN_GRID for c in row} == set("23456789CFJKLMPT")


# --------------------------------------------------------------------------
# canonical() / format_display()
# --------------------------------------------------------------------------


@pytest.mark.parametrize(
    "given",
    [
        "39J49LL8T4",  # canonical
        "39J 49LL 8T4",  # display, 3-4-3 with spaces
        "39J-49L-L8T4",  # legacy, 3-3-4 with hyphens
        "39J 49L L8T4",  # 3-3-4 with spaces, as printed in the technical document
        "39j49ll8t4",
        "39j 49ll 8t4",
        "39j-49l-l8t4",
        "39j 49l l8t4",
        " 39J 49L L8T4 ",
        "  39J49LL8T4\n",  # surrounding whitespace is trimmed, as upstream does
    ],
)
def test_every_accepted_form_normalises_to_the_canonical_form(given):
    assert digipin.canonical(given) == "39J49LL8T4"
    assert digipin.validate(given) is True
    assert digipin.decode(given) == digipin.decode("39J49LL8T4")
    assert digipin.format_display(given) == "39J 49LL 8T4"


def test_format_display_shape():
    shown = digipin.format_display(digipin.encode(13.11179621, 80.20264269))
    assert shown == "4T3 96F4 2L7"
    assert [len(part) for part in shown.split(" ")] == [3, 4, 3]


REJECTED = [
    "39J-49LL-8T4",  # hyphens in the 3-4-3 positions
    "39J 49L-L8T4",  # mixed separators
    "39J  49L L8T4",  # double space in the 3-3-4 positions
    "39J 49L  L8T4",
    "39J\t49L\tL8T4",
    "39J 49LL8T4",  # one space only
    "39J49L L8T4",
    "39J49LL 8T4",
    "39J4 9LL 8T4",  # spaces in a 4-3-3 grouping
    "39J4 9LL8 T4",  # 4-4-2
    "39 J49 LL8T4",  # 2-3-5
    "39J 49L L8T 4",  # three spaces
    "39J 49 LL 8T4",
    "39J-49L L8T4",
    "39J  49LL 8T4",  # double space
    "39J 49LL  8T4",
    "39J\t49LL\t8T4",  # tab is not a space
    "39J_49LL_8T4",
    "39J.49LL.8T4",
    "39J/49L/L8T4",
    "39J--49L-L8T4",
    "-39J49LL8T4",
    "39J49LL8T4-",
    "3 9J49LL8T4",
    "39J4-9LL8T4",
    "3-9-J-4-9-L-L-8-T-4",
    "39J 49LL 8T",  # nine characters
    "39J49LL8T",
    "39J49LL8T44",  # eleven characters
    "39J49LL8T4\n39J49LL8T4",
    "39J49LL8TA",  # A is not in the character set
    "39J49LL8T0",
    "39J49LL8T1",
    "39J49LL8TO",
    "",
    "   ",
]


@pytest.mark.parametrize("bad", REJECTED)
def test_everything_else_is_rejected(bad):
    assert digipin.validate(bad) is False
    for function in (digipin.decode, digipin.canonical, digipin.format_display):
        with pytest.raises(ValueError, match="DIGIPIN"):
            function(bad)


@pytest.mark.parametrize("bad", [None, 3949884, 39.4, b"39J49LL8T4", ["39J49LL8T4"]])
def test_non_string_is_rejected(bad):
    assert digipin.validate(bad) is False
    for function in (digipin.decode, digipin.canonical, digipin.format_display):
        with pytest.raises(ValueError, match="string"):
            function(bad)


def test_error_names_the_offending_character():
    with pytest.raises(ValueError, match=r"'A'"):
        digipin.decode("39J49LL8TA")


def test_error_states_the_length():
    with pytest.raises(ValueError, match=r"got 9"):
        digipin.decode("39J49LL8T")


def test_error_for_misplaced_separator_lists_the_accepted_forms():
    # "39J 49L L8T4" was the input here until spaced 3-3-4 became an accepted
    # input form. A space mixed with a hyphen is still misplaced.
    with pytest.raises(ValueError, match=r"XXX XXXX XXX"):
        digipin.decode("39J 49L-L8T4")
    with pytest.raises(ValueError, match=r"XXX XXX XXXX"):
        digipin.decode("39J4 9LL 8T4")


# --------------------------------------------------------------------------
# Round trip over a deterministic grid
# --------------------------------------------------------------------------

GRID_N = 50  # 50 x 50 = 2,500 points
CELL_DEG = (MAX_LAT - MIN_LAT) / 4**10  # side of a level-10 cell, in degrees
EDGE_POINTS = [
    (MIN_LAT, MIN_LON),
    (MIN_LAT, MAX_LON),
    (MAX_LAT, MIN_LON),
    (MAX_LAT, MAX_LON),
    (MIN_LAT, 80.0),
    (MAX_LAT, 80.0),
    (20.0, MIN_LON),
    (20.0, MAX_LON),
    # On level-1 grid lines (every 9 degrees from the south-west corner).
    (11.5, 72.5),
    (20.5, 81.5),
    (29.5, 90.5),
]


def _grid():
    for i in range(GRID_N):
        for j in range(GRID_N):
            yield (
                MIN_LAT + (MAX_LAT - MIN_LAT) * (i + 0.37) / GRID_N,
                MIN_LON + (MAX_LON - MIN_LON) * (j + 0.61) / GRID_N,
            )


def test_grid_has_at_least_2000_points_inside_the_bounding_box():
    points = list(_grid())
    assert len(points) == len(set(points)) >= 2000
    assert all(MIN_LAT < lat < MAX_LAT and MIN_LON < lng < MAX_LON for lat, lng in points)


def test_round_trip_over_the_grid():
    checked = 0
    for lat, lng in list(_grid()) + EDGE_POINTS:
        code = digipin.encode(lat, lng)
        assert len(code) == 10 and set(code) <= set("23456789CFJKLMPT")

        centre_lat, centre_lng = digipin.decode(code)
        # The decoded point is the centre of the cell that contains the input.
        assert abs(centre_lat - lat) <= CELL_DEG / 2 + 1e-12
        assert abs(centre_lng - lng) <= CELL_DEG / 2 + 1e-12
        # The centre encodes back to the same cell.
        assert digipin.encode(centre_lat, centre_lng) == code

        # Display and legacy renderings name the same cell.
        display = digipin.format_display(code)
        legacy = f"{code[:3]}-{code[3:6]}-{code[6:]}"
        assert digipin.canonical(display) == code
        assert digipin.canonical(legacy) == code
        assert digipin.decode(display) == (centre_lat, centre_lng)
        assert digipin.decode(legacy) == (centre_lat, centre_lng)
        assert digipin.decode(code.lower()) == (centre_lat, centre_lng)
        checked += 1
    assert checked == GRID_N * GRID_N + len(EDGE_POINTS)


def test_corner_codes():
    """Upstream assigns the top and right edges to the adjoining inner cell."""
    assert digipin.encode(MIN_LAT, MIN_LON) == "L" * 10
    assert digipin.encode(MAX_LAT, MAX_LON) == "8" * 10
    assert digipin.encode(MIN_LAT, MAX_LON) == "T" * 10
    assert digipin.encode(MAX_LAT, MIN_LON) == "F" * 10


def test_a_point_on_a_grid_line_goes_to_the_northward_eastward_cell():
    # (11.5, 72.5) is the south-west corner of level-1 cell "4".
    assert digipin.encode(11.5, 72.5) == "4" + "L" * 9


def test_the_spaced_3_3_4_example_of_the_technical_document_is_accepted_on_input_only():
    """Section 6 prints Dak Bhawan as ``39J 49L L8T4``. It decodes; it is never emitted."""
    printed = "39J 49L L8T4"
    assert digipin.validate(printed) is True
    assert digipin.canonical(printed) == "39J49LL8T4"
    assert digipin.decode(printed) == digipin.decode("39J49LL8T4")
    assert digipin.format_display(printed) == "39J 49LL 8T4" != printed
    assert digipin.encode(28.622788, 77.213033) == "39J49LL8T4"
