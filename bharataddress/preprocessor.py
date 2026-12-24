"""Preprocessing for Indian address strings.

Steps:
    1. NFKC unicode normalisation
    2. Whitespace + punctuation tidy
    3. Abbreviation expansion (H.No., Opp., Nr., S/O, ...)
    4. Vernacular token normalisation (Ngr -> Nagar, Gully -> Gali, ...)
    5. Pincode extraction: a regex proposes candidates, the embedded
       directory decides (see :func:`find_pincode_candidates`)

The preprocessor is deterministic and offline.
"""
from __future__ import annotations

import json
import re
import unicodedata
from functools import lru_cache
from importlib.resources import files

# Indian PIN: 6 digits, first digit 1-8 (0 and 9 are unallocated by India Post).
# Six digits beginning with 0 or 9 are not matched here; where they are still
# reported as a candidate is described at ``_PIN_UNALLOCATED_RE`` below.
PINCODE_RE = re.compile(r"\b([1-8]\d{5})\b")

# Token splitter that preserves word boundaries while keeping punctuation.
_TOKEN_RE = re.compile(r"[A-Za-z][A-Za-z./]*|\d+|,|-")


# Ordinal suffixes. Directly after a digit these are never abbreviations.
_ORDINAL_SUFFIXES = frozenset({"st", "nd", "rd", "th"})


@lru_cache(maxsize=1)
def _abbreviations() -> dict[str, str]:
    raw = (files("bharataddress.data") / "abbreviations.json").read_text(encoding="utf-8")
    return {k.lower(): v for k, v in json.loads(raw).items()}


from . import language as _language


@lru_cache(maxsize=1)
def _vernacular_legacy() -> dict[str, str]:
    """Deprecated v0.3 flat mapping. Kept only as a safety net for callers that
    invoke ``normalise_vernacular`` without a pincode hint and want the full v0.3
    behaviour. v0.4 routes through ``language.load_mappings`` instead.
    """
    raw = (files("bharataddress.data") / "vernacular_mappings.json").read_text(encoding="utf-8")
    table = json.loads(raw)
    return {k.lower(): v for k, v in table.items() if not k.startswith("_")}


def normalise_unicode(text: str) -> str:
    return unicodedata.normalize("NFKC", text)


def tidy_whitespace(text: str) -> str:
    text = text.replace("\n", ", ").replace("\t", " ")
    text = re.sub(r"\s*,\s*", ", ", text)
    text = re.sub(r"\s+", " ", text).strip()
    text = re.sub(r"(,\s*)+", ", ", text)
    return text.strip(", ").strip()


def expand_abbreviations(text: str) -> str:
    """Expand multi-word abbreviations first, then single tokens."""
    abbr = _abbreviations()
    # Multi-word keys (contain a space) — replace as substrings, case-insensitive.
    multi = {k: v for k, v in abbr.items() if " " in k}
    for k in sorted(multi, key=len, reverse=True):
        text = re.sub(rf"(?i)(?<![A-Za-z]){re.escape(k)}(?![A-Za-z])", multi[k], text)
    # Single-token keys: walk tokens and replace.
    single = {k: v for k, v in abbr.items() if " " not in k}

    def repl(match: re.Match[str]) -> str:
        tok = match.group(0)
        # An ordinal suffix glued to a digit ("3RD", "1st", "21ST.") is not a
        # road/street abbreviation. "nd" and "th" are not abbreviation keys
        # today; they are listed so that they stay safe if one is ever added.
        if (
            tok.rstrip(".").lower() in _ORDINAL_SUFFIXES
            and match.start() > 0
            and text[match.start() - 1].isdigit()
        ):
            return tok
        return single.get(tok.lower(), tok)

    text = re.sub(r"[A-Za-z][A-Za-z./]*", repl, text)
    return text


def normalise_vernacular(text: str, pincode: str | None = None) -> str:
    """Normalise vernacular tokens, language-aware via pincode -> state.

    When ``pincode`` is provided and resolves to a v0.4-supported state, the
    matching language file(s) are layered on top of ``common.json``. When the
    pincode is missing or resolves to no supported language, only ``common.json``
    is applied — preserving the v0.3 default for unknown / English addresses.
    """
    lang_codes = _language.from_pincode(pincode) if pincode else []
    vern = _language.load_mappings(lang_codes)

    def repl(match: re.Match[str]) -> str:
        tok = match.group(0)
        return vern.get(tok.lower(), tok)

    return re.sub(r"[A-Za-z]+", repl, text)


# --- pincode candidates ------------------------------------------------------
#
# A candidate is six ASCII digits, first digit 1 to 8, written contiguously or
# as two groups of three joined by one space or one hyphen, optionally after a
# "PIN" / "Pincode" / "Pin code" label. It may be glued to a word
# ("bangalore560001"). It is never part of a longer run of digits. ``[0-9]`` is
# used throughout because ``\d`` also matches digits of other scripts.
_PIN_CANDIDATE_RE = re.compile(r"(?<![0-9])([1-8][0-9]{2})([ \-]?)([0-9]{3})(?![0-9])")
# Six digits beginning with 0 or 9. India Post allocates no such pincode to a
# civil post office, so this is not returned as one unless it is a directory
# key (the official file lists two Army Postal Service numbers, 900056 and
# 900099). It is a candidate (and so is reported in
# ``pincode_not_in_directory`` and kept out of the text fields) only in
# pincode position. The exact rule:
#
#   1. six contiguous ASCII digits, the first 0 or 9, touching no other digit
#      and no letter other than its label (never spaced, hyphenated or glued
#      to a word);
#   2. the context checks of ``_plausible_pincode`` pass, as for any candidate;
#   3. and either (a) a PIN / Pincode / Postal code label stands directly
#      before it, or (b) no group of digits stands directly before it and
#      nothing follows it to the end of the address except punctuation, a
#      state name and "India" / "Bharat".
#
# Anywhere else such a number is an order number, an amount or part of a
# telephone number, and is left alone.
_PIN_UNALLOCATED_RE = re.compile(r"(?<![0-9])([09][0-9]{5})(?![0-9A-Za-z])")
_DIGIT_GROUP_BEFORE_RE = re.compile(r"[0-9][ \-]+$")
_COUNTRY_WORDS = frozenset({"india", "bharat"})
# The label, looked for in the few characters before a candidate.
_PIN_LABEL_BEFORE_RE = re.compile(
    r"(?<![A-Za-z])(?:pin\s*code|postal\s*code|post\s*code|zip\s*code|pin|zip)"
    r"\s*(?:no\b\.?|number\b)?\s*[:.#=\-]*\s*$",
    re.IGNORECASE,
)
# How far around a candidate the context checks look.
_CONTEXT = 32
# Words that introduce a number which is not a pincode: a flat, an order, an
# amount. Checked against the text just before an unlabelled candidate.
_NOT_A_PIN_LEAD_RE = re.compile(
    r"(?<![A-Za-z])(?:flat|house|h\.?\s*no|plot|door|shop|room|unit|order|invoice|bill|receipt|"
    r"ref|reference|ticket|booking|awb|tracking|consignment|account|a/c|id|rs|inr|amount|#)"
    r"\.?\s*(?:no\b\.?|number\b|id\b|#)?\s*[:.#=\-]*\s*$",
    re.IGNORECASE,
)
_NOT_A_PIN_TAIL_RE = re.compile(r"^\s*(?:/-|rs\b|rupees\b|inr\b|sq\b|sqft\b|kg\b|km\b)", re.IGNORECASE)
# Digit groups directly before / after a candidate, each joined by one space or
# hyphen: "9841 " before "110 001", " 2345" after "411 001".
_DIGITS_BEFORE_RE = re.compile(r"((?:\+?[0-9]+[ \-])+)$")
_DIGITS_AFTER_RE = re.compile(r"^((?:[ \-][0-9]+)+)")
_LETTERS_BEFORE_RE = re.compile(r"([A-Za-z0-9]*)$")
_LETTERS_AFTER_RE = re.compile(r"^([A-Za-z0-9]*)")
# Two-letter state and union-territory codes that people glue to a pincode
# ("UP201301"). Postal and vehicle-registration codes, old and new.
_GLUED_STATE_CODES = frozenset(
    "AN AP AR AS BR CG CH CT DD DL DN GA GJ HP HR JH JK KA KL LA LD MH ML MN MP MZ NL "
    "OD OR PB PY RJ SK TG TN TR TS UA UK UP WB".split()
)


def _digit_count(text: str) -> int:
    return sum(1 for c in text if "0" <= c <= "9")


def _plausible_pincode(before: str, after: str, separated: bool, labelled: bool) -> bool:
    """Context checks that do not need the directory.

    ``before`` and ``after`` are the text around the six digits (the label, if
    any, removed from ``before``). Rejects six digits that the surrounding
    text marks as something else: part of a telephone number written in
    groups, the number after a dialling code, an identifier ("AB560001",
    "INV-2024-560001"), or a flat, order or amount.
    """
    # Digit groups on either side: a telephone number written in groups.
    groups_before = groups_after = ""
    if before and before[-1] in " -":
        chain = _DIGITS_BEFORE_RE.search(before)
        if chain:
            groups_before = chain.group(1)
    if separated and after and after[0] in " -":
        chain = _DIGITS_AFTER_RE.match(after)
        if chain:
            groups_after = chain.group(1)
    if groups_before:
        # A dialling code ("020-", "+91 ") in front: the rest is a phone number.
        if groups_before.startswith(("0", "+")):
            return False
        # "INV-2024-560001": a hyphen-joined run after four or more digits.
        if re.search(r"[0-9]{4,}-$", groups_before):
            return False
    if separated:
        # Written in two groups: neighbouring groups must not make a number
        # of ten or more digits ("9841 110 001", "411 001 2345").
        if 6 + _digit_count(groups_before) + _digit_count(groups_after) >= 10:
            return False

    # Glued to letters on the right ("560001Karnataka", "411001A").
    glued_after = _LETTERS_AFTER_RE.match(after).group(1)
    if glued_after and not (glued_after.isalpha() and len(glued_after) >= 3):
        return False
    if labelled:
        return True

    # Glued to letters on the left. A word of three or more letters is a place
    # name ("bangalore560001"), and two letters that are a state code are a
    # state ("UP201301"). Anything else is an identifier ("AB560001",
    # "X9Z560001"), and so are digits with a word glued on both sides
    # ("Building560001Road").
    glued_before = _LETTERS_BEFORE_RE.search(before).group(1)
    if glued_before:
        if glued_after or not glued_before.isalpha():
            return False
        if len(glued_before) < 3 and glued_before.upper() not in _GLUED_STATE_CODES:
            return False

    if _NOT_A_PIN_LEAD_RE.search(before) or _NOT_A_PIN_TAIL_RE.match(after):
        return False
    return True


def _only_state_and_country_follow(tail: str) -> bool:
    """True when ``tail`` holds nothing but punctuation, a state name and "India"."""
    from . import states as _states  # local import: states does not import this module

    for part in tail.split(","):
        words = part.strip(" .-").split()
        if words and words[-1].strip(".").lower() in _COUNTRY_WORDS:
            words = words[:-1]
        if words and _states.canonical(" ".join(words)) is None:
            return False
    return True


def find_pincode_candidates(text: str) -> list[dict]:
    """Every plausible six-digit pincode candidate in ``text``, in order.

    Each entry is ``{"digits", "start", "end", "labelled", "plain", "valid"}``.
    ``start`` / ``end`` span the candidate including its label. ``plain`` is
    true when it is already six contiguous digits standing on their own.
    ``valid`` is true when the digits are a key of the embedded directory; only
    those are ever returned as a pincode.

    Six digits beginning with 0 or 9 are a candidate only at the end of the
    address or after a PIN label (the rule is written out at
    ``_PIN_UNALLOCATED_RE``). They are never ``valid``.
    """
    from . import pincode as _pincode  # local import: pincode has no dependency on this module

    matches = [(m, False) for m in _PIN_CANDIDATE_RE.finditer(text)]
    matches += [(m, True) for m in _PIN_UNALLOCATED_RE.finditer(text)]
    matches.sort(key=lambda pair: pair[0].start())

    out: list[dict] = []
    for match, unallocated in matches:
        d_start, d_end = match.span()
        before = text[max(0, d_start - _CONTEXT) : d_start]
        after = text[d_end : d_end + _CONTEXT]
        start = d_start
        labelled = False
        if before:
            label = _PIN_LABEL_BEFORE_RE.search(before)
            if label and label.group(0).strip():
                labelled = True
                start = d_start - (len(before) - label.start())
                before = before[: label.start()]
        separated = False if unallocated else bool(match.group(2))
        if not _plausible_pincode(before, after, separated, labelled):
            continue
        if unallocated and not labelled:
            if d_start > 0 and text[d_start - 1].isalpha():
                continue  # glued to a word: only a label may touch it
            if _DIGIT_GROUP_BEFORE_RE.search(before) or not _only_state_and_country_follow(text[d_end:]):
                continue
        digits = match.group(1) if unallocated else match.group(1) + match.group(3)
        glued = (not labelled and d_start > 0 and text[d_start - 1].isalpha()) or (
            d_end < len(text) and text[d_end].isalpha()
        )
        out.append(
            {
                "digits": digits,
                "start": start,
                "end": d_end,
                "labelled": labelled,
                "plain": not (labelled or separated or glued),
                "valid": _pincode.is_valid(digits),
            }
        )
    return out


def select_pincode(candidates: list[dict]) -> tuple[str | None, list[dict]]:
    """Choose the pincode among ``candidates`` and describe what was not chosen.

    Only directory-valid candidates can be chosen, and the last one in the
    address wins, labelled or not. Returns ``(pincode_or_None, issues)`` where
    issues may hold:

    * ``{"code": "multiple_pincodes", "used": ..., "others": [...]}`` when other,
      different directory-valid candidates were present;
    * ``{"code": "pincode_not_in_directory", "values": [...]}`` for six-digit
      numbers that are not directory keys, when no pincode was chosen at all,
      or when such a number is labelled or comes after the chosen one (it is
      then the likelier pincode, and it is unknown).
    """
    valid = [c for c in candidates if c["valid"]]
    issues: list[dict] = []
    chosen: dict | None = None
    if valid:
        chosen = valid[-1]
        others: list[str] = []
        for c in valid:
            if c["digits"] != chosen["digits"] and c["digits"] not in others:
                others.append(c["digits"])
        if others:
            issues.append({"code": "multiple_pincodes", "used": chosen["digits"], "others": others})
    unknown: list[str] = []
    for c in candidates:
        if c["valid"] or c["digits"] in unknown:
            continue
        if chosen is None or c["labelled"] or c["start"] > chosen["start"]:
            unknown.append(c["digits"])
    if unknown:
        issues.append({"code": "pincode_not_in_directory", "values": unknown})
    return (chosen["digits"] if chosen else None), issues


def _rewrite_pincodes(text: str, candidates: list[dict]) -> str:
    """Rewrite directory-valid candidates as six contiguous digits on their own.

    "Gurgaon 122 001", "Gurgaon122001" and "Gurgaon, PIN: 122-001" all become
    "Gurgaon 122001", so the rest of the pipeline sees one form. A candidate
    that is already in that form is left exactly as written. A labelled number
    that is not in the directory is rewritten too ("PIN 499999" becomes
    "499999"), so that its label does not stay behind as a word of the address.
    """
    for c in reversed(candidates):
        if not c["plain"] and (c["valid"] or c["labelled"]):
            text = text[: c["start"]] + " " + c["digits"] + " " + text[c["end"] :]
    return text


def extract_pincode(text: str) -> str | None:
    """The pincode in ``text``, or ``None``.

    Six digits are returned only if they are a key of the embedded directory.
    See :func:`find_pincode_candidates` for the accepted written forms and
    :func:`select_pincode` for the choice among several.
    """
    text = tidy_whitespace(_strip_phones(normalise_unicode(text)))
    return select_pincode(find_pincode_candidates(text))[0]


# Strip phone-number annotations ("Ph: 98765...", "Phone: 022-1234..."). These
# are never address components and the bare "Ph" token previously expanded to
# "phase", which then leaked into sub_locality.
_PHONE_RE = re.compile(
    r"\b(?:ph|phone|tel|telephone|mob|mobile|contact)\b[\s.:#-]*\+?\d[\d\s./-]*",
    re.IGNORECASE,
)
_PHONE_TAIL_PIN_RE = re.compile(r"^(?P<phone>.*[0-9])[ ]+(?P<pin>[1-8][0-9]{2}[ \-]?[0-9]{3})(?P<rest>[\s./-]*)$", re.DOTALL)


def _strip_phones(text: str) -> str:
    """Remove labelled phone numbers, keeping a pincode written straight after one.

    The phone pattern runs on through digits, spaces and hyphens, so in
    "Mob 9876543210 411001" it would swallow the pincode. When the swallowed
    text ends in a directory-valid pincode and what precedes it is still a
    whole phone number (8 to 13 digits), the pincode is put back.
    """
    from . import pincode as _pincode

    def repl(match: re.Match[str]) -> str:
        tail = _PHONE_TAIL_PIN_RE.match(match.group(0))
        if tail:
            digits = re.sub(r"[^0-9]", "", tail.group("pin"))
            if 8 <= _digit_count(tail.group("phone")) <= 13 and _pincode.is_valid(digits):
                return " " + tail.group("pin") + tail.group("rest")
        return " "

    return _PHONE_RE.sub(repl, text)


# Strip leftover "Pincode -" / "Pin Code:" labels — the pincode itself is
# already extracted by regex, the label only confuses the segmenter.
_PIN_LABEL_RE = re.compile(r"\bpin\s*code\b\s*[:#-]*\s*", re.IGNORECASE)


# --- v0.4: opt-in script transliteration --------------------------------------

# Unicode block ranges for the six v0.4 scripts. The first non-ASCII char in the
# input picks the script. ITRANS is the chosen Latin target scheme — ASCII-only,
# no diacritics, readable to Indian developers reviewing gold rows.
_SCRIPT_BLOCKS: tuple[tuple[int, int, str, str], ...] = (
    (0x0900, 0x097F, "DEVANAGARI", "hi"),
    (0x0980, 0x09FF, "BENGALI", "bn"),
    (0x0B80, 0x0BFF, "TAMIL", "ta"),
    (0x0C00, 0x0C7F, "TELUGU", "te"),
    (0x0C80, 0x0CFF, "KANNADA", "kn"),
    (0x0D00, 0x0D7F, "MALAYALAM", "ml"),
)

_INDIC_INSTALL_HINT = (
    "indic-transliteration is required for transliterate=True. "
    "Install with: pip install bharataddress[indic]"
)


def _detect_script(text: str) -> tuple[str, str] | None:
    """Return (sanscript_scheme_name, language_code) for the first non-ASCII
    char that lands in a supported Indic block, or None if the text is ASCII /
    unsupported.
    """
    for ch in text:
        cp = ord(ch)
        if cp < 0x80:
            continue
        for lo, hi, scheme, lang in _SCRIPT_BLOCKS:
            if lo <= cp <= hi:
                return scheme, lang
        # First non-ASCII char isn't in a supported block — give up rather than
        # scanning further. Mixed-script handling is out of scope for v0.4.
        return None
    return None


def transliterate_to_latin(text: str) -> tuple[str, str | None]:
    """Transliterate native-script Indic text to Latin (ITRANS scheme).

    Returns ``(latin_text, detected_lang_code)``. If the input is already ASCII
    or its first non-ASCII char isn't in one of the six v0.4 supported blocks,
    returns ``(text, None)`` *without* importing ``indic_transliteration`` — the
    extras dependency is only loaded when actually needed.

    Raises ``ImportError`` with the install hint if the extras package is not
    installed and the input requires transliteration.
    """
    detected = _detect_script(text)
    if detected is None:
        return text, None
    scheme_name, lang = detected
    try:
        from indic_transliteration import sanscript  # type: ignore[import-not-found]
    except ImportError as exc:
        raise ImportError(_INDIC_INSTALL_HINT) from exc
    source_scheme = getattr(sanscript, scheme_name)
    latin = sanscript.transliterate(text, source_scheme, sanscript.ITRANS)
    return latin, lang


def preprocess_detail(text: str) -> tuple[str, str | None, list[dict]]:
    """Return ``(cleaned_text, pincode_or_None, pincode_issues)``.

    The pincode is extracted *before* vernacular normalisation so that
    ``normalise_vernacular`` can pick the right per-language mapping file via
    pincode -> state -> language. In ``cleaned_text`` every directory-valid
    pincode is written as six contiguous digits, whatever form the input used.
    ``pincode_issues`` is described in :func:`select_pincode`.
    """
    text = normalise_unicode(text)
    text = _strip_phones(text)
    text = tidy_whitespace(text)
    candidates = find_pincode_candidates(text)
    pin, issues = select_pincode(candidates)
    text = _rewrite_pincodes(text, candidates)
    text = _PIN_LABEL_RE.sub(" ", text)
    text = tidy_whitespace(text)
    text = expand_abbreviations(text)
    text = normalise_vernacular(text, pincode=pin)
    text = tidy_whitespace(text)
    return text, pin, issues


def preprocess(text: str) -> tuple[str, str | None]:
    """Return ``(cleaned_text, pincode_or_None)``. See :func:`preprocess_detail`."""
    cleaned, pin, _issues = preprocess_detail(text)
    return cleaned, pin
