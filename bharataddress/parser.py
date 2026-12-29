"""Rule-based extractor for Indian address components.

This is the deterministic core of bharataddress v0.1. It walks comma-separated
segments left-to-right and classifies each by pattern.

Component priority (highest to lowest confidence):
    pincode  -> regex, validated against shipped India Post directory
    state    -> from pincode lookup (the state written in the text is kept
                in stated_state, and a disagreement raises an issue; nothing
                is overridden silently); with no pincode, the state written in the
                text (see states.py), or the state of a well-known city
    district -> from pincode lookup. A record whose district was created by a
                split may name the district(s) it was part of before
                (former_districts): they are returned in former_districts, and
                such a name written as a segment of the address is not read
                as a locality or as the city
    city     -> from pincode lookup; falls back to last non-pincode segment.
                When the record could name no town (its city is the district
                name, city_source "district") and the address names a town
                (see _read_text_town), city is that town; the record's value
                is always kept in pincode_city.
                A record may list other names of its city (city_aliases):
                city is still the record's city, the spelling in the text is
                kept in stated_city, and an alias never contradicts the pincode
    locality -> sector/phase/block/<x> nagar / <x> colony / <x> layout
    landmark -> segment beginning with near/opp/behind/beside/next to/in front of
    building_number, building_name -> first segment with a leading number or
        flat/house keyword

No LLM. No network. Pure regex + the embedded pincode table.
"""
from __future__ import annotations

import difflib
import re
from dataclasses import asdict, dataclass, field
from typing import Any

from . import pincode as _pincode
from . import states as _states
from .preprocessor import PINCODE_RE, preprocess_detail

LANDMARK_PREFIX_RE = re.compile(
    r"^(?:near|opposite|opp|behind|beside|next to|in front of|adjacent to|adj|adjoining)\b[\s,.-]*",
    re.IGNORECASE,
)

BUILDING_LEAD_RE = re.compile(
    r"^(?:flat|flat\s*number|house\s*number|house|h\s*number|plot|plot\s*number|door\s*number|apt|apartment|shop|shop\s*number|#)\s*[:.-]?\s*",
    re.IGNORECASE,
)

# Letter-prefixed building tokens like "B-302", "A-101", "BD-12", "E2017".
BUILDING_ALPHANUM_RE = re.compile(r"^[A-Za-z]{1,3}[-]?\d+[A-Za-z]?(?:[/-]\d+[A-Za-z]?)*$")

# Labels a house, plot or land-record number is written after, beyond those of
# ``BUILDING_LEAD_RE``. "Road No", "Ward No", "Sector", "Phase", "Gate No" and
# "NH" number something else and are not here.
_NUMBER_LABEL_RE = re.compile(
    r"^(?:(?:(?:d|s|p|h|sr|sy|dr)\.?\s*no|(?:door|survey|gat|khasra|khata|cts|new|building|site|unit|office)\s*"
    r"(?:no|number)|no|sco|scf|mig|hig|lig)\b)[\s.:#\-]*"
    r"([A-Za-z]?[\-/]?\d+[A-Za-z]?(?:[/\-]\d*[A-Za-z]?)*)(?![A-Za-z0-9])[\s.,\-]*(.*)$",
    re.IGNORECASE,
)
# "A/12", "B 7", "C - 21" as a whole segment.
_LETTER_NUMBER_RE = re.compile(r"^[A-Za-z]\s?[/\-]?\s?\d+[A-Za-z]?(?:[/\-]\d+[A-Za-z]?)*$")

_STREET_RE = re.compile(
    r"\b(?:road|street|marg|lane|salai|avenue|gali|sarani|veedhi|rasta|highway|bypass)\b"
    r"(?:\s*(?:no|number)\b[\s.:\-]*\d+[A-Za-z]?)?",
    re.IGNORECASE,
)
_NUMBERED_STREET_RE = re.compile(
    r"\b(?:\d+(?:st|nd|rd|th)\s+(?:main|cross)|nh[\s\-]*\d+[A-Za-z]?)\b", re.IGNORECASE
)
# A street name starts after the last of these words.
_BEFORE_STREET_RE = re.compile(
    r".*(?:\b(?:floor|building|apartments?|towers?|complex|plaza|house|hospital|clinic|off|on|at)\b|[()&:;]|\s-\s)",
    re.IGNORECASE,
)
_LANDMARK_WORD_RE = re.compile(r"\b(?:near|opposite|opp|behind|beside|next to|adjacent|adj)\b", re.IGNORECASE)
_MEASURED_ROAD_RE = re.compile(r"^\d+\s*(?:feet|foot|ft)\b", re.IGNORECASE)
_MAX_STREET_WORDS = 5

# Addressee prefixes that the abbreviation expander has already unfolded.
ADDRESSEE_RE = re.compile(r"^(?:son of|daughter of|wife of|care of)\b", re.IGNORECASE)

# Things that strongly look like a sub-locality (street, block, tower, floor)
# rather than a neighbourhood proper.
SUBLOCALITY_RE = re.compile(
    r"\b(?:block|sector|phase|tower|floor|cross|avenue|salai|marg|main\s+road|road\s*(?:no|number|num)?\b)|\d+(?:st|nd|rd|th)?\s*(?:cross|block|main|avenue)",
    re.IGNORECASE,
)
# Administrative annotations used in rural / semi-rural Indian addresses.
# A segment beginning with one of these words is almost always a sub-locality
# pointer (post-office name, village name, tehsil/taluka name, mouza, gram).
ADMIN_PREFIX_RE = re.compile(
    r"^(?:po|post|village|vill|tehsil|taluka|taluk|mouza|gram\s+sabha|gram|mandal|via)\b",
    re.IGNORECASE,
)

# Known major Indian city names and common aliases. Used to suppress trailing
# city tokens that the pincode lookup did not catch — e.g. when the user wrote
# "Kochi" but the pincode resolves to its administrative name "Ernakulam".
# Two-letter state abbreviations frequently written by Indian users at the
# end of an address (`AP`, `MP`, `UP`, `WB`, `TN`, ...). The full state name
# is recovered from the pincode lookup, so the abbreviation should be
# discarded as a duplicate rather than leaking into a locality slot.
_STATE_ABBREVS = frozenset({
    "ap", "ar", "as", "br", "cg", "ct", "dl", "ga", "gj", "hp", "hr", "jh",
    "jk", "ka", "kl", "ld", "mh", "ml", "mn", "mp", "mz", "nl", "od", "or",
    "pb", "py", "rj", "sk", "tg", "ts", "tn", "tr", "uk", "ua", "up", "wb",
})

_KNOWN_CITIES = frozenset({
    "mumbai", "bombay", "delhi", "new delhi", "bangalore", "bengaluru",
    "chennai", "madras", "kolkata", "calcutta", "hyderabad", "pune", "poona",
    "ahmedabad", "surat", "jaipur", "lucknow", "kanpur", "nagpur", "indore",
    "thane", "bhopal", "visakhapatnam", "vizag", "patna", "vadodara", "baroda",
    "ghaziabad", "ludhiana", "agra", "nashik", "faridabad", "meerut", "rajkot",
    "kalyan", "vasai", "varanasi", "srinagar", "aurangabad", "dhanbad",
    "amritsar", "navi mumbai", "allahabad", "prayagraj", "ranchi", "howrah",
    "coimbatore", "jabalpur", "gwalior", "vijayawada", "jodhpur", "madurai",
    "raipur", "kota", "guwahati", "chandigarh", "solapur", "hubli", "tiruchirappalli",
    "trichy", "bareilly", "mysore", "mysuru", "tiruppur", "gurgaon", "gurugram",
    "noida", "bhubaneswar", "salem", "warangal", "mangalore", "mangaluru",
    "cuttack", "thiruvananthapuram", "trivandrum", "kochi", "cochin",
    "ernakulam", "puducherry", "pondicherry", "dehradun", "shimla",
    "tirupati", "tirunelveli", "ujjain", "jamshedpur", "siliguri",
    "jammu", "panaji", "panjim", "shillong", "imphal", "aizawl", "kohima",
    "itanagar", "gangtok", "agartala", "dispur", "port blair", "kavaratti",
    "daman", "silvassa", "leh",
})
SUBLOC_END_RE = re.compile(r"\b(?:road|rd|street|st|lane|path)\s*$", re.IGNORECASE)

# A "locality token" — a segment containing one of these strongly suggests a
# named locality / sub-locality rather than a city or building.
LOCALITY_KEYWORDS = (
    "nagar", "colony", "layout", "vihar",
    "puram", "puri", "ganj", "bagh", "enclave", "extension", "township",
    "chowk", "gali", "mohalla", "wadi", "halli", "pally",
    "pet", "kunj",
    "park", "gardens", "estate",
)
LOCALITY_RE = re.compile(
    r"\b(?:" + "|".join(LOCALITY_KEYWORDS) + r")\b", re.IGNORECASE
)

# A "building name token" — a segment containing one of these strongly
# suggests a named building / complex / society rather than a neighbourhood.
BUILDING_NAME_KEYWORDS = (
    "tower", "towers", "apartment", "apartments", "apts",
    "heights", "residency", "residences", "society",
    "complex", "court", "plaza", "palace", "mansion",
    "villa", "villas", "flats",
)
BUILDING_NAME_RE = re.compile(
    r"\b(?:" + "|".join(BUILDING_NAME_KEYWORDS) + r")\b", re.IGNORECASE
)

SECTOR_RE = re.compile(r"\bsector\s*[-#]?\s*\d+[A-Za-z]?\b", re.IGNORECASE)
PHASE_RE = re.compile(r"\bphase\s*[-#]?\s*[IVX0-9]+\b", re.IGNORECASE)
BLOCK_RE = re.compile(r"\bblock\s*[-#]?\s*[A-Za-z0-9]+\b", re.IGNORECASE)


@dataclass(slots=True)
class ParsedAddress:
    raw: str
    cleaned: str
    building_number: str | None = None
    building_name: str | None = None
    landmark: str | None = None
    locality: str | None = None
    sub_locality: str | None = None
    city: str | None = None
    district: str | None = None
    state: str | None = None
    pincode: str | None = None
    digipin: str | None = None
    latitude: float | None = None
    longitude: float | None = None
    confidence: float = 0.0
    components_found: list[str] = field(default_factory=list)
    # Things the caller should check, each a dict with a stable "code" key.
    # Empty for an address that raised nothing. See README, "Issues".
    issues: list[dict[str, Any]] = field(default_factory=list)
    # What the TEXT says, read independently of the pincode. ``state`` above
    # holds the pincode's value whenever there is a pincode, and so does
    # ``city`` unless the record has only the district name and the address
    # names a town (see ``pincode_city``); these two hold the state (canonical
    # name) and the city named in the address, or None. When they contradict the pincode, ``issues``
    # says so. Neither is overwritten by the other. ``stated_city`` keeps the
    # spelling of the text: "Bangalore" stays "Bangalore" when the record's
    # city is "Bengaluru". It is also set for a name the gazetteer does not
    # know when that name is one of the record's ``city_aliases``.
    stated_state: str | None = None
    stated_city: str | None = None
    # The districts the record's ``district`` was part of before it was
    # created by a split, copied from the record's optional
    # ``former_districts`` key. Empty when there is no pincode or the record
    # has no such key.
    # ``district`` is always the current district.
    former_districts: list[str] = field(default_factory=list)
    # The ``city`` of the pincode's directory record, or None when there is no
    # record. ``city`` differs from it only when the record's city is the
    # district name for want of a town (``city_source`` ``"district"``) and the
    # address names a town: ``city`` is then the town from the text.
    pincode_city: str | None = None
    # A pincode the address gives that is not in the embedded directory, as
    # six digits. Set only when ``pincode`` is None, and never for a number
    # beginning with 0 or 9. It may be a real pincode the directory lacks or a
    # mistake: nothing is looked up from it.
    unverified_pincode: str | None = None
    # The district the address names, as written, or None. ``district`` stays
    # the pincode's; a difference between the two raises no issue.
    stated_district: str | None = None
    # The street the address names. Read on its own: the same words may also be
    # in ``locality``, ``sub_locality`` or ``building_name``, which are filled
    # as before.
    street: str | None = None
    # Parts of the address that no field holds, in order.
    unplaced: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d.pop("components_found", None)
        return d


# Tokens after which a segment boundary should be inserted in no-comma inputs.
# These are the closing words of a "named locality" or "named street" unit:
# `Defence Colony`, `Indira Nagar`, `Sarat Bose Road`, `MG Marg`, etc. The
# boundary lands AFTER the keyword so the keyword stays attached to its
# preceding modifier.
_NO_COMMA_POST_RE = re.compile(
    r"\b(?:colony|nagar|layout|vihar|puram|puri|ganj|bagh|enclave|extension|"
    r"township|park|gardens|estate|chowk|mohalla|wadi|halli|pally|pet|kunj|"
    r"road|rd|street|st|lane|marg|salai|path|cross|main)\b",
    re.IGNORECASE,
)

# Building leads at the start of a no-comma input. The match consumes the
# lead phrase + the building number so it lands as its own segment.
_NO_COMMA_LEAD_RE = re.compile(
    r"^(?:(?:flat|flat\s*number|house|house\s*number|h\s*number|plot|plot\s*number|"
    r"door\s*number|apartment|apt|shop|shop\s*number)\s*(?:no|number)?\s*[:.-]?\s*"
    r"\d+[A-Za-z]?(?:[/-]\d+[A-Za-z]?)*)\s+",
    re.IGNORECASE,
)

# Letter-prefixed building token at the very start (A-15, B/302, BD-12).
_NO_COMMA_ALPHANUM_LEAD_RE = re.compile(
    r"^([A-Za-z]{1,3}[-/]?\d+[A-Za-z]?(?:[/-]\d+[A-Za-z]?)*)\s+"
)


def _heuristic_resplit(text: str) -> str:
    """For no-comma inputs, insert commas at obvious unit boundaries.

    Triggers:
        - After a leading building lead + number (`Flat 302 ...` -> `Flat 302, ...`)
        - After a leading alphanumeric like `A-15`
        - After locality / sub-locality closing keywords (Colony, Nagar, Road, ...)
    """
    text = _NO_COMMA_LEAD_RE.sub(lambda m: m.group(0).rstrip() + ", ", text, count=1)
    text = _NO_COMMA_ALPHANUM_LEAD_RE.sub(r"\1, ", text, count=1)
    text = _NO_COMMA_POST_RE.sub(lambda m: m.group(0) + ",", text)
    return text


def _split_segments(cleaned: str) -> list[str]:
    parts = [p.strip(" ,.-") for p in cleaned.split(",")]
    parts = [p for p in parts if p]
    if len(parts) == 1 and " " in parts[0]:
        # No commas — try to recover structure heuristically.
        rebuilt = _heuristic_resplit(parts[0])
        if "," in rebuilt:
            new_parts = [p.strip(" ,.-") for p in rebuilt.split(",")]
            new_parts = [p for p in new_parts if p]
            if len(new_parts) > 1:
                return new_parts
    return parts


def _strip_pincode(segment: str, reported: tuple[str, ...] = ()) -> str:
    """Remove six-digit pincode-shaped numbers from a segment.

    ``reported`` holds the numbers named in a ``pincode_not_in_directory``
    issue. Those that begin with 0 or 9 are not matched by ``PINCODE_RE`` and
    are removed here, where they stand on their own.
    """
    segment = PINCODE_RE.sub("", segment)
    for number in reported:
        segment = re.sub(rf"(?<![0-9A-Za-z]){number}(?![0-9A-Za-z])", "", segment)
    return segment.strip(" ,.-")


def _classify(segment: str) -> str | None:
    """Return one of: 'addressee', 'landmark', 'building', 'sub_locality', 'locality', or None."""
    if ADDRESSEE_RE.match(segment):
        return "addressee"
    if LANDMARK_PREFIX_RE.match(segment):
        return "landmark"
    if BUILDING_LEAD_RE.match(segment):
        return "building"
    if re.match(r"^[#]?\d+[A-Za-z]?(?:[/-]\d+[A-Za-z]?)*\b", segment):
        return "building"
    if BUILDING_ALPHANUM_RE.match(segment):
        return "building"
    # Building-name cues (towers / apartments / heights / villas / complex)
    # take precedence — they almost always denote a named property.
    if BUILDING_NAME_RE.search(segment):
        return "building_name"
    # Administrative annotations classify as sub-locality. Post-office cues
    # (`PO Hajipur`, `Post Bawal`) are the strongest of this group — gold sets
    # consistently prefer them over `Village X` / `Tehsil X`.
    if re.match(r"^(?:po|post)\b", segment, re.IGNORECASE):
        return "sub_locality_po"
    if ADMIN_PREFIX_RE.match(segment):
        return "sub_locality"
    # Sub-locality cues take precedence over generic locality keywords because
    # tokens like "block" / "sector" appear in both lists.
    if SUBLOCALITY_RE.search(segment) or SUBLOC_END_RE.search(segment):
        return "sub_locality"
    if LOCALITY_RE.search(segment):
        return "locality"
    return None


def _extract_building(segment: str) -> tuple[str | None, str | None]:
    """Pull a building number (numeric or alphanumeric) off the front."""
    s = BUILDING_LEAD_RE.sub("", segment)
    s = re.sub(r"^(?:no|number|num)[.\s:-]*", "", s, flags=re.IGNORECASE)
    m = re.match(
        r"^([#]?[A-Za-z]{0,3}[-]?\d+[A-Za-z]?(?:[/-]\d+[A-Za-z]?)*)[\s,.-]*(.*)$",
        s,
    )
    if m:
        num = m.group(1).lstrip("#")
        name = m.group(2).strip(" ,.-") or None
        return num, name
    return None, segment.strip(" ,.-") or None


def _extract_landmark(segment: str) -> str:
    return LANDMARK_PREFIX_RE.sub("", segment).strip(" ,.-")


def _confidence(found: list[str], city_matches_pincode: bool) -> float:
    weights = {
        "pincode": 0.40,
        "city": 0.20 if city_matches_pincode else 0.10,
        "locality": 0.20,
        "building": 0.10,
        "landmark": 0.10,
    }
    score = sum(weights.get(c, 0.0) for c in set(found))
    return round(min(score, 1.0), 3)


def _city_key(text: str | None) -> str:
    return " ".join((text or "").lower().split()).strip(" .,-")


def _city_alias_keys(record: Any) -> frozenset[str]:
    """The record's ``city_aliases``, folded for comparison. Empty when the
    record has no such key."""
    aliases = record.get("city_aliases") if record else None
    if not aliases:
        return frozenset()
    return frozenset(_city_key(a) for a in aliases if isinstance(a, str) and _city_key(a))


def _former_districts(record: Any) -> list[str]:
    """A copy of the record's ``former_districts``. Empty when the record has
    no such key or the value is not a list."""
    former = record.get("former_districts") if record else None
    if not isinstance(former, list):
        return []
    return [name for name in former if isinstance(name, str) and _city_key(name)]


def _read_stated_alias(tagged: list[dict[str, str]], aliases: frozenset[str]) -> str | None:
    """The last whole segment that is one of ``aliases``, as written, or ``None``.

    Used only when the gazetteer reading found no city, or only a territory
    name: an alias of the
    pincode's record that the gazetteer does not know is still the city the
    address names. Landmark and building segments are not read.
    """
    if not aliases:
        return None
    for t in reversed(tagged):
        if t["kind"] not in ("landmark", "building") and _city_key(t["text"]) in aliases:
            return t["text"]
    return None


def _read_stated_city(tagged: list[dict[str, str]]) -> str | None:
    """The well-known city named in the text, as written, or ``None``.

    A city counts only if the library knows its state (``states.city_state``).
    It is the last whole segment that is such a city, or failing that the last
    words of the final segment ("Indiranagar Bangalore"), unless the word
    before them makes it another name ("Bank of Baroda"). Landmark segments are
    not read. Nothing is removed from the segments.
    """
    eligible = [t for t in tagged if t["kind"] != "landmark"]
    territory: str | None = None
    for t in reversed(eligible):
        # Any kind but a building: "Puri" is a city and also a locality suffix.
        if t["kind"] != "building" and _states.city_state(t["text"]):
            # "Noida, Delhi": the more specific city is Noida. A territory name
            # is the city only when no other city is named.
            if _states.canonical(t["text"]) in _states.CITY_STATES:
                territory = territory or t["text"]
                continue
            return t["text"]
    if territory:
        return territory
    if eligible and eligible[-1]["kind"] != "building_name":
        words = eligible[-1]["text"].split()
        for n in (2, 1):
            if len(words) > n:
                written = " ".join(words[-n:])
                if _states.city_state(written):
                    if words[-n - 1].strip(".").lower() in _STATE_NAME_BLOCKERS:
                        return None
                    return written
    return None


_DISTRICT_LEAD_RE = re.compile(r"^district\b[\s:.\-]*(.+)$", re.IGNORECASE)
_DISTRICT_TAIL_RE = re.compile(r"^(.+?)[\s.\-]*\bdistrict$", re.IGNORECASE)
# "District Hospital", "District Collector Office": an institution, not a name.
_DISTRICT_OFFICE_WORDS = frozenset({
    "administration", "bank", "board", "building", "central", "centre", "center", "collector",
    "collectorate", "complex", "cooperative", "council", "court", "courts", "education", "headquarter",
    "headquarters", "hospital", "hq", "industries", "jail", "judge", "library", "magistrate", "office",
    "panchayat", "police", "road", "school", "stadium",
})
# What may follow the name in the same segment: a "PIN" label, also glued to
# the name, or the next part of the address ("District Jajpur State Odisha").
_DISTRICT_AFTER_RE = re.compile(
    r"(?:\s*[.\-]?\s*pin(?:\s*code)?[\s:.\-]*$)|(?:\s+(?:state|taluka?|tehsil|tal)\b.*$)", re.IGNORECASE
)


def _read_street(tagged: list[dict[str, str]]) -> str | None:
    """The street named in the text, or ``None``.

    The words up to and including the first street word of a segment ("Hill
    Road" of "12 Hill Road Bandra"), without a house number or a building in
    front. A named street is preferred to a numbered one ("5th Cross", "NH
    48"). Landmarks are not read, also inside a segment ("Shop 4 near Hill
    Road"). Nothing is removed from the segments.
    """
    numbered: str | None = None
    for t in tagged:
        text = t["text"]
        if t["kind"] == "landmark":
            continue
        numeric = _NUMBERED_STREET_RE.search(text)
        if numeric and not numbered and not _LANDMARK_WORD_RE.search(text[: numeric.start()]):
            numbered = numeric.group(0)
        match = _STREET_RE.search(text)
        if not match or _LANDMARK_WORD_RE.search(text[: match.start()]):
            continue
        before = _BEFORE_STREET_RE.sub("", text[: match.start()]).strip(" .,-")
        if not _MEASURED_ROAD_RE.match(before):
            labelled = _NUMBER_LABEL_RE.match(before)
            if labelled:
                before = labelled.group(2)
            elif _classify(before) == "building":
                before = _extract_building(before)[1] or ""
        words = before.split()[-_MAX_STREET_WORDS:]
        if words or any(c.isdigit() for c in match.group(0)):
            return " ".join([*words, match.group(0)])
    return numbered


def _marked_district(text: str, state: str | None) -> str | None:
    """The name in a segment marked as a district ("District Pune", "Pune
    District"), as written, or ``None`` when the segment is not one."""
    lead = _DISTRICT_LEAD_RE.match(text)
    found = lead or _DISTRICT_TAIL_RE.match(text)
    if not found:
        return None
    words = _DISTRICT_AFTER_RE.sub("", found.group(1)).strip(" .,:-").split()
    if not lead:
        for n in range(min(len(words), 4), 0, -1):
            written = " ".join(words[-n:])
            if _pincode._is_district(written, state):
                return written
    if (
        0 < len(words) <= 3
        and all(w[0].isalpha() for w in words)
        and not any(w.strip(".").lower() in _DISTRICT_OFFICE_WORDS for w in words)
    ):
        return " ".join(words)
    return None


def _read_stated_district(
    tagged: list[dict[str, str]], state: str | None, city_keys: frozenset[str]
) -> str | None:
    """The district named in the text, as written, or ``None``.

    1. A segment marked as one ("District Pune", "Pune District"; "Dist" and
       "Distt" are expanded before this). The name need not be in the
       directory, unless words precede it in the segment.
    2. Failing that, the last segment when it is, as a whole, the name of a
       district of ``state`` and an earlier segment names the city: one of
       ``city_keys`` (the city of the result and its other names) or, when
       that is empty, a city the gazetteer knows. A name that stands alone is
       read as the city, not as the district.

    Landmark and building segments are not read. Nothing is removed.
    """
    readable = [t["text"] for t in tagged if t["kind"] not in ("landmark", "building", "building_name")]
    for text in reversed(readable):
        name = _marked_district(text, state)
        if name:
            return name
    if len(readable) < 2:
        return None
    last = readable[-1]
    if _city_key(last) in _DIRECTION_WORDS or not _pincode._is_district(last, state):
        return None
    for text in readable[:-1]:
        if _city_key(text) in city_keys or (not city_keys and _states.city_state(text)):
            return last
    return None


def _read_text_town(
    tagged: list[dict[str, str]], record: Any, excluded: frozenset[str]
) -> tuple[int, int, str, str] | None:
    """The town the address names, for a record whose city is its district.

    Returns ``(segment index, number of words of that segment that are kept,
    the town as written, the town's name)`` or ``None``. Only called for a
    record with ``city_source == "district"``.

    A town is one of two things, compared without case:

    * a town of the record's own district in the directory
      (``pincode.district_towns``), or
    * a city the gazetteer places in the record's state
      (``states.city_state``) that is not the name of one of the pincode's own
      post offices (a village called "Rampur" in another district is not the
      city of Rampur).

    It is read where a city is written:

    1. a whole segment that the parser reads as a plain name (not a street, a
       sector, a "... Nagar", a building or a landmark). A town of the
       district may be any such segment, the last one first; a city known only
       by its state must be the last segment of the address, landmarks and
       buildings aside ("Vijayanagar, Mysuru": Vijayanagar is not last, so it
       is a locality here even though a district has that name);
    2. failing that, the last one or two words of that last segment, after
       trailing words that name the record's district are set aside
       ("Hospital Road Silchar Cachar"), unless the word before them makes it
       another name ("Bank of Baroda"). A city known only by its state is not
       read this way out of a segment that is, as a whole, the name of one of
       the pincode's post offices.

    A name in ``excluded`` (the district, the record's city and its other
    names, the former districts) and a state name are never a town. The name
    returned is the directory's spelling when it has one, else the text's.
    """
    state, district = record.get("state"), record.get("district")
    towns = _pincode.district_towns(state, district)
    offices = {_city_key(o) for o in record.get("offices") or () if isinstance(o, str)}

    def town(written: str, state_wide: bool) -> str | None:
        key = _city_key(written)
        if not key or key in excluded or _states.canonical(written):
            return None
        if key in towns:
            return towns[key]
        if not state_wide or key in offices:
            return None
        known = _states.city_state(written)
        if known and _states.same_state(known, state):
            spelt = _pincode._town_spelling(written)
            if spelt:
                return spelt
            return written.title() if written in (written.lower(), written.upper()) else written
        return None

    readable = [
        i for i, t in enumerate(tagged)
        if t["kind"] not in ("landmark", "building", "building_name")
    ]
    if not readable:
        return None
    last = readable[-1]
    for i in reversed(readable):
        if tagged[i]["kind"] == "plain":
            name = town(tagged[i]["text"], state_wide=i == last)
            if name:
                return i, 0, tagged[i]["text"], name
    words = tagged[last]["text"].split()
    end = len(words)
    peeled = True
    while peeled and end > 1:
        peeled = False
        for n in (3, 2, 1):
            if end > n and _city_key(" ".join(words[end - n : end])) in excluded:
                end -= n
                peeled = True
                break
    # "Raja Ka Rampur", a post office of this pincode: a village, not Rampur.
    whole_is_office = _city_key(" ".join(words[:end])) in offices
    for n in (2, 1):
        if end < n or (end == n and end == len(words)):
            continue  # nothing before the words, and nothing set aside after them
        if end > n and words[end - n - 1].strip(".").lower() in _STATE_NAME_BLOCKERS:
            continue
        written = " ".join(words[end - n : end])
        name = town(written, state_wide=not whole_is_office)
        if name:
            return last, end - n, written, name
    return None


def find_contradictions(
    pincode: str | None, stated_state: str | None, stated_city: str | None
) -> list[dict[str, Any]]:
    """Issues for a pincode whose state differs from the one the text names.

    * ``pincode_state_mismatch``: the address names a state, and it is not the
      state of the pincode. Keys: ``pincode``, ``stated`` (canonical state name
      from the text), ``from_pincode`` (the directory's state string).
    * ``pincode_city_mismatch``: the address names a well-known city that lies
      in a different state from the pincode. Keys: ``pincode``, ``stated``
      (city as written), ``stated_city_state``, ``from_pincode`` (the
      directory's city), ``pincode_state``. Not raised when the address also
      names a state and that state agrees with the pincode.

    A stated city that is one of the record's ``city_aliases`` (an optional
    key; no shipped record has it yet) agrees with the pincode, whatever state
    the gazetteer gives that name: it raises no city issue and counts as the
    agreeing city in the exemption below.

    One exemption: Delhi, Chandigarh and Puducherry are also used as the name
    of the area around them ("Gurgaon, Delhi"). When the stated state is one
    of the three and the address names a city that agrees with the pincode, no
    state issue is raised.

    States are compared with ``states.same_state``: old names, spellings and
    the successor pairs are not differences. Two cities in one state are not
    compared. A pincode that is not in the directory raises nothing here.
    """
    record = _pincode.lookup(pincode)
    if not record:
        return []
    pin_state = record.get("state") or ""
    if _states.canonical(pin_state) is None:
        return []  # the directory names no usable state for this pincode
    issues: list[dict[str, Any]] = []
    city_state = _states.city_state(stated_city)
    state_agrees = bool(stated_state) and _states.same_state(stated_state, pin_state)
    is_alias = bool(stated_city) and _city_key(stated_city) in _city_alias_keys(record)
    city_agrees = is_alias or (bool(city_state) and _states.same_state(city_state, pin_state))
    # "Gurgaon, Delhi" with a Haryana pincode: Delhi, Chandigarh and Puducherry
    # are also used as the name of the area around them. When the address
    # names a city that agrees with the pincode, the territory is such a label.
    area_label = stated_state in _states.CITY_STATES and city_agrees
    if stated_state and not state_agrees and not area_label:
        issues.append(
            {
                "code": "pincode_state_mismatch",
                "pincode": pincode,
                "stated": stated_state,
                "from_pincode": pin_state,
            }
        )
    # One word, one issue: "Chandigarh" read as both the state and the city
    # raises the state issue only.
    same_word = bool(issues) and _states.canonical(stated_city) == stated_state
    if (
        city_state
        and not state_agrees
        and not same_word
        and not city_agrees
    ):
        issues.append(
            {
                "code": "pincode_city_mismatch",
                "pincode": pincode,
                "stated": stated_city,
                "stated_city_state": city_state,
                "from_pincode": record.get("city") or "",
                "pincode_state": pin_state,
            }
        )
    return issues


# How much each issue takes off the confidence. A second pincode means the one
# used may be the wrong one of the two.
_ISSUE_PENALTY = {
    "multiple_pincodes": 0.1,
}


# A pincode that contradicts the text halves the confidence, once: either the
# pincode or the text is wrong, and the result follows the pincode.
MISMATCH_CODES = frozenset({"pincode_state_mismatch", "pincode_city_mismatch"})


def _lower_for_issues(confidence: float, issues: list[dict[str, Any]]) -> float:
    if any(issue["code"] in MISMATCH_CODES for issue in issues):
        confidence *= 0.5
    for issue in issues:
        confidence -= _ISSUE_PENALTY.get(issue["code"], 0.0)
    return round(max(confidence, 0.0), 3)


# --- reading the state from the text ---------------------------------------

_COUNTRY_WORDS = frozenset({"india", "bharat"})
# If the word before a trailing state name is one of these, the state name is
# part of another name ("Hotel Rajasthan", "Bank of Maharashtra").
_STATE_NAME_BLOCKERS = frozenset({
    "of", "the", "and", "new", "old", "hotel", "bank", "restaurant", "dhaba", "lodge",
    "bhavan", "bhawan", "house", "niwas", "sadan", "store", "stores", "traders", "sweets",
    "emporium", "school", "college", "university", "club", "society", "apartment",
    "apartments", "tower", "towers", "mini", "little", "sri", "shri", "near", "opposite",
    "behind", "beside",
})
# If the word before a trailing two-letter code is one of these, the code is a
# label ("Block UP", "Tower TN").
_STATE_CODE_BLOCKERS = frozenset({
    "block", "sector", "tower", "wing", "phase", "flat", "plot", "door", "ward", "gate",
    "type", "pocket", "unit", "shop", "room", "house", "building", "no", "number", "road",
    "lane", "street", "cross", "main",
})
_DIRECTION_WORDS = frozenset({"north", "south", "east", "west", "central", "upper", "lower"})
_MAX_STATE_WORDS = max(len(name.split()) for name in _states.CANONICAL_NAMES)


def _retag(text: str) -> dict[str, str] | None:
    text = text.strip(" ,.-")
    if not text:
        return None
    return {"kind": _classify(text) or "plain", "text": text}


def _read_stated_state(tagged: list[dict[str, str]]) -> tuple[str | None, list[dict[str, str]]]:
    """Find the state written in the address and take it out of the segments.

    Returns ``(canonical_state_or_None, remaining_segments)``. Rules, in order:

    1. A segment that is exactly "India" is dropped, as is a trailing "India"
       on the last segment.
    2. A whole segment that is a state name (any spelling the gazetteer knows)
       is the state. If there are several, the last one is used.
    3. Otherwise, the last words of the final segment ("Kolkata West Bengal"),
       unless the word before them makes it another name ("Hotel Rajasthan").
    4. Otherwise, a two-letter code at the very end of the address, in upper
       case or dotted ("Indore MP", "Lucknow, U.P."), or in lower case when the
       segment before it is a city known to be in that state.

    Landmark segments ("Near ...") are never read. Delhi, Chandigarh and
    Puducherry are left in place as the city unless the address also names a
    city the library knows to be in that territory.
    """
    # 1. The country.
    segments: list[dict[str, str]] = []
    for t in tagged:
        if t["kind"] != "landmark" and t["text"].strip(" .").lower() in _COUNTRY_WORDS:
            continue
        segments.append(t)
    eligible = [i for i, t in enumerate(segments) if t["kind"] != "landmark"]
    if eligible:
        last = eligible[-1]
        words = segments[last]["text"].split()
        if (
            len(words) >= 2
            and words[-1].strip(".").lower() in _COUNTRY_WORDS
            and words[-2].lower() != "of"
        ):
            replacement = _retag(" ".join(words[:-1]))
            if replacement:
                segments[last] = replacement

    def keep_as_city(index_to_skip: int, name: str, written: str) -> bool:
        """True when a city-territory name should stay behind as the city."""
        if name not in _states.CITY_STATES or _states.city_state(written) != name:
            return False
        return not any(
            i != index_to_skip and _states.city_state(segments[i]["text"]) == name for i in eligible
        )

    # 2. Whole segments.
    whole = [(i, _states.canonical(segments[i]["text"])) for i in eligible]
    whole = [(i, name) for i, name in whole if name]
    if whole:
        chosen_index, stated = whole[-1]
        drop = {i for i, _ in whole}
        if keep_as_city(chosen_index, stated, segments[chosen_index]["text"]):
            drop.discard(chosen_index)
            segments[chosen_index] = {"kind": "plain", "text": segments[chosen_index]["text"]}
        return stated, [t for i, t in enumerate(segments) if i not in drop]

    if not eligible:
        return None, segments
    last = eligible[-1]
    text = segments[last]["text"]
    words = text.split()

    # 3. The last words of the final segment.
    if segments[last]["kind"] != "building_name":
        for n in range(min(len(words) - 1, _MAX_STATE_WORDS), 0, -1):
            written = " ".join(words[-n:])
            stated = _states.canonical(written)
            if not stated:
                continue
            rest = words[:-n]
            if rest[-1].strip(".").lower() in _STATE_NAME_BLOCKERS:
                break
            if len(rest) == 1 and rest[0].lower() in _DIRECTION_WORDS:
                rest = []  # "South Goa": a district of the state, nothing more
            out = segments[:last]
            replacement = _retag(" ".join(rest))
            if replacement:
                out.append(replacement)
            if keep_as_city(last, stated, written):
                out.append({"kind": "plain", "text": written})
            return stated, out + segments[last + 1 :]

    # 4. A two-letter code at the very end.
    token = words[-1]
    stated = _states.from_code(token) if len(token.replace(".", "")) == 2 else None
    if stated:
        marked = "." in token or token.isupper()
        if len(words) == 1:
            before = [i for i in eligible if i < last]
            if before and (marked or _states.city_state(segments[before[-1]]["text"]) == stated):
                return stated, segments[:last] + segments[last + 1 :]
        elif marked and words[-2].strip(".").lower() not in _STATE_CODE_BLOCKERS:
            out = segments[:last]
            replacement = _retag(" ".join(words[:-1]))
            if replacement:
                out.append(replacement)
            return stated, out + segments[last + 1 :]
    return None, segments


def parse(
    raw: str,
    *,
    latlng: tuple[float, float] | None = None,
    geocode: bool = False,
    transliterate: bool = False,
) -> ParsedAddress:
    """Parse a messy Indian address string into structured components.

    v0.4: pass ``transliterate=True`` to accept native-script input
    (Devanagari, Bengali, Tamil, Telugu, Kannada, Malayalam). Requires the
    optional extra: ``pip install bharataddress[indic]``. ASCII input is a
    no-op even when ``transliterate=True`` — the extras package is not loaded
    unless an Indic script is actually detected.

    ``parse()`` never opens a socket, whatever arguments it is given.

    ``latlng=(lat, lng)``: coordinates the caller already has for the address.
    ``digipin`` is set from them, and only from them; without ``latlng`` it is
    ``None``. Coordinates outside the DIGIPIN bounding box give ``None``.

    ``latitude`` / ``longitude`` are the centroid of the pincode's postal area
    from the embedded directory when it has one: the middle of an area, not
    the position of the address.

    ``geocode``: deprecated and ignored. ``geocode=True`` used to fall back to
    the online OpenStreetMap Nominatim service when the directory had no
    centroid. It no longer makes any network call: the result is identical to
    ``geocode=False``, and a ``FutureWarning`` is emitted (a
    ``DeprecationWarning`` would be hidden by default outside ``__main__``). For an online
    lookup, call ``bharataddress.geocoder.geocode_online()`` yourself.
    """
    if geocode:
        import warnings

        warnings.warn(
            "parse(geocode=True) no longer makes a network call and has no effect: "
            "latitude/longitude come from the offline pincode centroid whether or not it is "
            "passed. Call bharataddress.geocoder.geocode_online() to look an address up online.",
            FutureWarning,
            stacklevel=2,
        )
    if not isinstance(raw, str) or not raw.strip():
        return ParsedAddress(raw=raw or "", cleaned="")

    if transliterate:
        from .preprocessor import transliterate_to_latin
        raw_for_parse, _detected_lang = transliterate_to_latin(raw)
    else:
        raw_for_parse = raw

    cleaned, pin, pincode_issues = preprocess_detail(raw_for_parse)
    out = ParsedAddress(raw=raw, cleaned=cleaned, pincode=pin)
    out.issues.extend(pincode_issues)
    if pin is None:
        for issue in pincode_issues:
            if issue["code"] == "pincode_not_in_directory":
                written = [n for n in issue["values"] if n[0] not in "09"]
                out.unverified_pincode = written[-1] if written else None
    found: list[str] = []

    # Pincode → district/state/city from shipped directory.
    rec = _pincode.lookup(pin)
    if rec:
        out.district = rec["district"] or None
        out.state = rec["state"] or None
        out.city = rec["city"] or None
        out.pincode_city = out.city
        found.append("pincode")
        if out.city:
            found.append("city")
        out.former_districts = _former_districts(rec)
    # A former district written in the address names the district, not a
    # place inside it: it is neither the city nor a locality (whole segments
    # only). The directory's other names of that district count as well (its
    # old spelling, the name before a rename).
    former_keys = frozenset(
        _city_key(other)
        for name in out.former_districts
        for other in (name, *sorted(_states.other_names(out.state, name)))
    )

    segments = _split_segments(cleaned)
    # Each entry: dict(kind=..., text=...). Order is preserved so we can do
    # position-aware assignment (e.g. building_name immediately follows the
    # building number).
    tagged: list[dict[str, str]] = []
    reported = tuple(
        number
        for issue in pincode_issues
        if issue["code"] == "pincode_not_in_directory"
        for number in issue["values"]
    )
    for seg in segments:
        seg_no_pin = _strip_pincode(seg, reported)
        if not seg_no_pin:
            continue
        kind = _classify(seg_no_pin) or "plain"
        if kind == "addressee":
            continue  # Drop "son of Suresh" etc.
        tagged.append({"kind": kind, "text": seg_no_pin})

    # The state as written in the text, read before anything else can discard
    # it. The segment that held it is consumed, so a state name never reaches
    # city or locality.
    stated_state, tagged = _read_stated_state(tagged)
    out.stated_state = stated_state
    alias_keys = _city_alias_keys(rec)
    out.stated_city = _read_stated_city(tagged)
    # An alias of the record's city is read when the gazetteer found no city,
    # or found only a territory name ("Delhi"), which is the city only when no
    # other city is named.
    if alias_keys and (
        out.stated_city is None or _states.canonical(out.stated_city) in _states.CITY_STATES
    ):
        out.stated_city = _read_stated_alias(tagged, alias_keys) or out.stated_city
    # Both readings are kept. With a pincode, state / city / district stay the
    # pincode's; a disagreement is recorded, never resolved silently.
    out.issues.extend(find_contradictions(pin, out.stated_state, out.stated_city))

    as_written = list(tagged)

    # A district-derived city is a fallback. When the record could name no
    # town and the address names one, the town is the city; the record's value
    # stays in pincode_city. Nothing is taken when the text contradicts the
    # pincode: the result then follows the pincode, as before.
    if (
        rec
        and rec.get("city_source") == "district"
        and not any(issue["code"] in MISMATCH_CODES for issue in out.issues)
    ):
        excluded = alias_keys | former_keys | {_city_key(rec.get("city")), _city_key(rec.get("district"))}
        read = _read_text_town(tagged, rec, excluded)
        if read:
            index, kept, written, name = read
            out.stated_city = written
            out.city = name
            rest = _retag(" ".join(tagged[index]["text"].split()[:kept])) if kept else None
            tagged[index : index + 1] = [rest] if rest else []

    out.stated_district = _read_stated_district(
        as_written,
        out.state or stated_state,
        (alias_keys | {_city_key(out.city), _city_key(out.pincode_city)}) - {""} if rec else frozenset(),
    )

    out.street = _read_street(as_written)

    # Pull landmarks out first; they have a clear prefix and are unambiguous.
    landmark_parts = [_extract_landmark(t["text"]) for t in tagged if t["kind"] == "landmark"]
    tagged = [t for t in tagged if t["kind"] != "landmark"]
    if landmark_parts:
        out.landmark = "; ".join(p for p in landmark_parts if p) or None
        if out.landmark:
            found.append("landmark")

    # Pull the first building segment.
    building_idx = next((i for i, t in enumerate(tagged) if t["kind"] == "building"), None)
    if building_idx is None:
        # A number after a label the lead patterns do not know ("Survey No 45").
        for i, t in enumerate(tagged):
            labelled = _NUMBER_LABEL_RE.match(t["text"])
            if labelled:
                out.building_number = labelled.group(1).rstrip("/-")
                rest = _retag(labelled.group(2))
                tagged[i : i + 1] = [rest] if rest else []
            elif _LETTER_NUMBER_RE.match(t["text"]):
                out.building_number = t["text"]
                del tagged[i]
            else:
                continue
            found.append("building")
            break
    if building_idx is not None:
        seg = tagged[building_idx]["text"]
        num, name = _extract_building(seg)
        if num:
            out.building_number = num
        if num or name:
            found.append("building")
        del tagged[building_idx]
        # If extraction left behind a residue, reclassify it. A residue with
        # locality / sub-locality cues should compete for those slots, not be
        # silently planted in building_name. Only keep it as building_name if
        # it actually looks like a building name.
        if name:
            residue_kind = _classify(name) or "plain"
            if residue_kind == "building_name":
                out.building_name = name
            elif residue_kind in ("locality", "sub_locality"):
                tagged.insert(building_idx, {"kind": residue_kind, "text": name})
            elif residue_kind == "plain" and len(name.split()) <= 4:
                # Short plain residue: tentatively a building_name. Long
                # residues from no-comma inputs are usually a whole address
                # tail and should not pollute building_name.
                out.building_name = name

    # If pincode didn't give us a city, take the last "plain" segment as city.
    if not out.city and out.stated_district:
        # A segment marked as a district is not the city. The city is the
        # known one named beside it, or failing that the district's own name.
        marked = [
            i for i, t in enumerate(tagged)
            if t["kind"] == "plain" and _marked_district(t["text"], stated_state) == out.stated_district
        ]
        if marked and marked[-1] == max(i for i, t in enumerate(tagged) if t["kind"] == "plain"):
            for i in reversed(marked):
                del tagged[i]
            for i in range(len(tagged) - 1, -1, -1):
                if tagged[i]["kind"] == "plain" and _states.city_state(tagged[i]["text"]):
                    out.city = tagged.pop(i)["text"]
                    break
            else:
                out.city = out.stated_district
            found.append("city")
    if not out.city:
        for i in range(len(tagged) - 1, -1, -1):
            if tagged[i]["kind"] == "plain" and _city_key(tagged[i]["text"]) not in former_keys:
                out.city = tagged[i]["text"]
                del tagged[i]
                found.append("city")
                break

    # Drop tagged entries that just repeat the city, district, or state names
    # already pulled from the pincode lookup — they're trailing noise, not new
    # locality information.
    def _is_dup(text: str) -> bool:
        t = text.lower().strip()
        for ref in (out.city, out.district, out.state):
            if ref and (t == ref.lower() or t in ref.lower() or ref.lower() in t):
                return True
        # Catch trailing well-known city names that the pincode lookup
        # disagreed with (e.g. user wrote "Kochi" but pincode resolves to
        # "Ernakulam"). These should not leak into the locality slot.
        if t in _KNOWN_CITIES:
            return True
        # Another name of the pincode's city, listed on its record.
        if _city_key(t) in alias_keys:
            return True
        # A district the record's district was part of before a split.
        if _city_key(t) in former_keys:
            return True
        if t in _STATE_ABBREVS:
            return True
        # Catch common typos / misspellings of the lookup city ("kolkatta",
        # "bangalroe", "chenai"). difflib is stdlib, no new dep.
        if out.city and len(t) >= 4:
            ratio = difflib.SequenceMatcher(None, t, out.city.lower()).ratio()
            if ratio >= 0.8:
                return True
            # Phonetic alias check (Bengaluru/Bangalore, Gurugram/Gurgaon, ...)
            from . import phonetic as _phonetic
            if _phonetic.normalise(t) == _phonetic.normalise(out.city):
                return True
        return False

    tagged = [t for t in tagged if not _is_dup(t["text"])]

    # No directory record: the state is the one written in the text, or failing
    # that the state of a well-known city. Set after the duplicate filter so it
    # cannot remove a segment such as "Punjab Road".
    if not rec:
        out.state = stated_state or _states.city_state(out.city)

    # Known-locality lookup: if any remaining segment matches a known
    # post-office / locality name for this pincode, promote it to a
    # high-priority locality_known kind so it wins the locality slot below.
    known = _pincode.known_localities(out.pincode) if out.pincode else []
    if known:
        def _matches(seg_low: str) -> bool:
            for name in known:
                if len(name) < 4:
                    continue
                if name == seg_low or name in seg_low or (
                    len(seg_low) >= 4 and seg_low in name
                ):
                    return True
            return False

        # Only promote a non-plain segment (locality / sub_locality cue) when
        # NO plain segment is available — i.e. the cue is the only candidate
        # for locality and a known name match adds confidence. For plain
        # segments, only promote the EARLIEST plain so we never reorder which
        # plain wins the locality slot.
        plain_indices = [i for i, t in enumerate(tagged) if t["kind"] == "plain"]
        first_plain = plain_indices[0] if plain_indices else None
        for i, t in enumerate(tagged):
            if t["kind"] in ("building", "landmark", "building_name"):
                continue
            if t["kind"] == "plain" and i != first_plain:
                continue
            if not _matches(t["text"].lower()):
                continue
            t["kind"] = "locality_known"

    # Strong building_name cue (towers / apartments / heights / villas /
    # complex / society) — pull the first such segment regardless of position.
    if not out.building_name:
        for i, t in enumerate(tagged):
            if t["kind"] == "building_name":
                out.building_name = t["text"]
                del tagged[i]
                if "building" not in found:
                    found.append("building")
                break

    # Building name fallback: only when the next remaining segment is a plain
    # named token (e.g. "Lodha Altamount") AND there's still something left
    # behind it for locality. Sub_locality / locality cues stay where they are.
    if (
        out.building_number
        and not out.building_name
        and len(tagged) >= 2
        and tagged[0]["kind"] == "plain"
    ):
        out.building_name = tagged[0]["text"]
        del tagged[0]
        if "building" not in found:
            found.append("building")

    # Locality: prefer a "plain" or generic-locality segment over a
    # sub_locality cue (block/sector/road).
    def _take(predicate):
        for i, t in enumerate(tagged):
            if predicate(t):
                return tagged.pop(i)["text"]
        return None

    out.locality = (
        _take(lambda t: t["kind"] == "locality_known")
        or _take(lambda t: t["kind"] == "plain")
        or _take(lambda t: t["kind"] == "locality")
        or _take(lambda t: t["kind"] == "sub_locality")
        or _take(lambda t: t["kind"] == "building_name")
    )
    if out.locality:
        found.append("locality")

    # Sub-locality: PO / Post cues outrank generic sub_locality (village /
    # tehsil / mouza) which in turn outranks locality and plain.
    out.sub_locality = (
        _take(lambda t: t["kind"] == "sub_locality_po")
        or _take(lambda t: t["kind"] == "sub_locality")
        or _take(lambda t: t["kind"] == "locality")
        or _take(lambda t: t["kind"] == "plain")
    )
    if out.sub_locality:
        found.append("sub_locality")
    out.unplaced = [t["text"] for t in tagged]

    # DIGIPIN: populated only when the caller supplies a lat/lng. It is never
    # derived from the pincode centroid here: a centroid is the middle of a
    # postal area, not the address. geocoder.digipin_for_pincode_centroid()
    # gives that value to callers who ask for it.
    if latlng is not None:
        from . import digipin as _digipin

        try:
            out.digipin = _digipin.encode(latlng[0], latlng[1])
        except ValueError:
            out.digipin = None

    # Populate lat/lng from pincode centroid (free, offline).
    if rec and rec.get("latitude") is not None and rec.get("longitude") is not None:
        try:
            out.latitude = float(rec["latitude"])
            out.longitude = float(rec["longitude"])
        except (TypeError, ValueError):
            pass

    city_matches = bool(rec and out.city and rec["city"] and out.city.lower() == rec["city"].lower())
    out.confidence = _confidence(found, city_matches_pincode=city_matches or bool(rec))
    out.confidence = _lower_for_issues(out.confidence, out.issues)
    out.components_found = sorted(set(found))
    return out
