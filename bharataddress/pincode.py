"""Lazy-loaded pincode lookup table.

The dataset ships embedded in bharataddress/data/pincodes.json. First call
parses it; subsequent calls reuse the cached dict. No network, no I/O after
first use.

Public functions: :func:`lookup`, :func:`is_valid`, :func:`size`,
:func:`known_localities`, :func:`iter_records` (every record in the table) and
:func:`coordinates` (latitude and longitude of one pincode). ``_table()`` is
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

    ``city_aliases`` and ``city_source`` are optional and absent from the
    directory shipped today; read them with ``record.get(...)``.
    ``city_aliases`` lists other names of ``city`` (city ``Bengaluru``,
    aliases ``["Bangalore"]``). ``parse()`` treats a city written in the
    address that matches one of them as agreeing with the pincode, and still
    returns the record's ``city``. ``city_source`` says where the city name
    came from. :func:`lookup` and :func:`iter_records` return both as stored.

    ``former_districts`` is optional in the same way and also absent from the
    directory shipped today. It lists the district or districts that
    ``district`` was part of before it was created by a split (district
    ``Anakapalli``, former districts ``["Visakhapatanam"]``). ``parse()``
    returns the list in ``ParsedAddress.former_districts``, keeps ``district``
    as it is on the record, and does not read such a name written in the
    address as a locality. :func:`lookup` and :func:`iter_records` return it
    as stored.
    """

    latitude: float
    longitude: float
    city_aliases: list[str]
    city_source: str
    former_districts: list[str]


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
