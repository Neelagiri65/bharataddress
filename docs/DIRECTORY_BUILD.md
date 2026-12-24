# Rebuilding the pincode directory

`scripts/directory/build.py` rebuilds `pincodes.json` and `localities.json`
from one public file, the India Post "All India Pincode Directory".
`scripts/directory/gates.py` decides whether the result may ship. Both use the
standard library only and never touch the network.

Status: developed and tested against a **public mirror** of the directory.
Nothing here has been verified against the official file. The packaged data
under `bharataddress/data/` has not been replaced.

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
    --input /path/outside/repo/pincode.csv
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
- `gates.py` exits 0 only when all ten gates pass.

Output files:

| File | Contents |
|---|---|
| `pincodes.json` | pincode -> `pincode`, `district`, `city`, `state`, `offices`, and where available `latitude`, `longitude` (omitted, never null, when there is no centroid). New keys: `districts` (only for pincodes with offices in more than one district: a list of `{district, state, offices}`, largest first) and `ambiguous: true` (only when set) |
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
- **City.** The directory has no city column. `city` is set to the district
  name, as the previous build did for every pincode it took from India Post.
  See the open questions.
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
  pincodes whose every office is mislabelled in the source. It is empty.

## 4. The ten gates

| # | Gate | Fails when |
|---|---|---|
| 1 | key-count | The number of keys differs from the input's distinct pincodes by more than 2% |
| 2 | states | The state labels are not exactly the 36 current states and union territories |
| 3 | no-nulls | Any value is null, empty or junk (`NA`, `Null`), or a pincode has no office name |
| 4 | prefix-rule | More than 10 pincodes break the first-two-digits rule (`aliases.PREFIX_STATES`), or any violation is missing from `prefix_allowlist.json` with a reason and the same state |
| 5 | districts | A district does not resolve through the tables, the tables are inconsistent, the input had an unknown state or district label, or (with `--lgd-districts`) a canonical name is absent from the supplied list |
| 6 | india-box | A key is not a six-digit pincode, or a centroid is outside India's box |
| 7 | centroids | Fewer than 99% of keys carry a centroid |
| 8 | schema | A record lacks `pincode`, `district`, `city`, `state` or `offices`, has an unknown key or a wrong type, `latitude` without `longitude`, a localities entry that is not a sorted lower-case list, or a key of the shipped table that is gone or changed type |
| 9 | manifest | `SOURCES.json` is missing, incomplete, or its hashes do not match the files or the input |
| 10 | deterministic | A second run from the same input is not byte-identical |

A failing gate is a reason not to ship, not a warning. Fix the table (add the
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
5. When all ten gates pass, rerun the build with `--write-package`, update
   `DATA_LICENSES.md` with the attribution line from `SOURCES.json`, copy
   `SOURCES.json` next to the data, and commit.

Tests: `PYTHONPATH=. python3 -m pytest tests/test_directory_build.py -q`.
They use a synthetic fixture written in the test file; no real directory row
is in the repository.

## 6. Where the name tables come from

- **`district_reference.json`** was seeded from the district labels of the
  directory itself (754 labels in the mirror), not from the Local Government
  Directory. One request to `lgdirectory.gov.in` returned an error page and no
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
- **`district_overlay.json`** has 45 entries. Those that change the name the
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

### Renames looked for and NOT included

Each of these lacked a fetched page that states the change for the district.

- Trivandrum, Trichur, Palghat, Calicut, Cannanore (Kerala): only a general
  statement that some districts were renamed in 1990.
- Tuticorin to Thoothukudi: the rename found concerns the town. The directory
  prints `TUTICORIN`; LGD writes Thoothukkudi.
- Bengaluru Rural to Bengaluru North: stated on one page, without a date.
- Y.S.R. to YSR Kadapa (2025): year only. `YSR Kadapa` is attached as an alias.
- East Nimar to Khandwa: no date. The directory's `East Nimar` is kept and
  `Khandwa` is an alias, which may be the wrong way round.
- Pondicherry to Puducherry (district): no date. Handled the same way.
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
- Nine gates pass. **Gate 4 fails**: 8 prefix violations, 3 allow-listed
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

## 8. Open questions for the owner

1. **`city`.** It equals the district. In Delhi the directory's districts are
   compass words, so 110024 answers city `South` and 110085 `North West`
   (both `New Delhi` today); 560001 answers `Bengaluru Urban` and 400069
   `Mumbai Suburban`. City differs from the shipped value on 10,106 of 18,971
   shared keys. Alternatives: the head office's name, or leave it empty and
   let the parser take the city from the address. No existing test looks at a
   Delhi city, so the suite does not show this.
2. **Existing tests on rebuilt data** (run in a scratch copy, nothing
   committed): 2 of the 180 that run change from pass to fail; the 4 skipped
   tests need the optional transliteration extra and were not evaluated.
   - `test_parse_components[bangalore_mg]` expects city `Bangalore` and gets
     `Bengaluru Urban`.
   - `test_en_regression_gate_within_tolerance`: on the 200-row set, city F1
     goes from 0.959 to 0.585 and district F1 from 0.965 to 0.647; state is
     within tolerance. Measured row by row: 61 rows lose their district
     match, of which 32 are a rename only (the expected label is an alias of
     the new name; 26 are Bangalore), 28 are a different district or spelling
     (Ahmedabad / Ahmadabad, Anantapur / Sri Sathya Sai, Krishna / NTR, Delhi
     districts) and 1 is a pincode no longer in the table. 74 rows lose their
     city match: 27 rename only, 46 because city is now the district where
     the old table had a distinct city, 1 absent pincode. One row gains each.
     The set's labels were aligned to the old table.
3. **`state_languages.json`** is keyed by the old labels `Pondicherry`,
   `Lakshdweep` and `Chattisgarh`. The rebuilt table says `Puducherry` and
   `Lakshadweep`, so those lookups stop matching until that file is updated.
4. **State display strings.** `Dadra and Nagar Haveli and Daman and Diu`
   (LGD prefixes "The"), `Jammu and Kashmir` (was `Jammu & Kashmir`),
   `Andaman and Nicobar Islands` (was `Andaman Nicobar`).
5. **District display strings** follow the directory: `Y.S.R.`, `SPSR
   Nellore`, `Leh Ladakh`, `Ahmadabad`, `24 Paraganas North`, `Lakshadweep
   District`. Decide whether to adopt LGD spellings once the official list is
   in hand.
6. **The five mislabelled pincodes** in section 7, and whether Army Postal
   Service pincodes (prefix 90) belong in the table at all.
7. **Transposed coordinates** (791 rows in the mirror) are rejected. Swapping
   them back would be a repair of the source; coverage passes without it.
8. **Centroid quality.** Against the shipped centroids on 15,912 shared keys
   the median distance is 3.4 km, the 90th percentile 28.9 km and the 99th
   146.9 km. State extents for states with fewer than 100 pincodes are a
   plain minimum and maximum, so one bad value widens them (Nagaland,
   Tripura). Coverage is 99.30%, but a single-office pincode with a
   wrong coordinate inside its own state and within 200 km of its sorting
   district is accepted. The thresholds (50, 100, 200 km) are judgement.
9. **Size.** `pincodes.json` is 5.02 MB (4.27 MB today) and `localities.json`
   2.26 MB (2.57 MB). The pre-commit hook rejects files over 1 MB, so
   committing the rebuilt data needs a decision on the hook, not a bypass.
10. **`district_aliases.json`** is a new file. Shipping it and teaching the
    parser and validator to read it is work for the parser side.
11. **Dropped keys.** 7,740 shipped keys are absent from the mirror and 515
    are new. 100 mirror pincodes are dropped because every row has `NA` for
    state or district.
12. **`DATA_LICENSES.md`, `NOTICE` and the old scripts**
    (`build_pincode_data.py`, `build_pincode_centroids.py`) are untouched.
    They change when the rebuilt data is committed.
