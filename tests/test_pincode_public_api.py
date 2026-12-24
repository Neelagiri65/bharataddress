"""Public access to the embedded pincode table.

Callers used to reach into ``pincode._table()`` or read ``pincodes.json`` off
disk to iterate the directory or to get coordinates. ``iter_records()`` and
``coordinates()`` are the public way to do both. The private accessor, the
on-disk path and the ``latitude`` / ``longitude`` keys are pinned here too,
because existing callers depend on them.

Nothing here hard-codes a count or a coordinate: the directory is rebuilt from
time to time, so every expectation is derived from the table itself.

Run with: ``PYTHONPATH=. python3 -m pytest tests/test_pincode_public_api.py -q``
"""
from __future__ import annotations

import copy
import json
import socket
from pathlib import Path

import pytest

import bharataddress
from bharataddress import parse, pincode


def _first_with_coordinates() -> str:
    return next(p for p, r in pincode._table().items() if r.get("latitude") is not None)


def _first_without_coordinates() -> str | None:
    return next((p for p, r in pincode._table().items() if r.get("latitude") is None), None)


# ---------------------------------------------------------------- iter_records


def _assert_shares_no_container(copied, original) -> None:
    """No dict or list anywhere inside ``copied`` is the object in ``original``.

    Written against the shape of the record, whatever it is, so it keeps
    holding if records gain nested lists or dicts.
    """
    assert copied == original
    if isinstance(original, (dict, list)):
        assert copied is not original
        children = original.items() if isinstance(original, dict) else enumerate(original)
        for key, value in children:
            _assert_shares_no_container(copied[key], value)


def test_iter_records_yields_every_record_once():
    pairs = list(pincode.iter_records())
    assert len(pairs) == pincode.size() == len(pincode._table())
    assert [p for p, _ in pairs] == list(pincode._table())


def test_iter_records_matches_the_table_and_lookup():
    table = pincode._table()
    for pin, record in pincode.iter_records():
        assert record == table[pin]
        assert record["pincode"] == pin
    pin = _first_with_coordinates()
    assert dict(pincode.iter_records())[pin] == pincode.lookup(pin)


def test_iter_records_is_lazy():
    iterator = pincode.iter_records()
    assert iter(iterator) is iterator
    pin, record = next(iterator)
    assert pin == next(iter(pincode._table()))


def test_records_from_iter_records_cannot_mutate_the_table():
    snapshot = copy.deepcopy(pincode._table())
    for pin, record in pincode.iter_records():
        _assert_shares_no_container(record, pincode._table()[pin])
        record["state"] = "changed"
        record["offices"].append("changed")
        record["offices"][:] = []
        record["extra"] = 1
        record.pop("city")
    assert pincode._table() == snapshot
    pin = _first_with_coordinates()
    assert pincode.lookup(pin) == snapshot[pin]
    assert parse(f"MG Road, Somewhere {pin}").state == snapshot[pin]["state"]


# ----------------------------------------------------------------- coordinates


def test_coordinates_match_the_table():
    pin = _first_with_coordinates()
    record = pincode._table()[pin]
    result = pincode.coordinates(pin)
    assert result == (record["latitude"], record["longitude"])
    assert isinstance(result, tuple) and all(isinstance(v, float) for v in result)


def test_coordinates_agree_with_the_table_for_every_pincode():
    for pin, record in pincode._table().items():
        latitude, longitude = record.get("latitude"), record.get("longitude")
        expected = None if latitude is None or longitude is None else (latitude, longitude)
        assert pincode.coordinates(pin) == expected


def test_coordinates_none_when_the_directory_has_none():
    pin = _first_without_coordinates()
    if pin is None:
        pytest.skip("every pincode in this directory has coordinates")
    assert pincode.lookup(pin) is not None
    assert pincode.coordinates(pin) is None


@pytest.mark.parametrize("value", ["000000", "999999", "12345", "", None])
def test_coordinates_none_for_unknown_or_missing_pincode(value):
    assert pincode.lookup(value) is None
    assert pincode.coordinates(value) is None


def test_coordinates_agree_with_parse():
    pin = _first_with_coordinates()
    result = parse(f"MG Road, Somewhere {pin}")
    assert (result.latitude, result.longitude) == pincode.coordinates(pin)


def test_public_functions_open_no_socket(monkeypatch: pytest.MonkeyPatch):
    def blocked(*args, **kwargs):
        raise AssertionError("network access attempted")

    monkeypatch.setattr(socket, "socket", blocked)
    monkeypatch.setattr(socket, "create_connection", blocked)
    monkeypatch.setattr(socket, "getaddrinfo", blocked)
    assert sum(1 for _ in pincode.iter_records()) == pincode.size()
    pincode.coordinates(_first_with_coordinates())


# ------------------------------------------------- what existing callers rely on


def test_private_accessor_still_returns_the_table():
    table = pincode._table()
    assert isinstance(table, dict) and table
    assert table is pincode._table()  # cached: the same object every call
    pin = _first_with_coordinates()
    assert table[pin] is pincode.lookup(pin)
    for key in ("pincode", "district", "city", "state", "offices", "latitude", "longitude"):
        assert key in table[pin]


def test_data_file_path_and_coordinate_keys_are_unchanged():
    # One dependent builds this path itself and reads the file directly.
    path = Path(pincode.__file__).with_name("data") / "pincodes.json"
    assert path == Path(bharataddress.__file__).parent / "data" / "pincodes.json"
    assert path.is_file()
    on_disk = json.loads(path.read_text(encoding="utf-8"))
    assert on_disk == pincode._table()
    pin = _first_with_coordinates()
    assert (on_disk[pin]["latitude"], on_disk[pin]["longitude"]) == pincode.coordinates(pin)


def test_pincode_module_is_exported_from_the_package():
    assert "pincode" in bharataddress.__all__
    assert bharataddress.pincode is pincode
    for name in ("iter_records", "coordinates", "lookup", "is_valid", "size", "known_localities"):
        assert callable(getattr(pincode, name))
