# bharataddress

[![PyPI](https://img.shields.io/pypi/v/bharataddress)](https://pypi.org/project/bharataddress/)

**The deterministic Indian address parser. Zero config. Zero API keys.**

`pip install bharataddress` → parse messy Indian addresses into structured JSON in one line. No model downloads, no Claude API key, nothing to set up. The pincode directory ships embedded in the package.

> **Status: alpha.** Accuracy figures published with earlier releases have been
> withdrawn: they were measured against the project's own data. The bundled
> pincode directory was rebuilt in 0.6.0 from the official India Post file
> (19,486 pincodes; see "The bundled directory" below). It has not yet been
> checked against a pincode-level government reference, and its `city` is the
> district name for most pincodes. `parse()` never makes a network call, whatever arguments it is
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

Every record also has `city_source`, which says where `city` came from
(`metro_map`, `head_office` or `district`). Some keys are optional; read them
with `record.get(...)`. `city_aliases` is a list of other names of `city`
(city `Bengaluru`, aliases `["Bangalore"]`; 3,111 records have it).
`towns` lists towns that have their head post office at the pincode and are
not its `city` (189 records); `pincode.district_towns(state, district)`
returns the towns the directory can name in one district.
`districts` and `ambiguous` appear on pincodes whose post offices are in more
than one district (1,173 and 920 records). `former_districts` lists the
district or districts that the record's `district` was part of before a split
created it (district `Anakapalli`, former districts `["Visakhapatnam"]`;
542 records). `lookup()` and `iter_records()` return all of them as stored.
Where `former_districts` is present, `parse()` returns the list in `former_districts`,
`district` stays the record's current district, and a former district
written as a whole segment of the address is dropped instead of being read
as a locality or the city. It raises no issue.

Use these instead of the private `pincode._table()` or reading
`bharataddress/data/pincodes.json` from disk. Both of those still work. Not
every pincode has coordinates: `coordinates()` returns `None` for those (133
of the 19,486). For where the coordinates come from, see "Licence and data
attribution".

### The bundled directory

Rebuilt in 0.6.0 from the *All India Pincode Directory* of the Department of
Posts, downloaded from data.gov.in on 2026-12-24 (165,627 post office rows).
The method is in `docs/DIRECTORY_BUILD.md`; the file's source, licence and
hash are in `bharataddress/data/SOURCES.json`.

- 19,486 pincodes, 36 state and union territory names, 745 districts.
  District names follow the official LGD district list (`Visakhapatnam`,
  `Sri Potti Sriramulu Nellore`, `Puducherry`; 40 names differ from the
  postal file's, which are kept as other names). Casing is the package's own
  (`NTR`, a lower-case `and`), and three renames the list does not have yet
  are used (`Ahilyanagar`, `Sribhumi`, `Bengaluru South`).
- `state` and `district` are the majority among the pincode's delivery post
  offices. A pincode that spans districts says so (`districts`, `ambiguous`).
- A record's `city` is one of twelve cities from a hand-written map, else the town of the pincode's
  head office, else **the district name** (18,323 of the 19,486 records). For
  those records the district name is a fallback, not an answer: when the
  address itself names a town, `parse()` returns that town (see "`city`: the
  directory's value and the town in the text" below). When it names none, a
  town with only a sub post office answers with its district: an address in
  Sohna that does not say so gets the city `Gurugram`.
- Coordinates on 19,353 pincodes (99.3%): the median of the post offices'
  own coordinates in that file.
- Eleven of the twelve build gates pass. The twelfth, agreement with a
  pincode-level LGD reference, has not been run because no such reference
  was available. Five pincodes mislabelled in the official file are corrected
  by hand (334002, 384316, 504346, 612906, 799001); the district of 504346
  is a placeholder and is flagged `ambiguous`.
- 7,740 pincodes of the earlier table are not in the official file and no
  longer resolve; 515 are new.

---

## What you get back

| Field             | Type            | Source                                       |
| ----------------- | --------------- | -------------------------------------------- |
| `building_number` | `str \| None`   | First numeric segment / `Flat`/`H.No.` lead  |
| `building_name`   | `str \| None`   | Segment after building number                |
| `landmark`        | `str \| None`   | `Near/Opp/Behind/Beside/Next to/...` segment |
| `locality`        | `str \| None`   | `Sector/Phase/Block/<x> Nagar/<x> Colony/…`  |
| `sub_locality`    | `str \| None`   | Second locality match if present             |
| `city`            | `str \| None`   | Pincode lookup; a town named in the text when the directory has only the district name; with no pincode, a text guess |
| `district`        | `str \| None`   | Pincode lookup                               |
| `state`           | `str \| None`   | Pincode lookup; with no pincode, the state written in the text or the state of a well-known city |
| `pincode`         | `str \| None`   | Six digits that are a key of the embedded directory (see below) |
| `stated_state`    | `str \| None`   | The state the text names, read independently of the pincode |
| `stated_city`     | `str \| None`   | The well-known city the text names, as written |
| `former_districts` | `list[str]`    | Districts the pincode's district was split from; empty unless the directory record lists them |
| `pincode_city`    | `str \| None`   | The `city` of the pincode's directory record, whatever `city` holds |
| `unverified_pincode` | `str \| None` | A pincode the text gives that the directory does not hold; set only when `pincode` is `None` |
| `stated_district` | `str \| None`   | The district the text names, as written |
| `street`          | `str \| None`   | The street the text names; the same words may also be in `locality`, `sub_locality` or `building_name` |
| `unplaced`        | `list[str]`     | Parts of the address that no field holds, in order |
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
never returned as `pincode`; it is reported, and kept in `unverified_pincode`:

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
>>> result.unverified_pincode
'499999'
```

The bundled directory does not hold every real pincode, so
`unverified_pincode` may be a real one or a mistake. Nothing is looked up from
it, and it is `None` for a number beginning with 0 or 9 and whenever `pincode`
is set.

`stated_district` is the district the address itself names. `district` stays
the pincode's, and a difference between the two raises no issue, because
addresses often use an older name. It is read when the address marks it
(`Dist Pune`, `Pune District`) or writes a district's name last, after the
city. A single name that is both a city and a district is read as the city:

```python
>>> result = parse("5 GS Road, Guwahati, Kamrup, Assam 781005")
>>> (result.stated_district, result.district)
('Kamrup', 'Kamrup Metro')
>>> parse("Flat 1, Wakad, Pune 411057").stated_district is None
True
```

`street` is read on its own and moves nothing: a street is still also returned
in `locality` or `sub_locality` where it was before. A named street is
preferred to a numbered one (`5th Cross`, `NH 48`), and a street given only as
a landmark is not returned. `unplaced` lists what is left once every field is
filled, so no part of a long address is dropped silently:

```python
>>> result = parse("Flat 4, Rose Apartments, Hill Road, Lily Point, Fern Corner, Moss End, Pune 411001")
>>> result.street
'Hill Road'
>>> result.unplaced
['Fern Corner', 'Moss End']
```

India Post allocates no civil pincode beginning with 0 or 9. (The official
file lists two Army Postal Service numbers, 900056 and 900099; they are
directory keys and are returned when written where a pincode goes.) Any other
six digits that begin with 0 or 9 are reported in the same way when they stand where a pincode goes:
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
and both readings are kept. `state` and `district` hold what the
pincode says, exactly as in earlier releases, and so does `city`, with the
one exception described in the next section. `stated_state` and `stated_city`
hold what the text says. When they name different states an issue is raised
and the confidence is halved:

```python
>>> result = parse("12 MG Road, Indiranagar, Bangalore, Karnataka 110001")
>>> (result.city, result.state, result.pincode)
('Delhi', 'Delhi', '110001')
>>> (result.stated_city, result.stated_state)
('Bangalore', 'Karnataka')
>>> result.confidence
0.45
>>> for issue in result.issues:
...     print(issue)
{'code': 'pincode_state_mismatch', 'pincode': '110001', 'stated': 'Karnataka', 'from_pincode': 'Delhi'}
{'code': 'pincode_city_mismatch', 'pincode': '110001', 'stated': 'Bangalore', 'stated_city_state': 'Karnataka', 'from_pincode': 'Delhi', 'pincode_state': 'Delhi'}
```

**You must check `issues`.** The library does not know whether the pincode or
the text is wrong, and it does not choose: `state` keeps the pincode's value
only so that code written for earlier releases reads the same field as
before. On a mismatch, treat `state`, `city` and `district` as unconfirmed.

What is and is not flagged:

- Only a difference of **state** is flagged. Pune written with a Mumbai
  pincode raises nothing.
- Old names, spellings and codes are not differences, and neither are Andhra
  Pradesh / Telangana or Jammu and Kashmir / Ladakh, because addresses still
  use the earlier state.
- A city counts only if the library knows its state; a name used in several
  states (`Bilaspur`, `Aurangabad`, `Udaipur`) is never evidence. A city is not flagged
  when the address also writes a state that agrees with the pincode.
- Delhi, Chandigarh and Puducherry are also used as the name of the area
  around them. `Gurgaon, Delhi` with a Haryana pincode raises nothing,
  because the address names a city that agrees with the pincode. With no such
  city (`Sector 5, Panchkula, Chandigarh` and a Haryana pincode) the state
  issue is raised, although a person would call that address consistent.
- A directory record may list other names of its city in an optional
  `city_aliases` key (record city `Bengaluru`, aliases `["Bangalore"]`).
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
raised on 399 of 400 swapped addresses and on 0 of the 400 originals. The one
miss is a swap inside a successor pair (Andhra Pradesh / Telangana, Jammu and
Kashmir / Ladakh), which is not treated as a difference. The addresses are
built from the directory, where the city is the district name for most
pincodes, so this run says less about small towns than the figure would
suggest. Reproduce with
`PYTHONPATH=. python3 tests/test_contradiction_mutations.py`. This measures the
mechanism on synthetic addresses; it is not an accuracy figure for real ones.
<!-- readme-examples:end -->

---

### `city`: the directory's value and the town in the text

For 18,323 of the 19,486 pincodes the directory cannot name a town, and the
record's `city` is the district name (`city_source` is `"district"`). That is
a fallback. When the address names a town, the town is the city:

```python
>>> result = parse("14 Hospital Road, Tarapur, Silchar, Assam 788003")
>>> (result.city, result.pincode_city, result.district)
('Silchar', 'Cachar', 'Cachar')
>>> result.stated_city
'Silchar'
>>> result = parse("14 Hospital Road, Tarapur 788003")
>>> (result.city, result.pincode_city, result.stated_city)
('Cachar', 'Cachar', None)
```

The rule, in full:

- It applies only to a record whose `city_source` is `"district"`. A city
  from the metro map or from a head office is an answer and is never
  replaced (`12 SD Road, Secunderabad 500003` gives `city` `Hyderabad` and
  `stated_city` `Secunderabad`); nor is the city of a record without the key.
- A town is (a) a town of the record's own district in the directory
  (`pincode.district_towns`: the cities and city aliases of that district's
  metro-map and head-office records, and the entries of `towns`), or (b) a
  city the library places in the record's state (`states.city_state`) that
  is not the name of one of the pincode's own post offices. A same-state
  city is taken even when it is not in the pincode's district: the directory
  says nothing about the town, the address does.
- Where it is read: a whole comma-separated segment that reads as a plain
  name. A town of the district may be any such segment (the last one wins);
  a city known only by its state must be the last segment of the address,
  so `Vijayanagar, Mysuru 570017` keeps `Mysuru` although a district is
  called Vijayanagar. Failing that, the last one or two words of the last
  segment, after trailing words that name the district are set aside
  (`Hospital Road Silchar Cachar`).
- Never taken: the district's name or another name of it, a former district,
  a state, a building or building-name segment, a landmark (`Near ...`), a
  segment that reads as a street or locality (`Sector 14`, `MG Road`,
  `Nashik Road`, `Ambedkar Nagar`), and anything that is not a known town.
- Nothing is taken when the address contradicts the pincode
  (`pincode_state_mismatch` or `pincode_city_mismatch`): `city` stays the
  record's, as before.
- `city` takes the directory's spelling of the town when it has one;
  `stated_city` keeps the address's. The town is removed from the segments,
  so it does not also appear in `locality`.
- `pincode_city` always holds the record's `city` (`None` without a
  pincode in the directory). `city != pincode_city` means the city came from
  the text.

The directory knows few towns: those with a head post office that passes the
build's rule (`docs/DIRECTORY_BUILD.md`, section 8) and the cities with five
or more pincodes. A town with only a sub post office is not recognised
(`Manimajra, Chandigarh 160101` gives `Chandigarh`).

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

Versions up to 0.4.0 returned the hyphenated form `39J-429-L4TK` from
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

Without `latlng=` the field is `None`. Versions up to 0.4.0 filled it from the
pincode's centroid. A centroid is the middle of a postal area that can span
kilometres, while a DIGIPIN names a cell of about 3.8 m, so that value claimed
a precision it did not have. If you want it anyway, ask for it by name:

```python
from bharataddress import geocoder

geocoder.digipin_for_pincode_centroid("500001")
# '4225C6878P'   the centroid of the postal area, not an address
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
(28.46035, 77.02163)
>>> p = parse("Connaught Place, New Delhi 110001")
>>> (p.latitude, p.longitude)                         # the same centroid, on the result
(28.61986, 77.21292)
>>> reverse_geocode(28.6129, 77.2295)
{'digipin': '39J429L4TK', 'pincode': '110011', 'distance_km': 1.546}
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
columns that carry the flags, so that a contradiction is not silent in
a batch:

| Column | Holds |
|---|---|
| `parsed_issues` | The `code` of every issue, in order, joined with `;`. Empty when there is none |
| `parsed_stated_state` | The state the address itself names (`parsed_state` is the pincode's) |
| `parsed_stated_city` | The city the address itself names (`parsed_city` is the pincode's, or this one when the directory has only the district name) |
| `parsed_pincode_city` | The city of the pincode's directory record (`pincode_city`) |
| `parsed_unverified_pincode` | A pincode the address gives that the directory does not hold (`parsed_pincode` is then empty) |
| `parsed_stated_district` | The district the address itself names |
| `parsed_street` | The street the address names |
| `parsed_unplaced` | The parts no field holds, joined with `;` |

`parsed_former_districts`, before `parsed_pincode_city`, holds `former_districts` joined
with `;`. It is empty unless the pincode's district was created by a split
that the directory records.

They are appended after the existing columns, which keep their names and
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

- **Pincode directory** (`bharataddress/data/pincodes.json`, coordinates
  included, and `localities.json`): built from the *All India Pincode
  Directory* of the Department of Posts, downloaded from the Open Government
  Data (OGD) Platform India on 2026-12-24 and published there under the
  Government Open Data License - India (GODL-India),
  <https://www.data.gov.in/Godl>. District names were reconciled with the *Local Government
  Directory (LGD) - Districts* list of the Ministry of Panchayati Raj, from
  the same platform. The attribution statements, which must stay with any
  copy of these files, are in `DATA_LICENSES.md` and `NOTICE`. The licence
  text is not bundled.
- **All other data files**: written by the bharataddress authors, MIT.

Full statements are in `DATA_LICENSES.md` and `NOTICE`, which ship in the
source distribution and the wheel.
