# Testing

```
PYTHONPATH=. python3 -m pytest tests/ -q -rxX
```

`-rxX` lists every expected failure with its reason. A healthy run ends with
`N passed, M skipped, K xfailed` and nothing else. The skips are tests that
need the optional `indic` extra. CI (`.github/workflows/ci.yml`) runs the same
command on Python 3.10 to 3.14 with no extras, and again with the `fuzzy` and
`indic` extras installed.

There are three kinds of test. Knowing which kind a test is tells you what to
do when it changes colour.

## 1. Regression tests

Ordinary tests of behaviour that works. Most files in `tests/` are this kind.

- A failure means something broke. Fix the code.
- Do not change an assertion to make a test pass unless the behaviour was
  deliberately changed, and say so in the commit.

## 2. Known-defect tests (`xfail`, strict)

`tests/test_known_defects.py` and the manifest checks in
`tests/test_packaging_manifest.py`. Each test asserts the **correct**
behaviour for a defect that exists today, and carries

```python
@pytest.mark.xfail(strict=True, raises=AssertionError, reason="<defect id>: <measured baseline>")
```

- While the defect exists, the test fails as expected and is reported as
  `xfailed`. The suite stays green.
- When the defect is fixed, the test passes. Because the marker is strict, an
  unexpected pass is reported as a **failure**. That is the signal to delete
  the marker, after which the test is an ordinary regression test.
- `raises=` names the one exception the defect produces today, so a typo or an
  import error in the test is a real failure and not an expected one.

Why not simply leave these tests failing? A default branch that is always red
trains everyone to ignore it, and a new failure hides among the expected ones.
Strict `xfail` keeps the list of open defects visible in every run and keeps
red meaningful.

To see a known defect fail for real, ignore the markers:

```
PYTHONPATH=. python3 -m pytest tests/test_known_defects.py -q --runxfail
```

Rules for this file:

- Reproduce a defect before writing its test. If it does not reproduce, it
  does not go in.
- One assertion per test, so a partial fix cannot hide behind a second
  assertion that still fails.
- Preconditions (for example "this number is not a directory key") are plain
  tests, kept apart from the `xfail` tests.
- Never remove a marker without the fix, and never add `xfail` to a test that
  used to pass.

## 3. Directory baseline tests

`tests/test_directory_baseline.py`. Plain passing tests that record the
measured state of `bharataddress/data/pincodes.json` as exact numbers: key
count, distinct state strings, literal "Null" records, pincode-prefix
violations, centroid coverage and so on. Each has a comment naming the target
after the directory is rebuilt.

- These tests do not say the numbers are good. Several record known faults.
- They exist so that a rebuild shows up as a diff in these numbers, one by
  one, and so the data cannot change by accident.
- When the data file changes, update the expected values in the same commit
  and compare each with its target. A number that moves away from its target
  needs an explanation.

## Held-out evaluation

Not part of the test suite and not run in CI, because it needs third-party
data that is never committed. See `scripts/heldout/README.md`. The harness
itself is tested, on synthetic rows, by `tests/test_heldout_harness.py`.

## Other checks

- `python scripts/check_zero_deps.py` asserts that installing the package
  installs nothing else. CI runs it on every Python version.
