"""The `city` rule of the directory build. Standard library only.

The directory has no city column. `city` is chosen per pincode by the first
of three steps that answers, and `city_source` records which one did:

  metro_map    scripts/directory/metro_cities.json: a hand-written table from
               (state, district), optionally narrowed by pincode prefix, to
               the city name people write. Every entry carries a reason. An
               entry marked "after_head_office" gives way to the next step.
  head_office  the pincode holds exactly one head office, and the postal
               division that head office belongs to is named after it. The
               town is then the head office's name. A second guard (at least
               two other offices of the same district carry its name as their
               first or last words) is switched off: HEAD_OFFICE_CARRIER_GUARD.
  district     the district name. No town can be named from the directory.

Separately, `towns` lists on a record the towns that have their head office at
that pincode and are not its `city` (head_office_towns below). It never
changes `city`: the parser reads it to recognise a town written in an address.

Nothing here reads anything but the directory's own columns and the two JSON
tables beside this file. No city is ever invented.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

import aliases as A

HERE = Path(__file__).resolve().parent
METRO_PATH = HERE / "metro_cities.json"
CITY_ALLOWLIST_PATH = HERE / "city_allowlist.json"

SOURCES = ("metro_map", "head_office", "district")

# Words that are never a city on their own.
BARE_FRAGMENTS = frozenset({
    "north", "south", "east", "west", "central", "northeast", "northwest", "southeast",
    "southwest", "urban", "rural", "suburban", "suburb", "metropolitan", "metro", "city",
    "district", "division", "region", "zone", "dehat", "gramin", "sadar", "moffusil",
    "mofussil",
})
# Words that turn a metro name into an administrative district name
# ("Mumbai Suburban", "Bengaluru Rural", "South Delhi", "Kanpur Nagar").
AFFIX_FRAGMENTS = BARE_FRAGMENTS | {"nagar", "greater"}

# Words of a postal division's name that are not part of the place name.
DIVISION_QUALIFIERS = frozenset({
    "division", "north", "south", "east", "west", "central", "city", "moffusil", "mofussil",
    "gpo", "ho", "hq", "office",
})

# The second head-office guard: a head office whose division is not named
# after it still names its town when HEAD_OFFICE_MIN_CARRIERS other offices of
# the district carry its name. Off by the owner's decision (2026-12-24): the
# measured support for it was weak, and it stays off until it can be checked
# against the official directory file. Set to True to restore it.
HEAD_OFFICE_CARRIER_GUARD = False
HEAD_OFFICE_MIN_CARRIERS = 2

_HEAD_OFFICE_SUFFIX = re.compile(
    r"\s+(?:H\.?\s?O|H\.?\s?P\.?\s?O|G\.?\s?P\.?\s?O|HEAD\s+(?:POST\s+)?OFFICE)\.?\s*$",
    re.IGNORECASE)


def _words(name: str | None) -> list[str]:
    return re.findall(r"[a-z0-9]+", (name or "").lower())


def is_bare_fragment(name: str | None) -> bool:
    """True for "North", "South East", "Urban", "north-west" and for nothing at all."""
    words = _words(name)
    return not words or all(w in BARE_FRAGMENTS for w in words)


def fragment_problem(name: str | None, metro_names: frozenset = frozenset()) -> str | None:
    """Why `name` must not be a city, or None.

    `metro_names` holds the keys (aliases.key) of the metro map's cities and
    of their old names.
    """
    if is_bare_fragment(name):
        return "a compass or administrative word, not a place"
    words = _words(name)
    lo, hi = 0, len(words)
    while lo < hi and words[lo] in AFFIX_FRAGMENTS:
        lo += 1
    while hi > lo and words[hi - 1] in AFFIX_FRAGMENTS:
        hi -= 1
    if (lo, hi) != (0, len(words)) and A.key("".join(words[lo:hi])) in metro_names:
        return "a district name built on a metro name"
    return None


def clean_head_office(name: str | None) -> str:
    """"Fixtureganj H.O" -> "Fixtureganj"; "SAMPLEPUR GPO" -> "Samplepur"."""
    s = re.sub(r"\s*\([^)]*\)\s*", " ", name or "")
    s = re.sub(r"\s+", " ", s).strip()
    s = _HEAD_OFFICE_SUFFIX.sub("", s).strip()
    if s and s.upper() == s:
        s = s.title()
    return s


def division_place(division: str | None) -> str:
    """Key of a division name without "Division" and its qualifiers."""
    return A.key("".join(w for w in _words(division) if w not in DIVISION_QUALIFIERS))


def head_office_town(head_offices, district_offices=frozenset()) -> str | None:
    """The town named by a pincode's head office, or None.

    `head_offices` is the set of (cleaned office name, division name) pairs of
    the pincode's rows whose office type is HO; `district_offices` the
    normalised (aliases.norm) names of every office of the pincode's district.
    A town is named only when there is exactly one head office and its
    division carries its name. When HEAD_OFFICE_CARRIER_GUARD is on, a head
    office also names its town when HEAD_OFFICE_MIN_CARRIERS other offices of
    the district carry its name ("Sampleganj Bazaar", "East Sampleganj"). A
    head office named after a neighbourhood of a larger town meets neither
    condition.
    """
    names = {n for n, _ in head_offices}
    if len(names) != 1:
        return None
    name = next(iter(names))
    if len(A.key(name)) < 3 or A.is_junk(name) or is_bare_fragment(name):
        return None
    if any(division_place(d) == A.key(name) for _, d in head_offices):
        return name
    if not HEAD_OFFICE_CARRIER_GUARD:
        return None
    n = A.norm(name)
    carriers = sum(1 for o in district_offices
                   if o != n and (o.startswith(n + " ") or o.endswith(" " + n)))
    return name if carriers >= HEAD_OFFICE_MIN_CARRIERS else None


# A head office names a town in `towns` only when no other head office has a
# pincode with the same first TOWN_PREFIX_DIGITS digits. Head offices that
# share them are, as a rule, offices of one large town ("Shastri Nagar",
# "Lohia Nagar" beside the town's own head office), not towns.
TOWN_PREFIX_DIGITS = 4


def head_office_prefixes(head_offices_by_pincode) -> dict[str, set]:
    """Pincode prefix -> the cleaned names of the head offices under it."""
    out: dict[str, set] = {}
    for pin, head_offices in head_offices_by_pincode.items():
        for name, _ in head_offices:
            out.setdefault(pin[:TOWN_PREFIX_DIGITS], set()).add(name)
    return out


def head_office_towns(pincode: str, city: str, city_source: str, city_aliases, head_offices,
                      prefixes: dict[str, set]) -> list[str]:
    """The `towns` of one record: head-office names that are towns, sorted.

    A head office of the pincode names a town when all of these hold:

      * the record's city does not come from the metro map (a head office
        inside a mapped metro is the metro itself or one of its areas);
      * its cleaned name has three letters or more and is not junk or a
        compass or administrative word;
      * no other head office has a pincode with the same first
        TOWN_PREFIX_DIGITS digits;
      * the name is not the record's city or one of its aliases.
    """
    if city_source == "metro_map":
        return []
    taken = {A.key(city), *(A.key(a) for a in city_aliases or [])}
    out = set()
    for name, _ in head_offices:
        if len(A.key(name)) < 3 or A.is_junk(name) or is_bare_fragment(name):
            continue
        if prefixes.get(pincode[:TOWN_PREFIX_DIGITS], set()) - {name}:
            continue
        if A.key(name) not in taken:
            out.add(name)
    return sorted(out)


class MetroMap:
    """The hand-written (state, district[, pincode prefix]) -> city table."""

    def __init__(self, data: dict, table: A.DistrictTable):
        self.entries = list(data.get("entries") or [])
        self.problems: list[str] = []
        self._by_district: dict[tuple[str, str], list[dict]] = {}
        for i, e in enumerate(self.entries):
            where = f"metro map entry {i + 1} ({e.get('city')!r})"
            city, state = e.get("city"), e.get("state")
            if not isinstance(city, str) or not city.strip():
                self.problems.append(f"{where}: missing city")
                continue
            if fragment_problem(city):
                self.problems.append(f"{where}: the city is {fragment_problem(city)}")
            if not isinstance(e.get("reason"), str) or len(e["reason"].strip()) < 20:
                self.problems.append(f"{where}: needs a reason")
            if state not in A.STATES:
                self.problems.append(f"{where}: unknown state {state!r}")
                continue
            districts = e.get("districts")
            if not isinstance(districts, list) or not districts:
                self.problems.append(f"{where}: needs a list of districts")
                continue
            prefixes = e.get("pincode_prefixes")
            if prefixes is not None and not (
                    isinstance(prefixes, list) and prefixes
                    and all(isinstance(p, str) and p.isdigit() and 1 <= len(p) <= 6
                            for p in prefixes)):
                self.problems.append(f"{where}: pincode_prefixes must be a list of digit strings")
                continue
            for a in e.get("aliases") or []:
                if not isinstance(a, str) or is_bare_fragment(a) or A.key(a) == A.key(city):
                    self.problems.append(f"{where}: bad alias {a!r}")
            for d in districts:
                if table.resolve(state, d) != d:
                    self.problems.append(f"{where}: {state} / {d} is not a canonical district")
                    continue
                for other in self._by_district.get((state, d), []):
                    if not _disjoint_or_nested(prefixes, other.get("pincode_prefixes")):
                        self.problems.append(f"{where}: {state} / {d} is answered twice for the "
                                             f"same pincodes (also {other['city']!r})")
                self._by_district.setdefault((state, d), []).append(e)

    def lookup(self, state: str, district: str, pincode: str) -> dict | None:
        """The entry for this pincode; the longest matching prefix wins."""
        best, best_len = None, -1
        for e in self._by_district.get((state, district), ()):
            prefixes = e.get("pincode_prefixes")
            if prefixes is None:
                n = 0
            else:
                n = max((len(p) for p in prefixes if pincode.startswith(p)), default=-1)
            if n > best_len:
                best, best_len = e, n
        return best

    def names(self) -> frozenset:
        out = set()
        for e in self.entries:
            if isinstance(e.get("city"), str):
                out.add(A.key(e["city"]))
            out.update(A.key(a) for a in e.get("aliases") or [] if isinstance(a, str))
        return frozenset(out)


def _disjoint_or_nested(a, b) -> bool:
    """False when two entries for one district claim exactly the same pincodes."""
    if a is None and b is None:
        return False
    if a is None or b is None:
        return True  # one is the whole district, the other narrows it
    return not (set(a) & set(b))


def load_metro_map(path: Path = METRO_PATH, table: A.DistrictTable | None = None) -> MetroMap:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    return MetroMap(data, table or A.load_district_table())


def load_city_allowlist(path: Path = CITY_ALLOWLIST_PATH) -> dict[str, dict]:
    return json.loads(Path(path).read_text(encoding="utf-8"))["cities"]


def district_old_names(table: A.DistrictTable) -> dict[tuple[str, str], list[str]]:
    """(state, district) -> the overlay's old or variant names for that district."""
    out: dict[tuple[str, str], list[str]] = {}
    # An entry marked "city_alias": false holds a written form of the district
    # label ("Ananthapuramu (D)") that nobody would write as a town.
    skipped = {(e["state"], alias) for e in table.entries if e.get("city_alias") is False
               for alias in e["aliases"]}
    # A reader of the table compares names without their case and extra
    # spaces, and nothing else: "Barabanki" and "Bara Banki" are two names to
    # it, "Ntr" and "NTR" are one.
    def written(name: str) -> str:
        return " ".join(name.lower().split())

    for state, mapping in table.alias_index().items():
        for alias, canonical in mapping.items():
            if ((state, alias) not in skipped and written(alias) != written(canonical)
                    and not is_bare_fragment(alias)):
                out.setdefault((state, canonical), []).append(alias)
    return {k: sorted(v) for k, v in out.items()}


def choose_city(pincode: str, state: str, district: str, head_offices, metro: MetroMap,
                table: A.DistrictTable, old_names: dict,
                district_offices=frozenset()) -> tuple[str, str, list[str]]:
    """(city, city_source, city_aliases) for one pincode."""
    entry = metro.lookup(state, district, pincode)
    town = head_office_town(head_offices, district_offices)
    if entry is not None and not (entry.get("after_head_office") and town is not None):
        return entry["city"], "metro_map", sorted(entry.get("aliases") or [])
    if town is not None:
        if entry is not None and A.key(town) in {A.key(n) for n in
                                                 [entry["city"], *(entry.get("aliases") or [])]}:
            # The head office names the mapped city itself, perhaps by an old name.
            return entry["city"], "metro_map", sorted(entry.get("aliases") or [])
        if A.key(town) == A.key(district):
            return district, "head_office", list(old_names.get((state, district), []))
        if table.resolve(state, town) == district:
            # The tables know the head office's name as another name of the
            # district (often an older one). The directory's own name for the
            # town is kept and the district's name travels as an alias.
            return town, "head_office", [district]
        return town, "head_office", []
    return district, "district", list(old_names.get((state, district), []))
