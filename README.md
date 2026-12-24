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
| `state`           | `str \| None`   | Pincode lookup                               |
| `pincode`         | `str \| None`   | `[1-8]\d{5}` regex                           |
| `confidence`      | `float (0..1)`  | Weighted component-presence score            |
| `cleaned`         | `str`           | Normalised input after preprocessing         |
| `raw`             | `str`           | Original input                               |

**Confidence weights:** pincode 0.40, city-matches-pincode 0.20, locality 0.20, building 0.10, landmark 0.10.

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
Layer 2 — Extract pincode      regex [1-8]\d{5} → embedded lookup
                               → district / state / city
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

# Three input forms are accepted, in any letter case
digipin.validate('39J429L4TK')     # True   canonical
digipin.validate('39J 429L 4TK')   # True   display, 3-4-3 with spaces
digipin.validate('39J-429-L4TK')   # True   legacy, see below
digipin.validate('39J-429L-4TK')   # False  separators anywhere else
digipin.validate('AAABBBCCCC')     # False  characters outside the set

# Bring a stored legacy value to the canonical form
digipin.canonical('39J-429-L4TK')
# '39J429L4TK'
```

Versions up to 0.4.1 returned the hyphenated form `39J-429-L4TK` from
`encode()`. That form is still accepted by `decode()`, `validate()`,
`canonical()` and `format_display()`, so stored values keep working, but it is
never produced. The standard also asks for the official DIGIPIN symbol in front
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

`is_deliverable` is the minimum-fields check (pincode + city +
state).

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
and emit a `DeprecationWarning`.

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
