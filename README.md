# bharataddress

[![PyPI](https://img.shields.io/pypi/v/bharataddress)](https://pypi.org/project/bharataddress/)

**The deterministic Indian address parser. Zero config. Zero API keys.**

`pip install bharataddress` → parse messy Indian addresses into structured JSON in one line. No model downloads, no Claude API key, nothing to set up. The pincode directory ships embedded in the package.

> **Status: alpha.** Accuracy figures published with earlier releases have been
> withdrawn: they were measured against the project's own data. The bundled
> pincode directory is being rebuilt, and its district values in particular are
> unreliable. `parse()` never makes a network call, whatever arguments it is
> given. The only function in the package that can is
> `geocoder.geocode_online()`, which you have to call yourself.

```python
>>> from bharataddress import parse
>>> parse("Flat 302, Raheja Atlantis, Near Hanuman Mandir, Sector 31, Gurgaon 122001").to_dict()
```

---

## Why this exists

Indian addresses are different:

- **Landmark-based** — "Near Hanuman Mandir", "Opp SBI Bank", "Behind Reliance Fresh" are valid components, not noise
- **No street numbering** in most localities
- **Transliteration chaos** — Gurgaon / Gurugram / Gudgaon all refer to the same place
- **Mixed Hindi + English** in the same string
- **Abbreviation soup** — H.No., S/O, D/O, W/O, B.O., S.O., Opp., Nr., Ngr., Clny, Mohalla, Marg

---

## Install

```bash
pip install bharataddress
```

Or from source:

```bash
git clone https://github.com/Neelagiri65/bharataddress
cd bharataddress
pip install -e .
```

Requires Python ≥3.10. Zero runtime dependencies for the core install.

### Optional: native-script support (v0.4+)

```bash
pip install bharataddress[indic]
```

Adds the [`indic-transliteration`](https://pypi.org/project/indic-transliteration/) extra so you can parse addresses written in Devanagari, Bengali, Tamil, Telugu, Kannada, or Malayalam by passing `transliterate=True`. The core install stays zero-dep — the extra is only loaded when an Indic script is actually detected.

```python
from bharataddress import parse
parse("मुंबई, महाराष्ट्र 400001", transliterate=True)
# pincode='400001', state='Maharashtra', city='Mumbai', ...
```

---

## Usage

### Python

```python
from bharataddress import parse

result = parse("h.no.45/2 ; phase-2 ; sector 14 ; gurgaon - 122001")
print(result.pincode)     # '122001'
print(result.state)       # 'Haryana'

# JSON-friendly dict
result.to_dict()
```

### CLI

```bash
bharataddress parse "12, Dalal Street, Fort, Mumbai 400001" --pretty
bharataddress lookup 560001
bharataddress --version
```

### Pincode lookup (no parsing)

```python
from bharataddress import pincode
pincode.lookup("122001")
```

### Pincode table: every record, and coordinates

```python
from bharataddress import pincode

# Every pincode with its record. Each record is a copy, safe to modify.
for pin, record in pincode.iter_records():
    record["state"], record["district"], record["city"], record["offices"]

# (latitude, longitude) of a pincode, or None when the directory has none.
pincode.coordinates("122001")   # a (latitude, longitude) tuple of floats
pincode.coordinates("000000")   # None
```

A record may also carry two optional keys, `city_aliases` (a list of other
names of `city`) and `city_source`. The bundled directory has neither yet;
read them with `record.get("city_aliases")`. `lookup()` and `iter_records()`
return them as stored. A third optional key, `former_districts`, is handled
the same way: it lists the district or districts that the record's `district`
was part of before a split created it (district `Anakapalli`, former
districts `["Visakhapatanam"]`). The bundled directory does not have it yet.
Where it is present, `parse()` returns the list in `former_districts`,
`district` stays the record's current district, and a former district
written as a whole segment of the address is dropped instead of being read
as a locality or the city. It raises no issue.

Use these instead of the private `pincode._table()` or reading
`bharataddress/data/pincodes.json` from disk. Both of those still work. Not
every pincode has coordinates: `coordinates()` returns `None` for those. For
where the coordinates come from, see "Licence and data attribution".

---

## What you get back

| Field             | Type            | Source                                       |
| ----------------- | --------------- | -------------------------------------------- |
| `building_number` | `str \| None`   | First numeric segment / `Flat`/`H.No.` lead  |
| `building_name`   | `str \| None`   | Segment after building number                |
| `landmark`        | `str \| None`   | `Near/Opp/Behind/Beside/Next to/...` segment |
| `locality`        | `str \| None`   | `Sector/Phase/Block/<x> Nagar/<x> Colony/…`  |
| `sub_locality`    | `str \| None`   | Second locality match if present             |
| `city`            | `str \| None`   | Pincode lookup; falls back to text guess     |
| `district`        | `str \| None`   | Pincode lookup                               |
| `state`           | `str \| None`   | Pincode lookup; with no pincode, the state written in the text or the state of a well-known city |
| `pincode`         | `str \| None`   | Six digits that are a key of the embedded directory (see below) |
| `stated_state`    | `str \| None`   | The state the text names, read independently of the pincode |
| `stated_city`     | `str \| None`   | The well-known city the text names, as written |
| `former_districts` | `list[str]`    | Districts the pincode's district was split from; empty unless the directory record lists them |
| `issues`          | `list[dict]`    | Things to check, each with a stable `code` (see below) |
| `confidence`      | `float (0..1)`  | Weighted component-presence score, lowered by issues |
| `cleaned`         | `str`           | Normalised input after preprocessing         |
| `raw`             | `str`           | Original input                               |

**Confidence weights:** pincode 0.40, city-matches-pincode 0.20, locality 0.20, building 0.10, landmark 0.10. A pincode that contradicts the text halves the score; a second pincode in the address takes off 0.10.

<!-- readme-examples:start -->
### Pincode: written forms, and what is not a pincode

Six digits are returned as the pincode **only if they are a key of the
embedded directory**. They may be written contiguously, as two groups of
three, hyphenated, after a `PIN` / `Pincode` / `Pin code` label, or glued to
the word or state code before them:

```python
>>> from bharataddress import parse
>>> for address in ["Sector 31, Gurgaon 122001", "Sector 31, Gurgaon 122 001",
...                 "Sector 31, Gurgaon 122-001", "Sector 31, Gurgaon, PIN: 122001",
...                 "Sector 31, Gurgaon122001", "Sector 62, Noida, UP201301"]:
...     print(parse(address).pincode)
122001
122001
122001
122001
122001
201301
```

Digits inside a longer run, a telephone number written in groups, a number
after a dialling code, and a number introduced as a flat, an order or an
amount are not candidates. A six-digit number that is not in the directory is
never returned; it is reported:

```python
>>> parse("Sector 31, Gurgaon, 1220019876").pincode is None
True
>>> parse("Flat 400001, Camp, Pune").pincode is None
True
>>> result = parse("12 Main Road, Somewhere, Pune 499999")
>>> result.pincode is None
True
>>> result.issues
[{'code': 'pincode_not_in_directory', 'values': ['499999']}]
```

This means a real pincode that the bundled directory does not hold is not
returned either. Look for `pincode_not_in_directory` if that matters to you.

India Post allocates no pincode beginning with 0 or 9. Six digits that begin
with 0 or 9 are reported in the same way when they stand where a pincode goes:
on their own at the end of the address (a state name and `India` may follow)
or directly after a `PIN` / `Pincode` label. Anywhere else such a number is
left alone, as an order number, an amount or part of a telephone number:

```python
>>> result = parse("Plot 9, MG Road, Pune 999999")
>>> result.pincode is None, result.city
(True, 'Pune')
>>> result.issues
[{'code': 'pincode_not_in_directory', 'values': ['999999']}]
>>> parse("Order 999999, Camp, Pune").issues
[]
```

With more than one directory-valid candidate, the last one in the address is
used; the others are recorded and the choice is never silent:

```python
>>> result = parse("Regd office Nariman Point, Mumbai 400021, deliver to Whitefield, Bangalore 560066")
>>> result.pincode
'560066'
>>> result.issues
[{'code': 'multiple_pincodes', 'used': '560066', 'others': ['400021']}]
```

### No pincode: the state is read from the text

A state name, an old name or spelling of one (`Orissa`, `Pondicherry`,
`Uttaranchal`, `Tamilnadu`), or a two-letter code at the very end of the
address is returned in `state` under its current official name, and never in
`city`. With no state written, a well-known city gives it. A state name inside
another name is not a state.

```python
>>> result = parse("14 Park Street, Kolkata, West Bengal")
>>> (result.city, result.state)
('Kolkata', 'West Bengal')
>>> parse("Station Road, Cuttack, Orissa").state
'Odisha'
>>> parse("MG Road, Indore, MP").state
'Madhya Pradesh'
>>> parse("MG Road, Bangalore").state
'Karnataka'
>>> parse("12 Goa Colony, Sometown").state is None
True
>>> parse("Station Road, Bilaspur").state is None   # Bilaspur is in more than one state
True
```

District is not recovered without a pincode. Delhi, Chandigarh and Puducherry
named alone fill both `city` and `state`. The table of names and codes is
`bharataddress.states` (`canonical`, `from_code`, `same_state`, `city_state`).
When there is a pincode, `state` is the directory's string for that pincode,
which for some territories is an older spelling than the official name used
here; compare two state strings with `states.same_state`.

### A pincode that contradicts the address

The state and the city are read from the text independently of the pincode,
and both readings are kept. `state`, `city` and `district` hold what the
pincode says, exactly as in earlier releases. `stated_state` and `stated_city`
hold what the text says. When they name different states an issue is raised
and the confidence is halved:

```python
>>> result = parse("12 MG Road, Indiranagar, Bangalore, Karnataka 110001")
>>> (result.city, result.state, result.pincode)
('New Delhi', 'Delhi', '110001')
>>> (result.stated_city, result.stated_state)
('Bangalore', 'Karnataka')
>>> result.confidence
0.45
>>> for issue in result.issues:
...     print(issue)
{'code': 'pincode_state_mismatch', 'pincode': '110001', 'stated': 'Karnataka', 'from_pincode': 'Delhi'}
{'code': 'pincode_city_mismatch', 'pincode': '110001', 'stated': 'Bangalore', 'stated_city_state': 'Karnataka', 'from_pincode': 'New Delhi', 'pincode_state': 'Delhi'}
```

**You must check `issues`.** The library does not know whether the pincode or
the text is wrong, and it does not choose: `state` keeps the pincode's value
only so that code written for earlier releases reads the same field as
before. On a mismatch, treat `state`, `city` and `district` as unconfirmed.

What is and is not flagged:

- Only a difference of **state** is flagged. Pune written with a Mumbai
  pincode raises nothing.
- Old names, spellings and codes are not differences, and neither are Andhra
  Pradesh / Telangana or Jammu and Kashmir / Ladakh, because addresses and the
  bundled directory still use the earlier state.
- A city counts only if the library knows its state; a name used in several
  states (`Bilaspur`, `Aurangabad`) is never evidence. A city is not flagged
  when the address also writes a state that agrees with the pincode.
- Delhi, Chandigarh and Puducherry are also used as the name of the area
  around them. `Gurgaon, Delhi` with a Haryana pincode raises nothing,
  because the address names a city that agrees with the pincode. With no such
  city (`Sector 5, Panchkula, Chandigarh` and a Haryana pincode) the state
  issue is raised, although a person would call that address consistent.
- A directory record may list other names of its city in an optional
  `city_aliases` key (record city `Bengaluru`, aliases `["Bangalore"]`). No
  record in the bundled directory has the key yet, so nothing changes today.
  Where it is present, a city written in the address that is one of the
  aliases agrees with the pincode and raises no `pincode_city_mismatch`.
  `city` is still the record's `city`; the spelling used in the address is
  kept in `stated_city`, including for an alias the library would not
  otherwise know as a city.
- A wrong pincode in the same state as the right one is not detected.

Issue codes: `pincode_state_mismatch`, `pincode_city_mismatch`,
`multiple_pincodes`, `pincode_not_in_directory`. The codes and the keys shown
above are stable.

Measured on addresses generated from the directory (fixed seed, eight
templates, each pincode swapped for one from another state): the mismatch is
raised on 389 of 400 swapped addresses and on 0 of the 400 originals. Ten of
the eleven misses write no state and name a city the library does not know
the state of; the other is an Andhra Pradesh / Telangana swap. Reproduce with
`PYTHONPATH=. python3 tests/test_contradiction_mutations.py`. This measures the
mechanism on synthetic addresses; it is not an accuracy figure for real ones.
<!-- readme-examples:end -->

---

## How it works

```
input string
    │
    ▼
Layer 1 — Preprocess           NFKC unicode → expand abbreviations
                               → normalise vernacular tokens
                               → tidy whitespace
    │
    ▼
Layer 2 — Extract pincode      six-digit candidates (contiguous, spaced,
                               hyphenated, labelled, glued) → kept only if
                               in the embedded directory
                               → district / state / city
    │
    ▼
Layer 2b — Read the text       state and well-known city named in the
                               address → compared with the pincode's state
                               → issue on a contradiction
    │
    ▼
Layer 3 — Segment & classify   walk comma-separated parts; rules for
                               building / landmark / locality
    │
    ▼
Layer 4 — Confidence scoring   weighted component presence
    │
    ▼
ParsedAddress
```

---

## DIGIPIN

`bharataddress` ships a Python port of the India Post DIGIPIN
algorithm (Apache-2.0, [github.com/INDIAPOST-gov/digipin](https://github.com/INDIAPOST-gov/digipin)).
It follows the v2.0.0 standards revision (May 2026): a DIGIPIN is ten
continuous characters, hyphens are not permitted, and the one grouping allowed
for display is 3-4-3 with spaces. Arithmetic only: no network, no
dependencies.

```python
from bharataddress import digipin

# Encode lat/lng -> DIGIPIN, canonical form (store and exchange this)
digipin.encode(28.6129, 77.2295)
# '39J429L4TK'

# Display form, for people to read
digipin.format_display('39J429L4TK')
# '39J 429L 4TK'

# Decode back to the centre lat/lng of the cell
digipin.decode('39J429L4TK')
# (28.612905502319336, 77.22949409484863)

# Four input forms are accepted, in any letter case
digipin.validate('39J429L4TK')     # True   canonical
digipin.validate('39J 429L 4TK')   # True   display, 3-4-3 with spaces
digipin.validate('39J-429-L4TK')   # True   legacy, see below
digipin.validate('39J 429 L4TK')   # True   3-3-4 with spaces, input only
digipin.validate('39J-429L-4TK')   # False  separators anywhere else
digipin.validate('AAABBBCCCC')     # False  characters outside the set

# Bring a stored legacy value to the canonical form
digipin.canonical('39J-429-L4TK')
# '39J429L4TK'
```

Versions up to 0.4.1 returned the hyphenated form `39J-429-L4TK` from
`encode()`. That form is still accepted by `decode()`, `validate()`,
`canonical()` and `format_display()`, so stored values keep working, but it is
never produced. The same grouping written with single spaces
(`39J 429 L4TK`) is accepted on input as well, because India Post's technical
document prints one example that way; only the canonical form and the 3-4-3
display form are ever produced. The standard also asks for the official DIGIPIN symbol in front
of a displayed code; that is a logo, so adding it is up to you. Details and
the upstream test vectors are in [`docs/DIGIPIN_SPEC.md`](docs/DIGIPIN_SPEC.md).

`parse()` sets the `digipin` field only when you supply coordinates with
`latlng=`:

```python
from bharataddress import parse

result = parse(
    "Plot 88, Basheer Bagh, Hyderabad 500001",
    latlng=(17.3850, 78.4867),
)
result.digipin
# '422594J546'

parse("Plot 88, Basheer Bagh, Hyderabad 500001").digipin
# None
```

Without `latlng=` the field is `None`. Versions up to 0.4.1 filled it from the
pincode's centroid. A centroid is the middle of a postal area that can span
kilometres, while a DIGIPIN names a cell of about 3.8 m, so that value claimed
a precision it did not have. If you want it anyway, ask for it by name:

```python
from bharataddress import geocoder

geocoder.digipin_for_pincode_centroid("500001")
# '4225C78M77'   the centroid of the postal area, not an address
```

The bounding box is hard-coded to India
(lat 2.5–38.5, lng 63.5–99.5); points outside raise `ValueError`.

---

## Modules

### `formatter` — reconstruct a clean address

```python
>>> from bharataddress import parse, format
>>> p = parse("Flat 302, Raheja Atlantis, Sector 31, Gurgaon 122001")
>>> print(format(p, style="india_post"))
>>> format(p, style="single_line")
>>> print(format(p, style="label"))
```

### `validator`

```python
>>> from bharataddress import parse, validate, is_deliverable
>>> p = parse("Flat 302, Sector 31, Gurgaon 122001")
>>> is_deliverable(p)
True
>>> validate(p)
```

<!-- readme-examples:start -->
`is_deliverable` is a completeness check on the parsed result. It is true
exactly when the pincode is a key in the embedded directory and a city and a
state are present. It does not say that anyone can deliver to the address,
and it does not look at contradictions.

`validate` returns per-field scores, `issues` (sentences) and `issue_details`
(the structured issues, as on `ParsedAddress.issues`):

```python
>>> from bharataddress import parse, validate, is_deliverable
>>> report = validate(parse("12 MG Road, Bangalore, Karnataka 110001"))
>>> report["issues"][0]
"pincode_state_mismatch: the address says 'Karnataka', pincode 110001 is in 'Delhi'"
>>> report["issue_details"][0]["code"]
'pincode_state_mismatch'
>>> report["fields"]["state"]
0.4
>>> is_deliverable(parse("12 Main Road, Somewhere, Pune 499999"))
False
```
<!-- readme-examples:end -->

### `phonetic` (v0.3) — Indian-name canonicalisation + fuzzy match

```python
>>> from bharataddress import phonetic
>>> phonetic.normalise("Gurugram") == phonetic.normalise("Gudgaon")
True
>>> phonetic.fuzzy_ratio("Bengaluru", "Bangalore")
1.0
>>> phonetic.best_match("Kolkatta", ["Kolkata", "Delhi", "Mumbai"])
('Kolkata', 1.0)
```

Hand-tuned alias map for post-independence renames (Bombay/Mumbai,
Madras/Chennai, Calcutta/Kolkata, Bangalore/Bengaluru, Gurgaon/Gurugram,
Pune/Poona, Trivandrum/Thiruvananthapuram, Cochin/Kochi, Baroda/Vadodara,
Mysore/Mysuru, Allahabad/Prayagraj, Pondicherry/Puducherry,
Varanasi/Banaras/Benares, ...) plus common transliteration drift
(Gudgaon, Bangalroe, Kolkatta). Uses `rapidfuzz` when installed
(`pip install bharataddress[fuzzy]`), otherwise stdlib `difflib`. Zero
required dependencies.

### `geocoder` — pincode centroid and reverse geocoding (offline)

```python
>>> from bharataddress import parse, geocode, reverse_geocode
>>> geocode(parse("Sector 31, Gurgaon 122001"))      # offline pincode centroid
(28.47254, 77.03617)
>>> p = parse("Connaught Place, New Delhi 110001")
>>> (p.latitude, p.longitude)                         # the same centroid, on the result
(28.63083, 77.21781)
>>> reverse_geocode(28.6129, 77.2295)
{'digipin': '39J429L4TK', 'pincode': '110011', 'distance_km': 1.24}
```

All of this reads the embedded directory and makes no network call. The
coordinates are the centroid of the pincode's postal area, not the position of
the address. `reverse_geocode` returns the pincode whose centroid is nearest,
which is not always the pincode the point belongs to.

#### Online lookup: `geocode_online()` (sends address text to a third party)

```python
>>> from bharataddress import parse, geocoder
>>> geocoder.geocode_online(parse("Connaught Place, New Delhi"))
```

No output is shown: the result comes from a live service, and this example is
not run by the project's tests.

`geocode_online()` is the only function in the package that can open a network
connection, and nothing calls it for you. When the directory has a centroid
for the parsed pincode it returns that, offline. Otherwise it sends the parsed
locality, city, district, state and pincode to the public OpenStreetMap
[Nominatim](https://nominatim.openstreetmap.org) service. That address text
leaves your machine. Read the service's
[usage policy](https://operations.osmfoundation.org/policies/nominatim/)
first: at most one request per second (enforced per process), no bulk
geocoding, and attribution to OpenStreetMap. Answers are cached in
`~/.cache/bharataddress/geocode.sqlite` (or under `$XDG_CACHE_HOME`), keyed by
the query text in plain text. A definitive "no result" is cached for 30 days; a
failed lookup is never cached. The HTTP client is stdlib `urllib`.

`parse(geocode=True)` and `geocode(parsed, online=True)` used to trigger this
lookup. Both are still accepted, now do nothing beyond the offline centroid,
and emit a `FutureWarning` (visible by default, unlike a
`DeprecationWarning` raised from library code).

### `similarity` — fuzzy address matching

```python
>>> from bharataddress import address_similarity
>>> address_similarity("MG Road, Bengaluru 560001",
...                    "Mahatma Gandhi Road, Bangalore 560001")
0.9
```

Pincode is the strongest signal, then city (with Bengaluru/Bangalore,
Mumbai/Bombay, etc. aliasing), then locality token overlap. Returns a float
in `[0, 1]`.

### `batch` — list / CSV / DataFrame helpers

```python
>>> from bharataddress import parse_batch, parse_csv, parse_dataframe
>>> parse_batch(["Sector 31, Gurgaon 122001", "Anna Salai, Chennai 600002"])
[ParsedAddress(...), ParsedAddress(...)]
>>> parse_csv("addresses.csv", column="address")  # writes addresses_parsed.csv
PosixPath('addresses_parsed.csv')
>>> parse_dataframe(df, column="address")  # pandas optional, lazy import
```

`parse_csv` and `parse_dataframe` add one `parsed_<field>` column per field
(`building_number`, `building_name`, `landmark`, `sub_locality`, `locality`,
`city`, `district`, `state`, `pincode`, `digipin`, `confidence`), followed by
three columns that carry the flags, so that a contradiction is not silent in
a batch:

| Column | Holds |
|---|---|
| `parsed_issues` | The `code` of every issue, in order, joined with `;`. Empty when there is none |
| `parsed_stated_state` | The state the address itself names (`parsed_state` is the pincode's) |
| `parsed_stated_city` | The well-known city the address itself names (`parsed_city` is the pincode's) |

A last column, `parsed_former_districts`, holds `former_districts` joined
with `;`. It is empty for every row with the bundled directory.

The three are appended after the existing columns, which keep their names and
order. In the CSV a missing value is an empty cell; in the DataFrame it is
`None`, and `parsed_issues` and `parsed_former_districts` are always strings. For this input

```
id,address
1,"Sector 31, Gurgaon 122001"
2,"12 MG Road, Bangalore, Karnataka 400001"
```

the new columns of `addresses_parsed.csv` are

| id | parsed_state | parsed_issues | parsed_stated_state | parsed_stated_city |
|---|---|---|---|---|
| 1 | Haryana | | | Gurgaon |
| 2 | Maharashtra | `pincode_state_mismatch;pincode_city_mismatch` | Karnataka | Bangalore |

Row 2 would otherwise read as a clean Maharashtra address. Filter on
`parsed_issues` before trusting `parsed_state` and `parsed_city`. The codes
are listed under "A pincode that contradicts the address" above; the full
detail of each issue is in `parse(address).issues`.

### `enrichment` — non-address sources

```python
>>> from bharataddress import extract_state_from_gstin
>>> extract_state_from_gstin("29ABCDE1234F1Z5")
'Karnataka'
```

The first two digits of a GSTIN are the GST Council state code. Pure lookup,
no network.

---

## Tests

```bash
pip install -e ".[dev]"
pytest
```

---

## Contributing

Issues and PRs welcome. The most useful contributions:

1. **Failing addresses** — open an issue with a real-world string the parser mangles
2. **Vernacular mappings** — add to `bharataddress/data/vernacular_mappings.json`
3. **Test cases** — add to `tests/test_parse.py`

---

## Licence and data attribution

Code: MIT (see `LICENSE`), with one exception. `bharataddress/digipin.py` is a
Python translation of India Post's DIGIPIN reference implementation
(<https://github.com/INDIAPOST-gov/digipin>) and remains under that project's
Apache-2.0 licence; a copy is in `LICENSES/Apache-2.0-digipin.txt`.

Data: the bundled data files are **not** covered by the MIT licence and are not
public domain.

- **Pincode coordinates** (the `latitude` and `longitude` fields of
  `bharataddress/data/pincodes.json`): derived from OpenStreetMap data.
  © OpenStreetMap contributors, available under the Open Database License
  (ODbL) 1.0; see <https://www.openstreetmap.org/copyright> and
  `LICENSES/ODbL-1.0.txt`. If you publicly use an adapted copy of the
  coordinate table, ODbL share-alike applies to that table.
- **Pincode directory fields and locality names** (the other fields of
  `pincodes.json`, and `localities.json`): originate from India Post
  (Department of Posts) data, obtained through community-maintained copies
  whose own licence is unstated. No licence for this data is granted or
  implied by this package.
- **All other data files**: written by the bharataddress authors, MIT.

Full statements are in `DATA_LICENSES.md` and `NOTICE`, which ship in the
source distribution and the wheel.
