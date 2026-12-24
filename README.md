# bharataddress

[![PyPI](https://img.shields.io/pypi/v/bharataddress)](https://pypi.org/project/bharataddress/)

> **Status (December 2026): alpha software.** Accuracy figures published here earlier have been withdrawn because they were measured against the project's own data. The embedded pincode directory is being rebuilt, and `district` values in particular are unreliable. A pincode currently overrides conflicting city or state text without warning. `parse(geocode=True)` makes a network call (to OpenStreetMap Nominatim). A corrected release is in preparation.

**Offline Indian address resolution. Zero config. Zero API keys.**

`pip install bharataddress` → turn a messy Indian address into structured JSON in one line. No model downloads, no Claude API key — the pincode directory ships embedded in the package.

```python
>>> from bharataddress import parse
>>> parse("Flat 302, Raheja Atlantis, Near Hanuman Mandir, Sector 31, Gurgaon 122001").to_dict()
{
  "building_number": "302",
  "building_name": "Raheja Atlantis",
  "landmark": "Hanuman mandir",
  "locality": "Sector 31",
  "city": "Gurgaon",
  "district": "Gurgaon",
  "state": "Haryana",
  "pincode": "122001",
  "confidence": 1.0
}
```

---

## Why this exists

Indian addresses break every off-the-shelf parser. **Libpostal** (the global gold standard) has had an open issue for India support since 2018. **Deepparse** has no India training data. **Lokly** is abandoned. **Delhivery's AddFix** is the best solution but proprietary, patented, and unavailable. **HyperVerge** is closed-source, paid-only.

Indian addresses are different:

- **Landmark-based** — "Near Hanuman Mandir", "Opp SBI Bank", "Behind Reliance Fresh" are valid components, not noise
- **No street numbering** in most localities
- **Transliteration chaos** — Gurgaon / Gurugram / Gudgaon all refer to the same place
- **Mixed Hindi + English** in the same string
- **Abbreviation soup** — H.No., S/O, D/O, W/O, B.O., S.O., Opp., Nr., Ngr., Clny, Mohalla, Marg

`bharataddress` handles these with pure rules + the embedded directory. No ML model.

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
# {'pincode': '122001', 'district': 'Gurgaon', 'city': 'Gurgaon',
#  'state': 'Haryana', 'offices': [...]}
```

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
| `pincode`         | `str \| None`   | `[1-8]\d{5}` regex     |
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

The embedded `pincodes.json` contains Indian pincodes (base from [`kishorek/India-Codes`](https://github.com/kishorek/India-Codes), with post-2014 naming + Telangana-split overlays applied).

---

## DIGIPIN

`bharataddress` ships a Python port of the official India Post DIGIPIN
algorithm (Apache-2.0, [github.com/INDIAPOST-gov/digipin](https://github.com/INDIAPOST-gov/digipin)).
DIGIPIN is the 10-character geocode published by the Department of Posts in 2025
that maps any point in India to a ~3.8 m grid cell. Pure math, no network, no
dependencies.

```python
from bharataddress import digipin

# Encode lat/lng -> DIGIPIN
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

## v0.2 modules

v0.2 ships six new modules around the core parser. All
importable straight from the top-level package.

### `formatter` — reconstruct a clean address

```python
>>> from bharataddress import parse, format
>>> p = parse("Flat 302, Raheja Atlantis, Sector 31, Gurgaon 122001")
>>> print(format(p, style="india_post"))
>>> format(p, style="single_line")
>>> print(format(p, style="label"))
```

### `validator` — confidence + consistency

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

### `geocoder` — pincode centroid + reverse geocoding (online opt-in)

```python
>>> from bharataddress import parse, geocode
>>> geocode(parse("Sector 31, Gurgaon 122001"))      # offline pincode centroid
(28.47, 77.04)
>>> # Online opt-in fallback for pincodes missing centroids:
>>> geocode(parse("Some Locality, Town 999999"), online=True)  # hits Nominatim
(..., ...)
>>> # Or in one call:
>>> p = parse("Connaught Place, New Delhi 110001", geocode=True)
>>> (p.latitude, p.longitude)
(28.6, 77.2)
```

`parse()` populates `latitude`/`longitude` from the embedded pincode
centroid (16,459 pincodes / 61.6% coverage in v0.2.2+). Pass `geocode=True`
to fall back to OpenStreetMap Nominatim for pincodes without centroids — opt-in
only, never called by default. Results are cached in
`~/.cache/bharataddress/geocode.sqlite` so repeat lookups stay free. The HTTP
client is stdlib `urllib`; no `requests` dependency. Rate-limited to 1 req/s
to honour Nominatim's terms.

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

There is also an architectural-constraint test that monkeypatches `socket.socket` and asserts `parse()` opens **zero** network connections.

---

## Contributing

Issues and PRs welcome. The most useful contributions:

1. **Failing addresses** — open an issue with a real-world string the parser mangles
2. **Vernacular mappings** — add to `bharataddress/data/vernacular_mappings.json`
3. **Test cases** — add to `tests/test_parse.py`

---

## License

MIT.
