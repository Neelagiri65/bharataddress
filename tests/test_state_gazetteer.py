"""The state gazetteer, and reading a state from an address with no pincode.

Behaviour chosen, and tested below:

* A state is read when a whole comma-separated segment is a state name, or
  when the last words of the final segment are a state name ("Kolkata West
  Bengal"). Landmark segments ("Near ...") are skipped.
* A state name inside a longer name is not a state: "Goa Colony", "Punjab
  Road", "Kerala House", "Hotel Rajasthan", "Bank of Maharashtra".
* A two-letter code is read only at the very end of the address, written in
  upper case or with dots ("Indore, MP", "Lucknow U.P."). In lower case it is
  read only when the segment before it is a city the library knows to be in
  that state ("bangalore, ka").
* The state never goes into ``city``. Delhi, Chandigarh and Puducherry are both
  a city and a territory: named alone they fill both fields.
* With no state written, a well-known city gives the state ("MG Road,
  Bangalore"). A city name used in several states gives none ("Bilaspur").

Every address below was written for this file. None is a real address.
"""
from __future__ import annotations

import pytest

from bharataddress import parse, pincode, states
from bharataddress.preprocessor import preprocess

NOT_CITY_STATES = [name for name in states.CANONICAL_NAMES if name not in states.CITY_STATES]

# (text as written, canonical state)
ALTERNATES = [
    ("Orissa", "Odisha"),
    ("Pondicherry", "Puducherry"),
    ("Uttaranchal", "Uttarakhand"),
    ("Uttrakhand", "Uttarakhand"),
    ("Tamilnadu", "Tamil Nadu"),
    ("TAMIL NADU", "Tamil Nadu"),
    ("tamil nadu", "Tamil Nadu"),
    ("Chattisgarh", "Chhattisgarh"),
    ("Chhatisgarh", "Chhattisgarh"),
    ("Jammu & Kashmir", "Jammu and Kashmir"),
    ("Jammu Kashmir", "Jammu and Kashmir"),
    ("J&K", "Jammu and Kashmir"),
    ("J & K", "Jammu and Kashmir"),
    ("Andaman & Nicobar Islands", "Andaman and Nicobar Islands"),
    ("Andaman Nicobar", "Andaman and Nicobar Islands"),
    ("A&N Islands", "Andaman and Nicobar Islands"),
    ("Dadra & Nagar Haveli", "Dadra and Nagar Haveli and Daman and Diu"),
    ("Daman and Diu", "Dadra and Nagar Haveli and Daman and Diu"),
    ("Daman & Diu", "Dadra and Nagar Haveli and Daman and Diu"),
    ("Lakshdweep", "Lakshadweep"),
    ("Maharastra", "Maharashtra"),
    ("Gujrat", "Gujarat"),
    ("Telengana", "Telangana"),
    ("Karnatak", "Karnataka"),
    ("Himachal", "Himachal Pradesh"),
    ("Andhra", "Andhra Pradesh"),
    ("W Bengal", "West Bengal"),
    ("NCT of Delhi", "Delhi"),
]

# (code as written, canonical state)
CODES = [
    ("AP", "Andhra Pradesh"), ("AR", "Arunachal Pradesh"), ("AS", "Assam"), ("BR", "Bihar"),
    ("CG", "Chhattisgarh"), ("GA", "Goa"), ("GJ", "Gujarat"), ("HR", "Haryana"),
    ("HP", "Himachal Pradesh"), ("JH", "Jharkhand"), ("KA", "Karnataka"), ("KL", "Kerala"),
    ("MP", "Madhya Pradesh"), ("MH", "Maharashtra"), ("MN", "Manipur"), ("ML", "Meghalaya"),
    ("MZ", "Mizoram"), ("NL", "Nagaland"), ("OD", "Odisha"), ("OR", "Odisha"), ("PB", "Punjab"),
    ("RJ", "Rajasthan"), ("SK", "Sikkim"), ("TN", "Tamil Nadu"), ("TG", "Telangana"),
    ("TS", "Telangana"), ("TR", "Tripura"), ("UP", "Uttar Pradesh"), ("UK", "Uttarakhand"),
    ("WB", "West Bengal"), ("AN", "Andaman and Nicobar Islands"), ("CH", "Chandigarh"),
    ("DL", "Delhi"), ("JK", "Jammu and Kashmir"), ("LA", "Ladakh"), ("LD", "Lakshadweep"),
    ("PY", "Puducherry"),
]


# --- the table ---------------------------------------------------------------


def test_there_are_36_states_and_union_territories():
    assert len(states.CANONICAL_NAMES) == 36
    assert len(set(states.CANONICAL_NAMES)) == 36


@pytest.mark.parametrize("name", states.CANONICAL_NAMES)
def test_canonical_name_maps_to_itself_in_any_case(name):
    assert states.canonical(name) == name
    assert states.canonical(name.upper()) == name
    assert states.canonical(name.lower()) == name


@pytest.mark.parametrize("written,expected", ALTERNATES)
def test_alternate_names_map_to_the_canonical_name(written, expected):
    assert states.canonical(written) == expected


@pytest.mark.parametrize("code,expected", CODES)
def test_codes_map_to_the_canonical_name(code, expected):
    assert states.from_code(code) == expected
    assert states.from_code(code.lower()) == expected
    assert states.from_code(".".join(code) + ".") == expected


def test_a_code_is_not_a_name_and_a_name_is_not_a_code():
    assert states.canonical("KA") is None
    assert states.from_code("Karnataka") is None


def test_every_state_string_of_the_directory_is_a_canonical_name():
    # The directory rebuilt for 0.6.0 has no "Null" state and uses exactly the
    # 36 canonical names.
    strings = {record["state"] for _, record in pincode.iter_records()}
    assert sorted(s for s in strings if states.canonical(s) is None) == []
    assert strings == set(states.CANONICAL_NAMES)
    assert all(states.canonical(s) == s for s in strings)


@pytest.mark.parametrize(
    "text", ["Goa Colony", "Punjab Road", "Kerala House", "Hotel Rajasthan", "Null", "", "India"]
)
def test_canonical_is_whole_string_only(text):
    assert states.canonical(text) is None


def test_same_state():
    assert states.same_state("Pondicherry", "Puducherry")
    assert states.same_state("Chattisgarh", "Chhattisgarh")
    assert states.same_state("Andhra Pradesh", "Telangana")  # one state until 2014
    assert states.same_state("Ladakh", "Jammu & Kashmir")  # one state until 2019
    assert not states.same_state("Karnataka", "Delhi")
    assert not states.same_state("Karnataka", None)
    assert not states.same_state("Null", "Karnataka")


@pytest.mark.parametrize(
    "city,expected",
    [
        ("Bangalore", "Karnataka"), ("Bengaluru", "Karnataka"), ("bombay", "Maharashtra"),
        ("Mumbai", "Maharashtra"), ("Chennai", "Tamil Nadu"), ("Kolkata", "West Bengal"),
        ("Hyderabad", "Telangana"), ("New Delhi", "Delhi"), ("Pune", "Maharashtra"),
        ("Gurgaon", "Haryana"), ("Gurugram", "Haryana"), ("Jaipur", "Rajasthan"),
    ],
)
def test_city_state_knows_major_cities(city, expected):
    assert states.city_state(city) == expected


@pytest.mark.parametrize("city", ["Bilaspur", "Aurangabad", "Udaipur", "Hamirpur", "Sometown", "", None])
def test_city_state_is_none_for_shared_or_unknown_names(city):
    assert states.city_state(city) is None


@pytest.mark.parametrize("written", [w for w, _ in ALTERNATES] + list(states.CANONICAL_NAMES))
def test_every_surface_form_survives_preprocessing(written):
    cleaned, _ = preprocess(f"12 Lake Road, Sometown, {written}")
    assert states.canonical(cleaned.split(", ")[-1]) == states.canonical(written)


# --- no pincode: the state is returned, and never as the city ---------------


@pytest.mark.parametrize("name", NOT_CITY_STATES)
def test_state_name_is_returned_as_state_and_not_as_city(name):
    result = parse(f"12 Lake Road, Sometown, {name}")
    assert result.state == name
    assert result.city == "Sometown"


@pytest.mark.parametrize("name", NOT_CITY_STATES)
def test_state_name_after_the_city_without_a_comma(name):
    result = parse(f"12 Lake Road, Sometown {name}")
    assert result.state == name
    assert result.city == "Sometown"


@pytest.mark.parametrize("written,expected", ALTERNATES)
def test_alternate_name_is_returned_as_the_canonical_state(written, expected):
    result = parse(f"12 Lake Road, Sometown, {written}")
    assert result.state == expected
    if expected not in states.CITY_STATES:
        assert result.city == "Sometown"


@pytest.mark.parametrize("name", sorted(states.CITY_STATES))
def test_city_state_named_alone_fills_city_and_state(name):
    result = parse(f"House 4, Sector 17, {name}")
    assert result.state == name
    assert result.city == name


def test_city_state_after_its_own_city_is_the_state_only():
    result = parse("Flat 9, Lake Lane, New Delhi, Delhi")
    assert (result.city, result.state) == ("New Delhi", "Delhi")


def test_city_state_written_last_without_a_comma():
    result = parse("House 4, Sector 17 Chandigarh")
    assert (result.city, result.state) == ("Chandigarh", "Chandigarh")


@pytest.mark.parametrize(
    "address,city,state",
    [
        ("14 Park Street, Kolkata, West Bengal", "Kolkata", "West Bengal"),
        ("14 Park Street Kolkata West Bengal", "Kolkata", "West Bengal"),
        ("14 PARK STREET, KOLKATA, WEST BENGAL", "KOLKATA", "West Bengal"),
        ("Near Bus Stand, Bilaspur, Himachal Pradesh", "Bilaspur", "Himachal Pradesh"),
        ("MG Road, Bangalore, Karnataka, India", "Bangalore", "Karnataka"),
        ("MG Road, Bangalore, Karnataka India", "Bangalore", "Karnataka"),
        ("MG Road, Bangalore, Karnataka.", "Bangalore", "Karnataka"),
        ("Karnataka, Bangalore, MG Road", "MG Road", "Karnataka"),
        ("Station Road, Cuttack, Orissa", "Cuttack", "Odisha"),
        ("Mall Road, Dehradun, Uttaranchal", "Dehradun", "Uttarakhand"),
    ],
)
def test_no_pincode_examples(address, city, state):
    result = parse(address)
    assert result.state == state
    if city != "MG Road":
        assert result.city == city
    assert result.pincode is None


def test_state_named_in_the_middle_as_its_own_segment_is_read():
    # Chosen behaviour: a whole segment that is a state name is the state,
    # wherever it stands.
    assert parse("Karnataka, Bangalore, MG Road").state == "Karnataka"


# --- codes -------------------------------------------------------------------


@pytest.mark.parametrize(
    "address,state",
    [
        ("MG Road, Indore, MP", "Madhya Pradesh"),
        ("MG Road, Indore MP", "Madhya Pradesh"),
        ("Hazratganj, Lucknow, U.P.", "Uttar Pradesh"),
        ("Hazratganj, Lucknow U.P.", "Uttar Pradesh"),
        ("Anna Salai, Chennai, T.N.", "Tamil Nadu"),
        ("MG Road, Bangalore, KA, India", "Karnataka"),
        ("mg road, bangalore, ka", "Karnataka"),
        ("Park Street, Kolkata, WB", "West Bengal"),
    ],
)
def test_code_at_the_end_is_read(address, state):
    result = parse(address)
    assert result.state == state
    assert states.from_code(result.city or "") is None


@pytest.mark.parametrize(
    "address",
    [
        "Shop 3 or 4, Main Lane, Sometown",  # "or" is a word
        "Come up, Main Lane, Sometown",  # "up" is a word, and not at the end
        "AP Traders, Main Lane, Sometown",  # code at the start, not the end
        "Main Lane, Sometown, as",  # lower case, and Sometown is not known to be in Assam
        "Main Lane, Sometown, or",
        "Main Lane, Sometown, Block UP",  # a block label
        "Main Lane, Sometown, Tower TN",
        "MP",  # nothing before it
    ],
)
def test_code_elsewhere_or_in_lower_case_is_not_read(address):
    assert parse(address).state is None


# --- negatives: a state name inside another name ----------------------------


@pytest.mark.parametrize(
    "address",
    [
        "12 Goa Colony, Sometown",
        "Sometown, Goa Colony",
        "4 Punjab Road, Sometown",
        "Sometown, Punjab Road",
        "Kerala House, Lake Lane, Sometown",
        "Flat 2, Gujarat Bhavan, Lake Lane, Sometown",
        "Near Punjab National Bank, Lake Lane, Sometown",
        "Lake Lane, Sometown, Near Hotel Rajasthan",
        "Lake Lane, Sometown, Hotel Rajasthan",
        "Lake Lane, Sometown, Bank of Maharashtra",
        "C/O Bihari Lal, Lake Lane, Sometown",
        "Assam Tea Stores, Lake Lane, Sometown",
        "Lake Lane, Sometown, Opp Tamil Nadu Stores",
        "Lake Lane, Sometown, New Karnataka",
        "Sikkim Manipal Hostel, Lake Lane, Sometown",
    ],
)
def test_state_name_inside_another_name_is_not_the_state(address):
    assert parse(address).state is None


def test_building_named_after_a_state_does_not_hide_the_real_state():
    result = parse("Flat 2, Gujarat Bhavan, Lake Lane, Sometown, Maharashtra")
    assert result.state == "Maharashtra"


def test_two_states_written_as_segments_the_last_one_is_used():
    # Chosen behaviour, stated: the later one wins.
    assert parse("Lake Lane, Kerala, Sometown, Karnataka").state == "Karnataka"


# --- no state written: a well-known city gives it ---------------------------


@pytest.mark.parametrize(
    "address,state",
    [
        ("MG Road, Bangalore", "Karnataka"),
        ("MG Road, Bengaluru", "Karnataka"),
        ("14 Park Street, Kolkata", "West Bengal"),
        ("Anna Salai, Chennai", "Tamil Nadu"),
        ("12 Main Road, Somewhere, Pune 499999", "Maharashtra"),
    ],
)
def test_known_city_gives_the_state_when_none_is_written(address, state):
    assert parse(address).state == state


@pytest.mark.parametrize(
    "address", ["Station Road, Bilaspur", "Lake Lane, Udaipur", "Lake Lane, Sometown", "Lake Lane"]
)
def test_shared_or_unknown_city_gives_no_state(address):
    assert parse(address).state is None


def test_written_state_beats_the_state_of_the_city():
    # No pincode, city and state disagree: the written state is returned.
    result = parse("MG Road, Bangalore, Kerala")
    assert result.state == "Kerala"


# --- with a pincode: the state still comes from the pincode -----------------


@pytest.mark.parametrize(
    "address",
    [
        "Flat 4, Anna Salai, Chennai, Tamil Nadu 600001",
        "Flat 4, Anna Salai, Chennai 600001, Tamil Nadu",
        "Flat 4, Anna Salai, Chennai, TN 600001",
        "Flat 4, Anna Salai, Chennai, Tamil Nadu, India 600001",
    ],
)
def test_with_a_pincode_the_state_name_goes_nowhere_else(address):
    result = parse(address)
    assert result.state == "Tamil Nadu"
    assert result.city == "Chennai"
    for name in ("locality", "sub_locality", "building_name", "landmark"):
        value = (getattr(result, name) or "").lower()
        assert "tamil" not in value and value not in ("tn", "india"), (name, value)
