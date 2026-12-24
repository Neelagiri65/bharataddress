"""Architectural constraint: ``parse()`` never opens a socket, under any argument.

The one place in the package that can reach the network is
``geocoder.geocode_online()``, which the caller has to call by name. This file
pins both halves:

* ``parse()`` is run over every combination of its public arguments with the
  socket layer blocked and counted;
* every other public entry point is run the same way;
* ``geocode_online()`` is then shown to be the path that does reach for a
  socket;
* a source scan confirms that network-capable modules are imported in one
  function only, and that nothing in the package calls it except
  ``geocode_online()``.

No test here touches the network, and no geocoding service is contacted. Two
independent guards make sure of it: the socket layer is replaced before any
call is made, and the service URL is replaced by a host under the reserved
``.invalid`` top-level domain, which cannot resolve.
"""
from __future__ import annotations

import ast
import csv
import inspect
import itertools
import os
import socket
import subprocess
import sys
import warnings
from pathlib import Path

import pytest

import bharataddress
from bharataddress import _geocode_cache, digipin, geocoder, parse, pincode
from bharataddress.parser import ParsedAddress

PACKAGE_DIR = Path(bharataddress.__file__).resolve().parent
REPO_ROOT = PACKAGE_DIR.parent
UNREACHABLE_URL = "https://geocoder.invalid/search"


class _Network:
    def __init__(self, cache_file: Path) -> None:
        self.attempts: list[str] = []
        self.cache_file = cache_file


@pytest.fixture
def network(monkeypatch: pytest.MonkeyPatch, tmp_path):
    """Block the socket layer and record every attempt to use it.

    Attempts are counted as well as refused, because code that swallows the
    refusal would otherwise go unnoticed. The geocode cache is redirected to
    ``tmp_path`` so that a test can assert that no cache file appears, and so
    that nothing is written to the developer's real cache.
    """
    state = _Network(tmp_path / "bharataddress" / "geocode.sqlite")

    def blocked(kind: str):
        def _blocked(*args, **kwargs):
            state.attempts.append(kind)
            raise OSError("network access is blocked in this test")

        return _blocked

    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path))
    monkeypatch.setattr(_geocode_cache, "default_path", lambda: state.cache_file)
    monkeypatch.setattr(geocoder, "_NOMINATIM_URL", UNREACHABLE_URL)
    monkeypatch.setattr(geocoder, "_MIN_INTERVAL_S", 0.0)
    monkeypatch.setattr(socket, "socket", blocked("socket"))
    monkeypatch.setattr(socket, "create_connection", blocked("create_connection"))
    monkeypatch.setattr(socket, "getaddrinfo", blocked("getaddrinfo"))
    return state


# --------------------------------------------------------------------------
# parse(): every combination of its public arguments
# --------------------------------------------------------------------------

# Written for this file. The rows without a centroid are the ones that
# matter: before this change parse(geocode=True) connected for exactly those.
ADDRESSES = {
    "pincode_with_centroid": "MG Road, Bangalore 560001",
    "pincode_not_in_directory": "Connaught Place, New Delhi 999999",
    "no_pincode": "14 Lake View Road, Some Unknown Place",
    "empty": "",
    "whitespace": "   ",
    "indic_script": "मुंबई, महाराष्ट्र 400001",
    "indic_script_no_pincode": "गांधी रोड, कोई अनजान जगह",
}
LATLNG = {"none": None, "inside_box": (17.3850, 78.4867), "outside_box": (0.0, 0.0)}
GEOCODE = {"false": False, "true": True}
TRANSLITERATE = {"false": False, "true": True}

PARSE_MATRIX = [
    pytest.param(address, latlng, geocode, transliterate, id=f"{a}|latlng={l}|geocode={g}|transliterate={t}")
    for (a, address), (l, latlng), (g, geocode), (t, transliterate) in itertools.product(
        ADDRESSES.items(), LATLNG.items(), GEOCODE.items(), TRANSLITERATE.items()
    )
]


def test_the_matrix_covers_every_public_argument_of_parse():
    """If parse() gains an argument, this fails until the matrix covers it."""
    assert list(inspect.signature(parse).parameters) == ["raw", "latlng", "geocode", "transliterate"]
    assert len(PARSE_MATRIX) == len(ADDRESSES) * len(LATLNG) * len(GEOCODE) * len(TRANSLITERATE) == 84


def _parse_quietly(address, latlng, geocode, transliterate):
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", DeprecationWarning)
        try:
            return parse(address, latlng=latlng, geocode=geocode, transliterate=transliterate)
        except ImportError:
            # transliterate=True on Indic input without the optional extra
            # installed. Raised before anything could reach a socket.
            assert transliterate
            return None


@pytest.mark.parametrize("address,latlng,geocode,transliterate", PARSE_MATRIX)
def test_parse_never_reaches_for_a_socket(network, address, latlng, geocode, transliterate):
    _parse_quietly(address, latlng, geocode, transliterate)
    assert network.attempts == []
    assert not network.cache_file.exists()


def test_the_matrix_has_cells_without_a_centroid():
    """Guard against the matrix going vacuous: these cells have no offline answer."""
    for key in ("pincode_not_in_directory", "no_pincode"):
        result = parse(ADDRESSES[key])
        assert result.latitude is None and result.longitude is None


# --------------------------------------------------------------------------
# parse(geocode=True): accepted, deprecated, offline
# --------------------------------------------------------------------------


def test_geocode_true_warns_that_it_no_longer_goes_online(network):
    with pytest.warns(DeprecationWarning, match="geocode_online"):
        parse(ADDRESSES["no_pincode"], geocode=True)
    assert network.attempts == []


def test_geocode_true_warns_even_for_empty_input(network):
    with pytest.warns(DeprecationWarning):
        parse("", geocode=True)


def test_geocode_false_and_default_do_not_warn(network):
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        parse(ADDRESSES["pincode_with_centroid"])
        parse(ADDRESSES["pincode_with_centroid"], geocode=False)


@pytest.mark.parametrize("key", sorted(ADDRESSES))
def test_geocode_true_returns_exactly_what_the_default_returns(network, key):
    plain = parse(ADDRESSES[key])
    with pytest.warns(DeprecationWarning):
        flagged = parse(ADDRESSES[key], geocode=True)
    assert flagged == plain


def test_geocode_true_still_reports_the_offline_centroid(network):
    with pytest.warns(DeprecationWarning):
        result = parse(ADDRESSES["pincode_with_centroid"], geocode=True)
    assert (result.latitude, result.longitude) == pincode.coordinates("560001")


def test_parse_docstring_describes_every_argument():
    doc = parse.__doc__ or ""
    for name in ("latlng", "geocode", "transliterate"):
        assert name in doc
    assert "never opens a socket" in doc


# --------------------------------------------------------------------------
# Every other public entry point
# --------------------------------------------------------------------------

NO_CENTROID = ParsedAddress(
    raw="x", cleaned="x", locality="Lake View Road", city="Some Unknown Place", pincode="999999"
)


def _exercise_everything_offline(tmp_path):
    for address, latlng, geocode, transliterate in (p.values for p in PARSE_MATRIX):
        _parse_quietly(address, latlng, geocode, transliterate)

    parsed = parse(ADDRESSES["pincode_with_centroid"])
    unknown = parse(ADDRESSES["pincode_not_in_directory"])

    geocoder.geocode(parsed)
    geocoder.geocode(unknown)
    geocoder.geocode(NO_CENTROID)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", DeprecationWarning)
        geocoder.geocode(NO_CENTROID, online=True)
        geocoder.geocode(unknown, online=True)
    geocoder.reverse_geocode(12.9794, 77.5912)
    geocoder.reverse_geocode(0.0, 0.0)
    geocoder.digipin_for_pincode_centroid("560001")
    geocoder.digipin_for_pincode_centroid("999999")

    code = digipin.encode(28.6129, 77.2295)
    digipin.decode(code)
    digipin.validate(code)
    digipin.canonical(code)
    digipin.format_display(code)

    pincode.lookup("560001")
    pincode.coordinates("560001")
    next(iter(pincode.iter_records()))

    for result in (parsed, unknown, NO_CENTROID):
        bharataddress.validate(result)
        bharataddress.is_deliverable(result)
        bharataddress.format(result)
    bharataddress.address_similarity(ADDRESSES["pincode_with_centroid"], ADDRESSES["no_pincode"])
    bharataddress.extract_state_from_gstin("29ABCDE1234F1Z5")
    bharataddress.parse_batch(list(ADDRESSES.values()))

    source = tmp_path / "in.csv"
    with source.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(["address"])
        writer.writerows([a] for a in ADDRESSES.values() if a.isascii())
    bharataddress.parse_csv(source)


def _cached_rows(path: Path) -> list[tuple]:
    if not path.exists():
        return []
    import sqlite3

    conn = sqlite3.connect(str(path))
    try:
        return conn.execute("SELECT query, lat, lng, source FROM geocode").fetchall()
    finally:
        conn.close()


def test_only_geocode_online_reaches_for_a_socket(network, tmp_path):
    # Everything except the explicit online function: no attempt at all.
    _exercise_everything_offline(tmp_path)
    assert network.attempts == []
    assert not network.cache_file.exists()

    # The explicit online function with an offline answer: still no attempt.
    with_centroid = parse(ADDRESSES["pincode_with_centroid"])
    assert geocoder.geocode_online(with_centroid) == pincode.coordinates("560001")
    assert network.attempts == []

    # The explicit online function without one: it reaches for the socket.
    # The socket layer is blocked and the URL is unresolvable, so nothing
    # leaves the machine.
    assert geocoder.geocode_online(NO_CENTROID) is None
    assert network.attempts != []
    # A blocked connection is a transport failure, which must not be cached.
    assert _cached_rows(network.cache_file) == []


def test_geocode_with_online_true_is_deprecated_and_stays_offline(network):
    with pytest.warns(DeprecationWarning, match="geocode_online"):
        assert geocoder.geocode(NO_CENTROID, online=True) is None
    assert network.attempts == []
    assert not network.cache_file.exists()


# --------------------------------------------------------------------------
# Source scan: where network-capable code lives
# --------------------------------------------------------------------------

NETWORK_MODULES = {
    "socket", "ssl", "http", "urllib.request", "urllib.error", "ftplib", "smtplib",
    "poplib", "imaplib", "telnetlib", "xmlrpc", "socketserver", "asyncio", "selectors",
    "requests", "httpx", "aiohttp", "urllib3", "websocket", "websockets", "pycurl",
    "subprocess", "webbrowser",
}


def _is_network_module(name: str) -> bool:
    return any(name == m or name.startswith(m + ".") for m in NETWORK_MODULES)


def _network_imports(tree: ast.AST) -> list[tuple[str, str]]:
    """(enclosing function or '<module>', imported module) for each network import."""
    found: list[tuple[str, str]] = []

    def visit(node: ast.AST, scope: str) -> None:
        for child in ast.iter_child_nodes(node):
            child_scope = child.name if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)) else scope
            if isinstance(child, ast.Import):
                found.extend((scope, alias.name) for alias in child.names if _is_network_module(alias.name))
            elif isinstance(child, ast.ImportFrom) and child.level == 0 and child.module:
                names = [child.module] + [f"{child.module}.{alias.name}" for alias in child.names]
                found.extend((scope, name) for name in names if _is_network_module(name))
            visit(child, child_scope)

    visit(tree, "<module>")
    return found


def _package_sources() -> dict[str, ast.AST]:
    return {
        path.name: ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for path in sorted(PACKAGE_DIR.glob("*.py"))
    }


def test_network_modules_are_imported_in_one_function_only():
    imports = {name: _network_imports(tree) for name, tree in _package_sources().items()}
    imports = {name: found for name, found in imports.items() if found}
    assert list(imports) == ["geocoder.py"], imports
    assert {scope for scope, _ in imports["geocoder.py"]} == {"_nominatim_lookup"}


def test_no_dynamic_imports_in_the_package():
    for name, tree in _package_sources().items():
        for node in ast.walk(tree):
            if isinstance(node, ast.Name):
                assert node.id not in {"__import__", "import_module", "exec", "eval"}, name
            if isinstance(node, ast.Attribute):
                assert node.attr not in {"import_module", "__import__"}, name


def _functions_referring_to(target: str) -> set[tuple[str, str]]:
    """(file, enclosing function) for every use of ``target`` as a name or attribute."""
    users: set[tuple[str, str]] = set()

    def visit(node: ast.AST, scope: str, filename: str) -> None:
        for child in ast.iter_child_nodes(node):
            child_scope = child.name if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)) else scope
            if isinstance(child, ast.Name) and child.id == target:
                users.add((filename, scope))
            if isinstance(child, ast.Attribute) and child.attr == target:
                users.add((filename, scope))
            visit(child, child_scope, filename)

    for filename, tree in _package_sources().items():
        visit(tree, "<module>", filename)
    return users


def test_the_http_lookup_is_called_by_geocode_online_only():
    assert _functions_referring_to("_nominatim_lookup") == {("geocoder.py", "geocode_online")}


def test_nothing_in_the_package_calls_geocode_online():
    assert _functions_referring_to("geocode_online") == set()
    # It is re-exported by name, which is an import, not a call.
    assert bharataddress.geocode_online is geocoder.geocode_online


# --------------------------------------------------------------------------
# Import footprint, in a fresh interpreter
# --------------------------------------------------------------------------


def test_importing_and_parsing_loads_no_network_module():
    # sys.modules["socket"] = None makes any later "import socket" raise
    # ImportError, so this interpreter cannot open a connection even if a
    # regression brought the network modules back: the test would fail, and
    # nothing would be sent.
    program = (
        "import sys, warnings\n"
        "sys.modules['socket'] = None\n"
        "import bharataddress\n"
        "warnings.simplefilter('ignore')\n"
        "bharataddress.parse('MG Road, Bangalore 560001', latlng=(12.97, 77.59), geocode=True)\n"
        "bharataddress.parse('14 Lake View Road, Some Unknown Place', geocode=True)\n"
        "bharataddress.geocode(bharataddress.parse('Connaught Place, New Delhi 999999'))\n"
        "bharataddress.reverse_geocode(12.97, 77.59)\n"
        "watched = ('socket', '_socket', 'ssl', '_ssl', 'http.client', 'urllib.request', 'sqlite3')\n"
        "print(','.join(m for m in watched if sys.modules.get(m) is not None))\n"
    )
    env = dict(os.environ, PYTHONPATH=str(REPO_ROOT))
    done = subprocess.run(
        [sys.executable, "-c", program], capture_output=True, text=True, env=env, cwd=str(REPO_ROOT), check=True
    )
    assert done.stdout.strip() == ""
