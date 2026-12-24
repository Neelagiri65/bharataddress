"""Tests for the explicit online lookup, ``geocoder.geocode_online()``.

Until 0.5.0 the online path was reached through ``geocoder.geocode(online=True)``
and ``parse(geocode=True)``. Both are now offline; the tests that drove them
drive ``geocode_online()`` instead, with their assertions unchanged.

Real network is never hit and no geocoding service is contacted:
``urllib.request.urlopen`` is replaced by a fake transport in every test, the
socket layer is blocked for the whole file, the service URL is replaced by a
host under the reserved ``.invalid`` domain, and the SQLite cache is
redirected to a tmp_path file.
"""
from __future__ import annotations

import json
import socket
import sqlite3
import time
import urllib.error
import urllib.request
import warnings

import pytest

from bharataddress import _geocode_cache, geocoder, parser

UNREACHABLE_URL = "https://geocoder.invalid/search"


@pytest.fixture(autouse=True)
def _no_real_network(monkeypatch, tmp_path):
    def refuse(*args, **kwargs):
        raise AssertionError("a test in this file reached for a real socket")

    monkeypatch.setattr(socket, "socket", refuse)
    monkeypatch.setattr(socket, "create_connection", refuse)
    monkeypatch.setattr(socket, "getaddrinfo", refuse)
    monkeypatch.setattr(geocoder, "_NOMINATIM_URL", UNREACHABLE_URL)
    monkeypatch.setattr(geocoder, "_MIN_INTERVAL_S", 0.0)
    monkeypatch.setattr(geocoder, "_last_call_ts", 0.0)
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path / "xdg"))


def _stub_urlopen(payload):
    class _Resp:
        status = 200
        def __init__(self, body):
            self._body = body
        def read(self):
            return json.dumps(self._body).encode("utf-8")
        def __enter__(self):
            return self
        def __exit__(self, *a):
            return False

    calls = {"n": 0, "ua": None, "url": None}

    def _fake(req, timeout=None):
        calls["n"] += 1
        calls["url"] = req.full_url
        try:
            calls["ua"] = req.get_header("User-agent")
        except Exception:
            calls["ua"] = None
        return _Resp(payload)

    return _fake, calls


def _redirect_cache(monkeypatch, tmp_path):
    p = tmp_path / "geocode.sqlite"
    monkeypatch.setattr(_geocode_cache, "default_path", lambda: p)
    return p


def test_geocode_offline_default_no_network(monkeypatch, tmp_path):
    _redirect_cache(monkeypatch, tmp_path)
    def _boom(*a, **k):
        raise AssertionError("network call should not happen with online=False")
    monkeypatch.setattr(urllib.request, "urlopen", _boom)

    p = parser.parse("M G Road, Bangalore 560001")
    # offline path may or may not return centroid depending on dataset; but it
    # must NOT raise.
    geocoder.geocode(p, online=False)


def test_geocode_online_true_flag_no_longer_reaches_the_transport(monkeypatch, tmp_path):
    cache_path = _redirect_cache(monkeypatch, tmp_path)
    fake, calls = _stub_urlopen([{"lat": "12.97", "lon": "77.59"}])
    monkeypatch.setattr(urllib.request, "urlopen", fake)

    p = parser.ParsedAddress(raw="x", cleaned="x", city="Bangalore", state="Karnataka", pincode="999999")
    with pytest.warns(DeprecationWarning, match="geocode_online"):
        assert geocoder.geocode(p, online=True) is None
    assert calls["n"] == 0
    assert not cache_path.exists()


def test_geocode_online_hits_nominatim_and_caches(monkeypatch, tmp_path):
    cache_path = _redirect_cache(monkeypatch, tmp_path)
    fake, calls = _stub_urlopen([{"lat": "12.97", "lon": "77.59"}])
    monkeypatch.setattr(urllib.request, "urlopen", fake)
    # zero rate limit so test is fast
    monkeypatch.setattr(geocoder, "_MIN_INTERVAL_S", 0.0)
    monkeypatch.setattr(geocoder, "_last_call_ts", 0.0)

    # Use a parsed address with a pincode whose centroid is missing — force
    # the online path. We fabricate a ParsedAddress directly to skip the
    # offline centroid lookup entirely.
    p = parser.ParsedAddress(raw="x", cleaned="x", city="Bangalore", state="Karnataka", pincode="999999")

    result = geocoder.geocode_online(p)
    assert result == (12.97, 77.59)
    assert calls["n"] == 1
    assert calls["ua"] and "bharataddress" in calls["ua"].lower()
    import bharataddress
    assert f"bharataddress/{bharataddress.__version__} " in calls["ua"]
    # What is sent: the parsed fields, to the configured service URL.
    assert calls["url"].startswith(UNREACHABLE_URL + "?")
    assert "Bangalore" in calls["url"] and "Karnataka" in calls["url"] and "999999" in calls["url"]
    assert cache_path.exists()

    # Second call: cache hit, no extra network call.
    result2 = geocoder.geocode_online(p)
    assert result2 == (12.97, 77.59)
    assert calls["n"] == 1


def test_geocode_online_negative_cache(monkeypatch, tmp_path):
    _redirect_cache(monkeypatch, tmp_path)
    fake, calls = _stub_urlopen([])  # empty result
    monkeypatch.setattr(urllib.request, "urlopen", fake)
    monkeypatch.setattr(geocoder, "_MIN_INTERVAL_S", 0.0)
    monkeypatch.setattr(geocoder, "_last_call_ts", 0.0)

    p = parser.ParsedAddress(raw="x", cleaned="x", city="Nowhere", pincode="888888")
    assert geocoder.geocode_online(p) is None
    assert calls["n"] == 1
    # Second call: negative-cached, no network.
    assert geocoder.geocode_online(p) is None
    assert calls["n"] == 1


def test_geocode_online_network_error_returns_none(monkeypatch, tmp_path):
    _redirect_cache(monkeypatch, tmp_path)
    def _err(*a, **k):
        raise OSError("no network")
    monkeypatch.setattr(urllib.request, "urlopen", _err)
    monkeypatch.setattr(geocoder, "_MIN_INTERVAL_S", 0.0)
    monkeypatch.setattr(geocoder, "_last_call_ts", 0.0)

    p = parser.ParsedAddress(raw="x", cleaned="x", city="Anywhere", pincode="777777")
    assert geocoder.geocode_online(p) is None


def test_parse_geocode_kwarg_no_longer_reaches_the_transport(monkeypatch, tmp_path):
    """Until 0.5.0 this asserted that parse(geocode=True) returned the online
    answer (28.61, 77.23). parse() is now offline under every argument."""
    cache_path = _redirect_cache(monkeypatch, tmp_path)
    fake, calls = _stub_urlopen([{"lat": "28.61", "lon": "77.23"}])
    monkeypatch.setattr(urllib.request, "urlopen", fake)

    # 999999 is not in the directory, so there is no offline centroid.
    with pytest.warns(DeprecationWarning, match="geocode_online"):
        p = parser.parse("Connaught Place, New Delhi 999999", geocode=True)
    assert p.latitude is None
    assert p.longitude is None
    assert calls["n"] == 0
    assert not cache_path.exists()

    # The explicit function gives the answer parse() used to fetch.
    assert geocoder.geocode_online(p) == (28.61, 77.23)
    assert calls["n"] == 1


def test_geocode_online_prefers_the_offline_centroid(monkeypatch, tmp_path):
    cache_path = _redirect_cache(monkeypatch, tmp_path)
    fake, calls = _stub_urlopen([{"lat": "1.0", "lon": "2.0"}])
    monkeypatch.setattr(urllib.request, "urlopen", fake)

    p = parser.parse("M G Road, Bangalore 560001")
    assert geocoder.geocode_online(p) == (p.latitude, p.longitude) != (1.0, 2.0)
    assert calls["n"] == 0
    assert not cache_path.exists()


def test_geocode_online_docstring_discloses_what_it_does():
    doc = geocoder.geocode_online.__doc__ or ""
    assert "Nominatim" in doc and "OpenStreetMap" in doc
    assert "leaves this machine" in doc
    assert "https://operations.osmfoundation.org/policies/nominatim/" in doc
    assert "never cached" in doc


# --------------------------------------------------------------------------
# Only a definitive "no result" is cached; a failed lookup never is
# --------------------------------------------------------------------------


def _rows(path):
    if not path.exists():
        return []
    conn = sqlite3.connect(str(path))
    try:
        return conn.execute("SELECT query, lat, lng, source FROM geocode").fetchall()
    finally:
        conn.close()


class _FakeTransport:
    """Plays a scripted sequence of outcomes, one per request."""

    def __init__(self, *outcomes):
        self.outcomes = list(outcomes)
        self.calls = 0

    def __call__(self, req, timeout=None):
        self.calls += 1
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, BaseException):
            raise outcome
        status, body = outcome
        return _FakeResponse(status, body)


class _FakeResponse:
    def __init__(self, status, body):
        self.status = status
        self._body = body

    def read(self):
        return self._body

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


FOUND = (200, b'[{"lat": "12.97", "lon": "77.59"}]')
NO_RESULT = (200, b"[]")
FAILURES = {
    "connection_refused": OSError("connection refused"),
    "dns_failure": urllib.error.URLError("name resolution failed"),
    "timeout": TimeoutError("timed out"),
    "http_503": urllib.error.HTTPError(UNREACHABLE_URL, 503, "Service Unavailable", None, None),
    "http_429": urllib.error.HTTPError(UNREACHABLE_URL, 429, "Too Many Requests", None, None),
    "status_not_200": (503, b"[]"),
    "body_not_json": (200, b"<html>gateway error</html>"),
    "body_not_utf8": (200, b"\xff\xfe"),
    "body_not_a_list": (200, b'{"error": "rate limited"}'),
    "result_without_coordinates": (200, b'[{"display_name": "x"}]'),
    "empty_body": (200, b""),
}


def _somewhere():
    return parser.ParsedAddress(raw="x", cleaned="x", city="Somewhere", pincode="666666")


@pytest.mark.parametrize("failure", list(FAILURES.values()), ids=list(FAILURES))
def test_a_failed_lookup_is_not_cached_and_the_next_call_asks_again(monkeypatch, tmp_path, failure):
    cache_path = _redirect_cache(monkeypatch, tmp_path)
    transport = _FakeTransport(failure, FOUND)
    monkeypatch.setattr(urllib.request, "urlopen", transport)

    assert geocoder.geocode_online(_somewhere()) is None
    assert transport.calls == 1
    assert _rows(cache_path) == []

    # The failure did not poison the address: the next call reaches the
    # transport again and gets the real answer.
    assert geocoder.geocode_online(_somewhere()) == (12.97, 77.59)
    assert transport.calls == 2
    assert _rows(cache_path) == [("Somewhere, 666666, India", 12.97, 77.59, "nominatim")]


def test_a_failure_then_no_result_then_cached(monkeypatch, tmp_path):
    cache_path = _redirect_cache(monkeypatch, tmp_path)
    transport = _FakeTransport(OSError("down"), NO_RESULT)
    monkeypatch.setattr(urllib.request, "urlopen", transport)

    assert geocoder.geocode_online(_somewhere()) is None  # failure
    assert _rows(cache_path) == []
    assert geocoder.geocode_online(_somewhere()) is None  # definitive no result
    assert transport.calls == 2
    assert _rows(cache_path) == [("Somewhere, 666666, India", None, None, _geocode_cache.NO_RESULT_SOURCE)]
    assert geocoder.geocode_online(_somewhere()) is None  # served from the cache
    assert transport.calls == 2


def test_a_definitive_no_result_expires_after_the_ttl(monkeypatch, tmp_path):
    _redirect_cache(monkeypatch, tmp_path)
    transport = _FakeTransport(NO_RESULT, FOUND)
    monkeypatch.setattr(urllib.request, "urlopen", transport)

    assert geocoder.geocode_online(_somewhere()) is None
    later = time.time() + _geocode_cache._NEGATIVE_TTL_SECONDS + 60
    monkeypatch.setattr(_geocode_cache.time, "time", lambda: later)
    assert geocoder.geocode_online(_somewhere()) == (12.97, 77.59)
    assert transport.calls == 2


def test_rows_without_coordinates_written_by_earlier_versions_are_ignored(monkeypatch, tmp_path):
    """Versions up to 0.4.1 cached failures as (None, None, 'nominatim'). Such a
    row may be a failure, so it must not suppress a lookup."""
    cache_path = _redirect_cache(monkeypatch, tmp_path)
    _geocode_cache.put("Somewhere, 666666, India", None, None, "nominatim")
    assert _geocode_cache.get("Somewhere, 666666, India") == "miss"

    transport = _FakeTransport(FOUND)
    monkeypatch.setattr(urllib.request, "urlopen", transport)
    assert geocoder.geocode_online(_somewhere()) == (12.97, 77.59)
    assert transport.calls == 1
    assert _rows(cache_path) == [("Somewhere, 666666, India", 12.97, 77.59, "nominatim")]


def test_geocode_online_never_raises_for_a_failed_lookup(monkeypatch, tmp_path):
    _redirect_cache(monkeypatch, tmp_path)
    monkeypatch.setattr(urllib.request, "urlopen", _FakeTransport(*FAILURES.values()))
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        for _ in FAILURES:
            assert geocoder.geocode_online(_somewhere()) is None
