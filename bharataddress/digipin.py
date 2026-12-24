# SPDX-License-Identifier: Apache-2.0
# Translated to Python from src/digipin.js in https://github.com/INDIAPOST-gov/digipin
# Upstream header, retained verbatim:
#   DIGIPIN Encoder and Decoder Library
#   Developed by India Post, Department of Posts
#   Released under an open-source license for public use
# Copyright 08.04.2025 Department of Posts. Licensed under the Apache License, Version 2.0.
# Modified by the bharataddress authors: JavaScript to Python translation,
# added input validation and validate(). See NOTICE.
# Modified 2026-12-24 by the bharataddress authors, to follow the upstream
# v2.0.0 standards revision (May 2026; upstream commit
# a15339e8fdea93b13ae0d7336e567c9ae6ceac8e): encode() returns ten continuous
# characters and no longer inserts hyphens; added canonical() and
# format_display(); decode() and validate() accept exactly three input forms
# (continuous, 3-4-3 with spaces, legacy 3-3-4 with hyphens) and reject every
# other arrangement of separators (four forms since the note below). The grid
# arithmetic is unchanged.
# Modified 2026-12-24 by the bharataddress authors: a fourth input form,
# 3-3-4 with single spaces, is accepted, because section 6 of the upstream
# technical document prints its own example that way. Output is unchanged.
"""DIGIPIN encode / decode / validate, following India Post's v2.0.0 format.

DIGIPIN ("Digital PIN") is the 10-character alphanumeric geocode developed by
the Department of Posts (India Post) in collaboration with IIT Hyderabad and
NRSC. It encodes any point inside its bounding box to a cell of about
3.8 m x 3.8 m using a hierarchical 4x4 grid.

Canonical form:  XXXXXXXXXX    ten continuous characters. This is what
                               ``encode()`` returns and what should be stored
                               and exchanged.
Display form:    XXX XXXX XXX  the one grouping the standard permits, spaces
                               in a 3-4-3 pattern, for people to read. Produced
                               by ``format_display()``.
Legacy form:     XXX-XXX-XXXX  hyphens are not permitted by v2.0.0. This module
                               emitted this form before the revision, so it is
                               still accepted on input. It is never emitted.
Also on input:   XXX XXX XXXX  the legacy grouping written with spaces. The
                               standard's rule is 3-4-3, but section 6 of its
                               own technical document prints "39J 49L L8T4",
                               so a code copied from there is accepted. It is
                               never emitted.
Alphabet:        F C 9 8 J 3 2 7 K 4 5 6 L M P T  (16 symbols)
Bounds:          lat 2.5 to 38.5, lon 63.5 to 99.5 (degrees, EPSG:4326)

The standard also asks for the official DIGIPIN symbol in front of a displayed
code. That is a logo, not a character, so adding it is left to the caller.

The grid arithmetic is a line-for-line Python port of the official Apache-2.0
reference at github.com/INDIAPOST-gov/digipin (src/digipin.js). Input handling
is deliberately more lenient than the reference: the reference decoder rejects
any space or hyphen, while ``decode()`` here also accepts the display form, the
legacy form and the spaced 3-3-4 form. No network, no I/O, no dependencies: deterministic arithmetic
only.
"""
from __future__ import annotations

import re

DIGIPIN_GRID: tuple[tuple[str, ...], ...] = (
    ("F", "C", "9", "8"),
    ("J", "3", "2", "7"),
    ("K", "4", "5", "6"),
    ("L", "M", "P", "T"),
)

MIN_LAT = 2.5
MAX_LAT = 38.5
MIN_LON = 63.5
MAX_LON = 99.5

_VALID_CHARS = frozenset(c for row in DIGIPIN_GRID for c in row)
_CHAR_TO_RC = {c: (r, ci) for r, row in enumerate(DIGIPIN_GRID) for ci, c in enumerate(row)}

_X = "[23456789CFJKLMPT]"
_CANONICAL_RE = re.compile(f"{_X}{{10}}")
_DISPLAY_RE = re.compile(f"{_X}{{3}} {_X}{{4}} {_X}{{3}}")  # 3-4-3, single spaces
_LEGACY_RE = re.compile(f"{_X}{{3}}-{_X}{{3}}-{_X}{{4}}")  # 3-3-4, hyphens
# 3-3-4, single spaces: input only. Printed once in the upstream technical
# document (section 6, "39J 49L L8T4") against its own 3-4-3 rule.
_SPACED_334_RE = re.compile(f"{_X}{{3}} {_X}{{3}} {_X}{{4}}")
_ACCEPTED_FORMS = (
    "accepted forms are XXXXXXXXXX (canonical), XXX XXXX XXX (display), "
    "and on input only XXX-XXX-XXXX (legacy) and XXX XXX XXXX"
)


def encode(lat: float, lng: float) -> str:
    """Encode latitude / longitude to a DIGIPIN in its canonical form.

    Returns ten continuous characters with no separator, as DIGIPIN v2.0.0
    requires for storage and exchange (for example ``'39J49LL8T4'``). Use
    ``format_display()`` for the spaced form meant for people.

    Raises ValueError if (lat, lng) is outside the DIGIPIN bounding box.
    """
    if lat < MIN_LAT or lat > MAX_LAT:
        raise ValueError(f"latitude {lat} out of range [{MIN_LAT}, {MAX_LAT}]")
    if lng < MIN_LON or lng > MAX_LON:
        raise ValueError(f"longitude {lng} out of range [{MIN_LON}, {MAX_LON}]")

    min_lat, max_lat = MIN_LAT, MAX_LAT
    min_lon, max_lon = MIN_LON, MAX_LON
    out: list[str] = []

    for level in range(1, 11):
        lat_div = (max_lat - min_lat) / 4
        lon_div = (max_lon - min_lon) / 4

        # Reversed row logic to match the official implementation.
        row = 3 - int((lat - min_lat) // lat_div)
        col = int((lng - min_lon) // lon_div)
        row = max(0, min(row, 3))
        col = max(0, min(col, 3))

        out.append(DIGIPIN_GRID[row][col])

        # Update bounds (reverse logic for row).
        new_max_lat = min_lat + lat_div * (4 - row)
        new_min_lat = min_lat + lat_div * (3 - row)
        max_lat = new_max_lat
        min_lat = new_min_lat

        new_min_lon = min_lon + lon_div * col
        max_lon = new_min_lon + lon_div
        min_lon = new_min_lon

    return "".join(out)


def canonical(digipin: str) -> str:
    """Return the canonical ten-character form of a DIGIPIN given in any accepted form.

    Accepted, case-insensitively and ignoring surrounding whitespace:

    * ``XXXXXXXXXX``: the canonical form;
    * ``XXX XXXX XXX``: the display form, single spaces in a 3-4-3 grouping;
    * ``XXX-XXX-XXXX``: the legacy hyphenated form this library emitted before
      DIGIPIN v2.0.0. Accepted so that stored values keep working; never
      emitted;
    * ``XXX XXX XXXX``: single spaces in a 3-3-4 grouping. Not a form the
      standard defines, but its technical document prints one example this
      way (``39J 49L L8T4``). Accepted on input; never emitted.

    Anything else raises ValueError: a separator in any other position, any
    other separator, a wrong length, or a character outside the approved set.
    """
    if not isinstance(digipin, str):
        raise ValueError("invalid DIGIPIN: must be a string")
    pin = digipin.strip().upper()
    if _CANONICAL_RE.fullmatch(pin):
        return pin
    if _DISPLAY_RE.fullmatch(pin) or _SPACED_334_RE.fullmatch(pin):
        return pin.replace(" ", "")
    if _LEGACY_RE.fullmatch(pin):
        return pin.replace("-", "")

    # Not one of the accepted forms: say why.
    bare = pin.replace(" ", "").replace("-", "")
    for ch in bare:
        if ch not in _VALID_CHARS:
            raise ValueError(
                f"invalid DIGIPIN: character {ch!r} is not in the approved set "
                "2 3 4 5 6 7 8 9 C F J K L M P T"
            )
    if len(bare) != 10:
        raise ValueError(f"invalid DIGIPIN: must be 10 characters (got {len(bare)})")
    raise ValueError(f"invalid DIGIPIN: separators are misplaced; {_ACCEPTED_FORMS}")


def format_display(digipin: str) -> str:
    """Return the display form of a DIGIPIN: ``XXX XXXX XXX``.

    DIGIPIN v2.0.0 permits exactly one grouping for readability: spaces in a
    3-4-3 pattern. The input may be in any form ``canonical()`` accepts.
    Store and exchange the canonical form, not this one. Raises ValueError on
    bad input.
    """
    pin = canonical(digipin)
    return f"{pin[:3]} {pin[3:7]} {pin[7:]}"


def decode(digipin: str) -> tuple[float, float]:
    """Decode a DIGIPIN to the centre (lat, lng) of its level-10 cell.

    Accepts the canonical form, the 3-4-3 spaced display form, and the 3-3-4
    grouping with hyphens (legacy) or single spaces (see ``canonical()``).
    Raises ValueError on anything else.
    """
    pin = canonical(digipin)

    min_lat, max_lat = MIN_LAT, MAX_LAT
    min_lon, max_lon = MIN_LON, MAX_LON

    for ch in pin:
        ri, ci = _CHAR_TO_RC[ch]
        lat_div = (max_lat - min_lat) / 4
        lon_div = (max_lon - min_lon) / 4

        lat1 = max_lat - lat_div * (ri + 1)
        lat2 = max_lat - lat_div * ri
        lon1 = min_lon + lon_div * ci
        lon2 = min_lon + lon_div * (ci + 1)

        min_lat, max_lat = lat1, lat2
        min_lon, max_lon = lon1, lon2

    return ((min_lat + max_lat) / 2, (min_lon + max_lon) / 2)


def validate(digipin: str) -> bool:
    """Return True iff `digipin` is a DIGIPIN in one of the accepted forms.

    The accepted forms are those of ``canonical()``: canonical, 3-4-3 spaced
    display, and 3-3-4 with hyphens (legacy) or with single spaces. This checks the form only; every
    well-formed DIGIPIN names a cell inside the bounding box.
    """
    try:
        decode(digipin)
        return True
    except (ValueError, TypeError):
        return False
