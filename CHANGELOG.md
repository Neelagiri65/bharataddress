# Changelog

All notable changes to `bharataddress` are recorded here.

## Unreleased (0.6.0 in preparation)

Built on the unreleased 0.5.0 work below. The version number is not bumped.
This section lists the extraction and contradiction work, and four
follow-ups to it and to the 0.5.0 work (marked "follow-up").

### Data: the pincode directory is rebuilt from the official file

`bharataddress/data/pincodes.json` and `localities.json` are now built by
`scripts/directory/build.py` from the *All India Pincode Directory* of the
Department of Posts, downloaded from data.gov.in on 2026-12-24 (165,627 post
office rows, 19,586 pincodes; date of publication not recorded). District
names were reconciled with the *LGD - Districts* list of the Ministry of
Panchayati Raj (785 districts, same day). The earlier table came from two
community copies with no stated licence. Method: `docs/DIRECTORY_BUILD.md`.

| | Before | After |
|---|---|---|
| Pincodes (keys) | 26,711 | 19,486 (18,971 kept, 7,740 removed, 515 added) |
| State strings | 39, with `Null`, `Chattisgarh`, `Pondicherry`, `Lakshdweep`, `Andaman Nicobar`, `Jammu & Kashmir`; no Ladakh | the 36 current names |
| Pincode prefix that contradicts the state | 329 (318 of prefix 50 under Andhra Pradesh) | 3, all allow-listed |
| (state, district) labels | 724, 76 near-duplicate pairs | 745, none absent from the LGD list |
| Pincodes with coordinates | 16,459 (61.6%), derived from OpenStreetMap | 19,353 (99.3%), from the postal file |
| Post office names | 57,384 | 165,457 |
| Distinct `city` values | 2,581 | 823 |
| `pincodes.json` / `localities.json` | 4.27 MB / 2.57 MB | 5.63 MB / 2.26 MB |
| Wheel | 1.79 MB | 2.10 MB |

- New keys on a record: `city_source` (always), `city_aliases` (3,010
  records), `towns` (189 records: towns with a head post office at the
  pincode that are not its `city`), `districts` (1,173) and `ambiguous` (920) for pincodes that span
  districts, `former_districts` (542).
- Five pincodes are mislabelled in the official file and corrected by a
  reviewed override: 334002 (Rajasthan / Bikaner), 384316 (Gujarat /
  Mahesana), 612906 (Tamil Nadu / Ariyalur), 799001 (Tripura / West Tripura)
  and 504346 (Telangana; its district, Adilabad, is the plurality of its
  neighbours, not a verified value, and the record is flagged `ambiguous`).
- 100 pincodes of the official file are left out: no row of theirs has a
  usable state or district.
- `bharataddress/data/SOURCES.json` is new: source, licence, retrieval date
  and SHA-256 of every bundled data file.
- **Not done:** build gate 12 (agreement with a pincode-level LGD reference)
  has never been run, because no such reference was available. Eleven of the
  twelve gates pass. The build tool still prints "NOT RELEASE-READY" for that
  reason; the data ships by the owner's decision.

**Behaviour changes you will notice**

- **7,740 pincodes no longer resolve.** They are not in the official file. A
  six-digit number that is not a key is not returned as the pincode (see
  below), so addresses with those pincodes now get `pincode: None` and a
  `pincode_not_in_directory` issue.
- **The directory's `city` is coarser.** It is one of twelve mapped cities, the town of the
  pincode's head office, or otherwise the district name (18,323 of 19,486
  records). The earlier table often had a post office area or a town there.
  `Sohna 122103` now answers `Gurugram`. Where the record has only the
  district name and the address names a town the directory knows, `parse()`
  returns the town (next section).
- **Current city names.** `Bengaluru` (was `Bangalore`), `Gurugram` (was
  `Gurgaon`), `Delhi` for every Delhi pincode (was `New Delhi`, `South Delhi`,
  `West Delhi` and similar),
  `Prayagraj`, `Mysuru`, `Belagavi` and so on. The old name is in the
  record's `city_aliases`; written in an address it agrees with the pincode,
  and `stated_city` keeps what was written.
- **District names were reconciled with the LGD list** (31 take its
  spelling; the others keep the postal file's): `Ahmedabad` (the postal file writes
  `Ahmadabad`), `North 24 Parganas`, `Bengaluru Urban`, `Chhatrapati
  Sambhajinagar`, `Dharashiv`, `Khandwa (East Nimar)`. Districts created by a
  split are returned as the current district (`Anakapalli`, `NTR`, `Tirupati`)
  with the parent in `former_districts`.
- **State names are the 36 current ones**: `Puducherry`, `Lakshadweep`,
  `Jammu and Kashmir`, `Andaman and Nicobar Islands`, `Dadra and Nagar Haveli
  and Daman and Diu`, `Ladakh` for its own pincodes, `Telangana` for all of
  prefix 50. Code that compares `state` with the old strings needs
  `states.canonical()`.
- **Coordinates changed** for every pincode that had them (the centroid of
  122001 is now 28.46035, 77.02163), and 19,353 pincodes have them where
  16,459 did. `digipin_for_pincode_centroid()` changes with them.
- **Two Army Postal Service pincodes resolve**: 900056 and 900099, as the
  official file lists them. No other number beginning with 9 does.
- `validate()` accepts an alias of the record's city as the same city, and
  an old label or spelling of the record's state (`Pondicherry`, `Jammu &
  Kashmir`, `Orissa`; Andhra Pradesh on a Telangana pincode) as the same
  state.
- `language.from_state()` is new; the language lookup works for old and
  current state names (it returned nothing for Puducherry and Lakshadweep
  pincodes under the new names).
- The well-known-city gazetteer reads `city_aliases`. Ten names that are a
  district in one state and a town in another (`Udaipur`, `Sagar`, `Patan`,
  `Ramgarh`, `Raigarh`, `Rajgarh`, `Pali`, `Sultanpur`, `Fatehabad`,
  `Maharajganj`) are listed as shared and give no state. That list was
  written by hand.
- **The gazetteer knows different city names.** It is built from the
  directory's `city` column. Of the 595 names it knew, 181 are gone (towns
  and old spellings that were city values of the earlier table, such as
  `Agartala`, `Bhuj`, `Davanagere`) and 319 district and alias names are
  new; it knows 733. With no pincode, an address that names one of the 181
  and no state gets no state.

**Measured, not tuned**

- Public 200-row set (`scripts/evaluate.py`): city F1 0.979 to 0.682 and
  district F1 0.971 to 0.660. The state, district and city labels of that set
  were aligned to the old table, so these two figures measure the distance
  between the tables, not accuracy; no label was changed. State 0.997
  unchanged; pincode 1.000 to 0.997 (one row's pincode is not in the official
  file); locality 0.807 to 0.835; sub_locality 0.481 to 0.541; the other
  three unchanged. The regression gate reads the six non-administrative
  fields and passes without a change to its stored baseline.
- **Held-out set (4,566 rows, labels made by a language model; never tuned
  against; `scripts/heldout/score.py`). District results fell on the strict
  track and rose on the lineage track:**

  | Canonical district recall | Before | After |
  |---|---|---|
  | all rows | 0.564 | 0.398 |
  | bank rows | 0.390 | 0.509 |
  | company-registry rows | 0.904 | 0.179 |

  | Lineage-compatible district recall | Before | After |
  |---|---|---|
  | all rows | 0.626 | 0.830 |
  | bank rows | 0.483 | 0.762 |
  | company-registry rows | 0.908 | 0.963 |

  The lineage track counts a district and the district it was split from as
  a match. On the registry rows the table now answers with a district
  created by a split where the label has the district it was split from;
  that reading comes from the aggregates (strict 0.179, lineage 0.963), not
  from looking at rows. Lenient city recall on registry rows fell from 0.900
  to 0.453, the effect of the coarser `city`. Pincode F1 0.997 to 0.999;
  canonical state F1 0.988 unchanged. Section 11 of
  `docs/DIRECTORY_BUILD.md` says district recall on the rows a pincode-level
  LGD reference confirms must not fall; that figure cannot be computed
  without the reference, and the strict all-rows figure did fall.
- Speed on the 200 public inputs, old and new trees run alternately on a
  loaded machine: 4,091 to 4,500 addresses per second before, 3,897 to 4,116
  after.
- Mutation suite: mismatch raised on 399 of 400 swapped addresses (389
  before) and on 0 of 400 originals (0 before).
- Licence: the directory is published under the Government Open Data License
  - India. The licence page could not be fetched for this release, so its
  text is not bundled; see `DATA_LICENSES.md`. No bundled file derives from
  OpenStreetMap any more; the licence expression is `MIT AND Apache-2.0 AND
  LicenseRef-GODL-India`.

### `city`: a district name gives way to a town the address names

With the rebuilt directory `parse()` returned the district name as `city`
for most pincodes even when the address named the town (`Silchar` written,
`Cachar` returned).

- **Parser.** When the record's `city_source` is `"district"` and the address
  names a town, `city` is the town; `stated_city` keeps the address's
  spelling. A town is a town of the record's district in the directory, or a
  city the library places in the record's state that is not one of the
  pincode's own post office names. It is read as a whole plain segment (a
  city known only by its state must be the last segment) or as the last one
  or two words of the last segment, after a trailing district name. Not taken: the district
  or another name of it, a former district, a state, building and landmark
  segments, segments that read as a street or locality, and names the directory does not know as towns. Not applied to
  `metro_map` or `head_office` records, to records without `city_source`, or
  when the address contradicts the pincode (the mismatch issues are raised
  exactly as before and `city` stays the record's). An address that names no
  town parses as before. README, "`city`: the directory's value and the town
  in the text".
- **New field `ParsedAddress.pincode_city`** (appended last, in `to_dict()`):
  the record's `city`, always. `parse_csv` / `parse_dataframe` append a last
  column `parsed_pincode_city`. `validate()` no longer reports such a town
  as a city mismatch (field score 0.8).
- **New record key `towns`** and `pincode.district_towns(state, district)`.
  The build lists a head office's name on its pincode's record when the
  record's city does not come from the metro map, the name is not the city or
  an alias, and no other head office shares the pincode's first four digits:
  189 of the 318 head offices on district-derived records that do not
  already carry their record's city (build script 1.5.0; gate 11 checks the
  key).
- **Gazetteer.** `states.city_state` also knows a town with a head post
  office (a `head_office` city or a `towns` entry) with fewer than five
  pincodes, unless a post office of another state bears the same name. Of
  the 181 names the gazetteer lost when the directory was rebuilt, 31 are
  known again (`Agartala`, `Guwahati`, `Silchar`, `Tezpur`, `Shillong`,
  `Imphal`, `Jamshedpur`, `Panaji`, `Port Blair`) and 7 more are recognised
  inside their own district only (`Bhuj`, `Arrah`, `Suri`, `Palanpur`; one
  of the seven, `Jagdalpur`, sits on a record whose district looks wrong, so
  count six). 143
  stay unknown: 79 are not names in the official file (old spellings and
  errors of the old table: `Sholapur`, `Hissar`, `#n/a`, `Kanpur Nagar`), 56
  are sub post offices or head offices the rule leaves out (`Anekal`,
  `Motihari`, `Kollegal`), 8 are district names with under five pincodes or
  used in two states (`Phek`, `Pratapgarh`).
- **Metro map.** The 37 pincodes of Kamrup Metro (Assam) with prefix 7810
  answer `Guwahati`, alias `Gauhati`; source: the district's website, which
  states that Guwahati is its headquarters. `Secunderabad` was reviewed and
  is not made an alias of `Hyderabad`: it stays in `stated_city`.
  `city_source` counts: `metro_map` 825, `head_office` 338, `district` 18,323.
- **Measured, not tuned** (held-out set, aggregates only; before is the
  rebuilt directory without these changes). Lenient city recall on registry
  rows 0.453 to 0.939, of which the parser rule and `towns` account for
  0.453 to 0.516 and the Guwahati entry for the rest; on bank rows 0.215 to
  0.237, all rows 0.403 to 0.792. It was 0.900 on registry rows with the
  old table. Canonical district recall (0.398 all, 0.509 bank, 0.179 registry),
  pincode F1 0.999 and canonical state F1 0.988 are unchanged. Public
  evaluation: city F1 0.682 to 0.672 (seven addresses now answer with the
  city they name, such as `Kolkata`, `Bhubaneswar` or `Noida`; six of their
  labels hold another name, a net loss of two matches), locality 0.835 to 0.841, sub_locality 0.541 to 0.545, other
  fields unchanged. Mutation suite unchanged: 399 of 400 detected, 0 false
  flags.
- **Not covered:** a town with only a sub post office (`Manimajra`); a
  town written inside a longer segment that is not the last one; a city of
  the state written before the district (`Mysuru, Mandya`). `Secunderabad`
  on a Hyderabad pincode is kept in `stated_city` and, as before, also lands
  in `locality`.
- **Checked on the directory itself:** each of the 159,126 post office names
  of district-derived records was parsed as `12, <office> <pincode>` and as
  `12, <office>, <district> <pincode>`. No office name is taken as a city
  through the state-wide clause; the names taken are towns of their own
  district, whole (`Silchar`) or as last words (`Main Bazar Bahadurgarh`).
- **Tests changed because they pinned the old shape:** three assertions that
  `former_districts` is the last field / last CSV column now expect
  `pincode_city` after it; the directory baseline test has the new hash,
  size and counts.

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
- **Follow-up: six digits beginning with 0 or 9, written where a pincode
  goes, are reported.** India Post allocates no such pincode, and these
  numbers used to be ignored: `Plot 9, MG Road, Pune 999999` gave no issue
  and `city` `Pune 999999`. Now the number is reported in
  `pincode_not_in_directory`, `city` is `Pune`, and `state` is read from the
  text. `pincode` stays `None`. The rule: six contiguous digits, first digit
  0 or 9, touching no other digit and no letter except a label, passing the
  same context checks as any candidate, and either directly after a `PIN` /
  `Pincode` / `Postal code` label, or with no digit group directly before
  them and nothing after them to the end of the address except punctuation,
  a state name and `India`. Anywhere else (an order number, a flat, an
  amount, part of a telephone number, spaced or hyphenated, glued to a word)
  they are still ignored.
- **Follow-up: a labelled number that is not in the directory no longer
  leaves its label behind.** `Camp, Pune, PIN 499999` gave `city` `PIN`; it
  now gives `Pune`, and `cleaned` holds the number without the label.
- **Follow-up: `parse_csv` and `parse_dataframe` output has three more
  columns**, appended after the existing ones: `parsed_issues`,
  `parsed_stated_state`, `parsed_stated_city`. Existing columns keep their
  names and order. Code that reads the output by column name is unaffected;
  code that counts columns or reads the last one by position is not.
- **Follow-up: `parse(geocode=True)` and `geocode(parsed, online=True)` emit
  `FutureWarning`, not `DeprecationWarning`.** Python hides a
  `DeprecationWarning` raised from library code by default, so the notice
  that these flags no longer go online was not being seen. A filter written
  for `DeprecationWarning` no longer silences it.
- **Follow-up: `digipin.decode()`, `validate()`, `canonical()` and
  `format_display()` accept a fourth input form**, `XXX XXX XXXX` (single
  spaces, 3-3-4). India Post's technical document prints its own example as
  `39J 49L L8T4` although its rule is 3-4-3. That string used to be
  rejected. Output is unchanged: the canonical form and the 3-4-3 display
  form only. Every other stray separator is still rejected.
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
- Follow-up: batch columns `parsed_issues` (issue codes joined with `;`,
  empty when there are none), `parsed_stated_state` and `parsed_stated_city`
  in `parse_csv` and `parse_dataframe` output.
- Follow-up: support for two optional keys on a pincode record,
  `city_aliases` (list of other names of the record's city) and
  `city_source`. **No record in the bundled directory has them, so nothing
  changes today**; they are for a rebuilt directory. Where `city_aliases` is
  present, a city written in the address that is one of the aliases agrees
  with the pincode: no `pincode_city_mismatch`, and it counts as the agreeing
  city beside `Delhi` / `Chandigarh` / `Puducherry` used as an area name.
  `city` is still the record's `city`; the spelling in the address is kept
  in `stated_city`, also for an alias the library does not otherwise know as
  a city (whole segments only), and the alias does not land in `locality`.
  `pincode.lookup()` and `pincode.iter_records()` return both keys as
  stored, and `PincodeRecord` declares them.
- Follow-up: support for a third optional key on a pincode record,
  `former_districts` (the district or districts that the record's district
  was part of before a split created it). **No record in the bundled
  directory has it, so nothing changes today** apart from the new, empty
  field and column named here. New field `ParsedAddress.former_districts`
  (`list[str]`, default empty, last field, in `to_dict()`), a copy of the
  record's list; `district` stays the record's current district. A former
  district written as a whole segment of the address is dropped: it does not
  land in `locality` or `sub_locality` and is not taken as the city when the
  record has none (`Visakhapatanam Road` is left alone). It raises no issue
  and does not change `stated_city` or `confidence`;
  `find_contradictions()` compares no district and is unchanged.
  `parse_csv` and `parse_dataframe` append one last column,
  `parsed_former_districts` (names joined with `;`, empty when there are
  none). `pincode.lookup()` and `pincode.iter_records()` return the key as
  stored, and `PincodeRecord` declares it.

### Tests
- `tests/test_pincode_extraction.py` (table of written forms and
  non-pincodes), `tests/test_state_gazetteer.py`,
  `tests/test_contradictions.py`, a mutation suite generated from the
  directory (`tests/test_contradiction_mutations.py`: 389 of 400 swapped
  pincodes flagged, 0 of 400 originals flagged) and
  `tests/test_readme_examples.py`, which runs the marked README examples.
- The known-defect tests for C1, C4 and M6 pass and have lost their markers.
- Follow-up: `tests/test_pincode_leading_zero_nine.py`,
  `tests/test_city_aliases.py` and `tests/test_former_districts.py`
  (in-memory tables; no data file is touched),
  and new cases in `tests/test_batch.py` (`parse_dataframe` against a
  stand-in frame, since pandas is not a test dependency) and
  `tests/test_digipin_v2.py`. Two existing assertions in
  `tests/test_digipin_v2.py` changed on purpose: `39J 49L L8T4` moved from
  the rejected list to the accepted list, and the misplaced-separator error
  test now uses `39J 49L-L8T4`. The tests that asserted `DeprecationWarning`
  assert `FutureWarning`.
- Public evaluation (`scripts/evaluate.py`, gold_200) before and after the
  follow-ups: 131 of 200 exact both times. One field moves, `state`: recall
  0.990 to 0.995 (193 to 194 true positives, F1 0.995 to 0.997). The row is
  `Flat 5, MG Road, Bangalore 960001`, where `state` was `None` and is now
  `Karnataka`. Every other per-field count is unchanged.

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
2. **`digipin.decode()` and `digipin.validate()` accept exactly four forms**,
   in any letter case, ignoring surrounding whitespace: `XXXXXXXXXX`,
   `XXX XXXX XXX`, the legacy `XXX-XXX-XXXX` (input only) and `XXX XXX XXXX`
   (input only; added in the 0.6.0 follow-up, see above). Hyphens used to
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
   now has no effect, and emits a `FutureWarning`. If you relied on it,
   `latitude` / `longitude` will be `None` for those addresses until you call
   `geocoder.geocode_online(parsed)` yourself.
6. **`geocode(parsed, online=True)` is offline too.** Same treatment: accepted,
   no effect, `FutureWarning`. `geocoder.geocode_online()` is the only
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
