# Rebuilding the pincode directory

`scripts/directory/build.py` rebuilds `pincodes.json` and `localities.json`
from one public file, the India Post "All India Pincode Directory".
`scripts/directory/gates.py` decides whether the result may ship. Both use the
standard library only and never touch the network.

Status: developed against a public mirror of the directory, then run on the
**official file** and reconciled with the **official LGD district list**, both
downloaded from data.gov.in on 2026-12-24 (section 12). Eleven of the twelve
gates pass on the official file; gate 12 is skipped because no pincode-level
LGD reference is available yet, so `gates.py` still prints **NOT
RELEASE-READY**. The owner decided to ship that build in 0.6.0 with gate 12
not run: the packaged `pincodes.json` and `localities.json` under
`bharataddress/data/` are its output (after the second pass of 2026-12-25,
section 13: sha256 `b12ae4f1...` and `3c6eeedd...`),
copied from an output directory outside the repository, not written with
`--write-package`. `district_aliases.json` is not packaged, because nothing
in the package reads it. Sections 7, 8 and 11 still report the earlier runs
on the mirror, and items 2, 4, 10 and 13 of section 9 are settled by that
release (see `CHANGELOG.md`).

## 1. Get the official file (by hand)

The government hosts refuse automated access from the build environment
(`data.gov.in` returns HTTP 403), so the download is a manual step.

1. Open <https://www.data.gov.in/resource/all-india-pincode-directory-till-last-month>
   in a browser (publisher: Department of Posts, Ministry of Communications).
2. Download the CSV. The site may ask for a name, an email address and a
   purpose first. The data.gov.in API also serves it with your own API key.
3. Save it **outside the repository**. Do not rename the columns. Note the date
   you downloaded it and, if the page shows one, the snapshot ("updated") date.
4. Record its hash: `shasum -a 256 pincode.csv`.

Expected columns (header matching ignores case and punctuation; `Districtname`
is accepted for `district`):

    circlename, regionname, divisionname, officename, pincode, officetype,
    delivery, district, statename, latitude, longitude

The raw file is several megabytes. Do not commit it: the pre-commit hook
rejects files over 1 MB, and the hook must not be bypassed.

## 2. Build and gate

```sh
python3 scripts/directory/build.py \
    --input /path/outside/repo/pincode.csv \
    --retrieved 2026-12-24 \
    --snapshot 2026-11-26 \
    --out-dir /path/outside/repo/directory-out

python3 scripts/directory/gates.py \
    --out-dir /path/outside/repo/directory-out \
    --input /path/outside/repo/pincode.csv \
    --lgd-pincode-districts /path/outside/repo/lgd_pincode_districts.csv
```

- `--retrieved` (required) is the download date; it goes into the manifest.
  `--snapshot` is the publication date shown on the download page. Leave it
  out if the page shows none: the attribution line then says "not recorded"
  and is never filled from the download date.
- If the file came through a mirror, say so: `--source-url <mirror URL>
  --obtained-via "public mirror ..., not verified against the official file"`.
  The manifest records both; the attribution line always names the official
  publication.
- `--out-dir` must be outside the repository. The build refuses otherwise.
  Only `--write-package` lets it write into `bharataddress/data/`; use it once
  the gates pass on the official file, and commit the result deliberately.
- `--baseline` (default: the packaged `pincodes.json`) is only read, to print
  what changed. `--lgd-districts list.csv` compares the district names with a
  Local Government Directory list you supply (section 6).
- `--lgd-pincode-districts` (on `gates.py`) is the pincode-to-district
  reference that gate 12 needs (section 11 has the format). It must be
  outside the repository.
- `gates.py` exits **0** only when all twelve gates pass, **1** when any gate
  fails, and **2** when none fails but gate 12 was skipped because no
  reference was supplied. A skipped gate prints `SKIP`, never `PASS`, and
  the last line reads `NOT RELEASE-READY`. `run_gates()` gives each gate a
  `status` (`PASS`, `FAIL`, `SKIPPED`); `release_ready()` is true only when
  all twelve are `PASS`.

Output files:

| File | Contents |
|---|---|
| `pincodes.json` | pincode -> `pincode`, `district`, `city`, `state`, `offices`, and where available `latitude`, `longitude` (omitted, never null, when there is no centroid). New keys: `city_source` (always: `metro_map`, `head_office` or `district`, section 8), `city_aliases` (only when there is one: old or other names of the city, a list), `towns` (only when there is one: towns with their head office at the pincode that are not its `city`, a sorted list; section 8), `districts` (only for pincodes with offices in more than one district: a list of `{district, state, offices}`, largest first), `ambiguous: true` (only when set) and `former_districts` (only for a district created by a split that has a sourced entry in `district_lineage.json`: the district or districts it was carved out of, a sorted list; section 10) |
| `localities.json` | pincode -> sorted, lower-case, de-duplicated office names with the `B.O` / `S.O` / `H.O` / `G.P.O` suffix removed. Same schema as today |
| `district_aliases.json` | state -> {old or variant district name -> canonical name}. New file; the parser does not read it yet |
| `SOURCES.json` | Manifest for the three files above: source name, URL, retrieval date, input row count and SHA-256, licence, attribution string, build script version, output size and SHA-256 |
| `BUILD_REPORT.json` | The printed build report, as data |

## 3. What the build does

- **Majority vote.** State and district are the majority over the pincode's
  *delivery* offices (non-delivery offices vote only when a pincode has no
  delivery office). The same office listed twice votes once. Ties are broken
  alphabetically, never by row order. The state is chosen first, then the
  district within that state.
- **Ambiguity.** `ambiguous` is set when the top district holds less than 0.9
  of the votes or when more than one state appears.
- **States.** Normalised to the 36 names in `aliases.STATES` through
  `aliases.STATE_ALIASES`. Rows whose state or district is `NA`, `Null` or
  empty do not vote. A row that carries a parent state's name with a district
  that exists only in the successor (Andhra Pradesh / Hyderabad, Jammu and
  Kashmir / Kargil) is moved to the successor (`aliases.STATE_SUCCESSORS`).
- **Districts.** Every label must resolve, by (state, district), through
  `district_reference.json` (the closed list of canonical names) and
  `district_overlay.json` (renames and aliases, each with a source, a
  quotation and a retrieval date). An unknown label is reported and fails
  gate 5; it is never passed through silently.
- **Split lineage.** A record whose district was created by a split gets
  `former_districts`, the parent district(s) from `district_lineage.json`.
  Only sourced entries are written; an entry marked `unverified` is counted
  in the build report and nothing is written for it (section 10).
- **City.** The directory has no city column. `city` comes from the metro
  map, else from the pincode's head office, else it is the district name;
  `city_source` says which. Section 8 has the rule and its measurements.
- **Centroids.** Per-pincode median of the directory's own office coordinates.
  Rejected first: unparseable values, points outside India's box (6 to 37.5
  N, 68 to 97.5 E; transposed latitude/longitude pairs are counted separately
  and rejected, not repaired), points outside the pincode's state extent (a
  box derived from the input itself: per-pincode medians, Tukey fences at
  three interquartile ranges for states with 100 or more pincodes, minimum
  and maximum otherwise, plus 0.5 degrees), and points more than 50 km from
  the pincode's median. When a pincode's own offices disagree, the points
  within 100 km of the median centroid of its sorting district (same first
  three digits) decide. A centroid more than 200 km from that sorting-district
  median is recomputed the same way or withheld. No value derives from
  OpenStreetMap.
- **Overrides.** `pincode_overrides.json` holds reviewed corrections for
  pincodes whose office rows are mislabelled in the source (every usable
  row for five of them; 27 of 28 for 246761, section 13),
  applied after the vote. It has six entries (sections 12 and 13). An entry gives
  the state and either a canonical `district` or `"district_unverified":
  true`, never both. **Fallback for an unverified district:** the build
  takes the plurality district among the other pincodes that share the first
  four digits and that the vote placed in the entry's state (one vote per
  pincode, ties alphabetical, other overridden pincodes excluded; the first
  three digits when no pincode shares four; the build stops when there is
  none). That value is a placeholder, not evidence: the record is flagged
  `ambiguous`, and the build report lists the pincode, the district chosen
  and the tally under `overrides_district_unverified` and prints a line for
  it.

## 4. The twelve gates

| # | Gate | Fails when |
|---|---|---|
| 1 | key-count | The number of keys differs from the input's distinct pincodes by more than 2% |
| 2 | states | The state labels are not exactly the 36 current states and union territories |
| 3 | no-nulls | Any value is null, empty or junk (`NA`, `Null`), or a pincode has no office name |
| 4 | prefix-rule | More than 10 pincodes break the first-two-digits rule (`aliases.PREFIX_STATES`), or any violation is missing from `prefix_allowlist.json` with a reason and the same state |
| 5 | districts | A district does not resolve through the tables, the tables are inconsistent, the input had an unknown state or district label, (with `--lgd-districts`) a canonical name is absent from the supplied list, `district_lineage.json` is inconsistent, or a record's `former_districts` is not exactly what the sourced lineage entries give for its district |
| 6 | india-box | A key is not a six-digit pincode, or a centroid is outside India's box |
| 7 | centroids | Fewer than 99% of keys carry a centroid |
| 8 | schema | A record lacks `pincode`, `district`, `city`, `city_source`, `state` or `offices`, has an unknown key or a wrong type, `latitude` without `longitude`, a `city_aliases`, `towns` or `former_districts` that is not a non-empty list of strings, a localities entry that is not a sorted lower-case list, or a key of the shipped table that is gone or changed type |
| 9 | manifest | `SOURCES.json` is missing, incomplete, or its hashes do not match the files or the input |
| 10 | deterministic | A second run from the same input is not byte-identical |
| 11 | city-names | A `city` or a city alias is made only of compass or administrative words (`North`, `South East`, `Central`, `Urban`, `Rural`, `Suburban`, `City`, `District`, `Dehat` and the like); or a `city` is a metro-map name with such a word, `Nagar` or `Greater` before or after it (`Mumbai Suburban`, `Bengaluru Urban`, `South Delhi`, `Kanpur Nagar`) and `State / City` is not in `city_allowlist.json` with a reason, or its `city_source` is not `district`; or `city_source` is not one of the three values; or an entry of `towns` is such a fragment or sits on a `metro_map` record. A bare fragment cannot be allow-listed |

| 12 | lgd-agreement | Fewer than 0.93 of the pincodes carry a district that the supplied LGD pincode-to-district reference lists for that pincode; or the reference covers less than half of the table's pincodes; or the file cannot be read. **SKIPPED, not passed, when `--lgd-pincode-districts` is absent** (section 11) |

A failing gate is a reason not to ship, not a warning. A skipped gate is not
a pass. Fix the table (add the
district, the alias with its source, the allow-list entry with its reason, or
the override) and run again.

## 5. Refresh

1. Download the new file by hand (section 1).
2. Run the build and the gates (section 2). Read the printed diff against the
   shipped table: added and removed keys, state changes, district changes.
3. Expect gate 5 to fail when India Post starts printing a new district. Add
   the name to `district_reference.json`, or an entry to
   `district_overlay.json` if it is a rename, with the page that states it.
4. Expect gate 4 to fail for a new border pincode or a mislabelled one. Border
   pincodes go in `prefix_allowlist.json`; mislabelled ones in
   `pincode_overrides.json`.
5. Expect gate 11 to fail when a metro's district is split or renamed, or
   when the vote moves a pincode into a district the metro map does not
   cover. Add or widen an entry in `metro_cities.json` (section 8).
6. Expect gate 12 to fail when the directory starts printing a district
   under a spelling the reference writes differently, or when a block of
   pincodes sits in the wrong district. Add the spelling to
   `district_overlay.json` from the official list, or correct the pincodes;
   never lower the floor.
7. When all twelve gates pass, gate 12 included, copy `pincodes.json` and
   `localities.json` into `bharataddress/data/` (or rerun the build with
   `--write-package` and remove any file the package does not read), then
   write the packaged manifest:

   ```sh
   python3 -I scripts/directory/package_manifest.py \
       --build-manifest /path/outside/repo/directory-out/SOURCES.json \
       --lgd-districts /path/outside/repo/lgd_districts.csv --lgd-retrieved YYYY-MM-DD
   ```

   It keeps the build's entries for the files that are shipped, adds entries
   for the bundled files the build does not produce and records the hash of
   the build manifest it started from. Update `DATA_LICENSES.md` and `NOTICE`
   with the attribution line from `SOURCES.json`, update
   `tests/test_directory_baseline.py` in the same commit as the data where
   possible, and commit.

Tests: `PYTHONPATH=. python3 -m pytest tests/test_directory_build.py
tests/test_directory_build_city.py tests/test_directory_build_lineage.py
tests/test_directory_build_lgd_gate.py tests/test_directory_build_lgd_names.py
-q`. They use a synthetic fixture
written in the first test file and synthetic reference files; no real
directory row and no row of any LGD file is in the repository.

## 6. Where the name tables come from

- **`district_reference.json`** was seeded from the district labels of the
  directory itself (754 labels in the mirror), not from the Local Government
  Directory. Since 2026-12-24 thirty-one of its names are the official LGD
  English names and ten LGD districts have been added (section 12); it now
  holds 764 names. On 2026-12-25 nine more names followed the list (section
  13). The rest of this section describes the tables as they
  were before that reconciliation. One request to `lgdirectory.gov.in` returned an error page and no
  list. The third-party LGD snapshot whose terms forbid redistribution was not
  used, nor was any OpenStreetMap or 2012 India-Codes data.
- **`--lgd-districts`** takes a CSV with a state-name column and a
  district-name column (headers containing "state"/"name" and
  "district"/"name"). Download the district list from
  <https://lgdirectory.gov.in> by hand. In a scratch cross-check against a
  community copy of that list (790 districts, not committed, licence unclear),
  48 of the 745 canonical names had no exact match. They are spelling
  differences (Ahmadabad / Ahmedabad, Anugul / Anugola, 24 Paraganas North /
  North 24 Parganas) and need alias entries taken from the official list
  before gate 5 can pass with `--lgd-districts`. LGD also lists about 45
  newer districts that the directory does not print yet.
- **`district_overlay.json`** has 51 entries: 45 with a fetched source and 6
  with a `reason` (below). Of the 45, those that change the name the
  directory prints, each with a dated source (for Narmadapuram and Sribhumi the
  date is that of an approval, not of the notification): Aurangabad to Chhatrapati
  Sambhajinagar and Osmanabad to Dharashiv (Maharashtra, notification
  2023-09-15); Ahmednagar to Ahilyanagar (2024); Hoshangabad to Narmadapuram
  (2022); Ramanagara to Bengaluru South (2025-05-23); Karimganj to Sribhumi
  (2024-11); and the four Sikkim districts to Gangtok, Gyalshing, Mangan and
  Namchi (2021-12). The rest attach an old or variant name to a name the
  directory already prints: Allahabad (Prayagraj), Faizabad (Ayodhya), Gurgaon
  (Gurugram), Mewat (Nuh), the 2014 Karnataka batch (Bangalore, Bangalore
  Rural, Belgaum, Bellary, Bijapur, Chikmagalur, Gulbarga, Mysore, Shimoga,
  Tumkur), six Uttar Pradesh reversions of 2012 (Jyotiba Phule Nagar, Mahamaya
  Nagar, Panchsheel Nagar, Prabudh Nagar, Kanshiram Nagar, Bhimnagar),
  Alleppey and Quilon, Nawanshahr, North Cachar Hills, Warangal Urban and
  Rural, Nellore, Kadapa, Khandwa and West Nimar, Puducherry district, and
  four Odisha spellings. Most sources are Wikipedia pages, a secondary source;
  confirm against the gazette before release.
- **Six entries carry a `reason` instead of a source** (eight aliases). They
  attach another spelling or written form to the name the directory already
  prints; no page was fetched, and the loader refuses a reason on an entry
  that rewrites a directory label. They are the spellings the held-out
  district-recall diagnosis of 2026-12-24 found unknown to the tables:
  `South Andaman` (South Andamans); `Visakhapatnam` (Visakhapatanam);
  `Alluri Seetharama Raju`, `Alluri Sitarama Raju` and `Alluri Seetarama
  Raju` (Alluri Sitharama Raju; matching ignores spaces, so `Sitharamaraju`
  resolves too); `Ananthapuramu` and the label form `Ananthapuramu (D)`
  (Anantapur; the second is marked `"city_alias": false` so that it never
  appears in `city_aliases`); `Kamrup Metropolitan` (Kamrup Metro). (Since section 13 the Visakhapatnam
  and Ananthapuramu pairs are sourced entries with the LGD name canonical,
  so four entries carry a reason: South Andaman, the Alluri spellings, the
  `(D)` form and Kamrup Metropolitan.) All are
  in `district_aliases.json`. All but the `(D)` form also appear in
  `city_aliases` of the records whose city is the district name.
- **No alias joins two districts.** Kamrup and Kamrup Metro stay separate
  canonical names; the loader reports an alias that already resolves to
  another district, and the pair is related in `district_lineage.json` only
  (section 10).

### Renames looked for and NOT included

Each of these lacked a fetched page that states the change for the district.

- Trivandrum, Trichur, Palghat, Calicut, Cannanore (Kerala): only a general
  statement that some districts were renamed in 1990.
- Tuticorin to Thoothukudi: the rename found concerns the town. The directory
  prints `TUTICORIN`; LGD writes Thoothukkudi. **Paired in section 12** on
  the official LGD list and a page fetched for the district; that reverses
  this bullet and was the weakest of the pairings (no sentence of the page
  calls the district Tuticorin). **Re-sourced in section 13** on a page that
  does.
- Bengaluru Rural to Bengaluru North: stated on one page, without a date.
- Y.S.R. to YSR Kadapa (2025): year only. `YSR Kadapa` is attached as an alias.
- East Nimar to Khandwa: no date. The directory's `East Nimar` is kept and
  `Khandwa` is an alias, which may be the wrong way round. **Settled in
  section 12:** the canonical name is LGD's `Khandwa (East Nimar)` and both
  are aliases.
- Pondicherry to Puducherry (district): no date. Handled the same way.
  **Settled in section 13:** the canonical name is LGD's `Puducherry` and
  `Pondicherry` is the alias.
- Cuddapah to Kadapa, Mohali to S.A.S. Nagar, Ropar to Rupnagar, Muktsar to
  Sri Muktsar Sahib (city only on the page fetched), Sant Ravidas Nagar to
  Bhadohi, Chhatrapati Shahuji Maharaj Nagar to Amethi.
- Leh against "Leh Ladakh": the directory prints `LEH LADAKH`; nothing found.
- Bardhaman is a split (Purba and Paschim Bardhaman, 2017), not a rename, so
  the old name cannot map to one district.
- Dates for Allahabad to Prayagraj (district) and for the state notifications
  of Ahilyanagar and Narmadapuram were not confirmed.

## 7. Dry run on the mirror (2026-12-24)

Input: `github.com/aadityatamrakar/india-pincode`, `data/pincode-data.csv.gz`
at commit `a4180f25`, SHA-256 `d85eb4bf…adc66fd5`, 165,627 rows, 19,586
pincodes. Mirror, not verified against the official file.

- 19,486 keys (100 dropped: no usable state or district); 36 states; 745
  districts; 1,173 multi-district pincodes; 49 multi-state; 919 ambiguous.
- Centroids for 19,350 keys (99.30%).
- `city_source`: `metro_map` 788, `head_office` 339, `district` 18,359. 820
  distinct city names, 824 distinct (state, city) pairs (741 names when city
  was the district); 2,015 records carry `city_aliases`. With the second
  head-office guard, now switched off (section 8), the figures were 788, 543
  and 18,155, and 942 names: 204 pincodes moved from `head_office` to
  `district` and nothing else changed.
- (Figures of the run before gate 12 existed; the run with gate 12 is in
  section 11.) Ten of the eleven gates pass, gate 11 among them (two allow-listed values:
  `Bengaluru Rural` on 14 records, `Kanpur Dehat` on 16).
  **Gate 4 fails**: 8 prefix violations, 3 allow-listed
  (781131, a real border pincode; 900056 and 900099, Army Postal Service) and
  5 not.

The five are pincodes whose every usable row is mislabelled in the mirror.
The circle, division and coordinates in the same rows point elsewhere:

| Pincode | Mirror label | The same rows say |
|---|---|---|
| 334002 | Chhattisgarh / Raipur | Rajasthan Circle, Bikaner Division, 28.02 N 73.32 E |
| 384316 | Rajasthan / Nagaur | Gujarat Circle, Mahesana Division, 23.71 N 72.52 E |
| 504346 | Andhra Pradesh / Prakasam | Telangana Circle, Adilabad Division, about 19.5 N 78.7 E |
| 612906 | Kerala / Kozhikode | Tamilnadu Circle, Tiruchirapalli Division, 11.24 N 79.46 E |
| 799001 | Telangana / Nirmal | North Eastern Circle, Agartala Division, 23.83 N 91.28 E |

799001 (Agartala) is labelled Tripura in the shipped table, so this one is a
regression until it is corrected. They may be artefacts of the mirror. Check them in the official file; if they
are still wrong there, add entries to `pincode_overrides.json`. The state is
clear in each case; the district needs a source.

## 8. The city rule

A field called `city` must hold what a person would write as the city or town.
The directory has no such column, so `scripts/directory/cities.py` derives it
from the directory's own columns and one small hand-written table. No outside
gazetteer is read and no city is invented. The first step that answers wins;
`city_source` records it.

1. **`metro_map`** - `scripts/directory/metro_cities.json` maps the listed
   canonical districts of one state, optionally narrowed to pincodes that
   start with one of `pincode_prefixes`, to a city. `aliases` (old or other
   names) are written to `city_aliases`.
2. **`head_office`** - the pincode holds exactly one head office (office type
   `HO`) and the postal division of that head office is named after it,
   comparing the two names without case, punctuation, the word `Division`
   and the qualifiers `North`, `South`, `East`, `West`, `Central`, `City`,
   `Moffusil`, `GPO`, `HO`, `HQ` (guard (a)). The city is the head office's
   name without its suffix. If the tables know that name as another name of
   the district, the district's name becomes an alias.

   A second guard, (b), is **switched off**: at least two other offices of
   the same district carry the head office's name as their first or last
   words (for a head office `Sampleganj`: `Sampleganj Bazaar`, `East
   Sampleganj`). The code is kept behind `HEAD_OFFICE_CARRIER_GUARD = False`
   in `cities.py`, with a test for each setting. See "Decided by the owner"
   below.
3. **`district`** - otherwise the district name. `city_aliases` then holds
   the old district names from `district_overlay.json` (`Allahabad` for
   `Prayagraj`, `Belgaum` for `Belagavi`).

A metro entry with `"after_head_office": true` gives way to step 2, so a town
with its own head office inside a mapped district keeps its name.

### Decided by the owner (2026-12-24)

- **Guard (a) only.** The second head-office guard (b) is removed from the
  rule until the official directory file is available. The measured support
  for it was weak (see "What was measured"). On the mirror it had added 204
  pincodes; those now answer with the district.
- **`Delhi`, with `New Delhi` as an alias.** All eleven districts of Delhi
  answer `Delhi`, and `New Delhi` is in `city_aliases` on every Delhi
  pincode.

### The metro map

| City | Covers | Old names | Deliberate limits |
|---|---|---|---|
| Delhi | All eleven districts of Delhi | New Delhi | Decided by the owner: `Delhi` everywhere, the New Delhi district included |
| Mumbai | Mumbai, Mumbai Suburban | Bombay | Thane district's prefix-400 pincodes (Thane, Navi Mumbai) are not included |
| Bengaluru | Bengaluru Urban; Bengaluru Rural for prefix 560 only | Bangalore | The rest of Bengaluru Rural stays the district name (allow-listed in gate 11) |
| Ramanagara | Bengaluru South, after the head-office step | | The directory still prints `RAMANAGARA`; that label is used instead of the 2025 name, which reads as part of the city |
| Chennai | Chennai | Madras | Prefix-600 pincodes of Chengalpattu, Thiruvallur and Kanchipuram are not included |
| Kolkata | Kolkata, prefix 700 | Calcutta | Prefix-700 pincodes of the two 24 Parganas districts are not included |
| Hyderabad | Hyderabad; Medchal Malkajgiri and Ranga Reddy for prefix 500 only | | Secunderabad is not separated; prefixes 501 and 509 stay with their district |
| Pune | Pune, prefix 411 | | The rest of the district goes to steps 2 and 3 |
| Ahmedabad | Ahmadabad, after the head-office step | Ahmadabad | Whole district; the directory's spelling becomes an alias |
| Gurugram | Gurugram, after the head-office step | Gurgaon | |
| Kanpur | Kanpur Nagar, after the head-office step | | Kanpur Dehat stays the district name (allow-listed) |
| Guwahati | Kamrup Metro, prefix 7810 | Gauhati | Added 2026-12-25 with a source (the district's website names Guwahati as its headquarters). The six pincodes outside the prefix stay the district name |

Cities whose district already has the same name (Jaipur, Surat, Lucknow,
Nagpur, Indore and so on) need no entry: step 3 gives the right answer.

**To extend it**, add an entry with `city`, `state`, `districts` (canonical
names from `district_reference.json`; the build stops on any other spelling),
optionally `pincode_prefixes`, `aliases` and `after_head_office`, and a
`reason` that a reviewer can check against the directory: which divisions or
regions the pincodes sit in, how many there are, and what was left out on
purpose. When two entries cover one district the longest matching prefix
wins; two entries for exactly the same pincodes are an error. A value gate 11
rejects that really is only a district name goes in `city_allowlist.json`
with its reason instead.

### What was measured (mirror, not verified against the official file)

Agreement of each candidate with (a) the `city` of the shipped table on the
18,971 shared keys and (b) the `city` labels of `tests/data/gold_200.jsonl`
joined by pincode (185 rows). Neither is the truth: the shipped city is a
post-office area or taluk on many rows, and the gold labels were aligned to
the shipped table. "Agree" counts an exact match or an old name of the same
place. The metro columns are the pincodes of Delhi, Mumbai (two districts)
and prefixes 560, 600, 700, 500, 411, 380, 395, 302.

| Candidate | Fires on | Agrees with shipped | In the ten metros | Agrees with gold (rows) | Gold, metros |
|---|---|---|---|---|---|
| District name | 18,971 | 51.5% | 56.0% of 780 | 70.3% of 185 | 75.5% of 98 |
| Division name without qualifiers | 18,971 | 43.6% | 59.6% | 67.0% | 69.4% |
| Region name without qualifiers | 15,523 | 8.8% | 61.4% of 660 | 47.2% of 142 | 60.5% of 81 |
| Name of the only delivery sub or head office | 18,925 | 9.2% | 3.2% | 25.4% | 9.2% |
| The same, when the pincode also has branch offices | 16,077 | 9.2% | 3.8% | 45.1% of 51 | 25.0% of 12 |
| Head office name, any | 807 | 45.4% | 16.4% of 61 | 48.6% of 70 | 15.4% of 26 |
| Head office name = division name | 348 | 67.5% | 66.7% of 15 | 73.8% of 42 | 40.0% of 10 |
| Head office name carried by two other offices | 479 | 60.1% | 40.9% of 22 | 66.0% of 47 | 36.4% of 11 |

What these numbers say:

- The **delivery office's name** is a neighbourhood in a city and a village
  post town elsewhere. It reproduces the defect the held-out evaluation
  counted (the table's city is a post-office area, not the town written) and
  is not used.
- **Division and region names** find the metro for Delhi, Mumbai, Chennai,
  Kolkata and Hyderabad but are wrong for most of the country. They are
  evidence for the reasons in the metro map, not a rule.
- A **head office** was measured under two guards; the build now uses guard
  (a) alone, and the figures in this bullet and in the two tables below it
  were taken with both guards on and have not been taken again. The
  references do not settle this: against the shipped table the
  `head_office` records agree less often than the district name does on the
  same keys (58.6% against 60.4% of 543), and only the gold rows favour them
  (70.7% against 65.9% of 41). The support is the author's own reading of
  the names, not a measurement: the 85 names that differ from the district
  under guard (a) and the 204 pincodes that guard (b) adds all read as towns,
  with five borderline cases that are parts of a larger city (Srirangam
  under (a); Morar, Palayankottai, Belgharia, Jalandhar Cantt under (b)).
  Without a guard the head office is often a neighbourhood
  (Saraswathipuram, Lashkar, Park Town). With one other office carrying the
  name about one in eight is (Lucknow Chowk, Meerut City, Nashik Road), so
  the threshold is two.

The candidate table above was computed on all 18,971 shared keys and counts
an old name through the district tables and a short list of metro names.
The table below uses the built output: 18,922 keys (49 shipped values such
as `#N/A` left out) and counts an old name through `city_aliases` and the
district tables. That is why the district rule reads 51.5% there and 50.6%
here.

The rule as it was built with both head-office guards, against the old
district rule. Not measured again with guard (a) alone: the 204 pincodes that
guard (b) added now answer with the district, so the `head_office` row
describes 543 records where the build now has 339, and the "New rule" row
and the evaluation figures below it will have moved a little:

| | Shipped city, 18,922 keys | Ten metros, 780 | Gold rows, 185 | Gold, metros, 98 |
|---|---|---|---|---|
| City = district | 50.6% | 51.9% | 69.2% | 73.5% |
| New rule | 51.9% | 76.7% | 81.6% | 94.9% |
| New rule, `metro_map` records only | 86.9% of 746 (district: 53.8%) | | 95.7% of 93 (73.1%) | |
| New rule, `head_office` records only | 58.6% of 543 (district: 60.4%) | | 70.7% of 41 (65.9%) | |

Public evaluation (`scripts/evaluate.py`, 200 rows) in a scratch copy with
the data rebuilt under both guards: city F1 0.662 (shipped data 0.959; city = district 0.585),
district F1 0.647 (0.965), state 0.968 (0.971). 61 rows that matched on city
with the shipped data no longer do, and 3 are gained:

| Rows | Cause |
|---|---|
| 27 | Rename only: the gold's name is now in `city_aliases` (`Bangalore` on 23 rows, `Allahabad`, `Mysore`, `Gurgaon`, `Hoshangabad`). The parser does not read `city_aliases` yet |
| 12 | The gold city is the old table's district, and the district is now another one or spelt differently (Anantapur / Sri Sathya Sai, Puri / Khordha, Hissar / Hisar) |
| 11 | The gold city is the old table's post-office area or taluk (Sohna, Kasauli, Savner, Bidhan Nagar); the rebuilt city is the district |
| 10 | The gold city is the old table's value and the rebuilt value is another name for the place or a town inside it (Mahadevapura / Bengaluru on 3 rows, Mangalore / Mangaluru, Hazipur / Hajipur, Krishna / Vijayawada, Gautam Buddha Nagar / Noida) |
| 1 | The pincode is not in the mirror |

In all 61 rows the gold label is exactly the old table's value. Of the 34
rows that are not in `city_aliases`, the address text contains the rebuilt
city and not the gold one in 12, the gold city and not the rebuilt one in 9
(a town written in the address that the table overrides with the district:
the real loss), both in 5 and neither in 8. If the parser matched
`city_aliases`, the 27 rows would return and city F1 would be about 0.80
(arithmetic, not a run).
District F1 is untouched by this change: 32 of its 61 lost rows are renames,
28 are districts that the rebuilt table splits or names differently, 1 is
the absent pincode.

### What remains unresolved

- 18,359 of 19,486 records still answer with the district name. Towns that
  have only a sub office (Sohna, Kasauli, Savner) cannot be told from
  neighbourhoods with the directory alone.
- The head office gives a town to its own pincode only. Other pincodes of
  the same town (a second delivery pincode, its suburbs) keep the district.
- A head-office town can contradict the district the vote chose, where the
  district label in the mirror is wrong: `Agartala` under Telangana / Nirmal
  (799001, one of the five mislabelled pincodes), `Kanpur` under Fatehpur
  (208001). The town is the better answer in each; the district needs the
  fix. (246761, where the mirror's district is Aligarh and the head office
  is Dhampur, answers `Aligarh` now that guard (b) is off.)
- Head-office names follow the directory, including its old spellings and
  errors: `Calicut`, `Cuddapah`, `Burdwan`, `Faizabad`, `Osmanabad`,
  `Sriganganagar`, and `BDeoghar` in the mirror. Where the tables know the
  name as the district's, the current name is in `city_aliases`.
- District names used as cities keep the directory's spelling
  (`Visakhapatanam`, `Lakshadweep District`, `24 Paraganas North`). Gate 11
  does not judge those; it only rejects fragments and metro district names.
- (Settled: the parser and the validator read `city_aliases`, `city_source`
  and `towns`; see "Towns and the parser" below.)

### Towns and the parser (2026-12-25)

With `city_source` `district` on 18,359 of 19,486 records, the parser
answered with the district name even when the address named the town. Three
changes, all rebuilt from the same official file (sha256 `701ee84b...`):

1. **`towns`.** A record lists the cleaned name of a head office of its
   pincode when (a) the record's city does not come from the metro map, (b)
   the name has three letters or more and is not junk or a compass or
   administrative word, (c) no other head office has a pincode with the same
   first four digits (`cities.TOWN_PREFIX_DIGITS`), and (d) the name is not
   the record's city or an alias of it. `cities.head_office_towns`.
   Measured on the official file: 811 head-office rows; 57 on metro-map
   records; 339 name their record's city (`head_office`); 415 sit on
   district-derived records, 97 of them under the district's own name. Of
   the other 318, 189 pass (c) and are listed, one per record. Read by eye,
   none of the 189 is a neighbourhood; about fourteen carry an office
   qualifier nobody writes (`Faridabad NIT`, `Nashik Road`, `Kalyan City`,
   `Tonk Raj`, `Bilaspur Bilaspur HP`), which only means they never match.
   The 129 that (c) leaves out mix neighbourhoods (`Shastri Nagar`, `Lohia
   Nagar`, `Saraswathipuram`, `Agra Fort`) with real towns that share four
   digits with another head office (`Batala`, `Miraj`, `Hubballi`, `Kochi`):
   the rule prefers missing a town to naming a neighbourhood. `towns` never
   changes `city`.
2. **The parser rule.** For a record with `city_source` `district`, a town
   named in the address is returned as `city` and the record's value in
   `pincode_city`. A town is a town of the record's (state, district) (the
   city or an alias of a `metro_map` or `head_office` record of that
   district, or a `towns` entry), or a gazetteer city of the record's state
   that is not one of the pincode's own office names and is written last.
   The gazetteer (`states.city_state`) accepts a `head_office` city or a
   `towns` entry with fewer than five pincodes when no post office of another
   state bears exactly that name. The README has the full rule.
3. **Metro map: Guwahati.** Kamrup Metro (Assam), prefix 7810 (37 of its 43
   pincodes), answers `Guwahati` with alias `Gauhati`. Source, in the entry:
   the district's website (`kamrupmetro.assam.gov.in/about-us/history`, read
   2026-12-25) states that the district's headquarters is Guwahati. The page
   does not state the alias; it was asked for as the city's former spelling. The six
   pincodes outside the prefix (781128, 781150, 781171, 782401 to 782403)
   keep the district as their city. `Secunderabad` was reviewed and is not an
   alias of `Hyderabad` (a twin city, not another name); the parser keeps it
   in `stated_city`. Whether its pincodes should answer `Secunderabad` is
   still open.

After the rebuild: `metro_map` 825, `head_office` 338, `district` 18,323;
3,010 records with `city_aliases`; 189 with `towns`; 823 distinct city names.
Gates: 1 to 11 PASS, gate 12 SKIPPED (no pincode-level LGD reference;
nothing substituted), `NOT RELEASE-READY` printed for that reason.
`pincodes.json` sha256 `d639d247...`, 5,629,369 bytes; `localities.json`
unchanged.

Names the gazetteer knew before the directory was rebuilt (old table at
`19f8366`) and not after: 181. Known again: 31. Recognised inside their own
district only, because a post office of another state has the name: 7
(`Arrah`, `Bhuj`, `Bijapur`, `Jagdalpur`, `Karwar`, `Palanpur`, `Suri`;
`Jagdalpur` only under the suspect Raipur record noted below, so six). Still
unknown: 143, of which 79 are not names in the official file (old spellings
and errors of the old table), 56 are sub post offices or head offices that
rule (c) leaves out, and 8 are district names with under five pincodes or
used in two states. No outside list was used.

Still open: a town with only a sub post office (`Manimajra`) cannot be told
from a neighbourhood with this file; `Jagdalpur` and `Kanker` head offices
sit on records whose district is `Raipur`, and `Dhampur` on `Aligarh`, which
looks like a district error in the vote for those pincodes and was not
examined here. (Examined in section 13: 246761 is overridden to Bijnor; the
two Raipur records are part of a block the file labels Raipur and are left.)

## 9. Open questions for the owner

Decided and no longer open (section 8, "Decided by the owner"): `Delhi` with
`New Delhi` as an alias; head-office guard (a) only.

1. **Metro boundaries left out on purpose** (section 8): prefix-600
   pincodes outside Chennai district (40; a head office names Tambaram for
   one), prefix-700 pincodes in the 24 Parganas (89; head offices name
   Barrackpore, Barasat and Baruipur), Thane and Navi Mumbai under prefix 400
   (19), Secunderabad inside Hyderabad, and Gandhinagar next to Ahmedabad.
   Also `Ramanagara` for the Bengaluru South district; `Ahmedabad`,
   `Gurugram` and `Kanpur` for their whole districts (an address written
   `Sohna` now answers `Gurugram`); and whether `Ernakulam` district should answer
   `Kochi` (the head office of 682001 says so, but its division is not
   named after it, so with guard (a) alone no pincode answers `Kochi`).
2. **Existing tests on rebuilt data** (run in a scratch copy with both
   head-office guards on, nothing committed, not run again since): 2 of the 199 that run change from pass to fail, the same two
   as under the district rule; the 4 skipped tests need the optional
   transliteration extra and were not evaluated.
   - `test_parse_components[bangalore_mg]` expects city `Bangalore` and gets
     `Bengaluru` (`Bangalore` is in `city_aliases`, which the parser does
     not read).
   - `test_en_regression_gate_within_tolerance`: city F1 0.959 to 0.662 and
     district F1 0.965 to 0.647; the causes are in section 8. The set's
     labels were aligned to the old table, so the set needs relabelling, or
     the gate rebaselining, before rebuilt data can ship.
3. **Teaching the parser `city_aliases`**: match the old name in the text,
   and decide whether to answer with the name the person wrote.
4. **`state_languages.json`** is keyed by the old labels `Pondicherry`,
   `Lakshdweep` and `Chattisgarh`. The rebuilt table says `Puducherry` and
   `Lakshadweep`, so those lookups stop matching until that file is updated.
5. **State display strings.** `Dadra and Nagar Haveli and Daman and Diu`
   (LGD prefixes "The"), `Jammu and Kashmir` (was `Jammu & Kashmir`),
   `Andaman and Nicobar Islands` (was `Andaman Nicobar`).
6. **District display strings** follow the directory: `Y.S.R.`, `SPSR
   Nellore`, `Leh Ladakh`, `Ahmadabad`, `24 Paraganas North`, `Lakshadweep
   District`. Decide whether to adopt LGD spellings once the official list is
   in hand. **Partly done (section 12):** the 31 names absent from the LGD
   list now follow it (`Ahmedabad`, `North 24 Parganas`); `Y.S.R.`, `SPSR
   Nellore`, `Leh Ladakh`, `Lakshadweep District` and the other names that
   already resolved keep the directory's string. **Done for the names LGD
   spells differently (section 13):** `Sri Potti Sriramulu Nellore`,
   `Visakhapatnam`, `Ananthapuramu`, `Puducherry` and five more. `Y.S.R.`,
   `Leh Ladakh` and `Lakshadweep District` are LGD's own strings.
7. **The five mislabelled pincodes** in section 7 (overridden, section 12;
   the district of 504346 is unverified), and whether Army Postal
   Service pincodes (prefix 90) belong in the table at all.
8. **Transposed coordinates** (791 rows in the mirror) are rejected. Swapping
   them back would be a repair of the source; coverage passes without it.
9. **Centroid quality.** Against the shipped centroids on 15,912 shared keys
   the median distance is 3.4 km, the 90th percentile 28.9 km and the 99th
   146.9 km. State extents for states with fewer than 100 pincodes are a
   plain minimum and maximum, so one bad value widens them (Nagaland,
   Tripura). Coverage is 99.30%, but a single-office pincode with a
   wrong coordinate inside its own state and within 200 km of its sorting
   district is accepted. The thresholds (50, 100, 200 km) are judgement.
10. **Size.** `pincodes.json` is 5.57 MB (4.27 MB today) and `localities.json`
   2.26 MB (2.57 MB). The pre-commit hook rejects files over 1 MB, so
   committing the rebuilt data needs a decision on the hook, not a bypass.
11. **`district_aliases.json`** is a new file. Shipping it and teaching the
    parser and validator to read it is work for the parser side.
12. **Dropped keys.** 7,740 shipped keys are absent from the mirror and 515
    are new. 100 mirror pincodes are dropped because every row has `NA` for
    state or district.
13. **`DATA_LICENSES.md`, `NOTICE` and the old scripts**
    (`build_pincode_data.py`, `build_pincode_centroids.py`) are untouched.
    They change when the rebuilt data is committed.

## 10. District split lineage (`former_districts`)

An address often names the district a place belonged to before a split, and
a table sometimes still carries the parent where the place is now in the
child. `scripts/directory/district_lineage.json` records, for each district
**created by a split**: `state`, `district`, `parents` (one or more),
`year` and `source`. The build writes the parents to the optional key
`former_districts` of every record whose district has a sourced entry. No
existing key changes, and a record without lineage has no such key.

- **Sourcing.** The standard is that of `district_overlay.json`: `source` is
  a public page that was fetched on the `retrieved` date and states the split
  for that district, and `evidence` is a short quotation from it. An entry
  without such a page has `"source": "unverified"`. It stays in the file for
  review, the build report counts it and the records it would have touched,
  and **nothing is written for it**. Gate 5 fails if a record carries a
  `former_districts` that the sourced entries do not give.
- **What is in the table now.** Thirty-one entries, all sourced: the
  fourteen below and seventeen for LGD districts that no pincode votes for
  (section 12). `Konaseema` is now written `Dr. B.R. Ambedkar Konaseema`,
  the LGD name. The fourteen were **all sourced** on
  2026-12-24 (they had been written from general knowledge and were
  `unverified` until then). Every listed parent was checked against a page
  fetched that day; no page contradicted a parent or added one, so the
  parents are unchanged. Five entries rest on the official district page.
  For the other nine the official page was fetched and does not state the
  parents (six), or the guessed host name did not resolve (Konaseema, NTR,
  Sri Sathya Sai); those nine rest on the district's Wikipedia article, a
  secondary source: **confirm against the gazette before release**.
  Parents are written as the tables' canonical names, which since section
  13 are `Visakhapatnam`, `Ananthapuramu` and `Sri Potti Sriramulu Nellore`
  (the table below was written before that and shows the earlier strings
  `Visakhapatanam`, `Anantapur`, `SPSR Nellore`); the pages write YSR Kadapa,
  Anantapur and Nellore for `Y.S.R.`, `Ananthapuramu` and `Sri Potti
  Sriramulu Nellore`. The fetched text of the Kamrup Metro page breaks off in
  the date ("... the old Kamrup district on 3"), so its year 2003 is not
  taken from that page. The Wikipedia articles also describe a later
  reorganisation of 31 December 2025 (a Polavaram district out of Alluri
  Sitharama Raju, boundary changes to Annamayya and Tirupati); it is not in
  this table and was not checked.

  | State | District (year) | Parents | Source (retrieved 2026-12-24) |
  |---|---|---|---|
  | Andhra Pradesh | Alluri Sitharama Raju (2022) | East Godavari, Visakhapatanam | Wikipedia: `en.wikipedia.org/wiki/Alluri_Sitharama_Raju_district` |
  | Andhra Pradesh | Anakapalli (2022) | Visakhapatanam | Wikipedia: `en.wikipedia.org/wiki/Anakapalli_district` |
  | Andhra Pradesh | Annamayya (2022) | Chittoor, Y.S.R. | Wikipedia: `en.wikipedia.org/wiki/Annamayya_district` |
  | Andhra Pradesh | Bapatla (2022) | Guntur, Prakasam | official: `bapatla.ap.gov.in/about-district/` |
  | Andhra Pradesh | Eluru (2022) | Krishna, West Godavari | official: `eluru.ap.gov.in/about-district/` |
  | Andhra Pradesh | Kakinada (2022) | East Godavari | Wikipedia: `en.wikipedia.org/wiki/Kakinada_district` |
  | Andhra Pradesh | Konaseema (2022) | East Godavari | Wikipedia: `en.wikipedia.org/wiki/Konaseema_district` |
  | Andhra Pradesh | NTR (2022) | Krishna | Wikipedia: `en.wikipedia.org/wiki/NTR_district` |
  | Andhra Pradesh | Nandyal (2022) | Kurnool | Wikipedia: `en.wikipedia.org/wiki/Nandyal_district` |
  | Andhra Pradesh | Palnadu (2022) | Guntur | official: `palnadu.ap.gov.in/about-district/` |
  | Andhra Pradesh | Parvathipuram Manyam (2022) | Srikakulam, Vizianagaram | official: `parvathipurammanyam.ap.gov.in/about-district/` |
  | Andhra Pradesh | Sri Sathya Sai (2022) | Anantapur | Wikipedia: `en.wikipedia.org/wiki/Sri_Sathya_Sai_district` |
  | Andhra Pradesh | Tirupati (2022) | Chittoor, SPSR Nellore | Wikipedia: `en.wikipedia.org/wiki/Tirupati_district` |
  | Assam | Kamrup Metro (2003) | Kamrup | official: `kamrupmetro.assam.gov.in/about-us/history` |

- **To source an entry**, fetch a page that states the parent(s) of that
  district, replace `"unverified"` with its URL, and add `evidence` and
  `retrieved`. The loader rejects a sourced entry without both, a name that
  is not canonical for the state, a district listed as its own parent and a
  duplicate entry.
- **Reading the key.** With two parents (`Alluri Sitharama Raju`) the
  pincode belonged to one of them; the table does not say which.
- **Left out on purpose.** An older district that only gained or lost
  territory is not "created by a split": East Godavari took in part of West
  Godavari in 2022 and has no entry. Other splits (the Assam districts of
  2015 to 2021, Telangana 2016, Bardhaman 2017) are not listed yet.
- **Kamrup and Kamrup Metro are different districts.** They are related
  here and nowhere else; no alias joins them.

## 11. Gate 12 and the withdrawn held-out threshold

**Decided by the owner (2026-12-24).** The held-out district-recall
threshold of 0.70 is withdrawn. It is replaced by gate A, which is gate 12
(pass or fail), and by measure B, which is reported by
`scripts/heldout/score.py` and must not fall.

**Why.** The held-out labels copy the district the address writes, and on
bank rows that district is among the districts LGD lists for the pincode on
only about 63% of rows, so a table identical to the government mapping would
score about 0.60 against a 0.70 threshold. A gate must be one that a correct
table passes, so the table is now judged against the pincode-to-district
reference, and held-out recall is reported on the rows where the label and
that reference agree.

### Gate A = gate 12 (`lgd-agreement`)

The share of pincodes whose table district is among the districts an LGD
pincode-to-district reference lists for that pincode must be at least
**0.93**. The floor is the constant `MIN_LGD_DISTRICT_AGREEMENT` in
`gates.py`. It was set on 2026-12-24, after the value on the mirror had been
seen, and must not be lowered to make a build pass.

- **Reference file** (`--lgd-pincode-districts PATH`, outside the
  repository; the gate command refuses a path inside it). Either
  - a CSV (`.csv` or `.csv.gz`) with a header, one row per pincode and
    district. Columns are found by name, ignoring case and punctuation:
    `pincode` (or `pin`), `district` (or `district_name`) and optionally
    `state` (or `state_name`). Other columns are ignored; a pincode may have
    any number of rows; or
  - a JSON file (`.json`): a list of objects with `pincode`, `district` and
    optionally `state`, or an object mapping each pincode to a list whose
    items are a district name or such an object.

  Build it from the official LGD village-to-pincode and urban-pincode
  downloads at <https://lgdirectory.gov.in>, by hand. Rows with a pincode
  that is not six digits or with an empty district are dropped.
- **Names** go through the same tables as the build: the reference's state
  through `aliases.canonical_state` (the table's own state for the pincode
  when the reference gives none), the district through
  `district_reference.json` and `district_overlay.json` by (state,
  district). Exact names and overlay aliases only; there is no similarity
  matching. A reference name that does not resolve agrees with nothing.
- **Counting.** A pincode counts as agreeing when the record's (state,
  district) is any one of the reference's resolved entries for it. Minority
  districts in the record's `districts` list do not count. Pincodes absent
  from the reference are left out of the denominator and reported. A
  pincode none of whose reference names resolves stays in the denominator
  as a disagreement, and the gate reports how many there are: those are
  missing aliases, to be added from the official list.
- **Coverage.** A reference that knows fewer than half of the table's
  pincodes fails the gate (`MIN_LGD_REFERENCE_COVERAGE`), so a small file
  cannot pass it. This guard was added with the gate; it is not part of the
  owner's decision.
- **Without the option** gate 12 is `SKIPPED`: exit status 2 and `NOT
  RELEASE-READY` in the last line (section 2).

### Measure B (reported, must not fall)

`python3 scripts/heldout/score.py DATA --lgd-pincode-districts PATH` reports,
for all rows and for each source group, district recall restricted to the
rows whose labelled district the reference confirms for the row's labelled
pincode, with the scorer's bootstrap interval (rows resampled). It also
reports a separate **lineage-compatible** recall, in which a parent and a
child of `district_lineage.json` (sourced entries only) count as a match;
that figure is never folded into the strict canonical one. See
`scripts/heldout/README.md`.

### Recorded values

**Mirror data and a third-party LGD snapshot, not official files.** The
directory input is the public mirror of section 7, and "LGD" is a
third-party snapshot of the LGD village-to-pincode map (17,197 pincodes)
whose terms do not allow redistribution; no row of it is in this repository.

From the diagnosis of 2026-12-24 (its own name resolver, which also accepted
names at least 0.8 similar within the state, and a hand-written lineage
table):

| | Shipped table | Rebuilt from the mirror |
|---|---|---|
| A. Table district is in the reference's set for the pincode | 0.711 (12,027 / 16,914) | 0.945 (16,213 / 17,161) |
| B. Canonical district recall on confirmed rows, bank (1,320 rows, 103 pincodes) | 0.509 (0.36 to 0.66) | 0.792 (0.66 to 0.91) |

The diagnosis's intervals for B resample pincodes; the scorer's resample
rows and will be narrower.

From gate 12 as implemented (build 1.3.0, mirror, same snapshot, exact names
and overlay aliases only):

- **0.909 (15,593 / 17,161): gate 12 FAILS on the mirror build.** 2,325
  table pincodes are absent from the snapshot. 81 of the snapshot's
  district names do not resolve through the tables, and on 1,221 pincodes
  no reference name resolves; those count as disagreement. On the 15,940
  pincodes where at least one name resolves the share is 0.978.
- The gap to 0.945 is mostly name resolution: the diagnosis accepted
  similar spellings and the gate does not. A scratch check that also
  accepted names at least 0.85 similar added 480 pincodes (0.937); names
  written in another word order are not recovered by that either. Whether
  the build clears 0.93 once the spellings are in the tables is not known
  until they are. Section 6 already notes
  that about 48 canonical names differ in spelling from the LGD list. The
  remedy is alias entries taken from the official LGD list, each with its
  source, not a lower floor and not similarity matching. The aliases were
  deliberately not mined from the snapshot.
- Gate 4 still fails on the five mislabelled pincodes of section 7. The
  other ten gates pass.
- `former_districts`: 0 records in that run, because all 14 lineage
  entries were then unverified. After they were sourced (section 10) the
  same build on the same mirror file writes it on **541 records** (14
  sourced, 0 unverified, 0 withheld), and nothing else in the build report
  changes; gates 4 and 12 fail exactly as above and the other ten pass,
  gate 5 among them. 2,199
  records carry `city_aliases` (2,015 before the eight new aliases).


## 12. Official inputs and the LGD district reconciliation (2026-12-24)

### Inputs

Both files were downloaded by the owner from data.gov.in on 2026-12-24 and
are kept outside the repository. Neither is committed.

| File | Page | Publisher | Rows | SHA-256 |
|---|---|---|---|---|
| All India Pincode Directory | <https://www.data.gov.in/resource/all-india-pincode-directory-till-last-month> | Department of Posts | 165,627 (19,586 pincodes) | `701ee84ba125a914e7ffc979c0308b3a041b8adffa85ec9d5f4e0579ecf062e5` |
| LGD district list | <https://www.data.gov.in/resource/local-government-directory-lgd-districts> | Ministry of Panchayati Raj | 785 districts, 36 states | `b8901c98350a4057d3371ce14228181e4bb12cc447f847490efee599a0e38b59` |

The LGD list's columns are `state_code`, `state_name_english`,
`state_name_local`, `state_census2011_code`, `district_code`,
`district_name_english`, `district_name_local`, `district_census2011_code`.
No snapshot date was recorded for either file, so `--snapshot` was left out.

```sh
python3 -I scripts/directory/build.py --input PINCODE.csv --out-dir OUT \
    --retrieved 2026-12-24 --lgd-districts LGD_DISTRICTS.csv
python3 -I scripts/directory/gates.py --out-dir OUT --input PINCODE.csv
```

### Before and after

| | Before | After |
|---|---|---|
| Our districts not in the LGD list | 31 | **0** |
| LGD districts not in ours | 71 | **40** |
| Gate 4 (prefix-rule) | FAIL, 5 not allow-listed | PASS |
| Gate 5 (districts, with `--lgd-districts`) | FAIL, 31 names | PASS |
| Gates passed / failed / skipped | 9 / 2 / 1 | 11 / 0 / 1 |

Gate 12 is `SKIPPED`: the pincode-level LGD file (villages with PIN codes)
is not available, and no other reference was put in its place. `gates.py`
exits 2 and prints `NOT RELEASE-READY`.

Effect on the output, against the build of the same file before the
reconciliation (19,486 keys in both): **925 records** carry a different
`district` string because their district's canonical name changed and
nothing else about the district did; one more, 533341, moved from East
Godavari to Dr. B.R. Ambedkar Konaseema because its vote is tied and ties
are broken alphabetically (`Konaseema` sorted after `East Godavari`, the new
name sorts before it); five changed through the overrides. `city` changed on
840 records and `city_aliases` on 841 (the district is the city on most of
them, and the directory's spelling is now an alias), `districts` on 107,
centroids on 3. The build is deterministic: gate 10 passes and two separate
runs gave byte-identical files.

### How the 31 and the 71 were classified

No name was paired by similarity, in the build, in the gates or in this
review: each pairing is an entry in `district_overlay.json` with an `lgd`
block (district code of the LGD row, the list's page, the retrieval date
and the file's SHA-256) and `rewrites_directory_label`.

**(a) Same district, another spelling or official name: 31 of ours, 31 of
LGD's.** The LGD English name is now canonical and the directory's spelling
is an alias. Casing follows this table's convention (lower-case "and"; the
list prints `Lahaul And Spiti`).

- *Letters, spacing, punctuation or word order only (19; source: the LGD
  list itself):* Chhattisgarh Gaurella Pendra Marwahi / Gaurela-Pendra-Marwahi,
  Kabirdham / Kabeerdham; Gujarat Ahmadabad / Ahmedabad, Dang / Dangs, Dohad /
  Dahod; Himachal Pradesh Lahul and Spiti / Lahaul and Spiti; Karnataka
  Bagalkot / Bagalkote, Vijaynagar / Vijayanagar; Punjab Firozepur /
  Ferozepur; Tamil Nadu Kanchipuram / Kancheepuram, Villupuram / Viluppuram;
  Uttar Pradesh Maharajganj / Mahrajganj, Sant Kabeer Nagar / Sant Kabir
  Nagar, Shravasti / Shrawasti; West Bengal 24 Paraganas North / North 24
  Parganas, 24 Paraganas South / South 24 Parganas, Dinajpur Dakshin /
  Dakshin Dinajpur, Dinajpur Uttar / Uttar Dinajpur, Maldah / Malda.
- *A word added or replaced (12; source: a fetched page that gives both
  names for the district, all Wikipedia, retrieved 2026-12-24, a secondary
  source: confirm against the gazette before release):* Chhattisgarh Baloda
  Bazar / Balodabazar-Bhatapara, Balrampur / Balrampur-Ramanujganj,
  Dantewada / Dakshin Bastar Dantewada, Kanker / Uttar Bastar Kanker; Madhya
  Pradesh East Nimar / Khandwa (East Nimar), Khargone / Khargone (West Nimar)
  (both through the entries that were already sourced), Narsinghpur /
  Narsimhapur; Tamil Nadu Tuticorin / Thoothukkudi (the page says the
  district carries the name of its headquarters and that Tuticorin is its
  anglicised form); West Bengal Medinipur East / Purba Medinipur, Medinipur
  West / Paschim Medinipur; and the two renames under (c).

**(c) A name of ours that LGD no longer has: 2, both renames, counted among
the 12 above.** Andhra Pradesh Konaseema is LGD's Dr. B.R. Ambedkar
Konaseema (renamed 2 August 2022); Mizoram Saiha is LGD's Siaha (renamed
2016). No name of ours corresponds to a merged or abolished LGD district.

**(b) LGD districts with no pincode voting for them in the postal file:
40.** They need no action. Seventeen have a sourced entry in
`district_lineage.json` (Wikipedia, retrieved 2026-12-24); the build writes
them on no record.

| State | In the tables before, no pincode (9) | Not in the tables before (31) |
|---|---|---|
| Arunachal Pradesh | Kamle (from Lower Subansiri, Upper Subansiri), Kra Daadi (Kurung Kumey), Lower Dibang Valley (Dibang Valley), Siang (East Siang, West Siang); Leparada: no lineage, the page names two different parents | |
| Assam | | Tamulpur: parent not stated plainly |
| Chhattisgarh | | Khairagarh-Chhuikhadan-Gandai, Manendragarh-Chirmiri-Bharatpur(M C B), Mohla-Manpur-Ambagarh Chouki, Sakti, Sarangarh-Bilaigarh: pages not obtained |
| Madhya Pradesh | | Maihar (Satna), Mauganj (Rewa), Pandhurna (Chhindwara) |
| Manipur | Kamjong (Ukhrul) | |
| Meghalaya | | Eastern West Khasi Hills (West Khasi Hills) |
| Nagaland | Noklak (Tuensang) | Chumoukedima, Niuland, Shamator, Tseminyu: pages not obtained |
| Puducherry | Yanam: not created by a split | |
| Rajasthan | | Balotra (Barmer), Deeg (Bharatpur), Khairthal-Tijara (Alwar), Kotputli-Behror (Alwar, Jaipur), Phalodi (Jodhpur), Salumbar (Udaipur); Beawar, Didwana-Kuchaman: parent not stated; Anupgarh, Dudu, Gangapurcity, Jaipur (Gramin), Jodhpur (Gramin), Kekri, Neem Ka Thana, Sanchore, Shahpura: see below |
| Sikkim | Soreng (Gyalshing) | |

The ten districts with a lineage entry in the right-hand column were added
to `district_reference.json` under the LGD name, because the lineage loader
needs the name; the other 21 are not in the tables, so an input that prints
one of them fails gate 5 until a reviewer adds it. "Pages not obtained":
Wikipedia answered HTTP 429 to those requests and they were not sent
again.

**(d) Unresolved: none of the 31 or the 71 is unpaired.** What stays open:

- **Nine Rajasthan districts that the LGD list still carries** (Anupgarh,
  Dudu, Gangapurcity, Jaipur (Gramin), Jodhpur (Gramin), Kekri, Neem Ka
  Thana, Sanchore, Shahpura). The Wikipedia pages fetched for them say the
  state cancelled them at the end of December 2024. The postal file prints
  none of them, so nothing was added; the official list and those pages
  disagree, and that was not settled here.
- **Parents not established** for the 14 districts marked above.
- **(Settled in section 13: nine of these now follow the list.)** **Fifteen LGD names that already resolved through an alias or by key and
  were outside the 31/71** keep the table's display string: Kushinagar
  (ours `Kushi Nagar`), Siddharthnagar (`Siddharth Nagar`), Bara Banki
  (`Barabanki`), Agar-Malwa (`Agar Malwa`), Cooch Behar (`Coochbehar`), Ntr
  (`NTR`), Sri Potti Sriramulu Nellore (`SPSR Nellore`), Visakhapatnam
  (`Visakhapatanam`), Ananthapuramu (`Anantapur`), Puducherry
  (`Pondicherry`), and the casing of `Dadra and Nagar Haveli` and `North and
  Middle Andaman`. Three go the other way: LGD still writes Ahmednagar,
  Karimganj and Ramanagara, where the table has the sourced renames
  Ahilyanagar, Sribhumi and Bengaluru South.
- **District names used as the city** now include `Khandwa (East Nimar)`,
  `Khargone (West Nimar)`, `Dakshin Bastar Dantewada`, `Uttar Bastar Kanker`
  and the hyphenated Chhattisgarh names; the short names are in
  `city_aliases`. Gate 11 does not object. A metro-map or allow-list
  decision is the owner's.
- **Gate 12** has never been run on the official file.

### The five pincodes mislabelled in the official file

They are mislabelled in the official file exactly as in the mirror (section
7). In each, the postal circle and the pincode prefix agree with each other
against the state column. Entries are in `pincode_overrides.json`; the
evidence is from the official pincode file alone (counts are office rows).

| Pincode | File says | Override | State evidence | District evidence |
|---|---|---|---|---|
| 334002 | Chhattisgarh / Raipur | Rajasthan / Bikaner | Rajasthan Circle, Bikaner Division; prefix 33 | 4 other pincodes with the same five digits (41 rows) and all 86 rows with the same four are Bikaner; its office is named after Bikaner |
| 384316 | Rajasthan / Nagaur | Gujarat / Mahesana | Gujarat Circle, Mahesana Division; prefix 38 | 2 other pincodes with the same five digits (19 rows) and all 86 rows with the same four are Mahesana |
| 504346 | Andhra Pradesh / Prakasam | Telangana / **unverified** (fallback: Adilabad) | Telangana Circle, Adilabad Division on 18 of 19 rows; prefix 50 | Not determined: no pincode shares five digits; the rows that share four are Adilabad 118, Nirmal 20, Kumuram Bheem Asifabad 17, Mancherial 7 |
| 612906 | Kerala / Kozhikode | Tamil Nadu / Ariyalur | Tamilnadu Circle, Tiruchirapalli Division; prefix 61 | 5 other pincodes with the same five digits (39 rows, all the rows with the same four) are Ariyalur |
| 799001 | Telangana / Nirmal | Tripura / West Tripura | North Eastern Circle, Agartala Division; prefix 79 | 8 other pincodes with the same five digits (53 rows) are all West Tripura; with four digits West Tripura 84, Gomati 11, Sepahijala 7 |

The rule used for the district: it is taken from the file only when every
row of the other pincodes that share the first five digits carries one
district of the corrected state. 504346 fails that rule, so its entry is
`district_unverified`; the build's fallback (section 3) gives Adilabad
(7 of the 13 neighbouring pincodes with prefix 5043), the record is flagged
`ambiguous`, and the build report lists it. Its district needs a source.

## 13. Second pass: the remaining LGD spellings, Tuticorin, three suspect districts (2026-12-25)

Same official inputs as section 12 (pincode file sha256 `701ee84b...`, LGD
district list sha256 `b8901c98...`), same commands, `--retrieved 2026-12-24`.

### A. District names that resolved but did not follow the LGD spelling

Every row of the LGD list was resolved through the tables and the result
compared with the list's own string. Seventeen differ. Nine now follow the
list: the LGD English name is canonical, the earlier name is an alias, and
the entry carries `rewrites_directory_label` and the `lgd` block (district
code, page, retrieval date, file hash), as for the 31 of section 12.

| State | Was (now an alias) | Canonical (LGD) | LGD code | Source of the pairing |
|---|---|---|---|---|
| Andhra Pradesh | Visakhapatanam | Visakhapatnam | 520 | the LGD list (letters only) |
| Madhya Pradesh | Agar Malwa | Agar-Malwa | 667 | the LGD list (punctuation only) |
| Uttar Pradesh | Barabanki | Bara Banki | 129 | the LGD list (spacing only) |
| Uttar Pradesh | Kushi Nagar | Kushinagar | 160 | the LGD list (spacing only) |
| Uttar Pradesh | Siddharth Nagar | Siddharthnagar | 182 | the LGD list (spacing only) |
| West Bengal | Coochbehar | Cooch Behar | 308 | the LGD list (spacing only) |
| Andhra Pradesh | Anantapur | Ananthapuramu | 502 | `en.wikipedia.org/wiki/Anantapur_district`, read 2026-12-25: "Anantapur district, officially Ananthapuramu district" (secondary source) |
| Andhra Pradesh | SPSR Nellore (also Nellore, SPS Nellore) | Sri Potti Sriramulu Nellore | 515 | the entry that was already sourced (Wikipedia, 2026-12-24), turned round |
| Puducherry | Pondicherry | Puducherry | 600 | the entry that was already sourced (Wikipedia, 2026-12-24), turned round |

Eight are left as they are, on purpose:

- **Casing is this table's own (house style), five names.** A lower-case
  "and" (`Dadra and Nagar Haveli`, `North and Middle Andaman`, `Lahaul and
  Spiti`; the list prints `And`), initials in capitals (`NTR`; the list
  prints `Ntr`) and no name in capitals throughout (`Mauganj`; the list
  prints `MAUGANJ`). State names are written the same way. These differ from
  the list in casing only and resolve to it by key. `NTR` was on the list of
  names to change; it was kept because following the list's casing for it
  would mean following it for `MAUGANJ` and `And` as well.
- **Three sourced renames are ahead of the list**, which still prints the
  old name: `Ahilyanagar` (LGD `Ahmednagar`), `Sribhumi` (`Karimganj`) and
  `Bengaluru South` (`Ramanagara`). The sourced new names stay canonical and
  the list's names are their aliases.

What followed from the nine: the parents in `district_lineage.json` are now
`Visakhapatnam`, `Ananthapuramu` and `Sri Potti Sriramulu Nellore`; no
metro-map or allow-list entry names any of the nine. In the output 295
records carry a different `district` string and nothing else about their
district changed (Visakhapatnam 64, Sri Potti Sriramulu Nellore 63,
Ananthapuramu 49, Bara Banki 34, Cooch Behar 25, Kushinagar 21, Puducherry
18, Siddharthnagar 15, Agar-Malwa 6); no tie in the vote fell the other way.
`former_districts` changed on 140 records (the new parent strings; 542
records carry the key, as before), `city` on 292, `city_aliases` on 292 and
`districts` on 42. A head-office town keeps the directory's name, so
`Pondicherry`, `Anantapur` and `Nellore` are still the `city` of their own
pincodes, with the district's name as an alias.

**Old spellings that differ only in spacing or punctuation** (`Barabanki`,
`Kushi Nagar`, `Siddharth Nagar`, `Coochbehar`, `Agar Malwa`; 101 records)
are written to `city_aliases` like any other old name. Until build script
1.5.1 `cities.district_old_names` left out an alias whose comparison key
(`aliases.key`, which ignores spaces and punctuation) equalled the
canonical name's. The parser and its gazetteer compare names as written,
without case and extra spaces only, so `Barabanki` had stopped being a
known city once `Bara Banki` was canonical. The filter now uses that
comparison: a name that differs only in case (`Ntr`) is still not an alias.
Of the 150 names the gazetteer had lost against the old table (section 8:
143 unknown and 7 known inside their district), two are back through the
LGD spelling of their district (`Kushinagar`, `Siddharthnagar`), so 141
are unknown; it knows 947 names.

`district` values that are long official names (`Sri Potti Sriramulu
Nellore`) are also the `city` of the records with no head office; the short
names are in `city_aliases`.

The parser reads a former district under any of the directory's names for
it (`states.other_names`): `Visakhapatanam`, `Anantapur` and `SPSR Nellore`
written in an address of a district carved out of those are still read as
the former district, not as a locality or a town.

### B. Tuticorin / Thoothukkudi

Kept, with a new source. `simple.wikipedia.org/wiki/Thoothukudi_district`,
read 2026-12-25: "Thoothukudi District, also known as Tuticorin District is
a district in Tamil Nadu state in southern India." It is a secondary source
(Simple English Wikipedia): confirm against the gazette before release.
Read the same day and **not** stating it: the district's official site
(`thoothukudi.nic.in`, its home page, `/about-district/` and `/history/`:
no mention of Tuticorin) and the English Wikipedia article (it says so of
the town only). The earlier evidence, from the English article, was
replaced.

### C. Three suspect district assignments

Examined in the official pincode file only.

| Pincode | Head office | File says | Its own rows | Same five digits | Same four digits | Decision |
|---|---|---|---|---|---|---|
| 246761 | Dhampur | Uttar Pradesh / Aligarh on all 28 rows | 27 rows in Bareilly Region, Bijnor Division (the only 27 rows of that division labelled Aligarh; 280 are Bijnor); 1 row (Umri BO) in Agra Region, Aligarh Division | 3 pincodes, 56 rows: Bijnor 55, no state or district 1 | 24 pincodes, 281 rows: Bijnor 280, none 1 | **Overridden: Bijnor** |
| 494001 | Jagdalpur | Chhattisgarh / Raipur on 62 rows, none on 3 | all 65 in Bastar Division | no other pincode | 1 pincode, 42 rows: Raipur 40, none 2 | Left; suspect |
| 494334 | Kanker | Chhattisgarh / Raipur on 32 rows, none on 1 | all 33 in Bastar Division | 6 pincodes, 91 rows: Raipur 85, none 6 | 7 pincodes, 118 rows: Raipur 112, none 6 | Left; suspect |

- **246761** meets the rule of section 12: the file's district contradicts
  the division and region of the pincode's own rows, and every row of the
  neighbours that carries a district says Bijnor. A row with no state or
  district does not vote, in the build or here; the override note now says
  so. It is the first entry that corrects a district inside the right
  state. The one row the label fits (Umri BO, with a coordinate near
  Aligarh) looks like an office of another pincode.
- **494001 and 494334 do not meet it.** Their division (Bastar) is not
  Raipur's, and their office coordinates lie around 19 to 20 N, but the
  neighbours carry the same `RAIPUR` label, so the file does not point to
  another district and the rule gives none. They are part of a block: 19
  pincodes of Bastar Division (527 office rows) are labelled Raipur in the
  file: 494001, 494010, 494115, 494221 to 494223, 494331 to 494337, 494347,
  494444, 494446 to 494448 and 494670. Raipur Division has 144 rows with
  that label. The records are left as the file has them and are
  **suspect**; the district of each needs a source outside this file (the
  pincode-level LGD file would settle it).

**Are these isolated?** Counted on the rebuilt table (after the overrides,
canonical names): a pincode is *contradicted by its neighbours* when at
least three other pincodes share its first five digits, all of them carry
one (state, district), and its own differs. **249 of the 9,556 pincodes
that have such neighbours are contradicted** (250 before 246761 was
overridden); 46 of them are flagged `ambiguous`, and in 2 the neighbours are
in another state. They are spread over 213 district pairs: 2 pairs have
three pincodes, 32 have two and 179 have one. The ten largest (ties in
alphabetical order):

| Pincodes | The record's district | Its neighbours' district |
|---|---|---|
| 3 | Odisha / Baleshwar | Bhadrak |
| 3 | Tamil Nadu / Namakkal | Salem |
| 2 | Andhra Pradesh / Chittoor | Tirupati |
| 2 | Andhra Pradesh / East Godavari | Dr. B.R. Ambedkar Konaseema |
| 2 | Andhra Pradesh / Guntur | Palnadu |
| 2 | Andhra Pradesh / Sri Potti Sriramulu Nellore | Tirupati |
| 2 | Assam / Sribhumi | Hailakandi |
| 2 | Bihar / Siwan | Saran |
| 2 | Haryana / Yamunanagar | Ambala |
| 2 | Himachal Pradesh / Kangra | Hamirpur |

None of these was overridden or examined. Most pairs are adjoining
districts or a district and one split from it, which is what a real border
pincode looks like; the count does not say how many are errors. **The count
cannot see a block error**: the Bastar pincodes above agree with their
neighbours and are not in it.

### D. Build and gates

- 19,486 keys, 36 states, 745 districts, 6 overrides (one unverified
  district, 504346, as before). `metro_map` 825, `head_office` 338,
  `district` 18,323; 824 distinct city names, 827 (state, city) pairs;
  3,111 records with `city_aliases`, 189 with `towns`, 542 with
  `former_districts`, 920 flagged ambiguous; centroids on 19,353 (99.32%).
- LGD district list: ours not in LGD 0, LGD not in ours 40.
- Gates 1 to 11 PASS. Gate 12 SKIPPED: no pincode-level LGD reference, and
  nothing was substituted. `gates.py` exits 2 and prints `NOT
  RELEASE-READY`. Two separate runs gave byte-identical files.
- Build script 1.5.1. `pincodes.json` sha256 `b12ae4f13355fb1e2a18cb235ba884da313677109da54ec7ea0b77e856b58b73`,
  5,634,512 bytes; `localities.json` unchanged (`3c6eeedd...`, 2,263,258
  bytes). The build manifest's sha256 is `cf6c922a...`; the packaged
  `SOURCES.json` was written from it by `package_manifest.py`.
