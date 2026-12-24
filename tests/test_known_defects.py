"""Known defects, pinned to their measured baselines.

Every test marked ``xfail(strict=True)`` here asserts the CORRECT behaviour and
fails today. The suite therefore stays green while the defect exists, and goes
red the moment a defect is fixed without its marker being removed
(``strict=True`` turns an unexpected pass into a failure). Fixing a defect
means: make the test pass, delete its marker, and the test becomes an ordinary
regression test.

Why not leave these red? The plan asked for "CI red on exactly the known
failures". That was deliberately refined: a default branch that is permanently
red trains everyone to ignore it, and a new, unrelated failure hides among the
expected ones. Strict xfail keeps the same information (each defect is listed
by ``pytest -rxX`` with its identifier and baseline) while keeping red
meaningful.

Conventions:

* One assertion per xfail test, so a partial fix cannot hide behind a second
  assertion that still fails.
* ``raises=AssertionError`` (or the one exception the defect raises today), so a
  typo or an import error in a test is reported as a real failure and not
  swallowed as an expected one.
* Preconditions and behaviours that already hold are plain tests at the bottom
  of the file. They are not xfail.
* Every address below was written for this file. None is a real address.

Defect identifiers (C1, C4, M1, M5, M6) are those of the December 2026
adversarial review. Each reason string also carries the baseline measured on
``main`` at ``2eca753``.

Run with: ``PYTHONPATH=. python3 -m pytest tests/test_known_defects.py -q -rxX``
"""
from __future__ import annotations

import dataclasses
import inspect
import re
import socket

import pytest

from bharataddress import _geocode_cache, digipin, geocoder, is_deliverable, parse, pincode, validate
from bharataddress import parser as parser_module

# --------------------------------------------------------------------------
# C1. A pincode that contradicts the stated city and state
# --------------------------------------------------------------------------

# (address, state named in the text, state of the pincode in the directory)
CONTRADICTIONS = [
    ("12 MG Road, Indiranagar, Bangalore, Karnataka 110001", "Karnataka", "Delhi"),
    ("Flat 4, Anna Salai, Chennai, Tamil Nadu 400001", "Tamil Nadu", "Maharashtra"),
]


@pytest.mark.xfail(
    strict=True,
    raises=AssertionError,
    reason="C1: pincode contradicting the stated city/state raises no issue. "
    "Baseline: validate().issues == [] and confidence 0.9 on both inputs.",
)
@pytest.mark.parametrize("address,stated,from_pincode", CONTRADICTIONS)
def test_contradicting_pincode_raises_an_issue(address, stated, from_pincode):
    issues = validate(parse(address))["issues"]
    assert issues, f"text says {stated}, pincode says {from_pincode}, and no issue was raised"


@pytest.mark.xfail(
    strict=True,
    raises=AssertionError,
    reason="C1: the pincode's state silently replaces the stated one at full confidence. "
    "Baseline: validate().fields['state'] == 1.0 on both inputs.",
)
@pytest.mark.parametrize("address,stated,from_pincode", CONTRADICTIONS)
def test_contradicting_pincode_is_not_applied_at_full_confidence(address, stated, from_pincode):
    state_confidence = validate(parse(address))["fields"].get("state", 0.0)
    assert state_confidence < 1.0, (
        f"text says {stated}, result says {from_pincode} with state confidence {state_confidence}"
    )


# --------------------------------------------------------------------------
# C4. Pincodes not written as six contiguous digits after a word boundary
# --------------------------------------------------------------------------


@pytest.mark.xfail(
    strict=True,
    raises=AssertionError,
    reason="C4: spaced, hyphenated and glued pincodes are not extracted. "
    "Baseline: pincode is None for all three forms.",
)
@pytest.mark.parametrize(
    "address,expected",
    [
        ("Sector 31, Gurgaon 122 001", "122001"),
        ("Sector 31, Gurgaon 122-001", "122001"),
        ("MG Road, bangalore560001", "560001"),
    ],
    ids=["spaced", "hyphenated", "glued"],
)
def test_pincode_written_in_other_forms_is_extracted(address, expected):
    assert parse(address).pincode == expected


# --------------------------------------------------------------------------
# M6. is_deliverable ignores the directory
# --------------------------------------------------------------------------

# Six-digit numbers that are not directory keys (checked by a plain test below).
NOT_IN_DIRECTORY = [
    ("12 Main Road, Somewhere, Pune 499999", "499999"),
    ("Plot 5, Rs 250000 deposit, Wakad, Pune", "250000"),
]


@pytest.mark.xfail(
    strict=True,
    raises=AssertionError,
    reason="M6: is_deliverable is True for a pincode that is not in the directory. "
    "Baseline: True on both inputs once a state is present, alongside the issue "
    "'not in India Post directory'.",
)
@pytest.mark.parametrize("address,number", NOT_IN_DIRECTORY)
def test_is_deliverable_false_when_pincode_not_in_directory(address, number):
    # The state is set by hand. On the 0.4.x line parse() takes the state only
    # from the directory record, so for these inputs it is None and
    # is_deliverable is False for that unrelated reason (see the plain test
    # test_holds_no_state_without_a_directory_record below). On `main`, parse()
    # also recovers the state from the city name, which exposes the defect
    # directly. Supplying the state makes the test measure the same thing on
    # both lines: is_deliverable never consults the directory.
    parsed = dataclasses.replace(parse(address), state="Maharashtra")
    assert parsed.pincode == number and parsed.city
    assert is_deliverable(parsed) is False


# --------------------------------------------------------------------------
# Ordinals rewritten as road and street
# --------------------------------------------------------------------------

ORDINAL_ADDRESSES = [
    "12, 3RD CROSS, 1ST MAIN, Indiranagar, Bangalore 560038",
    "12, 3rd cross, 1st main, Indiranagar, Bangalore 560038",
]
# A digit glued to "road" or "street" is the corruption: "3RD" -> "3road".
CORRUPTED_ORDINAL = re.compile(r"\d(?:road|street)\b", re.IGNORECASE)
OUTPUT_FIELDS = ("building_number", "building_name", "landmark", "locality", "sub_locality", "city")


@pytest.mark.xfail(
    strict=True,
    raises=AssertionError,
    reason="Ordinals: 'rd' and 'st' after a digit are expanded as abbreviations. "
    "Baseline: cleaned text reads '3road CROSS, 1street MAIN' (and the same in lower case).",
)
@pytest.mark.parametrize("address", ORDINAL_ADDRESSES, ids=["upper", "lower"])
def test_ordinals_survive_in_cleaned_text(address):
    cleaned = parse(address).cleaned
    assert not CORRUPTED_ORDINAL.search(cleaned), cleaned


@pytest.mark.xfail(
    strict=True,
    raises=AssertionError,
    reason="Ordinals: the corruption reaches output fields. "
    "Baseline: sub_locality '3road CROSS', locality '1street MAIN' (and the same in lower case).",
)
@pytest.mark.parametrize("address", ORDINAL_ADDRESSES, ids=["upper", "lower"])
def test_ordinals_survive_in_output_fields(address):
    result = parse(address)
    fields = " | ".join(str(getattr(result, name) or "") for name in OUTPUT_FIELDS)
    assert not CORRUPTED_ORDINAL.search(fields), fields


# --------------------------------------------------------------------------
# C4. No pincode: a stated state name lands in `city`
# --------------------------------------------------------------------------

STATE_WITHOUT_PINCODE = [
    ("14 Park Street, Kolkata, West Bengal", "West Bengal"),
    ("Near Bus Stand, Bilaspur, Himachal Pradesh", "Himachal Pradesh"),
    ("MG Road, Bangalore, Karnataka", "Karnataka"),
]


@pytest.mark.xfail(
    strict=True,
    raises=AssertionError,
    reason="C4: without a pincode a stated state name is not returned as state. "
    "Baseline: state is None on all three inputs.",
)
@pytest.mark.parametrize("address,state", STATE_WITHOUT_PINCODE)
def test_state_name_without_pincode_is_returned_as_state(address, state):
    assert parse(address).state == state


@pytest.mark.xfail(
    strict=True,
    raises=AssertionError,
    reason="C4: without a pincode a stated state name lands in city. "
    "Baseline: city equals the state name on all three inputs.",
)
@pytest.mark.parametrize("address,state", STATE_WITHOUT_PINCODE)
def test_state_name_without_pincode_does_not_land_in_city(address, state):
    assert parse(address).city != state


# --------------------------------------------------------------------------
# M1. parse(geocode=True) opens a connection; the documentation says it cannot
# --------------------------------------------------------------------------


@pytest.fixture
def connection_attempts(monkeypatch: pytest.MonkeyPatch, tmp_path):
    """Record every attempt to reach the network, and block it.

    The geocoder swallows every exception from its HTTP call, so a patch that
    only raises would go unnoticed. Attempts are counted instead. The geocode
    cache is redirected to ``tmp_path`` because a blocked lookup writes a
    negative cache row, which must not land in the developer's real cache.
    """
    attempts: list[str] = []

    def blocked(kind: str):
        def _blocked(*args, **kwargs):
            attempts.append(kind)
            raise OSError("network access is blocked in this test")

        return _blocked

    monkeypatch.setattr(_geocode_cache, "default_path", lambda: tmp_path / "geocode.sqlite")
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path))
    monkeypatch.setattr(socket, "socket", blocked("socket"))
    monkeypatch.setattr(socket, "create_connection", blocked("create_connection"))
    monkeypatch.setattr(socket, "getaddrinfo", blocked("getaddrinfo"))
    return attempts


# No pincode, so there is no centroid and the online fallback is taken.
NO_CENTROID_ADDRESS = "14 Lake View Road, Some Unknown Place"


@pytest.mark.xfail(
    strict=True,
    raises=AssertionError,
    reason="M1: the parser module says 'No network' but parse(geocode=True) tries to connect. "
    "Baseline: 1 connection attempt (to the Nominatim host) for an address with no centroid. "
    "Fix either the behaviour or the documented guarantee.",
)
def test_parse_geocode_true_matches_the_no_network_claim(connection_attempts):
    claims_no_network = "No network" in (parser_module.__doc__ or "")
    parse(NO_CENTROID_ADDRESS, geocode=True)
    assert not (claims_no_network and connection_attempts), (
        f"parser module docstring says 'No network'; attempts made: {connection_attempts}"
    )


@pytest.mark.xfail(
    strict=True,
    raises=AssertionError,
    reason="M1: geocoder module docstring says 'No network calls. No external services.' "
    "while the module contains an online lookup. Baseline: both are true.",
)
def test_geocoder_docstring_matches_its_online_lookup():
    claims_no_network = "No network calls" in (geocoder.__doc__ or "")
    has_online_lookup = hasattr(geocoder, "_nominatim_lookup")
    assert not (claims_no_network and has_online_lookup)


@pytest.mark.xfail(
    strict=True,
    raises=AssertionError,
    reason="M1: parse() takes a geocode flag that can send address text to a third party, "
    "and its docstring does not mention the flag. Baseline: flag present, 'geocode' absent "
    "from parse.__doc__. Fix by documenting the flag or by removing it from parse().",
)
def test_parse_geocode_flag_is_documented_or_absent():
    has_flag = "geocode" in inspect.signature(parse).parameters
    documented = "geocode" in (parse.__doc__ or "")
    assert documented or not has_flag


# --------------------------------------------------------------------------
# M5. DIGIPIN format (official specification v2.0.0, May 2026)
# --------------------------------------------------------------------------
# v2.0.0: a DIGIPIN is ten continuous characters. Hyphens are not permitted.
# For display only, spaces may be used in a 3-4-3 grouping.

# Official published vectors: (latitude, longitude, continuous code).
DIGIPIN_VECTORS = [
    (13.11179621, 80.20264269, "4T396F42L7"),
    (28.622788, 77.213033, "39J49LL8T4"),  # Dak Bhawan
]
DAK_BHAWAN_3_4_3 = "39J 49LL 8T4"


@pytest.mark.xfail(
    strict=True,
    raises=AssertionError,
    reason="M5: encode() emits the hyphenated 3-3-4 form, not ten continuous characters. "
    "Baseline: '4T3-96F-42L7' and '39J-49L-L8T4'.",
)
@pytest.mark.parametrize("lat,lng,expected", DIGIPIN_VECTORS)
def test_digipin_encode_emits_ten_continuous_characters(lat, lng, expected):
    assert digipin.encode(lat, lng) == expected


@pytest.mark.xfail(
    strict=True,
    raises=AssertionError,
    reason="M5: validate() rejects the 3-4-3 spaced display form. "
    "Baseline: validate('39J 49LL 8T4') is False.",
)
def test_digipin_validate_accepts_3_4_3_spaced_form():
    assert digipin.validate(DAK_BHAWAN_3_4_3) is True


@pytest.mark.xfail(
    strict=True,
    raises=ValueError,
    reason="M5: decode() rejects the 3-4-3 spaced display form. "
    "Baseline: ValueError 'DIGIPIN must be 10 characters (got 12)'.",
)
def test_digipin_decode_accepts_3_4_3_spaced_form():
    assert digipin.decode(DAK_BHAWAN_3_4_3) == digipin.decode("39J49LL8T4")


# ==========================================================================
# Plain tests: preconditions of the tests above, and behaviour that holds
# today. These pass. They are here so that the xfail tests above cannot be
# "fixed" by a change in the data they rest on without anyone noticing.
# ==========================================================================


@pytest.mark.parametrize("address,stated,from_pincode", CONTRADICTIONS)
def test_precondition_contradiction_inputs_really_contradict(address, stated, from_pincode):
    number = re.search(r"\d{6}", address).group()
    assert pincode.lookup(number)["state"] == from_pincode
    assert stated in address and stated != from_pincode


@pytest.mark.parametrize("address,number", NOT_IN_DIRECTORY)
def test_precondition_numbers_are_not_directory_keys(address, number):
    assert number in address
    assert pincode.lookup(number) is None


def test_holds_no_state_without_a_directory_record():
    """0.4.x line: parse() fills state only from the directory record.

    This is why the M6 test above supplies a state by hand. If state recovery
    from the city name arrives on this line (it exists on `main`), this test
    fails and should be deleted; the M6 test needs no change.
    """
    for address, _ in NOT_IN_DIRECTORY:
        assert parse(address).state is None


def test_precondition_contiguous_pincode_is_extracted():
    assert parse("Sector 31, Gurgaon 122001").pincode == "122001"
    assert parse("MG Road, Bangalore 560001").pincode == "560001"


def test_holds_default_parse_makes_no_connection_attempt(connection_attempts):
    parse(NO_CENTROID_ADDRESS)
    parse("Flat 302, Raheja Atlantis, Sector 31, Gurgaon 122001")
    assert connection_attempts == []


def test_holds_geocode_true_with_a_centroid_makes_no_connection_attempt(connection_attempts):
    result = parse("MG Road, Bangalore 560001", geocode=True)
    assert result.latitude is not None
    assert connection_attempts == []


@pytest.mark.parametrize("lat,lng,expected", DIGIPIN_VECTORS)
def test_holds_digipin_arithmetic_matches_official_vectors(lat, lng, expected):
    """The grid arithmetic is right; only the output format is not."""
    assert digipin.encode(lat, lng).replace("-", "") == expected


def test_holds_digipin_decode_matches_official_vector():
    lat, lng = digipin.decode("4P3JK852C9")
    assert abs(lat - 12.971601) < 1e-5
    assert abs(lng - 77.594584) < 1e-5
