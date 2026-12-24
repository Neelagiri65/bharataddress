"""Pincode-centroid geocoding, reverse geocoding, and one explicit online lookup.

Offline (the default, and everything ``parse()`` uses):

* ``geocode(parsed)``: the centroid of the parsed pincode from the embedded
  directory, or ``None``.
* ``reverse_geocode(lat, lng)``: the DIGIPIN of the point and the nearest
  pincode centroid.
* ``digipin_for_pincode_centroid(pincode)``: the DIGIPIN of a centroid, with
  the precision caveat in its docstring.

Online (one function, which the caller must call by name):

* ``geocode_online(parsed)``: sends address text to the public OpenStreetMap
  Nominatim service when the directory has no centroid. Nothing else in this
  package opens a socket: not ``parse()``, under any argument, and not
  ``geocode()``. The modules that can reach the network are imported inside
  the lookup itself, so importing ``bharataddress`` does not load them.
"""
from __future__ import annotations

import json
import time
from math import asin, cos, radians, sin, sqrt

from . import digipin as _digipin
from . import pincode as _pincode
from .parser import ParsedAddress

_NOMINATIM_URL = "https://nominatim.openstreetmap.org/search"
_NOMINATIM_POLICY_URL = "https://operations.osmfoundation.org/policies/nominatim/"
_MIN_INTERVAL_S = 1.0  # Nominatim usage policy: at most 1 request per second
_last_call_ts: float = 0.0


class _TransportFailure(Exception):
    """The lookup did not get a usable answer. Says nothing about the address."""


def _user_agent() -> str:
    from . import __version__

    return f"bharataddress/{__version__} (+https://github.com/Neelagiri65/bharataddress)"


def _record_latlng(rec: dict | None) -> tuple[float, float] | None:
    if not rec:
        return None
    lat = rec.get("latitude")
    lng = rec.get("longitude")
    if lat is None or lng is None:
        return None
    try:
        return float(lat), float(lng)
    except (TypeError, ValueError):
        return None


def _build_query(parsed: ParsedAddress) -> str:
    parts = [
        parsed.locality,
        parsed.sub_locality,
        parsed.city,
        parsed.district,
        parsed.state,
        parsed.pincode,
        "India",
    ]
    return ", ".join(p for p in parts if p)


def _nominatim_lookup(query: str, timeout: float) -> tuple[float, float] | None:
    """Send one request to Nominatim.

    Returns ``(lat, lng)``, or ``None`` when the service answered and has no
    result for the query (HTTP 200 with an empty JSON list). Every other
    outcome raises ``_TransportFailure``: no connection, timeout, a status
    other than 200, or a body that is not the expected JSON. The caller must
    be able to tell "no such place" from "could not ask".

    This is the only function in the package that imports a module able to
    open a socket.
    """
    import urllib.parse
    import urllib.request

    global _last_call_ts
    elapsed = time.monotonic() - _last_call_ts
    if elapsed < _MIN_INTERVAL_S:
        time.sleep(_MIN_INTERVAL_S - elapsed)
    _last_call_ts = time.monotonic()

    params = urllib.parse.urlencode({"q": query, "format": "json", "limit": "1"})
    url = f"{_NOMINATIM_URL}?{params}"
    req = urllib.request.Request(url, headers={"User-Agent": _user_agent()})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            if resp.status != 200:
                raise _TransportFailure(f"HTTP status {resp.status}")
            data = json.loads(resp.read().decode("utf-8"))
    except _TransportFailure:
        raise
    except Exception as exc:
        raise _TransportFailure(f"{type(exc).__name__}: {exc}") from exc
    if not isinstance(data, list):
        raise _TransportFailure("unexpected response body")
    if not data:
        return None  # the definitive "no result" answer
    try:
        return float(data[0]["lat"]), float(data[0]["lon"])
    except (KeyError, ValueError, TypeError, IndexError) as exc:
        raise _TransportFailure("unexpected response body") from exc


def geocode(
    parsed: ParsedAddress,
    *,
    online: bool = False,
    timeout: float = 5.0,
) -> tuple[float, float] | None:
    """Return the pincode centroid ``(lat, lng)`` of a parsed address, or ``None``.

    Offline: reads the embedded pincode directory and nothing else. The result
    is the centroid of the postal area, not the position of the address.
    ``None`` means the address has no pincode, or the directory has no
    centroid for it.

    ``online`` and ``timeout`` are kept so that existing calls do not break,
    and are ignored. ``online=True`` used to fall back to the OpenStreetMap
    Nominatim service; it now emits a ``DeprecationWarning`` and stays
    offline. Call ``geocode_online()`` for the online lookup.
    """
    if online:
        import warnings

        warnings.warn(
            "geocode(online=True) no longer makes a network call and returns only the "
            "offline pincode centroid. Call bharataddress.geocoder.geocode_online() to "
            "look an address up online.",
            DeprecationWarning,
            stacklevel=2,
        )
    if parsed.pincode:
        return _record_latlng(_pincode.lookup(parsed.pincode))
    return None


def geocode_online(parsed: ParsedAddress, *, timeout: float = 5.0) -> tuple[float, float] | None:
    """Return ``(lat, lng)`` for a parsed address, asking an online service if needed.

    THIS FUNCTION CAN MAKE A NETWORK CALL AND SEND ADDRESS TEXT TO A THIRD
    PARTY. It is the only function in ``bharataddress`` that can. Nothing
    calls it for you: ``parse()`` never does, under any argument.

    What happens:

    1. If the embedded directory has a centroid for the parsed pincode, that
       is returned and no network call is made.
    2. Otherwise a query built from the parsed locality, sub-locality, city,
       district, state and pincode, followed by "India", is sent over HTTPS
       to the public OpenStreetMap Nominatim service
       (``https://nominatim.openstreetmap.org``), operated by the
       OpenStreetMap Foundation. That address text leaves this machine, along
       with your IP address and a User-Agent naming this library. Do not call
       this with addresses you are not permitted to disclose to that service.

    Use of the service is subject to its usage policy,
    https://operations.osmfoundation.org/policies/nominatim/ : at most one
    request per second (enforced here, per process), no bulk geocoding, and
    attribution of results to OpenStreetMap, whose data is under the ODbL.
    Read it before using this in production; for volume, run your own
    Nominatim instance or use a commercial provider.

    Caching: answers are stored in an SQLite file at
    ``$XDG_CACHE_HOME/bharataddress/geocode.sqlite`` (default
    ``~/.cache/bharataddress/geocode.sqlite``), keyed by the query text, which
    is therefore kept on disk in plain text. A definitive "no result" answer
    is cached for 30 days. A failure to get an answer (no connection, timeout,
    an HTTP error, a malformed body) is never cached, so the next call asks
    again.

    Returns ``None`` both when the service has no result and when it could
    not be reached. Never raises for network errors.
    """
    offline = geocode(parsed)
    if offline is not None:
        return offline

    query = _build_query(parsed)
    if not query.strip(", "):
        return None

    from . import _geocode_cache

    cached = _geocode_cache.get(query)
    if cached != "miss":
        return cached  # tuple, or None for a cached "no result"

    try:
        result = _nominatim_lookup(query, timeout)
    except _TransportFailure:
        return None  # not an answer about the address: do not cache
    if result is None:
        _geocode_cache.put(query, None, None, _geocode_cache.NO_RESULT_SOURCE)
    else:
        _geocode_cache.put(query, result[0], result[1], "nominatim")
    return result


def digipin_for_pincode_centroid(pincode: str | None) -> str | None:
    """Return the DIGIPIN of a pincode's centroid, or ``None``.

    Precision caveat: this is NOT the DIGIPIN of an address. The centroid is
    one point in the middle of a postal area that can cover many square
    kilometres, and the directory's centroids are themselves approximate. A
    DIGIPIN names a cell of about 3.8 m, so the ten characters returned here
    look far more precise than they are: the result identifies the centroid,
    not the address, and must not be stored, shown or used for delivery as
    if it located a building. Use it only as a coarse "somewhere in this
    pincode" marker. For a real DIGIPIN, pass measured coordinates to
    ``digipin.encode()`` or to ``parse(..., latlng=...)``.

    ``parse()`` does not call this. Returns ``None`` when the pincode is not
    in the directory, has no centroid, or the centroid lies outside the
    DIGIPIN bounding box. Offline and deterministic.
    """
    ll = _pincode.coordinates(pincode)
    if ll is None:
        return None
    try:
        return _digipin.encode(ll[0], ll[1])
    except ValueError:
        return None


def _haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    r = 6371.0
    p1, p2 = radians(lat1), radians(lat2)
    dp = radians(lat2 - lat1)
    dl = radians(lng2 - lng1)
    a = sin(dp / 2) ** 2 + cos(p1) * cos(p2) * sin(dl / 2) ** 2
    return 2 * r * asin(sqrt(a))


def reverse_geocode(lat: float, lng: float) -> dict:
    """Return ``{"digipin": ..., "pincode": ..., "distance_km": ...}``.

    ``digipin`` is the DIGIPIN of the point in its canonical ten-character
    form, or ``None`` when the point is outside the DIGIPIN bounding box.
    ``pincode`` is the pincode whose centroid is nearest to the point, with
    the great-circle distance to that centroid; the point may still lie in a
    different postal area. Offline.
    """
    out: dict = {"digipin": None, "pincode": None, "distance_km": None}
    try:
        out["digipin"] = _digipin.encode(lat, lng)
    except ValueError:
        out["digipin"] = None

    table = _pincode._table()  # noqa: SLF001 — internal access is fine in-package
    nearest_pin: str | None = None
    nearest_d = float("inf")
    for pin, rec in table.items():
        ll = _record_latlng(rec)
        if ll is None:
            continue
        d = _haversine_km(lat, lng, ll[0], ll[1])
        if d < nearest_d:
            nearest_d = d
            nearest_pin = pin
    if nearest_pin is not None:
        out["pincode"] = nearest_pin
        out["distance_km"] = round(nearest_d, 3)
    return out
