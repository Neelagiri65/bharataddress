"""Lazy-loaded pincode lookup table.

The dataset ships embedded in bharataddress/data/pincodes.json. First call
parses it; subsequent calls reuse the cached dict. No network, no I/O after
first use.

Public functions: :func:`lookup`, :func:`is_valid`, :func:`size`,
:func:`known_localities`, :func:`iter_records` (every record in the table),
:func:`coordinates` (latitude and longitude of one pincode) and
:func:`district_towns` (the towns the directory can name in one district). ``_table()`` is
private; it is kept working because existing callers use it, but new code
should use :func:`iter_records`.
"""
from __future__ import annotations

import copy
import json
from functools import lru_cache
from importlib.resources import files
from typing import Iterator, TypedDict


class _PincodeRecordRequired(TypedDict):
    pincode: str
    district: str
    city: str
    state: str
    offices: list[str]


class PincodeRecord(_PincodeRecordRequired, total=False):
    """One entry of the embedded directory.

    ``latitude`` and ``longitude`` are present only for pincodes that have a
    centroid; read them with :func:`coordinates` or ``record.get(...)``.

    ``city_source`` is on every record of the directory shipped since 0.6.0;
    ``city_aliases`` only where the city has another name. Read both with
    ``record.get(...)``.
    ``city_aliases`` lists other names of ``city`` (city ``Bengaluru``,
    aliases ``["Bangalore"]``). ``parse()`` treats a city written in the
    address that matches one of them as agreeing with the pincode, and still
    returns the record's ``city``. ``city_source`` says where the city name
    came from. :func:`lookup` and :func:`iter_records` return both as stored.

    ``former_districts`` is optional in the same way. It lists the district or districts that
    ``district`` was part of before it was created by a split (district
    ``Anakapalli``, former districts ``["Visakhapatnam"]``). ``parse()``
    returns the list in ``ParsedAddress.former_districts``, keeps ``district``
    as it is on the record, and does not read such a name written in the
    address as a locality. :func:`lookup` and :func:`iter_records` return it
    as stored.

    ``city_source`` ``"district"`` means the directory could name no town for
    the pincode and ``city`` is the district name. ``parse()`` then returns a
    town the address itself names, if it names one, and keeps the record's
    value in ``ParsedAddress.pincode_city``.

    ``towns`` is optional too: towns that have their head post office at this
    pincode and are not the record's ``city``. :func:`district_towns` reads it.
    """

    latitude: float
    longitude: float
    city_aliases: list[str]
    city_source: str
    former_districts: list[str]
    towns: list[str]


@lru_cache(maxsize=1)
def _table() -> dict[str, PincodeRecord]:
    raw = (files("bharataddress.data") / "pincodes.json").read_text(encoding="utf-8")
    return json.loads(raw)


@lru_cache(maxsize=1)
def _localities_table() -> dict[str, list[str]]:
    raw = (files("bharataddress.data") / "localities.json").read_text(encoding="utf-8")
    return json.loads(raw)


def lookup(pincode: str | None) -> PincodeRecord | None:
    if not pincode:
        return None
    return _table().get(pincode)


def known_localities(pincode: str | None) -> list[str]:
    """Return the lowercased list of post-office / locality names known for a pincode."""
    if not pincode:
        return []
    return _localities_table().get(pincode, [])


def iter_records() -> Iterator[tuple[str, PincodeRecord]]:
    """Yield ``(pincode, record)`` for every pincode in the embedded directory.

    Each record is a deep copy (nested lists included), so changing
    one does not change the table that :func:`lookup` and ``parse()`` read.
    Order is the order of the data file.

        >>> from bharataddress import pincode
        >>> by_state = {}
        >>> for pin, record in pincode.iter_records():
        ...     by_state.setdefault(record["state"], []).append(pin)
    """
    for pin, record in _table().items():
        yield pin, copy.deepcopy(record)


def _fold(name: str) -> str:
    return " ".join(name.lower().split()).strip(" .,-")


# (the table object the index was built from, the index). Rebuilt when the
# table object changes, so a table swapped in by a test is read afresh.
_towns_cache: tuple[object, dict[tuple[str, str], dict[str, str]], dict[str, str]] | None = None


def _towns_index() -> tuple[dict[tuple[str, str], dict[str, str]], dict[str, str]]:
    global _towns_cache
    table = _table()
    if _towns_cache is not None and _towns_cache[0] is table:
        return _towns_cache[1], _towns_cache[2]
    by_district: dict[tuple[str, str], dict[str, str]] = {}
    spellings: dict[str, str] = {}
    for pin in sorted(table):
        record = table[pin]
        named: list[str] = []
        aliases = record.get("city_aliases")
        aliases = [a for a in aliases if isinstance(a, str)] if isinstance(aliases, list) else []
        towns = record.get("towns")
        towns = [t for t in towns if isinstance(t, str)] if isinstance(towns, list) else []
        city = record.get("city") or ""
        if record.get("city_source") in ("metro_map", "head_office"):
            named = [city, *aliases]
        named.extend(towns)
        district = record.get("district") or ""
        for name in named:
            key = _fold(name)
            if key and key != _fold(district):
                by_district.setdefault((record.get("state") or "", district), {}).setdefault(key, name)
        for name in [city, *aliases, *towns]:
            if _fold(name):
                spellings.setdefault(_fold(name), name)
    _towns_cache = (table, by_district, spellings)
    return by_district, spellings


def district_towns(state: str | None, district: str | None) -> dict[str, str]:
    """The towns the directory can name in one district: folded name -> name.

    ``state`` and ``district`` are the strings of a directory record. A town is
    the ``city`` (or a ``city_aliases`` entry) of a record of that district
    whose ``city_source`` is ``metro_map`` or ``head_office``, or an entry of
    a record's ``towns``. The district's own name is left out. Most districts
    have few such towns or none; a town that has no head post office is
    not listed. The returned dict is a copy.
    """
    return dict(_towns_index()[0].get((state or "", district or ""), {}))


def _town_spelling(name: str) -> str | None:
    """The directory's spelling of a city, alias or town name, or ``None``."""
    return _towns_index()[1].get(_fold(name))


_districts_cache: tuple[object, dict[str, set[str]]] | None = None


def _is_district(name: str, state: str | None) -> bool:
    """True when ``name`` is a district in the directory, by its current name,
    a former one or another name recorded for it. ``state``, when given, is the
    state it must be in."""
    global _districts_cache
    from . import states as _states  # local import: states imports this module

    table = _table()
    if _districts_cache is None or _districts_cache[0] is not table:
        index: dict[str, set[str]] = {}
        for record in table.values():
            home = record.get("state") or ""
            named = [(record.get("district"), home)]
            former = record.get("former_districts")
            if isinstance(former, list):
                named += [(f, home) for f in former]
            several = record.get("districts")
            if isinstance(several, list):
                named += [(d.get("district"), d.get("state") or home) for d in several if isinstance(d, dict)]
            for district, where in named:
                if isinstance(district, str) and _fold(district):
                    index.setdefault(_fold(district), set()).add(where)
        for district, homes in list(index.items()):
            for where in list(homes):
                for other in _states.other_names(where, district):
                    index.setdefault(_fold(other), set()).add(where)
        _districts_cache = (table, index)
    homes = _districts_cache[1].get(_fold(name), set())
    return bool(homes) and (not state or any(_states.same_state(state, home) for home in homes))


def coordinates(pincode: str | None) -> tuple[float, float] | None:
    """Return ``(latitude, longitude)`` for a pincode, or ``None``.

    ``None`` means the pincode is not in the directory, or it is but the
    directory holds no centroid for it. No network call is made.

        >>> from bharataddress import pincode
        >>> pincode.coordinates("000000") is None
        True
    """
    record = lookup(pincode)
    if record is None:
        return None
    latitude = record.get("latitude")
    longitude = record.get("longitude")
    if latitude is None or longitude is None:
        return None
    return float(latitude), float(longitude)


def is_valid(pincode: str | None) -> bool:
    return lookup(pincode) is not None


def size() -> int:
    return len(_table())
