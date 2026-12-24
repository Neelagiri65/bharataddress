# Data licences

The MIT License in `LICENSE` covers the source code only (and not
`bharataddress/digipin.py`; see `NOTICE`). The data files under
`bharataddress/data/` come from the sources below. They are not covered by the
MIT License and they are not public domain.

## `bharataddress/data/pincodes.json`, fields `latitude` and `longitude`

Contains information from OpenStreetMap, which is made available here under
the Open Database License (ODbL) 1.0.

© OpenStreetMap contributors. <https://www.openstreetmap.org/copyright>

Licence text: `LICENSES/ODbL-1.0.txt`, or
<https://opendatacommons.org/licenses/odbl/1-0/>.

The latitude/longitude values are a database derived from OpenStreetMap: the
mean position, per pincode, of OpenStreetMap nodes tagged `addr:postcode`,
taken from an India extract. Extract date: not recorded. That derived table,
that is the mapping from pincode to latitude/longitude, is licensed under the
ODbL 1.0, not under the MIT License. If you publicly use an adapted version of
it, you must offer that version under the ODbL and keep this notice. The
method is `scripts/build_pincode_centroids.py` in the source repository,
<https://github.com/Neelagiri65/bharataddress>.

## `bharataddress/data/pincodes.json`, fields `pincode`, `district`, `city`, `state`, `offices`
## `bharataddress/data/localities.json`

Post office, district and state names originate from the pincode directory of
India Post (Department of Posts, Government of India). In this release they
were not taken from a Department of Posts publication. They were obtained
through community-maintained copies, neither of which carries a licence
statement:

- <https://github.com/kishorek/India-Codes> (`csv/pincodes.csv`), the base
  table. That repository's own description says most of its data was collected
  from internet sources.
- An overlay of India Post directory data, which the build script
  (`scripts/build_pincode_data.py`) describes as the mirror at
  <https://github.com/saravanakumargn/All-India-Pincode-Directory>. Origin and
  retrieval date of the copy actually used: not recorded.

The licence of this data is therefore **unstated**. This package does not
grant, and cannot grant, a licence for it. It is not described here as
licensed under the Government Open Data License - India, and it is not public
domain.

Modifications made by the build script: records merged per pincode; some
state and district names rewritten (see the script's docstring).

`localities.json` was derived from the same two sources, according to the
commit that added it. No build script for it is in the repository.

The Department of Posts does not endorse this package.

## All other files under `bharataddress/data/`

`abbreviations.json`, `vernacular_mappings.json`, `state_languages.json` and
`mappings/*.json` were written by the bharataddress authors. MIT License.

## Licence texts shipped in `LICENSES/`

Both files were fetched on 2026-12-24 and copied byte for byte.

| File | Source URL | SHA-256 |
|---|---|---|
| `LICENSES/ODbL-1.0.txt` | <https://opendatacommons.org/licenses/odbl/odbl-10.txt> (the plain-text version linked from <https://opendatacommons.org/licenses/odbl/1-0/>) | `607680718977f6f6c9607972afd98f208573f19251315ed1362a8589b51beaf5` |
| `LICENSES/Apache-2.0-digipin.txt` | <https://raw.githubusercontent.com/INDIAPOST-gov/digipin/a15339e8fdea93b13ae0d7336e567c9ae6ceac8e/LICENSE> (the `LICENSE` file of the upstream DIGIPIN repository, as published there) | `c694cb501e239c8393334f329653723622efe9429fc13864f01c792cade56a49` |
