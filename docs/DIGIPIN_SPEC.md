# DIGIPIN in bharataddress

Status: **implemented** in `bharataddress/digipin.py`, following India Post's
DIGIPIN v2.0.0 standards revision (May 2026).

An earlier version of this file was a pre-implementation draft. It described
functions that were never built (`digipin_to_latlng`, `latlng_to_digipin`,
`pincode_to_digipins`, `parse(addr, digipin="centroid")`) and the hyphenated
format. None of that is current; this file replaces it.

## Source

| | |
|---|---|
| Repository | <https://github.com/INDIAPOST-gov/digipin> (Apache-2.0) |
| Commit read | `a15339e8fdea93b13ae0d7336e567c9ae6ceac8e` (default branch, 2026-05-29), read on 2026-12-24 |
| Tag `v2.0.0` | `1f8be44900af67a3580eb5636db0dba82c6cdbdd`. Not an ancestor of the default branch, but `README.md`, `src/digipin.js`, `docs/DIGIPIN_Technical_Document.md` and `swagger.yaml` are byte-identical at both commits |
| Files used | `README.md` ("DIGIPIN Representation Guidelines", "API Usage"), `docs/DIGIPIN_Technical_Document.md` (sections 2, 4 and 6), `src/digipin.js`, `swagger.yaml`, `docs/changelog.md` |

## What a DIGIPIN is

A 10-character code for a cell of about 3.8 m x 3.8 m, obtained by dividing a
fixed bounding box into a 4x4 grid ten times over. It is a pure function of
latitude and longitude. There is no registry, and no mapping between PIN codes
and DIGIPINs.

- Character set (16): `2 3 4 5 6 7 8 9 C F J K L M P T`, upper case.
- Bounding box: latitude 2.5 to 38.5, longitude 63.5 to 99.5 (EPSG:4326).
- Grid, north row first:

  ```
  F C 9 8
  J 3 2 7
  K 4 5 6
  L M P T
  ```

- A point on a grid line belongs to the cell to its north / east, except on
  the top (38.5) and right (99.5) edges of the box, where it belongs to the
  cell inside the box.
- Decoding returns the centre of the level-10 cell.

## Format rules (v2.0.0)

Quoted from the upstream README:

> For digital processing, storage, transmission, and interoperability, DIGIPIN
> shall be maintained as a continuous 10-character identifier containing only
> approved DIGIPIN characters. Hyphens (-) and other punctuation characters
> are not permitted. For display purposes, spaces may optionally be used in a
> 3-4-3 grouping pattern to improve readability.

| Representation | Upstream status | In this library |
|---|---|---|
| `C4P8K63M4M` | Approved (with the DIGIPIN symbol in front) | **Canonical.** What `encode()` returns |
| `C4P 8K63 M4M` | Acceptable display format | What `format_display()` returns. Accepted on input |
| `C4P-8K6-3M4M` | Hyphens are not permitted | **Legacy.** Accepted on input only, because this library emitted it up to 0.4.1. Never emitted |
| `C4P 8K6 3M4M` | Not a defined format; the technical document prints one example this way | Accepted on input only (see "Where upstream contradicts itself", item 1). Never emitted |
| anything else | not defined | Rejected with `ValueError` |

The DIGIPIN symbol is a logo, not a character. The library does not add it;
a caller that displays a DIGIPIN to people should.

## API

```python
from bharataddress import digipin

digipin.encode(lat, lng)        # -> 'XXXXXXXXXX'; ValueError outside the box
digipin.decode(code)            # -> (lat, lng), centre of the cell
digipin.validate(code)          # -> bool
digipin.canonical(code)         # -> 'XXXXXXXXXX' from any accepted form
digipin.format_display(code)    # -> 'XXX XXXX XXX'
```

`decode()`, `validate()`, `canonical()` and `format_display()` accept exactly
four forms, case-insensitively, ignoring whitespace around the whole string:

1. `XXXXXXXXXX`
2. `XXX XXXX XXX` (single ASCII spaces, 3-4-3)
3. `XXX-XXX-XXXX` (hyphens, 3-3-4)
4. `XXX XXX XXXX` (single ASCII spaces, 3-3-4)

Forms 3 and 4 are input only. The library emits form 1 (`encode()`,
`canonical()`) and form 2 (`format_display()`), and nothing else.

Everything else is rejected: a separator in any other position, mixed
separators, double spaces, tabs, other punctuation, a wrong length, a
character outside the set, and anything that is not a string. The error
message says which of these it was.

### Where this differs from the reference implementation

- The grid arithmetic is a line-for-line port of `src/digipin.js`. Running the
  upstream JavaScript and this module over the same 2,500-point grid and the
  box corners gave identical codes and identical decoded coordinates to six
  decimal places (one-off check, 2026-12-24).
- Input handling is more lenient. The reference decoder rejects any space or
  hyphen; this module also accepts the display form, the legacy form and the
  spaced 3-3-4 form.
- The reference decoder returns coordinates as strings rounded to six decimal
  places. `decode()` returns unrounded floats.

## Official vectors

All are asserted in `tests/test_digipin_v2.py`.

| Source | Input | Output |
|---|---|---|
| README, encode example | (13.11179621, 80.20264269) | `4T396F42L7` |
| README, decode example | `4P3JK852C9` | ("12.971601", "77.594584") |
| Technical document, section 6, Dak Bhawan | (28.622788, 77.213033) | `39J49LL8T4` |
| README, representation table | `C4P8K63M4M` | display `C4P 8K63 M4M` |

## Where upstream contradicts itself

1. **Dak Bhawan is printed as `39J 49L L8T4`** in section 6 of the technical
   document: spaces in a 3-3-4 grouping. Section 2 of the same document and
   the README permit only 3-4-3 (`39J 49LL 8T4`). The characters are right;
   the spacing is a leftover from the hyphenated layout. Resolution in this
   library: ten valid characters with single spaces in either grouping,
   3-4-3 or 3-3-4, are accepted on **input** to `decode()`, `validate()`,
   `canonical()` and `format_display()`, so a code copied verbatim from the
   official document validates and decodes. Output follows the rule, not the
   example: `format_display()` returns 3-4-3 only. Every other placement of
   spaces is still rejected (one space, double spaces, tabs, 4-3-3, a space
   mixed with a hyphen). Asserted in `tests/test_digipin_v2.py`.
2. **`swagger.yaml` pairs (13.067526, 80.270956) with `4T396F42L7`** in its
   examples, in both directions. The reference algorithm gives `4T38MJK524`
   for that point, and `4T396F42L7` is the code of the README's point
   (13.11179621, 80.20264269). The swagger pair is not used as a vector.
3. **The reference decoder is stricter than the README.** The README allows
   spaces for display; `getLatLngFromDigiPin` rejects them. That is
   consistent with "display only", but it means the display form cannot be
   passed back to the reference API.
4. The README marks a bare `C4P8K63M4M` as "DIGIPIN symbol missing", while its
   own API returns exactly that. The symbol rule is about presentation to
   people, not about data.

## DIGIPIN and `parse()`

`ParsedAddress.digipin` is set only when the caller supplies coordinates:

```python
parse("Plot 88, Basheer Bagh, Hyderabad 500001", latlng=(17.3850, 78.4867)).digipin
# '422594J546'
parse("Plot 88, Basheer Bagh, Hyderabad 500001").digipin
# None
```

Up to 0.4.1, `parse()` filled the field from the pincode's centroid. A
centroid is the middle of a postal area that can span kilometres; ten DIGIPIN
characters name a cell of about 3.8 m. The value claimed a precision that did
not exist, so it is no longer emitted. Callers who still want it ask by name:

```python
from bharataddress import geocoder
geocoder.digipin_for_pincode_centroid("500001")
# '4225C78M77'
```

Its docstring carries the caveat. `latitude` and `longitude` on the parsed
result are still the centroid.

## Network

None. `digipin.py` imports only `re`. The official REST API is not used.

## Licence

`bharataddress/digipin.py` is a translation of Apache-2.0 code and stays under
Apache-2.0. Its header retains the upstream notice and lists the modifications
with their dates. See `NOTICE` and `LICENSES/Apache-2.0-digipin.txt`.

## Not implemented

- Covering a pincode's area with DIGIPIN cells. It needs boundary polygons the
  package does not ship.
- Shorter, lower-level codes (fewer than ten characters).
- Finding a DIGIPIN inside free address text.
