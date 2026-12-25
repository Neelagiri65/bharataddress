"""States and union territories of India: names, old names, spellings, codes.

A small gazetteer used to read a state from the text of an address. It is what
lets ``parse()`` return a state when there is no pincode, and what lets it
notice that the state written in the address is not the state of the pincode.

The 36 canonical names are the current official ones (28 states, 8 union
territories). Everything else maps to one of them:

* old names and common spellings (``Orissa``, ``Pondicherry``, ``Uttaranchal``,
  ``Tamilnadu``, ``Chattisgarh``);
* the strings the embedded pincode directory uses (``Andaman Nicobar``,
  ``Lakshdweep``, ``Jammu & Kashmir``);
* two-letter codes (``KA``, ``TN``, ``UP``), kept apart from names because a
  code is only trusted in a position where it cannot be an ordinary word.

Public functions: :func:`canonical`, :func:`from_code`, :func:`same_state`,
:func:`city_state`. Standard library only. No network.
"""
from __future__ import annotations

import re
from functools import lru_cache

# (canonical name, two-letter codes, other names and spellings)
_STATES: tuple[tuple[str, tuple[str, ...], tuple[str, ...]], ...] = (
    ("Andhra Pradesh", ("AP",), ("Andhra", "Andra Pradesh", "Andhrapradesh")),
    ("Arunachal Pradesh", ("AR",), ("Arunachal", "Arunachalpradesh")),
    ("Assam", ("AS",), ("Asom",)),
    ("Bihar", ("BR",), ()),
    ("Chhattisgarh", ("CG", "CT"), ("Chattisgarh", "Chhatisgarh", "Chatisgarh")),
    ("Goa", ("GA",), ()),
    ("Gujarat", ("GJ",), ("Gujrat", "Gujarath")),
    ("Haryana", ("HR",), ("Hariyana",)),
    ("Himachal Pradesh", ("HP",), ("Himachal", "Himachalpradesh")),
    ("Jharkhand", ("JH",), ("Jharkand",)),
    ("Karnataka", ("KA",), ("Karnatak", "Karnatka")),
    ("Kerala", ("KL",), ("Keralam",)),
    ("Madhya Pradesh", ("MP",), ("Madhyapradesh",)),
    ("Maharashtra", ("MH",), ("Maharastra", "Maharasthra")),
    ("Manipur", ("MN",), ()),
    ("Meghalaya", ("ML",), ()),
    ("Mizoram", ("MZ",), ()),
    ("Nagaland", ("NL",), ()),
    ("Odisha", ("OD", "OR"), ("Orissa", "Odissa")),
    ("Punjab", ("PB",), ("Panjab",)),
    ("Rajasthan", ("RJ",), ("Rajastan", "Rajsthan")),
    ("Sikkim", ("SK",), ()),
    ("Tamil Nadu", ("TN",), ("Tamilnadu", "Tamil Nad", "Tamilnad")),
    ("Telangana", ("TG", "TS"), ("Telengana", "Telangana State")),
    ("Tripura", ("TR",), ()),
    ("Uttar Pradesh", ("UP",), ("Uttarpradesh",)),
    ("Uttarakhand", ("UK", "UA"), ("Uttaranchal", "Uttrakhand", "Uttarkhand")),
    ("West Bengal", ("WB",), ("Westbengal", "W Bengal", "Paschim Banga")),
    # Union territories
    (
        "Andaman and Nicobar Islands",
        ("AN",),
        ("Andaman and Nicobar", "Andaman Nicobar", "Andaman Nicobar Islands", "A and N Islands",
         "A and N", "Andaman"),
    ),
    ("Chandigarh", ("CH",), ()),
    (
        "Dadra and Nagar Haveli and Daman and Diu",
        ("DN", "DD", "DH"),
        ("Dadra and Nagar Haveli", "Dadra Nagar Haveli", "Daman and Diu", "Daman Diu"),
    ),
    ("Delhi", ("DL",), ("NCT of Delhi", "NCT Delhi", "National Capital Territory of Delhi")),
    ("Jammu and Kashmir", ("JK",), ("Jammu Kashmir", "J and K")),
    ("Ladakh", ("LA",), ()),
    ("Lakshadweep", ("LD",), ("Lakshdweep", "Lakshadweep Islands")),
    ("Puducherry", ("PY",), ("Pondicherry", "Pondichery", "Puducheri")),
)

CANONICAL_NAMES: tuple[str, ...] = tuple(name for name, _, _ in _STATES)

# Union territories that are also the name of their one city. "Sector 17,
# Chandigarh" names a city and a state with one word.
CITY_STATES: frozenset[str] = frozenset({"Delhi", "Chandigarh", "Puducherry"})

# States that were one state not long ago. An address, or the directory, may
# still use the earlier one, so a difference inside a group is not treated as
# a contradiction: Telangana was part of Andhra Pradesh until 2014 and Ladakh
# part of Jammu and Kashmir until 2019.
_SUCCESSOR_GROUPS: tuple[frozenset[str], ...] = (
    frozenset({"Andhra Pradesh", "Telangana"}),
    frozenset({"Jammu and Kashmir", "Ladakh"}),
)

# Well-known cities, and other names of them, that the directory's city column
# does not settle: the name is absent from it, or it appears under two states.
_EXTRA_CITIES: dict[str, str] = {
    "bengaluru": "Karnataka", "mysuru": "Karnataka", "mangaluru": "Karnataka",
    "bombay": "Maharashtra", "navi mumbai": "Maharashtra", "poona": "Maharashtra",
    "kalyan": "Maharashtra", "vasai": "Maharashtra",
    "calcutta": "West Bengal", "siliguri": "West Bengal",
    "madras": "Tamil Nadu", "trichy": "Tamil Nadu", "tiruppur": "Tamil Nadu",
    "baroda": "Gujarat",
    "cochin": "Kerala",
    "gurugram": "Haryana",
    "noida": "Uttar Pradesh", "greater noida": "Uttar Pradesh", "prayagraj": "Uttar Pradesh",
    "panjim": "Goa",
    "bhubaneswar": "Odisha",
    "tirupati": "Andhra Pradesh", "vijayawada": "Andhra Pradesh", "vizag": "Andhra Pradesh",
    "hyderabad": "Telangana", "secunderabad": "Telangana", "warangal": "Telangana",
    "srinagar": "Jammu and Kashmir",
    "itanagar": "Arunachal Pradesh",
    "dispur": "Assam",
    "silvassa": "Dadra and Nagar Haveli and Daman and Diu",
    "kavaratti": "Lakshadweep",
    "delhi": "Delhi", "new delhi": "Delhi",
    "puducherry": "Puducherry", "pondicherry": "Puducherry",
}

# Names that the directory's city column gives to one state only, and that are
# also towns in another state. The directory answers with the district for
# most pincodes, so the smaller town of the same name is not in its city
# column and the count below cannot see that the name is shared. Written by
# hand, like the table above; each second place is named. Without this,
# "Udaipur, Tripura" would be read as a city of Rajasthan.
_SHARED_CITY_NAMES: frozenset[str] = frozenset({
    "fatehabad",    # Haryana district; town in Agra district, Uttar Pradesh
    "maharajganj",  # Uttar Pradesh district; town in Siwan district, Bihar
    "pali",         # Rajasthan district; towns in Maharashtra and Madhya Pradesh
    "patan",        # Gujarat district; towns in Maharashtra and Madhya Pradesh
    "raigarh",      # Chhattisgarh district; old spelling of Raigad, Maharashtra
    "rajgarh",      # Madhya Pradesh district; towns in Rajasthan and Himachal Pradesh
    "ramgarh",      # Jharkhand district; towns in Rajasthan and elsewhere
    "sagar",        # Madhya Pradesh district; town in Shivamogga district, Karnataka
    "sultanpur",    # Uttar Pradesh district; Sultanpur Lodhi in Punjab, and others
    "udaipur",      # Rajasthan district; town in Gomati district, Tripura
})

# A directory city is trusted as evidence of a state only when it has at least
# this many pincodes, all in one state. Small places share their names with
# villages elsewhere ("Rampur", "Islampur").
_MIN_PINCODES_FOR_CITY = 5

_KEY_STRIP_RE = re.compile(r"[^a-z0-9]+")


def key(text: str) -> str:
    """Comparison key: lower case, ``&`` read as "and", punctuation dropped.

    ``"Jammu & Kashmir"`` and ``"jammu and kashmir"`` share a key; so do
    ``"T.N."`` and ``"tn"``.
    """
    lowered = text.lower().replace("&", " and ").replace(".", "")
    return _KEY_STRIP_RE.sub(" ", lowered).strip()


@lru_cache(maxsize=1)
def _name_index() -> dict[str, str]:
    index: dict[str, str] = {}
    for name, _codes, others in _STATES:
        index[key(name)] = name
        for other in others:
            index[key(other)] = name
    return index


@lru_cache(maxsize=1)
def _code_index() -> dict[str, str]:
    return {code: name for name, codes, _ in _STATES for code in codes}


def canonical(text: str | None) -> str | None:
    """The canonical state for a name, old name or spelling; ``None`` if unknown.

    Codes are not accepted here; use :func:`from_code`.

        >>> canonical("Orissa")
        'Odisha'
        >>> canonical("jammu & kashmir")
        'Jammu and Kashmir'
        >>> canonical("Goa Colony") is None
        True
    """
    if not text:
        return None
    return _name_index().get(key(text))


def from_code(text: str | None) -> str | None:
    """The canonical state for a two-letter code, in any case, dots allowed.

        >>> from_code("KA")
        'Karnataka'
        >>> from_code("u.p.")
        'Uttar Pradesh'
    """
    if not text:
        return None
    return _code_index().get(text.replace(".", "").strip().upper())


def same_state(a: str | None, b: str | None) -> bool:
    """True when two state strings name the same state.

    Each side is canonicalised first, so ``"Pondicherry"`` equals
    ``"Puducherry"``. Two states of one successor group (Andhra Pradesh and
    Telangana; Jammu and Kashmir and Ladakh) also count as the same, because
    addresses and the directory still use the earlier state. A string that is
    not a known state is compared as written.
    """
    ca, cb = canonical(a), canonical(b)
    if ca is None or cb is None:
        return key(a or "") == key(b or "") and bool(a)
    if ca == cb:
        return True
    return any(ca in group and cb in group for group in _SUCCESSOR_GROUPS)


@lru_cache(maxsize=1)
def _city_index() -> dict[str, str]:
    """City name (lower case) -> canonical state, from the embedded directory.

    A record counts once for its ``city`` and once for each of its
    ``city_aliases`` (``Bengaluru`` and ``Bangalore``), so an old name is known
    wherever the current one is, and an old name that another state also uses
    (``Aurangabad``) is known to be shared. Only names whose every pincode is
    in one state, with at least ``_MIN_PINCODES_FOR_CITY`` pincodes and four
    letters or more. ``_SHARED_CITY_NAMES`` is taken out and ``_EXTRA_CITIES``
    is laid on top.

    A town with a head post office is known with fewer pincodes: the ``city``
    of a record whose ``city_source`` is ``head_office``, and every entry of a
    record's ``towns``. Such a name counts when it is a city, alias or town in
    one state only and no post office of another state bears exactly that
    name (``Bhuj`` is also an office in Maharashtra, so it is not evidence of
    a state).
    """
    from . import pincode as _pincode

    seen: dict[str, dict[str, int]] = {}
    head_office_towns: set[str] = set()
    for record in _pincode._table().values():
        state = canonical(record.get("state"))
        if not state:
            continue
        names = [record.get("city") or ""]
        aliases = record.get("city_aliases")
        if isinstance(aliases, list):
            names.extend(alias for alias in aliases if isinstance(alias, str))
        towns = record.get("towns")
        towns = [town for town in towns if isinstance(town, str)] if isinstance(towns, list) else []
        names.extend(towns)
        for city in {" ".join(name.lower().split()) for name in names} - {""}:
            counts = seen.setdefault(city, {})
            counts[state] = counts.get(state, 0) + 1
        if record.get("city_source") == "head_office":
            towns = towns + [record.get("city") or ""]
        head_office_towns.update(" ".join(town.lower().split()) for town in towns)
    index: dict[str, str] = {}
    for city, counts in seen.items():
        if len(counts) == 1 and len(city) >= 4 and city not in _SHARED_CITY_NAMES:
            (state, count), = counts.items()
            if count >= _MIN_PINCODES_FOR_CITY:
                index[city] = state
    candidates = {
        town for town in head_office_towns
        if town not in index and len(seen.get(town, {})) == 1 and len(town) >= 4
        and town not in _SHARED_CITY_NAMES
    }
    if candidates:
        elsewhere: set[str] = set()
        for record in _pincode._table().values():
            state = canonical(record.get("state"))
            for office in record.get("offices") or ():
                name = " ".join(office.lower().split()) if isinstance(office, str) else ""
                if name in candidates and state not in seen[name]:
                    elsewhere.add(name)
        for town in sorted(candidates - elsewhere):
            (state, _count), = seen[town].items()
            index[town] = state
    index.update(_EXTRA_CITIES)
    return index


_NAME_GROUPS: list = [None, {}]  # the table the groups were built from, the groups


def _name_groups() -> dict[tuple[str, str], frozenset[str]]:
    """(canonical state, name in lower case) -> every name the embedded
    directory lists for the same place: the ``city`` of a record and its
    ``city_aliases``. A name is joined only with names of its own state.
    Built once for a table, and again if the table is another object."""
    from . import pincode as _pincode

    table = _pincode._table()
    if _NAME_GROUPS[0] is table:
        return _NAME_GROUPS[1]
    groups: dict[tuple[str, str], set[str]] = {}
    for record in table.values():
        aliases = record.get("city_aliases")
        state = canonical(record.get("state"))
        if not state or not isinstance(aliases, list):
            continue
        names = {" ".join(name.lower().split())
                 for name in [record.get("city") or "", *aliases] if isinstance(name, str)} - {""}
        for name in names:
            groups.setdefault((state, name), set()).update(names)
    _NAME_GROUPS[:] = [table, {k: frozenset(v) for k, v in groups.items()}]
    return _NAME_GROUPS[1]


def other_names(state: str | None, name: str | None) -> frozenset[str]:
    """The names, in lower case, that the directory lists for ``name`` in
    ``state``: ``name`` itself and the old or other names recorded beside it
    (``Visakhapatnam`` and ``Visakhapatanam``). Only ``name`` when the
    directory lists no other; empty for an empty name."""
    folded = " ".join((name or "").lower().split())
    if not folded:
        return frozenset()
    return _name_groups().get((canonical(state) or "", folded), frozenset()) | {folded}


def city_state(city: str | None) -> str | None:
    """The canonical state of a well-known city, or ``None``.

    ``None`` means the library does not know, or the name is used in more than
    one state (``Bilaspur``, ``Aurangabad``, ``Udaipur``).

        >>> city_state("Bengaluru")
        'Karnataka'
        >>> city_state("Bilaspur") is None
        True
    """
    if not city:
        return None
    return _city_index().get(" ".join(city.lower().split()))
