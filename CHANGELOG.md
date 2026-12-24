# Changelog

All notable changes to `bharataddress` are recorded here.

## Unreleased (0.6.0 in preparation)

Built on the unreleased 0.5.0 work below. The version number is not bumped.
This section lists the extraction and contradiction work only.

### Changed (behaviour a current user can notice)
- **Six digits are a pincode only if they are a key of the embedded
  directory.** A six-digit number that is not in the directory used to be
  returned in `pincode`; it is now `None`, and the number is reported in a
  `pincode_not_in_directory` issue. A real pincode missing from the bundled
  directory is therefore no longer returned.
- **Pincodes written in other forms are extracted**: two groups of three
  (`122 001`), hyphenated (`122-001`), after `PIN` / `Pincode` / `Pin code` /
  `Pin No.` with any separator, and glued to the word or state code before
  them (`bangalore560001`, `UP201301`). In `cleaned` the pincode is written
  as six contiguous digits.
- **Some six-digit numbers are no longer candidates** even when they are
  directory keys: digits after a dialling code, groups that form a telephone
  number, an identifier (`AB560001`, `INV-2024-560001`, digits with a word
  glued on both sides), and a number introduced as a flat, order, invoice or
  amount.
- **Several pincodes in one address are reported.** The last one is used, as
  before; the others are recorded in a `multiple_pincodes` issue and the
  confidence drops by 0.10. Because spaced, hyphenated, labelled and glued
  forms now count, "the last one" can be a different number than before.
- **A labelled phone number no longer swallows a pincode** written straight
  after it (`Mob 9876543210 411001`).
- **No pincode: `state` is now filled** from a state name, old name, spelling
  or end-of-address code written in the text (as the current official name),
  or failing that from a well-known city. It used to be `None`, with the state
  name in `city`. A trailing `India` is dropped instead of becoming the city
  or locality.
- **With a pincode, a state name written in the address no longer lands in
  `locality`.**
- **A pincode that contradicts the stated state or city halves `confidence`**
  and raises `pincode_state_mismatch` / `pincode_city_mismatch`. `state`,
  `city` and `district` still hold the pincode's values: the caller must
  check `issues`. The library does not decide which side is wrong.
- **`is_deliverable` is stricter.** It is true exactly when the pincode is a
  key in the embedded directory and a city and a state are present. A pincode
  outside the directory used to count. It remains a completeness check and
  says nothing about real-world delivery.
- `validate()` reports the issues above, lowers the `state`, `city` and
  `pincode` field scores on a contradiction, and compares the stated state
  and city with the directory itself, so it now works on `parse()` output
  (it used to compare the pincode's state with itself).

### Added
- `ParsedAddress.issues` (list of dicts with a stable `code`),
  `ParsedAddress.stated_state` and `ParsedAddress.stated_city`. All three are
  in `to_dict()`. Existing fields keep their names, types and order.
- `validate()["issue_details"]`: the structured issues. `issues` stays a list
  of sentences.
- `bharataddress.states`: `canonical()`, `from_code()`, `same_state()`,
  `city_state()`, `CANONICAL_NAMES`, `CITY_STATES`.
- `preprocessor.find_pincode_candidates()`, `select_pincode()` and
  `preprocess_detail()`. `preprocess()` and `extract_pincode()` keep their
  signatures.
- `parser.find_contradictions()`.

### Tests
- `tests/test_pincode_extraction.py` (table of written forms and
  non-pincodes), `tests/test_state_gazetteer.py`,
  `tests/test_contradictions.py`, a mutation suite generated from the
  directory (`tests/test_contradiction_mutations.py`: 389 of 400 swapped
  pincodes flagged, 0 of 400 originals flagged) and
  `tests/test_readme_examples.py`, which runs the marked README examples.
- The known-defect tests for C1, C4 and M6 pass and have lost their markers.

### Known limits
- A wrong pincode in the same state as the right one is not detected.
- `Delhi`, `Chandigarh` or `Puducherry` written for a place just outside the
  territory raises a state issue unless the address also names a city that
  agrees with the pincode (`Gurgaon, Delhi` raises nothing; `Panchkula,
  Chandigarh` with a Haryana pincode is flagged).
- Andhra Pradesh / Telangana and Jammu and Kashmir / Ladakh are treated as
  the same state when comparing, because the bundled directory still files
  some pincodes under the earlier state.
- With no pincode the state uses the official name (`Odisha`, `Puducherry`);
  with a pincode it is the directory's string, which for a few territories is
  an older spelling. Compare with `states.same_state`.
- Digits written in an Indian script (Devanagari and others) are not read as
  a pincode by default.

## Unreleased (0.5.0 in preparation)

Built on the 0.4.1 code. The version number is not bumped yet, and this
section lists only what is done so far.

### Behaviour changes
Read these before upgrading if you use DIGIPIN, `geocode=True`, or the
`digipin` field of a parsed address.

1. **`digipin.encode()` returns ten continuous characters.** `39J429L4TK`,
   not `39J-429-L4TK`. India Post's DIGIPIN v2.0.0 revision (May 2026) defines
   the code as a continuous 10-character identifier and does not permit
   hyphens. The characters are the same; only the separators are gone.
   `reverse_geocode()["digipin"]` and `ParsedAddress.digipin` change with it.
   If you compare new output with stored hyphenated values, pass both through
   `digipin.canonical()`. If you sliced on the hyphens, use
   `digipin.format_display()`, which gives the one display grouping the
   standard permits, `39J 429L 4TK` (3-4-3 with spaces).
2. **`digipin.decode()` and `digipin.validate()` accept exactly three forms**,
   in any letter case, ignoring surrounding whitespace: `XXXXXXXXXX`,
   `XXX XXXX XXX`, and the legacy `XXX-XXX-XXXX` (input only). Hyphens used to
   be stripped wherever they appeared, so strings such as `39J4-29L4TK` or
   `-39J429L4TK` were accepted; they now raise `ValueError` / return `False`.
   Error messages are reworded and all begin `invalid DIGIPIN:`.
3. **`parse()` no longer fills `digipin` from the pincode centroid.** It is
   `None` unless you pass `latlng=`. A centroid is the middle of a postal area,
   not the address, and a ten-character DIGIPIN implied a precision that did
   not exist. The `parsed_digipin` column of `parse_csv()` and the `digipin`
   key of `to_dict()` and of the CLI's JSON are therefore empty by default.
   The old value is available from
   `geocoder.digipin_for_pincode_centroid(pincode)`.
4. **`latitude` and `longitude` are unchanged.** `parse()` still fills them
   from the pincode centroid, and `pincode.coordinates()`, `geocode()` and the
   `pincodes.json` keys behave as before.
5. **`parse()` never opens a socket, under any argument.**
   `parse(geocode=True)` used to send address text to the public OpenStreetMap
   Nominatim service when the pincode had no centroid. It is still accepted,
   now has no effect, and emits a `DeprecationWarning`. If you relied on it,
   `latitude` / `longitude` will be `None` for those addresses until you call
   `geocoder.geocode_online(parsed)` yourself.
6. **`geocode(parsed, online=True)` is offline too.** Same treatment: accepted,
   no effect, `DeprecationWarning`. `geocoder.geocode_online()` is the only
   function in the package that can make a network call. Its docstring says
   what is sent and to whom, and links the service's usage policy.
7. **A failed online lookup is no longer cached.** Before, a timeout or any
   other transport error was stored as "no result" for 30 days. Now only a
   definitive empty answer from the service is. Cache rows without
   coordinates written by earlier versions cannot be told apart from failures
   and are ignored, so the first lookup of such an address after upgrading
   goes to the service again. No cache file needs deleting.
8. **`import bharataddress` no longer loads `socket`, `ssl`, `http.client`,
   `urllib.request` or `sqlite3`.** They are imported inside
   `geocode_online()`. Code that reached `bharataddress.geocoder.urllib` will
   not find it.

### Fixed
- Ordinals are no longer rewritten as road and street. `3RD CROSS` used to
  become `3road CROSS` and `1ST MAIN` `1street MAIN`, because `rd` and `st`
  were expanded as abbreviations even when glued to a digit. `st`, `nd`, `rd`
  and `th` directly after a digit are now left alone, in any case and with or
  without a trailing dot. Genuine abbreviations (`MG Rd`, `Park St`,
  `St. Mary's Road`, `12 Rd No 3`) expand exactly as before. If you mask
  ordinals before calling `parse()`, you can stop.
- The online geocoder's User-Agent named version 0.3.0; it now carries the
  installed version.
- Docstrings that said "no network" about code that could make a network
  call, and the reverse.

### Added
- `pincode.iter_records()`: yields `(pincode, record)` for every entry of the
  embedded directory. Each record is a copy.
- `pincode.coordinates(pincode)`: `(latitude, longitude)`, or `None` when the
  pincode is unknown or the directory has no coordinates for it.
- `pincode` is listed in the package's `__all__`.
- The private `pincode._table()`, the path `bharataddress/data/pincodes.json`
  and its `latitude` / `longitude` keys are unchanged and now covered by tests.
- README section "Pincode table: every record, and coordinates".
- `digipin.canonical()` and `digipin.format_display()`.
- `geocoder.digipin_for_pincode_centroid()` and `geocoder.geocode_online()`
  (the latter also importable from the package root).
- `docs/DIGIPIN_SPEC.md` rewritten: it described a design that was never
  built. It now records the v2.0.0 format, the upstream commit it was read
  from, the official vectors and where upstream contradicts itself.
- Tests: the official DIGIPIN vectors and a 2,500-point round trip
  (`tests/test_digipin_v2.py`); `parse()` with the socket layer blocked over
  every combination of its arguments, and a source scan that confines
  network-capable imports to one function (`tests/test_no_network.py`).

### Tests and tooling
- CI workflow (Python 3.10 to 3.14, plus the optional extras), a
  zero-dependency install check, known-defect tests (strict xfail, each pinned
  to a measured baseline), directory baseline tests, a packaging-manifest test,
  a held-out scoring harness that ships no data, and `docs/TESTING.md`.
- The regression gate on the 200-row set no longer gates `state`, `district`
  or `city`: those labels were realigned to the project's own pincode table,
  so the gate was circular. It still gates the other six fields.

## v0.4.1 — December 2026

Attribution and honesty release. **No code change and no data change**: the
parser and every file under `bharataddress/data/` are identical to 0.4.0.

Releases 0.2.2, 0.3.0 and 0.4.0 shipped without the notices listed below.

### Added (notices)
- `NOTICE` and `DATA_LICENSES.md`, in the repository, the sdist and the wheel.
- `LICENSES/ODbL-1.0.txt` and `LICENSES/Apache-2.0-digipin.txt`.
- OpenStreetMap attribution for the pincode coordinates (the `latitude` and
  `longitude` fields of `pincodes.json`), which are derived from OpenStreetMap
  data and are available under the ODbL 1.0. © OpenStreetMap contributors.
- A statement that the other pincode fields and `localities.json` come from
  community-maintained copies of India Post data whose own licence is unstated.
- The upstream attribution header on `bharataddress/digipin.py` (comment
  only). The module is a port of India Post's Apache-2.0 reference
  implementation and stays under that licence.
- README sections "Status" and "Licence and data attribution".

### Changed (metadata only)
- Licence metadata is now the SPDX expression
  `MIT AND Apache-2.0 AND ODbL-1.0` with `license-files`; the
  `License :: OSI Approved :: MIT License` classifier is removed. The
  expression cannot represent the data whose licence is unstated; see
  `DATA_LICENSES.md`.
- Build requirement raised from `setuptools>=68` to `setuptools>=77`,
  which supports those fields. This affects building from source
  only.
- Version string.

### Withdrawn (claims)
- "MIT. Use it for anything" and "public domain via data.gov.in".
- All accuracy figures and the comparison table: they were measured against
  the project's own data.
- Size, speed, pincode-count and test-count figures.
- "Zero network calls" and "offline" stated without qualification:
  `parse(geocode=True)` makes a network call.
- Roadmap, "enforced in CI", and example output that this version does not
  produce.
- Corrections to licence statements in `tests/data/SOURCES.md` and
  `CONTRIBUTING.md`, and to this changelog's 0.4.0 entry.

## v0.4.0 — 2026-04-09

The multilingual / vernacular release.

### Added
- **Opt-in transliteration shim** for 6 Indic scripts: Devanagari (hi),
  Bengali (bn), Tamil (ta), Telugu (te), Kannada (kn), Malayalam (ml).
  Install via `pip install bharataddress[indic]` and pass
  `parse(addr, transliterate=True)` (Python API) or
  `bharataddress parse --transliterate "<addr>"` (CLI). The optional
  extras pull in `indic-transliteration`. Core
  install remains zero-dependency.
- **Per-language vernacular mappings** under `bharataddress/data/mappings/`.
  409 total entries across 7 files: `common.json` (161 pan-Indian terms)
  plus per-language overlays for hi/ta/te/kn/bn/ml. The matcher resolves
  pincode → state → language code at preprocess time and only loads the
  relevant overlay. Common.json always wins.
- **Per-language F1 in `scripts/evaluate.py`**. The report grows a new
  additive `per_language` block keyed by language code, each carrying its
  own `total`, `exact_match`, `exact_match_rate`, and `per_field` (same
  shape as the top-level block). Failures gain a `language` tag. The
  evaluator auto-routes native-script gold rows through
  `parse(transliterate=True)` based on Unicode block detection — no
  per-row flag needed. Single-language eval is byte-identical to v0.3
  output.
- **Tier B candidate scraper** at `scripts/build_gold_tier_b.py`. Pulls
  open data from OSMNames (Latin regional rows) and the Overpass
  API (native-script rows for the 6 supported scripts). Output is
  gitignored and hand-promoted. Includes exponential backoff on HTTP
  429/504 and a `--langs`/`--append` workflow for partial retries.
- **Pincode dataset sanity check** at `scripts/crosscheck_pincodes.py`.
  Fully offline internal consistency report — buckets pincodes by 3-digit
  prefix and flags any prefix that maps to 3+ states. Sanity log, not a
  gate. Output: `reports/pincode_crosscheck.md`.
- **`tests/data/SOURCES.md`** documenting provenance, licences, and the
  AI4Bharat / BSTD rejection rationale for v0.4 gold sources.

### Changed
- `preprocess()` now extracts the pincode **before** vernacular
  normalisation, so the language-aware matcher can pick the correct
  per-language overlay from the start.
- `bharataddress.data` package data now includes `mappings/*.json`.
- `parse()` accepts a new `transliterate: bool = False` keyword argument.
  When `True`, native-script input is transliterated to ITRANS Latin
  before parsing; the original string is preserved on `ParsedAddress.raw`,
  the Latin form on `ParsedAddress.cleaned`. Default behaviour is
  unchanged.

### Architectural constraints (still binding)
- Core import works without `indic-transliteration` installed; the
  optional extras only load on demand. Locked by `tests/test_no_indic_dep.py`.
- v0.3 English regression gate: every per-field F1 on `gold_200.jsonl`
  must stay within ±0.02 of the v0.3.0 baseline. Locked by
  `tests/test_en_regression_gate.py` against `tests/data/v03_baseline.json`.

### Tests
162 tests passing. New tests:
`test_no_indic_dep.py`, `test_no_network_v04.py`, `test_en_regression_gate.py`,
`test_language_mapping.py`, `test_vernacular_coverage.py`,
`test_transliteration.py`, `test_evaluate_per_language.py`,
`test_cli_transliterate.py`.

## v0.3.0 — 2026-04
- Phonetic alias matching + Nominatim online geocoding (opt-in).

## v0.2.2
- Pincode directory rebuild, README PyPI badge.
