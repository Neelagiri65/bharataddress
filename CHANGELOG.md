# Changelog

All notable changes to `bharataddress` are recorded here.

## v0.7.0 — December 2026

Four new fields, all appended last. Existing fields differ from 0.6.0 only on
the addresses described under "Changed" and "Fixed".

### Added

- `ParsedAddress.unverified_pincode`: a pincode the address gives that the
  directory does not hold. `pincode` is still `None` and
  `pincode_not_in_directory` is still raised; nothing is looked up from the
  number. `None` for numbers beginning with 0 or 9.
- `ParsedAddress.stated_district`: the district the address names, as written.
  `district` is unchanged and a difference raises no issue.
- `ParsedAddress.street`: the street the address names. The same words may
  still be in `locality`, `sub_locality` or `building_name`.
- `ParsedAddress.unplaced`: the parts of the address that no field holds.
- All four are appended to `to_dict()`, and to the batch output as
  `parsed_unverified_pincode`, `parsed_stated_district`, `parsed_street` and
  `parsed_unplaced`. Adding them changes no existing field or column.

### Changed

- `building_number` is also read after labels such as `No`, `D.No`, `Door No`, `S.No`,
  `Survey No`, `Gat No`, `Khasra No`, `CTS No`, `New No`, `Building No`,
  `Site No`, `SCO`, `SCF`, `MIG`, `HIG`, `LIG`, and from a segment such as
  `A/12`. Only addresses that had no `building_number` change. The number used
  to be returned in `locality`, `sub_locality` or, with no pincode, `city`;
  those fields now hold the next part of the address or are empty, and
  `building_name`, `state` and `confidence` can change with them.

### Fixed

- With no pincode in the directory, a last segment marked as a district was
  returned whole as the city (`Kalyan, Dist Thane` gave `district Thane`). The
  city is now the known city named beside it, or the district's name alone,
  and `state` is filled when that name is a well-known city.

## v0.6.0 — December 2026

The first release since 0.4.0. Versions 0.4.1 and 0.5.0 were prepared and
never published; their changes are part of this entry. Everything below is
written for someone upgrading from 0.4.0.

### Breaking and behaviour changes

1. **The pincode directory is replaced.** `pincodes.json` and
   `localities.json` are built by `scripts/directory/build.py` from the *All
   India Pincode Directory* of the Department of Posts, downloaded from
   data.gov.in on 2026-12-24 (165,627 post office rows, 19,586 pincodes; date
   of publication not recorded). The earlier table came from two community
   copies with no stated licence. Method: `docs/DIRECTORY_BUILD.md`.

   | | 0.4.0 | 0.6.0 |
   |---|---|---|
   | Pincodes (keys) | 26,711 | 19,486 (18,971 kept, 7,740 removed, 515 added) |
   | State strings | 39, with `Null`, `Chattisgarh`, `Pondicherry`, `Lakshdweep`, `Andaman Nicobar`, `Jammu & Kashmir`; no Ladakh | the 36 current names |
   | Pincode prefix that contradicts the state | 329 (318 of prefix 50 under Andhra Pradesh) | 3, all allow-listed |
   | (state, district) labels | 724, 76 near-duplicate pairs | 745, none absent from the LGD list |
   | Pincodes with coordinates | 16,459 (61.6%), derived from OpenStreetMap | 19,353 (99.3%), from the postal file |
   | Post office names | 57,384 | 165,457 |
   | Distinct `city` values | 2,581 | 824 |
   | `pincodes.json` / `localities.json` | 4.27 MB / 2.57 MB | 5.63 MB / 2.26 MB |
   | Wheel | 1.79 MB | 2.11 MB |

   - **7,740 pincodes no longer resolve.** They are not in the official
     file. See item 7 for what `parse()` returns for them.
   - **Coordinates changed** for every pincode that had them (the centroid
     of 122001 is now 28.46035, 77.02163), and 19,353 pincodes have them
     where 16,459 did. `digipin_for_pincode_centroid()` changes with them.
   - **Two Army Postal Service pincodes resolve**: 900056 and 900099, as the
     official file lists them. No other number beginning with 9 does.
   - New keys on a record: `city_source` (always), `city_aliases` (3,111
     records), `towns` (189 records: towns with a head post office at the
     pincode that are not its `city`), `districts` (1,173) and `ambiguous`
     (920) for pincodes that span districts, `former_districts` (542).
   - Six pincodes are mislabelled in the official file and corrected by a
     reviewed override: 334002 (Rajasthan / Bikaner), 384316 (Gujarat /
     Mahesana), 612906 (Tamil Nadu / Ariyalur), 799001 (Tripura / West
     Tripura), 246761 (district only: Bijnor, where the file says Aligarh)
     and 504346 (Telangana; its district, Adilabad, is the plurality of its
     neighbours, not a verified value, and the record is flagged
     `ambiguous`).
   - 100 pincodes of the official file are left out: no row of theirs has a
     usable state or district.

2. **`city` means something else, and `pincode_city` is new.**
   - The directory's `city` is coarser. It is one of twelve mapped cities,
     the town of the pincode's head office, or otherwise the district name
     (18,323 of 19,486 records; `city_source` says which: `metro_map` 825,
     `head_office` 338, `district` 18,323). The earlier table often had a
     post office area or a town there. `Sohna 122103` now answers
     `Gurugram`.
   - Current city names: `Bengaluru` (was `Bangalore`), `Gurugram` (was
     `Gurgaon`), `Delhi` for every Delhi pincode (was `New Delhi`, `South
     Delhi`, `West Delhi` and similar), `Prayagraj`, `Mysuru`, `Belagavi`
     and so on. The old name is in the record's `city_aliases`; written in
     an address it agrees with the pincode, and `stated_city` keeps what was
     written.
   - Where the record has only the district name (`city_source`
     `"district"`) and the address names a town, `city` is the town
     (`Silchar` written on a `Cachar` pincode answers `Silchar`);
     `stated_city` keeps the address's spelling. A town is a town of the
     record's district in the directory, or a city the library places in the
     record's state that is not one of the pincode's own post office names.
     It is read as a whole plain segment (a city known only by its state
     must be the last segment) or as the last one or two words of the last
     segment, after a trailing district name. Not taken: the district or
     another name of it, a former district, a state, building and landmark
     segments, segments that read as a street or locality, and names the
     directory does not know as towns. Not applied to `metro_map` or
     `head_office` records, or when the address contradicts the pincode (the
     mismatch issues are raised and `city` stays the record's). README,
     "`city`: the directory's value and the town in the text".
   - New field `ParsedAddress.pincode_city` (appended last, in `to_dict()`):
     the record's `city`, always.
   - The metro map answers `Guwahati` (alias `Gauhati`) for the 37 pincodes
     of Kamrup Metro (Assam) with prefix 7810; source: the district's
     website, which states that Guwahati is its headquarters. `Secunderabad`
     was reviewed and is not made an alias of `Hyderabad`: it stays in
     `stated_city`.

3. **District names follow the LGD district list** of the Ministry of
   Panchayati Raj (785 districts, downloaded the same day). Forty names
   differ from the postal file's spelling: `Ahmedabad` (the postal file
   writes `Ahmadabad`), `North 24 Parganas`, `Visakhapatnam`
   (`Visakhapatanam`), `Ananthapuramu` (`Anantapur`), `Sri Potti Sriramulu
   Nellore` (`SPSR Nellore`), `Puducherry` (`Pondicherry`), `Kushinagar`,
   `Bara Banki`, `Cooch Behar`, `Thoothukkudi` (`Tuticorin`), `Khandwa (East
   Nimar)`. The postal file's spelling is kept as another name of the
   district. Casing is the package's own (`NTR`, a lower-case `and`). Three
   renames the list does not have yet are used: `Ahilyanagar`, `Sribhumi`,
   `Bengaluru South`; so are `Chhatrapati Sambhajinagar`, `Dharashiv` and
   `Bengaluru Urban`. Districts created by a split are returned as the
   current district (`Anakapalli`, `NTR`, `Tirupati`) with the parent in
   `former_districts` (new field `ParsedAddress.former_districts`). A former
   district written in the address, under any name the directory has for
   it, is read as that: it does not land in `locality` and is not taken as
   the city.

4. **State names are the 36 current ones**: `Puducherry`, `Lakshadweep`,
   `Jammu and Kashmir`, `Andaman and Nicobar Islands`, `Dadra and Nagar
   Haveli and Daman and Diu`, `Ladakh` for its own pincodes, `Telangana` for
   all of prefix 50. Code that compares `state` with the old strings needs
   `states.canonical()`. `language.from_state()` is new; the language lookup
   works for old and current state names.

5. **DIGIPIN output has no hyphens.** `digipin.encode()` returns ten
   continuous characters: `39J429L4TK`, not `39J-429-L4TK`. India Post's
   DIGIPIN v2.0.0 revision (May 2026) defines the code as a continuous
   10-character identifier and does not permit hyphens. The characters are
   the same; only the separators are gone. `reverse_geocode()["digipin"]`
   and `ParsedAddress.digipin` change with it. If you compare new output
   with stored hyphenated values, pass both through `digipin.canonical()`.
   If you sliced on the hyphens, use `digipin.format_display()`, which gives
   the one display grouping the standard permits, `39J 429L 4TK` (3-4-3 with
   spaces). `digipin.decode()` and `digipin.validate()` accept exactly four
   forms, in any letter case, ignoring surrounding whitespace:
   `XXXXXXXXXX`, `XXX XXXX XXX`, the legacy `XXX-XXX-XXXX` (input only) and
   `XXX XXX XXXX` (input only; India Post's technical document prints its
   own example as `39J 49L L8T4` although its rule is 3-4-3). Hyphens used
   to be stripped wherever they appeared, so strings such as `39J4-29L4TK`
   or `-39J429L4TK` were accepted; they now raise `ValueError` / return
   `False`. Error messages are reworded and all begin `invalid DIGIPIN:`.

6. **`parse().digipin` is filled only when you give coordinates.** It is
   `None` unless you pass `latlng=`. A centroid is the middle of a postal
   area, not the address, and a ten-character DIGIPIN implied a precision
   that did not exist. The `parsed_digipin` column of `parse_csv()` and the
   `digipin` key of `to_dict()` and of the CLI's JSON are therefore empty by
   default. The old value is available from
   `geocoder.digipin_for_pincode_centroid(pincode)`. `latitude` and
   `longitude` are still filled from the pincode centroid.

7. **`geocode=True` no longer goes online; `parse()` never opens a socket,
   under any argument.** `parse(geocode=True)` used to send address text to
   the public OpenStreetMap Nominatim service when the pincode had no
   centroid. It is still accepted, now has no effect, and emits a
   `FutureWarning` (not a `DeprecationWarning`, which Python hides when it
   is raised from library code). `geocode(parsed, online=True)` gets the
   same treatment. If you relied on either, `latitude` / `longitude` will be
   `None` for those addresses until you call
   `geocoder.geocode_online(parsed)` yourself: it is the only function in
   the package that can make a network call, and its docstring says what is
   sent and to whom.
   - A failed online lookup is no longer cached. Before, a timeout or any
     other transport error was stored as "no result" for 30 days. Now only a
     definitive empty answer from the service is. Cache rows without
     coordinates written by earlier versions are ignored, so the first
     lookup of such an address after upgrading goes to the service again. No
     cache file needs deleting.
   - `import bharataddress` no longer loads `socket`, `ssl`, `http.client`,
     `urllib.request` or `sqlite3`. They are imported inside
     `geocode_online()`. Code that reached `bharataddress.geocoder.urllib`
     will not find it.

8. **A pincode that is not in the directory is returned as `None`, with an
   issue.** Six digits are a pincode only if they are a key of the embedded
   directory. A six-digit number that is not used to be returned in
   `pincode`; it is now `None`, and the number is reported in a
   `pincode_not_in_directory` issue (`ParsedAddress.issues`). A real pincode
   missing from the bundled directory, the 7,740 removed ones included, is
   therefore no longer returned. Also:
   - Pincodes written in other forms are extracted: two groups of three
     (`122 001`), hyphenated (`122-001`), after `PIN` / `Pincode` / `Pin
     code` / `Pin No.` with any separator, and glued to the word or state
     code before them (`bangalore560001`, `UP201301`). In `cleaned` the
     pincode is written as six contiguous digits.
   - Some six-digit numbers are no longer candidates even when they are
     directory keys: digits after a dialling code, groups that form a
     telephone number, an identifier (`AB560001`, `INV-2024-560001`, digits
     with a word glued on both sides), and a number introduced as a flat,
     order, invoice or amount. A labelled phone number no longer swallows a
     pincode written straight after it (`Mob 9876543210 411001`).
   - Several pincodes in one address are reported. The last one is used, as
     before; the others are recorded in a `multiple_pincodes` issue and the
     confidence drops by 0.10. Because spaced, hyphenated, labelled and
     glued forms now count, "the last one" can be a different number than
     before.
   - Six digits beginning with 0 or 9, written where a pincode goes, are
     reported. India Post allocates no such pincode, and these numbers used
     to be ignored: `Plot 9, MG Road, Pune 999999` gave no issue and `city`
     `Pune 999999`. Now the number is reported in
     `pincode_not_in_directory`, `city` is `Pune`, and `state` is read from
     the text. `pincode` stays `None`. The rule: six contiguous digits,
     first digit 0 or 9, touching no other digit and no letter except a
     label, passing the same context checks as any candidate, and either
     directly after a `PIN` / `Pincode` / `Postal code` label, or with no
     digit group directly before them and nothing after them to the end of
     the address except punctuation, a state name and `India`. Anywhere else
     they are still ignored.
   - A labelled number that is not in the directory no longer leaves its
     label behind: `Camp, Pune, PIN 499999` gave `city` `PIN`; it now gives
     `Pune`.

9. **The state and city written in the address are read, and a
   contradiction with the pincode is reported.**
   - With no pincode, `state` is now filled from a state name, old name,
     spelling or end-of-address code written in the text (as the current
     official name), or failing that from a well-known city. It used to be
     `None`, with the state name in `city`. A trailing `India` is dropped
     instead of becoming the city or locality.
   - With a pincode, a state name written in the address no longer lands in
     `locality`.
   - A pincode that contradicts the stated state or city halves `confidence`
     and raises `pincode_state_mismatch` / `pincode_city_mismatch`. `state`,
     `city` and `district` still hold the pincode's values: the caller must
     check `issues`. The library does not decide which side is wrong.
   - `validate()` reports these issues, lowers the `state`, `city` and
     `pincode` field scores on a contradiction, and compares the stated
     state and city with the directory itself, so it now works on `parse()`
     output (it used to compare the pincode's state with itself). It accepts
     an alias of the record's city as the same city, an old label or
     spelling of the record's state (`Pondicherry`, `Jammu & Kashmir`,
     `Orissa`; Andhra Pradesh on a Telangana pincode) as the same state, and
     does not report a town read from the text as a city mismatch (field
     score 0.8).

10. **`is_deliverable` is stricter.** It is true exactly when the pincode is
    a key in the embedded directory and a city and a state are present. A
    pincode outside the directory used to count. It remains a completeness
    check and says nothing about real-world delivery.

11. **Batch output has five more columns.** `parse_csv` and
    `parse_dataframe` append, after the existing ones and in this order:
    `parsed_issues` (issue codes joined with `;`, empty when there are
    none), `parsed_stated_state`, `parsed_stated_city`,
    `parsed_former_districts` (names joined with `;`) and
    `parsed_pincode_city`. Existing columns keep their names and order. Code
    that reads the output by column name is unaffected; code that counts
    columns or reads the last one by position is not. `to_dict()` gains the
    matching keys (`issues`, `stated_state`, `stated_city`,
    `former_districts`, `pincode_city`), appended after the existing ones.

12. **The licence expression changed.** 0.4.0 declared `MIT` and carried no
    notice for its data. The metadata is now the SPDX expression `MIT AND
    Apache-2.0 AND LicenseRef-GODL-India` with `license-files`, and the
    `License :: OSI Approved :: MIT License` classifier is removed.
    - The code is MIT. `bharataddress/digipin.py` is a port of India Post's
      Apache-2.0 reference implementation and stays under that licence (it
      now carries the upstream attribution header; a copy of the licence is
      in `LICENSES/Apache-2.0-digipin.txt`).
    - The bundled directory is published under the Government Open Data
      License - India. Its text is not bundled; `DATA_LICENSES.md` gives the
      attribution statement, the address of the licence and a summary of its
      conditions as read on 2026-12-25. `NOTICE` and `DATA_LICENSES.md` are
      in the repository, the sdist and the wheel, and
      `bharataddress/data/SOURCES.json` records the source, licence,
      retrieval date and SHA-256 of every bundled data file.
    - No bundled file derives from OpenStreetMap any more. (0.4.0 and
      earlier shipped pincode coordinates derived from OpenStreetMap data,
      available under the ODbL 1.0, without attribution, and other pincode
      fields from community copies of India Post data whose licence was
      unstated; both are gone with the old table.)
    - Building from source needs `setuptools>=77` (was `>=68`).
    - Claims withdrawn from the README and the 0.4.0 changelog entry: "MIT.
      Use it for anything" and "public domain via data.gov.in"; all accuracy
      figures and the comparison table, which were measured against the
      project's own data; size, speed, pincode-count and test-count figures;
      "zero network calls" and "offline" stated without qualification for
      0.4.0, whose `parse(geocode=True)` made a network call; the roadmap,
      "enforced in CI", and example output that the version did not produce.

13. **The well-known-city gazetteer knows different names.** It is built
    from the directory's `city`, `city_aliases` and `towns`. Of the 595
    names it knew in 0.4.0, 181 were lost when the directory was rebuilt
    (towns and old spellings that were city values of the earlier table).
    Of those 181, 31 are known again through head post offices (`Agartala`,
    `Guwahati`, `Silchar`, `Tezpur`, `Shillong`, `Imphal`, `Jamshedpur`,
    `Panaji`, `Port Blair`), 2 through the LGD spelling of their district
    (`Kushinagar`, `Siddharthnagar`) and 7 more are recognised inside their
    own district only (`Bhuj`, `Arrah`, `Suri`, `Palanpur`; one of the
    seven, `Jagdalpur`, sits on a record whose district looks wrong, so
    count six). 141 stay unknown (see "Known limitations"). It knows 947
    names in all. District and alias names
    are new. Ten names that are a district in one state and a town in
    another (`Udaipur`, `Sagar`, `Patan`, `Ramgarh`, `Raigarh`, `Rajgarh`,
    `Pali`, `Sultanpur`, `Fatehabad`, `Maharajganj`) are listed as shared
    and give no state; that list was written by hand. With no pincode, an
    address that names an unknown town and no state gets no state.

### Added

- `ParsedAddress.issues` (list of dicts with a stable `code`),
  `ParsedAddress.stated_state`, `ParsedAddress.stated_city`,
  `ParsedAddress.former_districts` and `ParsedAddress.pincode_city`. All
  are in `to_dict()`. Existing fields keep their names, types and order.
- `validate()["issue_details"]`: the structured issues. `issues` stays a
  list of sentences.
- `bharataddress.states`: `canonical()`, `from_code()`, `same_state()`,
  `city_state()`, `CANONICAL_NAMES`, `CITY_STATES`.
- `pincode.iter_records()`: yields `(pincode, record)` for every entry of
  the embedded directory. Each record is a copy. `pincode.coordinates(pincode)`:
  `(latitude, longitude)`, or `None` when the pincode is unknown or the
  directory has no coordinates for it. `pincode.district_towns(state,
  district)`: the towns the directory can name in one district. `pincode` is
  listed in the package's `__all__`, and `PincodeRecord` declares the
  optional record keys.
- `preprocessor.find_pincode_candidates()`, `select_pincode()` and
  `preprocess_detail()`. `preprocess()` and `extract_pincode()` keep their
  signatures.
- `parser.find_contradictions()`.
- `digipin.canonical()` and `digipin.format_display()`.
- `geocoder.digipin_for_pincode_centroid()` and `geocoder.geocode_online()`
  (the latter also importable from the package root).
- `language.from_state()`.
- `bharataddress/data/SOURCES.json`, `NOTICE`, `DATA_LICENSES.md`.
- README: a status note, and the sections "The bundled directory",
  "Pincode table: every record, and coordinates" and "Licence and data
  attribution".
- `docs/DIRECTORY_BUILD.md`: how the directory is built, its gates, every
  table behind it and what is unresolved. `docs/DIGIPIN_SPEC.md` rewritten:
  it described a design that was never built; it now records the v2.0.0
  format, the upstream commit it was read from, the official vectors and
  where upstream contradicts itself. `docs/TESTING.md`.

### Fixed

- Ordinals are no longer rewritten as road and street. `3RD CROSS` used to
  become `3road CROSS` and `1ST MAIN` `1street MAIN`, because `rd` and `st`
  were expanded as abbreviations even when glued to a digit. `st`, `nd`,
  `rd` and `th` directly after a digit are now left alone, in any case and
  with or without a trailing dot. Genuine abbreviations (`MG Rd`, `Park
  St`, `St. Mary's Road`, `12 Rd No 3`) expand exactly as before. If you
  mask ordinals before calling `parse()`, you can stop.
- The online geocoder's User-Agent named version 0.3.0; it now carries the
  installed version.
- Docstrings that said "no network" about code that could make a network
  call, and the reverse.
- The language lookup returned nothing for Puducherry and Lakshadweep
  pincodes under their current names.

### Measured, not tuned

- Public 200-row set (`scripts/evaluate.py`), before the directory was
  rebuilt and now: city F1 0.979 to 0.672 and district F1 0.971 to 0.660. The
  state, district and city labels of that set were aligned to the old
  table, so these two figures measure the distance between the tables, not
  accuracy; no label was changed. State 0.997; pincode 1.000 to 0.997 (one
  row's pincode is not in the official file); locality 0.807 to 0.841;
  sub_locality 0.481 to 0.545; the other three unchanged. The regression
  gate reads the six non-administrative fields and passes without a change
  to its stored baseline; it no longer gates `state`, `district` or `city`,
  because those labels were realigned to the project's own pincode table
  and the gate was circular.
- **Held-out set (4,566 rows, labels made by a language model; never tuned
  against; `scripts/heldout/score.py`). District results fell on the strict
  track and rose on the lineage track.** These were measured on the
  directory as built on 2026-12-24 and were not run again after the last
  rebuild of 2026-12-25 (nine district names respelt, one pincode moved to
  another district).

  | Canonical district recall | Old table | Rebuilt |
  |---|---|---|
  | all rows | 0.564 | 0.398 |
  | bank rows | 0.390 | 0.509 |
  | company-registry rows | 0.904 | 0.179 |

  | Lineage-compatible district recall | Old table | Rebuilt |
  |---|---|---|
  | all rows | 0.626 | 0.830 |
  | bank rows | 0.483 | 0.762 |
  | company-registry rows | 0.908 | 0.963 |

  The lineage track counts a district and the district it was split from as
  a match. On the registry rows the table now answers with a district
  created by a split where the label has the district it was split from;
  that reading comes from the aggregates (strict 0.179, lineage 0.963), not
  from looking at rows. Lenient city recall: registry rows 0.900 with the
  old table, 0.453 with the rebuilt one before the town rule and 0.939 with
  it (the parser rule and `towns` account for 0.453 to 0.516 and the
  Guwahati entry for the rest); bank rows 0.215 to 0.237; all rows 0.403 to
  0.792. Pincode F1 0.997 to 0.999; canonical state F1 0.988 unchanged.
  Section 11 of `docs/DIRECTORY_BUILD.md` says district recall on the rows a
  pincode-level LGD reference confirms must not fall; that figure cannot be
  computed without the reference, and the strict all-rows figure did fall.
- Speed on the 200 public inputs, old and new trees run alternately on a
  loaded machine: 4,091 to 4,500 addresses per second before the rebuild,
  3,897 to 4,116 after.
- Mutation suite (`tests/test_contradiction_mutations.py`): mismatch raised
  on 399 of 400 swapped addresses and on 0 of 400 originals.
- Checked on the directory itself: each of the 159,126 post office names of
  district-derived records was parsed as `12, <office> <pincode>` and as
  `12, <office>, <district> <pincode>`. No office name is taken as a city
  through the state-wide clause; the names taken are towns of their own
  district, whole (`Silchar`) or as last words (`Main Bazar Bahadurgarh`).

### Known limitations

- **The LGD pincode-level agreement gate was not run for this release.**
  Build gate 12 compares each pincode's district with a pincode-level LGD
  reference; no such reference was available, and nothing was put in its
  place. Eleven of the twelve gates pass, the twelfth is skipped, and the
  build tool prints "NOT RELEASE-READY" for that reason; the data ships by
  the owner's decision. The district of a pincode has therefore not been
  checked against any government pincode-to-district mapping.
- **Fewer small-town names are recognised than in 0.4.0.** Of the 595 names
  the gazetteer knew, 141 are unknown now. As classified when 143 were
  unknown (two, `Kushinagar` and `Siddharthnagar`, have come back since):
  79 are not names in the official file (old spellings and errors of the
  old table: `Sholapur`, `Hissar`, `#n/a`, `Kanpur Nagar`), 56 are sub post
  offices or head offices the rule leaves out (`Anekal`, `Motihari`,
  `Kollegal`), 8 are district names with under five pincodes or used in two
  states (`Phek`, `Pratapgarh`). The
  directory's `city` is the district name on 18,323 of 19,486 records, and
  7,740 pincodes of 0.4.0 are gone.
- **Known suspect districts.** The official file labels 19 pincodes of its
  Bastar postal division as Raipur district (494001 Jagdalpur and 494334
  Kanker among them); the file gives no other district for them, so they
  are shipped as the file has them. 249 pincodes carry a district that
  differs from the one district of at least three neighbouring pincodes
  (same first five digits); most are borders, none was examined.
  `docs/DIRECTORY_BUILD.md`, section 13.
- Not read as a town: a town with only a sub post office (`Manimajra`); a
  town written inside a longer segment that is not the last one; a city of
  the state written before the district (`Mysuru, Mandya`). `Secunderabad`
  on a Hyderabad pincode is kept in `stated_city` and, as before, also
  lands in `locality`.
- A wrong pincode in the same state as the right one is not detected.
- `Delhi`, `Chandigarh` or `Puducherry` written for a place just outside
  the territory raises a state issue unless the address also names a city
  that agrees with the pincode (`Gurgaon, Delhi` raises nothing;
  `Panchkula, Chandigarh` with a Haryana pincode is flagged).
- Andhra Pradesh / Telangana and Jammu and Kashmir / Ladakh are treated as
  the same state when comparing, because addresses still use the earlier
  state.
- Digits written in an Indian script (Devanagari and others) are not read
  as a pincode by default.
- Most sources for district renames and splits are Wikipedia pages, a
  secondary source; they have not been confirmed against the gazette.

### Tests and tooling

- CI workflow (Python 3.10 to 3.14, plus the optional extras), a
  zero-dependency install check, known-defect tests (each pinned to a
  measured baseline; those for C1, C4 and M6 now pass and are kept as
  regression tests), directory baseline tests, a packaging-manifest test, a
  version test, a held-out scoring harness that ships no data.
- New test files: pincode extraction (a table of written forms and
  non-pincodes), the state gazetteer, contradictions and a mutation suite
  generated from the directory, city aliases, former districts, the town
  read from the text, the directory build and its gates (synthetic rows
  only), the official DIGIPIN vectors and a 2,500-point round trip,
  `parse()` with the socket layer blocked over every combination of its
  arguments, a source scan that confines network-capable imports to one
  function, and `tests/test_readme_examples.py`, which runs the marked
  README examples.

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
