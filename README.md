# bharataddress

[![PyPI](https://img.shields.io/pypi/v/bharataddress)](https://pypi.org/project/bharataddress/)

**The deterministic Indian address parser. Zero config. Zero API keys.**

`pip install bharataddress` → parse messy Indian addresses into structured JSON in one line. No model downloads, no Claude API key, nothing to set up. The pincode directory ships embedded in the package.

> **Status: alpha.** Accuracy figures published with earlier releases have been
> withdrawn: they were measured against the project's own data. The bundled
> pincode directory is being rebuilt, and its district values in particular are
> unreliable. `parse()` makes no network call by default, but
> `parse(geocode=True)` can make a network call to the public OpenStreetMap
> Nominatim service.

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
Pure math, no network, no dependencies.

```python
from bharataddress import digipin

# Encode lat/lng -> DIGIPIN (XXX-XXX-XXXX)
digipin.encode(28.6129, 77.2295)
# '39J-429-L4TK'

# Decode back to the centre lat/lng of the cell
digipin.decode('39J-429-L4TK')
# (28.612906..., 77.229494...)

# Validate
digipin.validate('39J-429-L4TK')   # True
digipin.validate('AAA-BBB-CCCC')   # False
```

`parse()` accepts an optional `latlng=` hint and populates a `digipin` field
on the result when a coordinate is supplied:

```python
from bharataddress import parse

result = parse(
    "Plot 88, Basheer Bagh, Hyderabad 500001",
    latlng=(17.3850, 78.4867),
)
result.digipin
# '422-594-J546'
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

### `geocoder` — pincode centroid + reverse geocoding (online opt-in)

```python
>>> from bharataddress import parse, geocode
>>> geocode(parse("Sector 31, Gurgaon 122001"))      # offline pincode centroid
>>> p = parse("Connaught Place, New Delhi 110001", geocode=True)
>>> (p.latitude, p.longitude)
```

Pass `geocode=True`
to fall back to OpenStreetMap Nominatim — opt-in
only, never called by default. Results are cached in
`~/.cache/bharataddress/geocode.sqlite`. The HTTP
client is stdlib `urllib`; no `requests` dependency. Rate-limited to 1 req/s.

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
