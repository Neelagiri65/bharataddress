# Held-out evaluation harness

Scripts for scoring the parser on labelled addresses that the project did not
write and has never tuned against. **This folder holds scripts only.**

## Rules

1. **No data rows are ever committed.** Not the third-party file, not a sample
   of it, not predictions made from it, not a single address in a test, a
   comment, a commit message or an issue. `.gitignore` ignores everything in
   this folder except `*.py` and this README, and the scripts refuse to run
   when a data or output path is inside the repository.
2. **This set is never used for tuning.** Do not read its rows to decide what
   to change in the parser, the directory or the alias tables. Do not add a
   rule because a row here fails. Run it, record the aggregate numbers, and
   stop. A set that has been tuned against stops measuring anything. If a
   change is motivated by a failure class seen here, write a synthetic test
   for that class in `tests/` instead.
3. **Aggregates only.** The scripts print counts, precision, recall, F1 and
   intervals. They never print an address or a label value. Keep it that way
   when you report results.

## The data, and its limits

You fetch the data yourself. It is not redistributed with this project.

- Source: the Hugging Face dataset `gagan1985/indian-addresses-gold`, revision
  `6398563`, file `data/gold_addresses.parquet`
  (sha256 `50546b56730ff8304fb5fd2556f2102912e8eb76fb585fffd9ef703822845645`).
  `prepare.py` checks the hash.
- **The labels are made by a language model**, with human review on a small
  fraction. The same address labelled twice agrees on all thirteen fields only
  about a third of the time. Treat the gold as noisy.
- **It covers about eight states**, and is concentrated: most company-registry
  rows come from one state and nearly all bank rows from another. It is not a
  national benchmark.
- **It has no licence file.** The dataset card carries a licence tag, but the
  underlying company-registry and bank-branch records were not published under
  stated terms, and the publisher's own card says the bank records can contain
  personal details. Treat it as not redistributable: evaluate locally, keep
  the file outside the repository, and delete it when you are done.

## How to run

Use a scratch directory outside the repository. `prepare.py` needs `pyarrow`;
install it in a scratch virtual environment, not into the project. `score.py`
needs only the standard library.

```
WORK=/some/scratch/dir                       # outside the repository
python3 -m venv $WORK/venv && $WORK/venv/bin/pip install pyarrow
# download data/gold_addresses.parquet from the dataset above into $WORK
$WORK/venv/bin/python scripts/heldout/prepare.py $WORK/gold_addresses.parquet $WORK/heldout.jsonl
python3 scripts/heldout/score.py $WORK/heldout.jsonl --check-baseline
```

`score.py` parses each address with the parser in this working tree and prints
per-field tables for all rows and for each source (`mca` is the company
registry, `bank` is bank branches). `--json` writes the same aggregates to a
file, which must also be outside the repository.

## What is measured

Three matching rules, defined in `scoring.py`:

- **exact**: equal after trimming and lower-casing.
- **lenient**: two-way substring match, the rule of `scripts/evaluate.py`. It
  rewards over-long predictions; read it as an upper bound.
- **canonical** (state and district): the gold label is mapped through an alias
  table to a canonical name, the prediction is mapped the same way, and the two
  must be equal. The reference for a row is what its label says, **never what
  the project's own pincode table says for that pincode**, which would score
  100% by construction. The directory itself is judged separately, against
  the LGD district list, when it is rebuilt.

Two more district tracks are **reported only** and are never folded into
the canonical figure:

- **directory**: gold and prediction are each resolved by state through the
  directory build's tables (`scripts/directory/district_reference.json` and
  `district_overlay.json`), after the written forms `District`, `Dist` and
  `(D)` are removed; they match when the canonical rule matches or both
  resolve to the same district of the same state.
- **lineage** ("lineage-compatible"): the directory rule, or one district
  was carved out of the other according to the **sourced** entries of
  `scripts/directory/district_lineage.json`. Siblings of one split do not
  match. `--include-unverified-lineage` lets unverified entries count too;
  the output and the JSON say so, and such a figure must be labelled.

Each field reports precision, recall and F1 with support counts and a 95%
percentile bootstrap interval over rows (2,000 resamples, seed 0).

The alias tables in `scoring.py` contain public facts only: postal codes for
states, spelling variants and official renames. Extending them by looking at
which rows fail is tuning, and rule 2 forbids it. Any change to them changes
the canonical numbers and must be recorded with the result.

## The district gate was withdrawn (2026-12-24)

The owner has withdrawn the held-out district-recall threshold of 0.70. The
labels copy the district the address writes, which on bank rows is among
the districts LGD lists for the pincode on only about 63% of rows, so a
table identical to the government mapping would score about 0.60. A correct
table could not pass, so the directory is now gated on its agreement with an
LGD pincode-to-district reference instead (gate A).

- **Gate A (pass or fail)** is gate 12 of `scripts/directory/gates.py`: at
  least 0.93 of the pincodes must carry a district that the reference lists
  for them. It is not run from this folder. See `docs/DIRECTORY_BUILD.md`,
  section 11, which also defines the reference file format.
- **Measure B (reported, must not fall)** is produced here:

  ```
  python3 scripts/heldout/score.py $WORK/heldout.jsonl \
      --lgd-pincode-districts $WORK/lgd_pincode_districts.csv
  ```

  For all rows and for each source group it prints district recall on the
  rows whose labelled district the reference confirms for the row's
  labelled pincode: the row's pincode is in the reference, the label
  resolves to a district through the directory tables, and that district is
  one the reference lists for the pincode. The parser's output plays no
  part in choosing the rows. The canonical, directory and lineage figures
  are printed side by side, each with the 95% bootstrap interval over rows.
  The reference file stays outside the repository; the script refuses a
  path inside it.
- Canonical district recall on all rows is still printed. It is a reported
  figure, not a gate.

Recorded values, from the diagnosis of 2026-12-24. **Mirror data and a
third-party LGD snapshot, not official files**:

| Measure | Shipped table | Rebuilt from the mirror |
|---|---|---|
| A. Table district is in the reference's set for the pincode | 0.711 | 0.945 |
| B. Canonical district recall on confirmed rows, bank (1,320 rows, 103 pincodes) | 0.509 | 0.792 |

These were computed by the diagnosis's own scripts, whose name resolver
also accepted similar spellings and whose intervals for B resampled
pincodes (0.36 to 0.66, and 0.66 to 0.91). Gate 12 as implemented accepts
exact names and aliases only and reads 0.909 on the same mirror build and
snapshot, which is below the floor (`docs/DIRECTORY_BUILD.md`, section 11).
B has not yet been measured with `score.py` itself; record the value here,
with the commit, when it is.

The spellings that the diagnosis found unknown were added to the directory
build's alias overlay, with reasons, by the owner's decision. They were not
added to `DISTRICT_ALIASES` in `scoring.py`, so the canonical numbers are
unchanged.

## Baseline to reproduce

Measured on `main` at `2eca753`, on the 4,566 addresses left after
deduplication (2,359 registry, 2,207 bank):

| Measure | Rows | Value |
|---|---|---|
| Pincode F1 (lenient) | all | 0.999 |
| State F1 (canonical) | all | 0.986 |
| District recall (lenient) | registry | 0.909 |
| District recall (lenient) | bank | 0.022 |

`--check-baseline` passes when each recorded value lies inside the interval
measured by the run. These four are the acceptance figures. The canonical
district track was added with this harness and had no earlier measurement; its
first reading on the same tree is recall 0.564 on all rows (0.904 registry,
0.390 bank).

When a release changes these numbers, record the new values here with the
commit they were measured on. Do not delete the old ones.

### `release/0.6.0` at `876e613` (pincode extraction, state gazetteer, contradiction flags)

Same 4,566 rows.

| Measure | Rows | Baseline | Now |
|---|---|---|---|
| Pincode F1 (lenient) | all | 0.999 | 0.997 |
| State F1 (canonical) | all | 0.986 | 0.988 |
| District recall (lenient) | registry | 0.909 | 0.909 |
| District recall (lenient) | bank | 0.022 | 0.022 |

`--check-baseline` now reports DIFFERS for pincode F1. The cause is the
deliberate rule that six digits are a pincode only if they are a key of the
embedded directory: 17 labelled pincodes are not keys of the bundled
directory, and they are no longer returned (15 rows return no pincode, 2
return another number from the text). On every other row the pincode result
is the same as, or better than, the baseline. The recorded baseline above is
left as measured; update `BASELINE` in `score.py` when the directory is
rebuilt, not before.

On the 237 rows with the pincode removed: a state is returned on 202 rows
(none before), canonical state precision 1.000 and recall 0.863; the number
of rows whose `city` is a state name fell from 107 to 0.

Mismatch issues (`pincode_state_mismatch`, `pincode_city_mismatch`) on the
4,566 rows: raised on 3 rows (0.07%). On all 3 the labelled state differs
from the directory's state for the pincode; on no row was an issue raised
where the two agree. With the Andhra Pradesh / Telangana and Jammu and
Kashmir / Ladakh pairs counted as different states, the count is 11 rows
(0.24%); the 8 extra rows are pincodes that the label and the bundled
directory file under different states of one pair.
