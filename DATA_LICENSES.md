# Data licences

The MIT License in `LICENSE` covers the source code only (and not
`bharataddress/digipin.py`; see `NOTICE`). The data files under
`bharataddress/data/` come from the sources below. The two directory files are
not covered by the MIT License and they are not public domain.
`bharataddress/data/SOURCES.json` holds the same facts in machine-readable
form, with the SHA-256 of every bundled file.

## `bharataddress/data/pincodes.json` and `bharataddress/data/localities.json`

Both files are built from one publication:

> Department of Posts, Ministry of Communications, Government of India, year of publication not recorded, All India Pincode Directory till last month, Open Government Data (OGD) Platform India, date of publication not recorded (retrieved 2026-12-24), https://www.data.gov.in/resource/all-india-pincode-directory-till-last-month. Published under Government Open Data License - India: https://www.data.gov.in/Godl

That is the attribution statement, and it must be kept with any copy of the
two files. Facts about the copy that was used:

| | |
|---|---|
| Dataset | All India Pincode Directory till last month |
| Publisher | Department of Posts, Ministry of Communications, Government of India |
| Page | <https://www.data.gov.in/resource/all-india-pincode-directory-till-last-month> |
| Downloaded | 2026-12-24, by hand, from that page |
| File | 165,627 rows, 19,586 distinct pincodes, SHA-256 `701ee84ba125a914e7ffc979c0308b3a041b8adffa85ec9d5f4e0579ecf062e5` |
| Date of publication | not recorded. The page showed "updated 10/08/2026" on the day of the download; that string is kept here as it was read and is not used as a publication date |
| Licence | Government Open Data License - India (GODL-India), <https://www.data.gov.in/Godl> |

The licence text is **not** bundled with this package. Its terms and its
attribution template were read on the licence page at the address above, in a
browser, on 2026-12-25 (an automated request on 2026-12-24 had been answered
with HTTP 403). As read that day, the licence permits lawful use including
copying, distribution, adaptation and derivative works, for commercial and
non-commercial purposes, on these conditions: the user publishes the
attribution statement with the address of the data; the user does not suggest
that the data provider endorses the user or the use; and the data comes with
no warranty. Read the page yourself before you redistribute the two files:
this paragraph is a summary, not the licence.

The attribution statement is the one `scripts/directory/build.py` writes. It
follows the template on the licence page: provider, year of publication, name
of the data, name of the repository, date of publication, address, then
"Published under" with the licence's name and address. The year and the date
say "not recorded" because they were not recorded, and are not filled in from
the download date.

Modifications (`scripts/directory/build.py`, version 1.5.1; the method is in
`docs/DIRECTORY_BUILD.md`): office rows merged into one record per pincode;
state and district chosen by majority vote over the delivery offices; state
and district names normalised to one name each; `city` derived, because the
publication has no city column (a hand-written map of twelve
cities, else the pincode's head office when its postal division carries its
name, else the district name); `latitude` and `longitude` are the median of
the publication's own office coordinates for the pincode, after rejecting
values that are unparseable, outside India, outside the state or far from the
other offices; six pincodes whose rows are mislabelled in the publication
carry a reviewed correction (246761, 334002, 384316, 504346, 612906, 799001);
`former_districts` and `city_aliases` are added from tables kept in
`scripts/directory/`, each entry of which names its source. 100 pincodes of
the publication are left out because no row of theirs has a usable state or
district.

### District names

The district names were reconciled with a second publication, of which no row
is shipped:

> Ministry of Panchayati Raj, Government of India, year of publication not recorded, Local Government Directory (LGD) - Districts, Open Government Data (OGD) Platform India, date of publication not recorded (retrieved 2026-12-24), https://www.data.gov.in/resource/local-government-directory-lgd-districts. Published under Government Open Data License - India: https://www.data.gov.in/Godl

File: 785 rows, SHA-256 `b8901c98350a4057d3371ce14228181e4bb12cc447f847490efee599a0e38b59`, downloaded by
hand on 2026-12-24. Thirty-one district names in `pincodes.json` are this
list's English names in place of the postal directory's spelling.

Old and alternative district and city names (`city_aliases`,
`former_districts`) come from `scripts/directory/district_overlay.json`,
`district_lineage.json` and `metro_cities.json`. Those tables were written by
the bharataddress authors; each entry records the page it was checked against,
most of them Wikipedia articles read on 2026-12-24. The names are facts taken
from those pages; no text of the pages is shipped.

### What is no longer in these files

Earlier releases shipped a table assembled from two community-maintained
copies of the directory with no stated licence, and coordinates derived from
OpenStreetMap under the ODbL 1.0. Both were replaced in 0.6.0. No bundled data
file is derived from OpenStreetMap now, so the ODbL notice and the ODbL from
the package's licence expression are gone. (The optional online geocoder,
`bharataddress.geocoder.geocode_online`, queries the public Nominatim service
when you call it; what it returns is OpenStreetMap data under the ODbL, and
none of it is bundled.)

The Department of Posts and the Ministry of Panchayati Raj do not endorse this
package.

## All other files under `bharataddress/data/`

`abbreviations.json`, `vernacular_mappings.json`, `state_languages.json` and
`mappings/*.json` were written by the bharataddress authors. MIT License. No
external source is recorded for them; `SOURCES.json` says "not recorded" where
that is the case.

`SOURCES.json` itself is written by `scripts/directory/package_manifest.py`.

## Licence texts shipped in `LICENSES/`

Fetched on 2026-12-24 and copied byte for byte.

| File | Source URL | SHA-256 |
|---|---|---|
| `LICENSES/Apache-2.0-digipin.txt` | <https://raw.githubusercontent.com/INDIAPOST-gov/digipin/a15339e8fdea93b13ae0d7336e567c9ae6ceac8e/LICENSE> (the `LICENSE` file of the upstream DIGIPIN repository, as published there) | `c694cb501e239c8393334f329653723622efe9429fc13864f01c792cade56a49` |

`LICENSES/ODbL-1.0.txt`, from the releases that shipped OpenStreetMap-derived
coordinates, was removed from the repository after 0.6.0. It applied to no
bundled file in 0.6.0 and was not in that release's wheel or source
distribution.
