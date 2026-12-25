"""Per-field confidence + consistency checks for a ``ParsedAddress``.

The parser is deterministic but the *input* may be wrong. ``validator`` answers
two different questions:

- ``validate(parsed)`` — for each populated field, give a 0.0–1.0 confidence
  plus a list of consistency issues: the issues ``parse()`` raised
  (``parsed.issues``), and a comparison of the state and city written in the
  address (``parsed.stated_state``, ``parsed.stated_city``) with the directory
  record of the pincode.
- ``is_deliverable(parsed)`` — quick boolean: the pincode is a key in the
  embedded directory and a city and a state are present. It is a completeness
  check on the parsed result, not a statement about real-world delivery.

No network. The pincode lookup is the embedded India Post directory.
"""
from __future__ import annotations

from typing import Any

from . import pincode as _pincode
from . import states as _states
from .parser import MISMATCH_CODES, ParsedAddress, find_contradictions


def is_deliverable(parsed: ParsedAddress) -> bool:
    """True when the result has a directory pincode, a city and a state.

    Exact definition: pincode is a key in the embedded directory AND city is
    non-empty AND state is non-empty (the three fields of ``parsed``).

    It does not mean that India Post, a courier or anyone else can deliver
    to the address. The directory is an offline snapshot: it cannot know
    whether a pincode is still in use, whether the building exists, or
    whether the pincode belongs with the rest of the address. For that last
    point read ``parsed.issues`` (or ``validate(parsed)["issues"]``): a result
    can be ``is_deliverable`` and still carry a ``pincode_state_mismatch``.

    Changed in 0.6.0: a pincode that is not in the directory used to count.
    The new result is True only where the old one was.
    """
    if not (parsed.pincode and parsed.city and parsed.state):
        return False
    return _pincode.is_valid(parsed.pincode)


def _describe(issue: dict[str, Any]) -> str | None:
    """One sentence for a structured issue raised by ``parse()``."""
    code = issue.get("code")
    if code == "multiple_pincodes":
        return (
            f"multiple pincodes: used {issue['used']}, also found {', '.join(issue['others'])}"
        )
    if code == "pincode_not_in_directory":
        return (
            f"six-digit number {', '.join(issue['values'])} not in India Post directory; "
            "not returned as pincode"
        )
    if code == "pincode_state_mismatch":
        return (
            f"pincode_state_mismatch: the address says {issue['stated']!r}, "
            f"pincode {issue['pincode']} is in {issue['from_pincode']!r}"
        )
    if code == "pincode_city_mismatch":
        return (
            f"pincode_city_mismatch: the address says {issue['stated']!r} "
            f"({issue['stated_city_state']}), pincode {issue['pincode']} is "
            f"{issue['from_pincode']!r} in {issue['pincode_state']!r}"
        )
    return None


def _is_town_for(city: str, rec: Any) -> bool:
    """True when ``city`` is a town of the record's district in the directory,
    or a city the gazetteer places in the record's state."""
    key = " ".join(city.lower().split()).strip(" .,-")
    if key in _pincode.district_towns(rec.get("state"), rec.get("district")):
        return True
    known = _states.city_state(city)
    return bool(known) and _states.same_state(known, rec.get("state"))


def _norm(s: str | None) -> str:
    return (s or "").strip().lower()


def validate(parsed: ParsedAddress) -> dict[str, Any]:
    """Return per-field confidence + a list of consistency issues.

    Shape::

        {
          "fields": {"pincode": 1.0, "city": 0.9, ...},
          "issues": ["state mismatch: parsed='Karnataka' expected='Tamil Nadu'"],
          "issue_details": [{"code": "multiple_pincodes", "used": ..., "others": [...]}],
          "is_deliverable": True,
          "overall": 0.87,
        }

    ``issues`` is a list of sentences for people. ``issue_details`` is the
    machine-readable list raised by ``parse()`` (``parsed.issues``): each entry
    is a dict with a stable ``code``. Every entry of ``issue_details`` also has
    a sentence in ``issues``.
    """
    fields: dict[str, float] = {}
    issues: list[str] = []

    rec = _pincode.lookup(parsed.pincode) if parsed.pincode else None

    if parsed.pincode:
        fields["pincode"] = 1.0 if rec else 0.3
        if not rec:
            issues.append(f"pincode {parsed.pincode} not in India Post directory")

    if parsed.state:
        if rec and rec.get("state"):
            # An old label or another spelling of the record's state
            # ("Pondicherry" for "Puducherry", "Jammu & Kashmir") is the same
            # state, and so is the other state of a successor pair, exactly
            # as for the contradiction issues.
            ok = _norm(parsed.state) == _norm(rec["state"]) or _states.same_state(
                parsed.state, rec["state"]
            )
            fields["state"] = 1.0 if ok else 0.4
            if not ok:
                issues.append(
                    f"state mismatch: parsed={parsed.state!r} expected={rec['state']!r}"
                )
        else:
            fields["state"] = 0.5

    if parsed.district:
        if rec and rec.get("district"):
            ok = _norm(parsed.district) == _norm(rec["district"])
            fields["district"] = 1.0 if ok else 0.4
            if not ok:
                issues.append(
                    f"district mismatch: parsed={parsed.district!r} expected={rec['district']!r}"
                )
        else:
            fields["district"] = 0.5

    if parsed.city:
        if rec and rec.get("city"):
            pc, rc = _norm(parsed.city), _norm(rec["city"])
            aliases = rec.get("city_aliases")
            alias_keys = {_norm(a) for a in aliases if isinstance(a, str)} if isinstance(aliases, list) else set()
            if pc == rc or (pc and pc in alias_keys):
                # The record's city, or another name of it ("Gurgaon" for
                # "Gurugram"): the same place.
                fields["city"] = 1.0
            elif pc in rc or rc in pc:
                fields["city"] = 0.8
            elif rec.get("city_source") == "district" and _is_town_for(parsed.city, rec):
                # The record names no town (its city is the district); the
                # city is a town of that district or a city of its state.
                fields["city"] = 0.8
            else:
                fields["city"] = 0.4
                issues.append(
                    f"city mismatch: parsed={parsed.city!r} expected={rec['city']!r}"
                )
        else:
            fields["city"] = 0.5

    details = [dict(issue) for issue in getattr(parsed, "issues", None) or []]
    # The stated state and city are compared with the directory here as well,
    # so a result that was built or edited by hand is checked too.
    present = {issue.get("code") for issue in details}
    for issue in find_contradictions(
        parsed.pincode, getattr(parsed, "stated_state", None), getattr(parsed, "stated_city", None)
    ):
        if issue["code"] not in present:
            details.append(issue)
    mismatches = {issue["code"] for issue in details} & MISMATCH_CODES
    if mismatches:
        # The pincode and the text disagree about the state: neither the state
        # nor (for a city mismatch) the city can be held at full confidence.
        if "state" in fields:
            fields["state"] = min(fields["state"], 0.4)
        if "pincode_city_mismatch" in mismatches and "city" in fields:
            fields["city"] = min(fields["city"], 0.4)
        if "pincode" in fields:
            fields["pincode"] = min(fields["pincode"], 0.5)
    for issue in details:
        text = _describe(issue)
        if text:
            issues.append(text)

    for soft in ("locality", "sub_locality", "building_name", "building_number", "landmark"):
        v = getattr(parsed, soft)
        if v:
            fields[soft] = 0.7

    overall = round(sum(fields.values()) / len(fields), 3) if fields else 0.0
    return {
        "fields": fields,
        "issues": issues,
        "issue_details": details,
        "is_deliverable": is_deliverable(parsed),
        "overall": overall,
    }
