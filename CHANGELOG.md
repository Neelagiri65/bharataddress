# Changelog

All notable changes to `bharataddress` are recorded here.

## Unreleased (0.5.0 in preparation)

Built on the 0.4.1 code. The version number is not bumped yet, and this
section lists only what is done so far.

### Fixed
- Ordinals are no longer rewritten as road and street. `3RD CROSS` used to
  become `3road CROSS` and `1ST MAIN` `1street MAIN`, because `rd` and `st`
  were expanded as abbreviations even when glued to a digit. `st`, `nd`, `rd`
  and `th` directly after a digit are now left alone, in any case and with or
  without a trailing dot. Genuine abbreviations (`MG Rd`, `Park St`,
  `St. Mary's Road`, `12 Rd No 3`) expand exactly as before. This is the only
  parser behaviour change. If you mask ordinals before calling `parse()`, you
  can stop.

### Added
- `pincode.iter_records()`: yields `(pincode, record)` for every entry of the
  embedded directory. Each record is a copy.
- `pincode.coordinates(pincode)`: `(latitude, longitude)`, or `None` when the
  pincode is unknown or the directory has no coordinates for it.
- `pincode` is listed in the package's `__all__`.
- The private `pincode._table()`, the path `bharataddress/data/pincodes.json`
  and its `latitude` / `longitude` keys are unchanged and now covered by tests.
- README section "Pincode table: every record, and coordinates".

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
