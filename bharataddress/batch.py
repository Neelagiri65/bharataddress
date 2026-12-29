"""Batch helpers for parsing many addresses at once.

- ``parse_batch(strings)`` — list-in, list-of-``ParsedAddress``-out.
- ``parse_csv(path, column="address")`` — read a CSV, write a structured CSV
  with one column per parsed field next to the original.
- ``parse_dataframe(df, column="address")`` — pandas DataFrame in, DataFrame
  with parsed columns added. ``pandas`` is *not* a runtime dependency; the
  function imports it lazily and raises if missing.

``parse_csv`` and ``parse_dataframe`` write the same columns, in this order:
one ``parsed_<field>`` for each of the eleven fields in ``_FIELDS``, then

- ``parsed_issues``: the ``code`` of every entry in ``ParsedAddress.issues``,
  in order, joined with ``;``. An empty string when there is none. A row
  whose pincode contradicts the address has ``pincode_state_mismatch`` or
  ``pincode_city_mismatch`` here.
- ``parsed_stated_state`` and ``parsed_stated_city``: the state and the
  well-known city the address itself names (``parsed_state`` holds the
  pincode's value whenever there is a pincode, and so does ``parsed_city``
  unless the directory names no town for the pincode and the address does).
- ``parsed_former_districts``: the entries of
  ``ParsedAddress.former_districts`` joined with ``;``. An empty string when
  there is none.
- ``parsed_pincode_city``: ``ParsedAddress.pincode_city``, the city of the
  pincode's directory record.
- ``parsed_unverified_pincode`` and ``parsed_stated_district``: a pincode the
  address gives that the directory does not hold (``parsed_pincode`` is then
  empty), and the district the address itself names.
- ``parsed_street`` and ``parsed_unplaced``: the street the address names, and
  the parts no field holds, joined with ``;``. Appended last.

All operations are pure-Python and offline. ``parse_csv`` writes to a path
next to the input by default.
"""
from __future__ import annotations

import csv
from pathlib import Path
from typing import Any, Iterable

from .parser import ParsedAddress, parse

_FIELDS = (
    "building_number",
    "building_name",
    "landmark",
    "sub_locality",
    "locality",
    "city",
    "district",
    "state",
    "pincode",
    "digipin",
    "confidence",
)
# Appended after ``_FIELDS`` so that existing columns keep their position.
_STATED_FIELDS = ("stated_state", "stated_city")
# Added after 0.6.0, so after every column of that release.
_TEXT_FIELDS = ("unverified_pincode", "stated_district", "street")
# A list, written joined with ``;``; appended last for the same reason.
_COLUMNS = tuple(
    f"parsed_{f}"
    for f in _FIELDS + ("issues",) + _STATED_FIELDS + ("former_districts", "pincode_city") + _TEXT_FIELDS + ("unplaced",)
)


def _issue_codes(parsed: ParsedAddress) -> str:
    """The issue codes of one result, in order, joined with ``;`` ("" if none)."""
    return ";".join(issue["code"] for issue in parsed.issues)


def _former_districts(parsed: ParsedAddress) -> str:
    """The former districts of one result, joined with ``;`` ("" if none)."""
    return ";".join(parsed.former_districts)


def parse_batch(addresses: Iterable[str]) -> list[ParsedAddress]:
    """Parse a sequence of address strings. Empty / non-string entries return an empty ``ParsedAddress``."""
    return [parse(a) if isinstance(a, str) else ParsedAddress(raw="", cleaned="") for a in addresses]


def parse_csv(
    filepath: str | Path,
    column: str = "address",
    output: str | Path | None = None,
) -> Path:
    """Parse a CSV file and write a structured CSV alongside it.

    The output file has every original column plus one ``parsed_<field>``
    column for each parsed field, then ``parsed_issues``,
    ``parsed_stated_state``, ``parsed_stated_city`` and the others listed in
    the module docstring. ``None`` is written as an empty cell. Returns the output
    ``Path``.
    """
    in_path = Path(filepath)
    out_path = Path(output) if output else in_path.with_name(in_path.stem + "_parsed.csv")

    with in_path.open("r", encoding="utf-8", newline="") as fh:
        reader = csv.DictReader(fh)
        if reader.fieldnames is None or column not in reader.fieldnames:
            raise ValueError(f"column {column!r} not found in {in_path}")
        rows = list(reader)
        in_fields = list(reader.fieldnames)

    out_fields = in_fields + list(_COLUMNS)

    with out_path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=out_fields)
        writer.writeheader()
        for row in rows:
            p = parse(row.get(column) or "")
            for f in _FIELDS + _STATED_FIELDS + _TEXT_FIELDS:
                row[f"parsed_{f}"] = getattr(p, f) if getattr(p, f) is not None else ""
            row["parsed_issues"] = _issue_codes(p)
            row["parsed_former_districts"] = _former_districts(p)
            row["parsed_pincode_city"] = p.pincode_city or ""
            row["parsed_unplaced"] = ";".join(p.unplaced)
            writer.writerow(row)

    return out_path


def parse_dataframe(df: Any, column: str = "address") -> Any:
    """Add ``parsed_<field>`` columns to a pandas DataFrame.

    The columns and their order are those of ``parse_csv``. A field that was
    not found is ``None``; ``parsed_issues`` and ``parsed_former_districts``
    are always strings.

    Lazily imports pandas. Returns a *new* DataFrame; the input is not mutated.
    """
    try:
        import pandas as pd  # noqa: F401
    except ImportError as e:  # pragma: no cover - depends on user env
        raise ImportError("parse_dataframe requires pandas; install with `pip install pandas`") from e

    if column not in df.columns:
        raise ValueError(f"column {column!r} not found in DataFrame")

    out = df.copy()
    parsed = [parse(a or "") for a in out[column].tolist()]
    for f in _FIELDS:
        out[f"parsed_{f}"] = [getattr(p, f) for p in parsed]
    out["parsed_issues"] = [_issue_codes(p) for p in parsed]
    for f in _STATED_FIELDS:
        out[f"parsed_{f}"] = [getattr(p, f) for p in parsed]
    out["parsed_former_districts"] = [_former_districts(p) for p in parsed]
    out["parsed_pincode_city"] = [p.pincode_city for p in parsed]
    for f in _TEXT_FIELDS:
        out[f"parsed_{f}"] = [getattr(p, f) for p in parsed]
    out["parsed_unplaced"] = [";".join(p.unplaced) for p in parsed]
    return out
