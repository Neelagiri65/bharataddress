import pytest

from bharataddress import is_deliverable, parse, validate
from bharataddress.parser import ParsedAddress


def test_deliverable_when_pincode_city_state_present():
    p = parse("Flat 302, Sector 31, Gurgaon 122001")
    assert is_deliverable(p) is True


def test_not_deliverable_when_pincode_missing():
    p = ParsedAddress(raw="x", cleaned="x", city="Mumbai", state="Maharashtra")
    assert is_deliverable(p) is False


def test_validate_returns_field_confidences():
    p = parse("Flat 302, Sector 31, Gurgaon 122001")
    r = validate(p)
    assert "fields" in r
    assert r["fields"]["pincode"] == 1.0
    assert r["is_deliverable"] is True
    assert r["overall"] > 0.5
    assert r["issues"] == []


def test_validate_flags_state_mismatch():
    p = parse("Flat 302, Sector 31, Gurgaon 122001")
    p.state = "Karnataka"
    r = validate(p)
    assert any("state mismatch" in i for i in r["issues"])
    assert r["fields"]["state"] < 1.0


def test_validate_unknown_pincode():
    p = ParsedAddress(raw="x", cleaned="x", pincode="000000")
    r = validate(p)
    assert any("not in India Post" in i for i in r["issues"])
    assert r["fields"]["pincode"] < 1.0


# --- is_deliverable: the definition since 0.6.0 ------------------------------
# True exactly when: pincode is a key in the embedded directory AND city is
# non-empty AND state is non-empty.


def test_not_deliverable_when_pincode_is_not_a_directory_key():
    p = ParsedAddress(raw="x", cleaned="x", pincode="499999", city="Pune", state="Maharashtra")
    assert is_deliverable(p) is False
    assert validate(p)["is_deliverable"] is False


def test_not_deliverable_when_pincode_is_malformed():
    for bad in ("", "12345", "1220011", "abcdef", "122 001"):
        p = ParsedAddress(raw="x", cleaned="x", pincode=bad, city="Gurgaon", state="Haryana")
        assert is_deliverable(p) is False, bad


def test_not_deliverable_when_city_or_state_missing():
    assert is_deliverable(ParsedAddress(raw="x", cleaned="x", pincode="122001", state="Haryana")) is False
    assert is_deliverable(ParsedAddress(raw="x", cleaned="x", pincode="122001", city="Gurgaon")) is False


def test_deliverable_with_directory_pincode_city_and_state():
    p = ParsedAddress(raw="x", cleaned="x", pincode="122001", city="Gurgaon", state="Haryana")
    assert is_deliverable(p) is True


def test_deliverable_is_a_strict_subset_of_the_old_minimum_fields_check():
    """Wherever the new definition says True, the pre-0.6.0 one did too."""
    for pin in ("122001", "499999", None):
        for city in ("Gurgaon", None):
            for state in ("Haryana", None):
                p = ParsedAddress(raw="x", cleaned="x", pincode=pin, city=city, state=state)
                if is_deliverable(p):
                    assert pin and city and state


def test_docstring_states_the_definition_and_makes_no_delivery_claim():
    doc = " ".join(is_deliverable.__doc__.split())
    assert "pincode is a key in the embedded directory AND" in doc
    assert "does not mean" in doc


# --- state labels of the directory before 0.6.0 ------------------------------


@pytest.mark.parametrize(
    "pin,label",
    [
        ("605001", "Pondicherry"), ("605001", "Puducherry"),
        ("180001", "Jammu & Kashmir"), ("180001", "Jammu and Kashmir"),
        ("682555", "Lakshdweep"), ("751001", "Orissa"),
        ("500001", "Andhra Pradesh"),  # successor pair, as for the contradiction issues
    ],
)
def test_an_old_label_of_the_records_state_is_not_a_state_mismatch(pin, label):
    from bharataddress import ParsedAddress, validate

    report = validate(ParsedAddress(raw="x", cleaned="x", pincode=pin, state=label))
    assert report["issues"] == []
    assert report["fields"]["state"] == 1.0


def test_another_state_is_still_a_state_mismatch():
    from bharataddress import ParsedAddress, validate

    report = validate(ParsedAddress(raw="x", cleaned="x", pincode="605001", state="Kerala"))
    assert report["issues"] == ["state mismatch: parsed='Kerala' expected='Puducherry'"]
    assert report["fields"]["state"] == 0.4
