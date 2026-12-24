"""Name tables for the pincode-directory build. Standard library only.

Everything the build knows about names lives here or in the JSON files
beside this module, so that a reviewer can read it in one sitting:

    STATES                   the 36 current states and union territories
    STATE_ALIASES            every accepted spelling of a state name
    STATE_SUCCESSORS         parent state -> states carved out of it
    PREFIX_STATES            first two pincode digits -> states allowed there
    district_reference.json  the closed list of canonical district names
    district_overlay.json    renames and spelling aliases, each with a source
    district_lineage.json    districts created by a split, with their parents
    prefix_allowlist.json    reviewed exceptions to PREFIX_STATES
    pincode_overrides.json   reviewed corrections for mislabelled pincodes

Nothing here is derived from OpenStreetMap, from the 2012 India-Codes list or
from any third-party Local Government Directory snapshot.
"""
from __future__ import annotations

import csv
import gzip
import json
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
REFERENCE_PATH = HERE / "district_reference.json"
OVERLAY_PATH = HERE / "district_overlay.json"
LINEAGE_PATH = HERE / "district_lineage.json"
# The 'source' of a lineage entry that no fetched page backs yet. Such an
# entry is kept for review and is never written to the build's output.
UNVERIFIED = "unverified"
PREFIX_ALLOWLIST_PATH = HERE / "prefix_allowlist.json"
OVERRIDES_PATH = HERE / "pincode_overrides.json"

# India's bounding box, mainland plus both island groups, in degrees.
INDIA_BOX = (6.0, 37.5, 68.0, 97.5)  # south, north, west, east

# Values that mean "no value" in the directory.
JUNK = frozenset({"", "NA", "N A", "NULL", "NONE", "NIL", "NAN"})

# The 36 current states and union territories, as written to the output.
STATES = (
    "Andaman and Nicobar Islands",
    "Andhra Pradesh",
    "Arunachal Pradesh",
    "Assam",
    "Bihar",
    "Chandigarh",
    "Chhattisgarh",
    "Dadra and Nagar Haveli and Daman and Diu",
    "Delhi",
    "Goa",
    "Gujarat",
    "Haryana",
    "Himachal Pradesh",
    "Jammu and Kashmir",
    "Jharkhand",
    "Karnataka",
    "Kerala",
    "Ladakh",
    "Lakshadweep",
    "Madhya Pradesh",
    "Maharashtra",
    "Manipur",
    "Meghalaya",
    "Mizoram",
    "Nagaland",
    "Odisha",
    "Puducherry",
    "Punjab",
    "Rajasthan",
    "Sikkim",
    "Tamil Nadu",
    "Telangana",
    "Tripura",
    "Uttar Pradesh",
    "Uttarakhand",
    "West Bengal",
)

_DNHDD = "Dadra and Nagar Haveli and Daman and Diu"

# Accepted spellings, written in the normalised form produced by norm().
# Each canonical name is also accepted as itself (added below).
STATE_ALIASES = {
    "ANDAMAN AND NICOBAR": "Andaman and Nicobar Islands",
    "ANDAMAN NICOBAR": "Andaman and Nicobar Islands",
    "ANDAMAN AND NICOBAR ISLAND": "Andaman and Nicobar Islands",
    "A AND N ISLANDS": "Andaman and Nicobar Islands",
    "CHATTISGARH": "Chhattisgarh",
    "CHHATISGARH": "Chhattisgarh",
    # Union territories merged on 26 January 2020.
    "THE DADRA AND NAGAR HAVELI AND DAMAN AND DIU": _DNHDD,
    "DADRA AND NAGAR HAVELI": _DNHDD,
    "DAMAN AND DIU": _DNHDD,
    "NEW DELHI": "Delhi",
    "NCT OF DELHI": "Delhi",
    "JAMMU KASHMIR": "Jammu and Kashmir",
    "LAKSHDWEEP": "Lakshadweep",
    "ORISSA": "Odisha",
    "PONDICHERRY": "Puducherry",
    "TAMILNADU": "Tamil Nadu",
    "TELENGANA": "Telangana",
    "UTTARANCHAL": "Uttarakhand",
}

# A state created out of another. A row that still carries the parent's name
# but a district that exists only in the successor is moved to the successor
# (for example "ANDHRA PRADESH / HYDERABAD" is a pre-2014 label for Telangana).
STATE_SUCCESSORS = {
    "Andhra Pradesh": ("Telangana",),
    "Jammu and Kashmir": ("Ladakh",),
    "Uttar Pradesh": ("Uttarakhand",),
    "Bihar": ("Jharkhand",),
    "Madhya Pradesh": ("Chhattisgarh",),
}


def _prefix_table() -> dict[str, frozenset[str]]:
    table: dict[str, frozenset[str]] = {}

    def add(prefixes, states):
        for p in prefixes:
            table["%02d" % p] = frozenset(states)

    add([11], ["Delhi"])
    add([12, 13], ["Haryana"])
    add([14, 15], ["Punjab"])
    add([16], ["Chandigarh", "Punjab", "Haryana"])
    add([17], ["Himachal Pradesh"])
    add([18, 19], ["Jammu and Kashmir", "Ladakh"])
    add(range(20, 29), ["Uttar Pradesh", "Uttarakhand"])
    add(range(30, 35), ["Rajasthan"])
    add(range(36, 40), ["Gujarat", _DNHDD])
    add(range(40, 45), ["Maharashtra", "Goa"])
    add(range(45, 49), ["Madhya Pradesh"])
    add([49], ["Chhattisgarh"])
    add([50], ["Telangana"])
    add([51, 52, 53], ["Andhra Pradesh", "Puducherry"])
    add(range(56, 60), ["Karnataka"])
    add(range(60, 67), ["Tamil Nadu", "Puducherry"])
    add([67, 68, 69], ["Kerala", "Lakshadweep", "Puducherry"])
    add(range(70, 75), ["West Bengal", "Sikkim", "Andaman and Nicobar Islands"])
    add([75, 76, 77], ["Odisha"])
    add([78], ["Assam"])
    add([79], ["Arunachal Pradesh", "Manipur", "Meghalaya", "Mizoram",
               "Nagaland", "Tripura", "Assam"])
    add(range(80, 86), ["Bihar", "Jharkhand"])
    return table


# First two digits of a pincode -> states that postal circle serves.
PREFIX_STATES = _prefix_table()


def norm(text: str | None) -> str:
    """Upper-case, '&' -> AND, punctuation -> space, single spaces."""
    s = (text or "").upper().replace("&", " AND ")
    s = re.sub(r"[^A-Z0-9 ]", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def key(text: str | None) -> str:
    """Comparison key: norm() with the spaces removed."""
    return norm(text).replace(" ", "")


def is_junk(text: str | None) -> bool:
    return norm(text) in JUNK


_STATE_LOOKUP = {norm(k): v for k, v in STATE_ALIASES.items()}
_STATE_LOOKUP.update({norm(s): s for s in STATES})


def canonical_state(text: str | None) -> str | None:
    """One of STATES, or None for junk and for names not in the table."""
    return _STATE_LOOKUP.get(norm(text))


def prefix_violation(pincode: str, state: str) -> bool:
    allowed = PREFIX_STATES.get(pincode[:2])
    return allowed is None or state not in allowed


class DistrictTable:
    """Closed district vocabulary plus the alias and rename overlay.

    resolve(state, label) returns the canonical district name, or None when
    the label is not known for that state. Lookups are always by
    (state, district): the same district name exists in several states.
    """

    def __init__(self, reference: dict, overlay: dict):
        self.reference = {s: list(v) for s, v in reference["districts"].items()}
        self.entries = list(overlay["entries"])
        self._lookup: dict[tuple[str, str], str] = {}
        self.problems: list[str] = []
        for state, names in self.reference.items():
            if state not in STATES:
                self.problems.append(f"reference: unknown state {state!r}")
            for name in names:
                k = (state, key(name))
                if k in self._lookup:
                    self.problems.append(f"reference: duplicate {state} / {name}")
                self._lookup[k] = name
        for e in self.entries:
            state, canon = e.get("state"), e.get("canonical")
            # A 'reason' may stand in for the fetched page only where the entry
            # attaches another spelling to the name the directory already prints.
            by_reason = (bool(e.get("reason")) and e.get("kind") in ("spelling", "alias")
                         and "rewrites_directory_label" not in e and "source" not in e)
            needed = ("state", "canonical", "aliases", "kind")
            for field in needed if by_reason else needed + ("source", "retrieved"):
                if not e.get(field):
                    self.problems.append(f"overlay: {state} / {canon}: missing {field}")
            if (state, key(canon)) not in self._lookup or self._lookup[(state, key(canon))] != canon:
                self.problems.append(f"overlay: {state} / {canon}: canonical name not in the reference")
            for alias in e.get("aliases") or []:
                k = (state, key(alias))
                if self._lookup.get(k, canon) != canon:
                    self.problems.append(
                        f"overlay: {state} / {alias}: already resolves to {self._lookup[k]!r}")
                self._lookup[k] = canon

    def resolve(self, state: str, label: str | None) -> str | None:
        return self._lookup.get((state, key(label)))

    def alias_index(self) -> dict[str, dict[str, str]]:
        """{state: {alias: canonical}} for every overlay alias, sorted."""
        out: dict[str, dict[str, str]] = {}
        for e in self.entries:
            for alias in e["aliases"]:
                out.setdefault(e["state"], {})[alias] = e["canonical"]
        return {s: dict(sorted(m.items())) for s, m in sorted(out.items())}


class DistrictLineage:
    """Districts created by a split, and the district(s) they were carved from.

    Lookups are by (state, district) with canonical names. An entry whose
    'source' is UNVERIFIED is listed for review only: parents() and related()
    leave it out unless include_unverified is set, and the build never sets it.
    """

    def __init__(self, data: dict, table: DistrictTable):
        self.entries = list(data["entries"])
        self.problems: list[str] = []
        self._sourced: dict[tuple[str, str], list[str]] = {}
        self._unverified: dict[tuple[str, str], list[str]] = {}
        for e in self.entries:
            state, district = e.get("state"), e.get("district")
            label = f"lineage: {state} / {district}"
            parents = e.get("parents")
            for field in ("state", "district", "parents", "year", "source"):
                if not e.get(field):
                    self.problems.append(f"{label}: missing {field}")
            if e.get("year") and type(e["year"]) is not int:
                self.problems.append(f"{label}: year is not a whole number")
            if not isinstance(parents, list):
                parents = []
            for name in [district] + parents:
                if table.resolve(state, name) != name:
                    self.problems.append(
                        f"{label}: {name!r} is not a canonical district of {state}")
            if district in parents:
                self.problems.append(f"{label}: listed as its own parent")
            sourced = e.get("source") != UNVERIFIED
            if sourced:
                for field in ("evidence", "retrieved"):
                    if not e.get(field):
                        self.problems.append(f"{label}: a sourced entry needs {field}")
            k = (state, district)
            if k in self._sourced or k in self._unverified:
                self.problems.append(f"{label}: duplicate entry")
            (self._sourced if sourced else self._unverified)[k] = sorted(parents)

    def parents(self, state: str, district: str, include_unverified: bool = False) -> list[str]:
        k = (state, district)
        found = self._sourced.get(k)
        if found is None and include_unverified:
            found = self._unverified.get(k)
        return list(found or [])

    def related(self, state: str, a: str, b: str, include_unverified: bool = False) -> bool:
        """True when one of the two districts was carved out of the other."""
        return (b in self.parents(state, a, include_unverified)
                or a in self.parents(state, b, include_unverified))

    def unverified(self) -> list[tuple[str, str]]:
        return sorted(self._unverified)

    def sourced(self) -> list[tuple[str, str]]:
        return sorted(self._sourced)


def load_district_lineage(path: Path = LINEAGE_PATH,
                          table: DistrictTable | None = None) -> DistrictLineage:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    return DistrictLineage(data, table or load_district_table())


def load_district_table(reference_path: Path = REFERENCE_PATH,
                        overlay_path: Path = OVERLAY_PATH) -> DistrictTable:
    reference = json.loads(Path(reference_path).read_text(encoding="utf-8"))
    overlay = json.loads(Path(overlay_path).read_text(encoding="utf-8"))
    return DistrictTable(reference, overlay)


def load_prefix_allowlist(path: Path = PREFIX_ALLOWLIST_PATH) -> dict[str, dict]:
    return json.loads(Path(path).read_text(encoding="utf-8"))["pincodes"]


def load_overrides(path: Path = OVERRIDES_PATH) -> dict[str, dict]:
    return json.loads(Path(path).read_text(encoding="utf-8"))["pincodes"]


# --------------------------------------------------------------------------
# Pincode-to-district reference (gate 12 and the held-out scorer)

_REFERENCE_COLUMNS = {
    "pincode": ("pincode", "pin", "pincodes"),
    "district": ("district", "districtname"),
    "state": ("state", "statename"),
}


def _valid_pincode(text) -> str | None:
    pin = str(text if text is not None else "").strip()
    return pin if len(pin) == 6 and pin.isdigit() and pin[0] != "0" else None


def load_pincode_district_reference(path) -> dict[str, list[tuple[str | None, str]]]:
    """Read a pincode-to-district reference: {pincode: [(state or None, district)]}.

    The caller supplies the file; nothing of it is kept in the repository.
    Accepted formats:

    CSV (``.csv`` or ``.csv.gz``), one row per pincode and district, with a
    header. Columns are found by name, ignoring case and punctuation:
    ``pincode`` (or ``pin``), ``district`` (or ``district_name``) and,
    optionally, ``state`` (or ``state_name``). Other columns are ignored and a
    pincode may have any number of rows.

    JSON (``.json``), either a list of objects with the keys ``pincode``,
    ``district`` and optionally ``state``, or an object that maps each pincode
    to a list whose items are a district name or such an object.

    Rows whose pincode is not six digits or whose district is empty or junk
    are dropped. Repeated (state, district) pairs of a pincode are kept once,
    in first-seen order.
    """
    path = Path(path)
    name = path.name.lower()
    pairs: list[tuple] = []
    if name.endswith(".json"):
        data = json.loads(path.read_text(encoding="utf-8-sig"))
        if isinstance(data, dict):
            for pin, items in data.items():
                for item in items if isinstance(items, list) else [items]:
                    if isinstance(item, dict):
                        pairs.append((pin, item.get("state"), item.get("district")))
                    else:
                        pairs.append((pin, None, item))
        elif isinstance(data, list):
            for item in data:
                if not isinstance(item, dict):
                    raise ValueError(f"{path.name}: a list must hold objects")
                pairs.append((item.get("pincode"), item.get("state"), item.get("district")))
        else:
            raise ValueError(f"{path.name}: expected a list or an object")
    else:
        opener = gzip.open if name.endswith(".gz") else open
        with opener(path, "rt", encoding="utf-8-sig", errors="replace", newline="") as f:
            reader = csv.reader(f)
            header = [re.sub(r"[^a-z]", "", h.lower()) for h in next(reader, [])]
            ix = {}
            for field, names in _REFERENCE_COLUMNS.items():
                ix[field] = next((header.index(n) for n in names if n in header), None)
            if ix["pincode"] is None or ix["district"] is None:
                raise ValueError(f"{path.name}: needs a 'pincode' and a 'district' column; "
                                 f"found {header}")

            def cell(row, i):
                return row[i] if i is not None and i < len(row) else None

            for row in reader:
                pairs.append((cell(row, ix["pincode"]), cell(row, ix["state"]),
                              cell(row, ix["district"])))
    out: dict[str, list[tuple[str | None, str]]] = {}
    for pin, state, district in pairs:
        pin = _valid_pincode(pin)
        if pin is None or not isinstance(district, str) or is_junk(district):
            continue
        state = state.strip() if isinstance(state, str) and not is_junk(state) else None
        pair = (state, district.strip())
        if pair not in out.setdefault(pin, []):
            out[pin].append(pair)
    return out


def coerce_pincode_district_reference(reference) -> dict[str, list[tuple[str | None, str]]]:
    """Accept a path or an already loaded mapping (items: name, pair or object)."""
    if not isinstance(reference, dict):
        return load_pincode_district_reference(reference)
    out: dict[str, list[tuple[str | None, str]]] = {}
    for pin, items in reference.items():
        for item in items:
            if isinstance(item, dict):
                item = (item.get("state"), item.get("district"))
            elif isinstance(item, str):
                item = (None, item)
            out.setdefault(pin, []).append(tuple(item))
    return out


def reference_districts(table: DistrictTable, entries, fallback_state: str | None):
    """Resolve one pincode's reference entries through the district tables.

    Returns (resolved, unresolved): a set of (state, canonical district) and a
    set of comparison keys of the names that did not resolve. A name is looked
    up under its own state when the reference gives one that the tables know,
    otherwise under `fallback_state`. Exact names and overlay aliases only:
    there is no similarity matching, so an unknown spelling never agrees.
    """
    resolved, unresolved = set(), set()
    for state_text, district in entries:
        state = canonical_state(state_text) if state_text else None
        state = state or fallback_state
        canon = table.resolve(state, district) if state else None
        if canon is None:
            unresolved.add(key(district))
        else:
            resolved.add((state, canon))
    return resolved, unresolved

