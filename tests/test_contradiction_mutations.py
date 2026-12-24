"""Mutation suite for the pincode contradiction flags.

Addresses are generated from the embedded directory itself: city, state and
pincode triples drawn with a fixed seed and written through eight templates
(state as the directory writes it, the official name, upper case, a two-letter
code, an old name where one exists, no comma, a spaced pincode, and one
template with no state at all).

Two measurements:

* **Detection.** Each address has its pincode swapped for one from a
  different state. A mismatch issue (``pincode_state_mismatch`` or
  ``pincode_city_mismatch``) must fire on at least 90% of them.
* **False flags.** The unmutated addresses are consistent by construction, so
  any mismatch issue on them is a false flag. At most 1% may raise one.

Print the measured rates, per template, with every miss class and every
false flag::

    PYTHONPATH=. python3 tests/test_contradiction_mutations.py

Nothing here is a real address: the street and house number are invented and
the place names come from the public directory.
"""
from __future__ import annotations

import collections
import random

from bharataddress import parse, pincode, states

SEED = 20261224
SAMPLE_SIZE = 400
MISMATCH_CODES = {"pincode_state_mismatch", "pincode_city_mismatch"}

# Old names and spellings, used by the "alternate" template where one exists.
ALTERNATE = {
    "Odisha": "Orissa",
    "Puducherry": "Pondicherry",
    "Uttarakhand": "Uttaranchal",
    "Tamil Nadu": "Tamilnadu",
    "Chhattisgarh": "Chattisgarh",
    "Jammu and Kashmir": "J&K",
    "Maharashtra": "Maharastra",
    "Gujarat": "Gujrat",
    "Karnataka": "Karnatak",
    "Telangana": "Telengana",
    "West Bengal": "W Bengal",
    "Himachal Pradesh": "Himachal",
}
CODE = {
    "Andhra Pradesh": "AP", "Arunachal Pradesh": "AR", "Assam": "AS", "Bihar": "BR",
    "Chhattisgarh": "CG", "Goa": "GA", "Gujarat": "GJ", "Haryana": "HR", "Himachal Pradesh": "HP",
    "Jharkhand": "JH", "Karnataka": "KA", "Kerala": "KL", "Madhya Pradesh": "MP",
    "Maharashtra": "MH", "Manipur": "MN", "Meghalaya": "ML", "Mizoram": "MZ", "Nagaland": "NL",
    "Odisha": "OD", "Punjab": "PB", "Rajasthan": "RJ", "Sikkim": "SK", "Tamil Nadu": "TN",
    "Telangana": "TS", "Tripura": "TR", "Uttar Pradesh": "UP", "Uttarakhand": "UK",
    "West Bengal": "WB", "Andaman and Nicobar Islands": "AN", "Chandigarh": "CH",
    "Dadra and Nagar Haveli and Daman and Diu": "DN", "Delhi": "DL", "Jammu and Kashmir": "JK",
    "Ladakh": "LA", "Lakshadweep": "LD", "Puducherry": "PY",
}


def _templates(number, city, directory_state, official, pin):
    """The eight written forms of one (city, state, pincode) triple."""
    spaced = pin[:3] + " " + pin[3:]
    return [
        ("directory-string", f"{number} Lake Road, {city}, {directory_state} {pin}"),
        ("state-after-pincode", f"{number} Lake Road, {city} {pin}, {directory_state}"),
        ("no-comma-hyphen", f"{number} Lake Road, {city} {directory_state} - {pin}"),
        ("upper-case-label-spaced", f"{number} LAKE ROAD, {city.upper()}, {official.upper()}, PIN {spaced}"),
        ("two-letter-code", f"{number} Lake Road, {city}, {CODE[official]} {pin}"),
        ("official-name-india", f"{number} Lake Road, {city}, {official} {pin}, India"),
        ("no-state-city-only", f"{number} Lake Road, {city} {pin}"),
        ("alternate-name", f"{number} Lake Road, {city}-{pin}, {ALTERNATE.get(official, directory_state)}"),
    ]


def build():
    """Deterministic list of cases: dicts with the original and mutated address."""
    usable = sorted(
        (pin, record)
        for pin, record in pincode.iter_records()
        if states.canonical(record["state"]) and record["city"].strip()
    )
    excluded = pincode.size() - len(usable)
    rng = random.Random(SEED)
    sample = rng.sample(usable, SAMPLE_SIZE)
    by_state = collections.defaultdict(list)
    for pin, record in usable:
        by_state[states.canonical(record["state"])].append(pin)
    state_names = sorted(by_state)
    cases = []
    for index, (pin, record) in enumerate(sample):
        official = states.canonical(record["state"])
        other_state = rng.choice([name for name in state_names if name != official])
        other_pin = rng.choice(by_state[other_state])
        name, original = _templates(index + 1, record["city"], record["state"], official, pin)[index % 8]
        _, mutated = _templates(index + 1, record["city"], record["state"], official, other_pin)[index % 8]
        cases.append(
            {
                "template": name,
                "city": record["city"],
                "state": official,
                "pincode": pin,
                "other_state": other_state,
                "other_pincode": other_pin,
                "original": original,
                "mutated": mutated,
            }
        )
    return cases, excluded


def _flags(address):
    return sorted({issue["code"] for issue in parse(address).issues} & MISMATCH_CODES)


def measure():
    cases, excluded = build()
    missed, false_flags, wrong_pin = [], [], []
    per_template = collections.defaultdict(lambda: [0, 0])
    for case in cases:
        per_template[case["template"]][1] += 1
        if parse(case["mutated"]).pincode != case["other_pincode"]:
            wrong_pin.append(case)
        if _flags(case["mutated"]):
            per_template[case["template"]][0] += 1
        else:
            missed.append(case)
        flags = _flags(case["original"])
        if flags:
            false_flags.append((case, flags))
    return {
        "cases": cases,
        "excluded": excluded,
        "missed": missed,
        "false_flags": false_flags,
        "wrong_pin": wrong_pin,
        "per_template": dict(per_template),
        "detection_rate": 1 - len(missed) / len(cases),
        "false_flag_rate": len(false_flags) / len(cases),
    }


def _miss_class(case):
    if states.same_state(case["state"], case["other_state"]):
        return "successor pair (Andhra Pradesh / Telangana, Jammu and Kashmir / Ladakh): not treated as a difference"
    if case["template"] == "no-state-city-only":
        if states.city_state(case["city"]) is None:
            return "no state written, and the city is not one the library knows the state of"
        return "no state written, city known, still missed"
    return "state written, still missed"


# --- tests -------------------------------------------------------------------


def test_suite_is_large_enough_and_deterministic():
    first, _ = build()
    second, _ = build()
    assert first == second
    assert len(first) >= 300
    assert len({case["template"] for case in first}) == 8
    assert all(not states.canonical(c["state"]) == states.canonical(c["other_state"]) for c in first)


def test_every_mutated_address_uses_a_pincode_of_another_state():
    cases, _ = build()
    for case in cases:
        assert states.canonical(pincode.lookup(case["pincode"])["state"]) == case["state"]
        assert states.canonical(pincode.lookup(case["other_pincode"])["state"]) == case["other_state"]
        assert case["state"] != case["other_state"]


def test_the_swapped_pincode_is_the_one_extracted():
    result = measure()
    assert result["wrong_pin"] == []


def test_mismatch_fires_on_at_least_90_percent_of_mutated_addresses():
    result = measure()
    assert result["detection_rate"] >= 0.90, [
        (c["template"], c["mutated"]) for c in result["missed"]
    ]


def test_every_template_that_writes_a_state_detects_at_least_95_percent():
    result = measure()
    for template, (hit, total) in result["per_template"].items():
        if template != "no-state-city-only":
            assert hit / total >= 0.95, (template, hit, total)


def test_false_flag_rate_on_unmutated_addresses_is_at_most_1_percent():
    result = measure()
    assert result["false_flag_rate"] <= 0.01, [
        (c["template"], c["original"], flags) for c, flags in result["false_flags"]
    ]


def test_every_miss_has_a_known_class():
    """A miss is either a successor pair or the template that writes no state."""
    result = measure()
    unexplained = [
        (c["template"], c["mutated"])
        for c in result["missed"]
        if _miss_class(c).endswith("still missed")
    ]
    assert unexplained == []


def report():
    result = measure()
    total = len(result["cases"])
    print(f"cases: {total} (seed {SEED}); directory records left out (no usable state or city): {result['excluded']}")
    print(f"detection on mutated addresses: {total - len(result['missed'])}/{total} = {result['detection_rate']:.1%}")
    for template in sorted(result["per_template"]):
        hit, n = result["per_template"][template]
        print(f"    {template:26s} {hit}/{n}")
    classes = collections.Counter(_miss_class(c) for c in result["missed"])
    print("missed, by class:")
    for name, count in classes.most_common():
        print(f"    {count:3d}  {name}")
    print(f"false flags on unmutated addresses: {len(result['false_flags'])}/{total} = {result['false_flag_rate']:.2%}")
    for case, flags in result["false_flags"]:
        print(f"    {flags} [{case['template']}] {case['original']}")
    print(f"mutated addresses where another pincode was extracted: {len(result['wrong_pin'])}")


if __name__ == "__main__":
    report()
