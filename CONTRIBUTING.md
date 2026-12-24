# Contributing to bharataddress

Thank you for considering a contribution.

## Most useful contributions

### 1. Failing addresses (highest priority)

If `parse()` mangles a real address, **open an issue**. Include:

- The raw input string (anonymise PII — change names and exact house numbers)
- What `parse(addr).to_dict()` currently returns
- What the correct parse should look like
- The city/state context if relevant

### 2. Vernacular mappings

`bharataddress/data/vernacular_mappings.json` contains Romanised Hindi locality terms and their canonical forms (`Ngr` → `Nagar`, `Gully` → `Gali`). It is incomplete by design.

To add a mapping:

1. Edit `vernacular_mappings.json` and add the variant on the left, the canonical form on the right.
2. Add at least one test case in `tests/test_parse.py` that exercises the new mapping.
3. Run `pytest`. All tests must pass.
4. Open a PR.

Tamil, Telugu, Bengali, Marathi, and Punjabi Romanisations are all welcome.

### 3. Test fixtures

The test suite in `tests/test_parse.py` is the parser's spec. New labelled examples — especially for tier 3 cities, rural addresses, and the north-east — help protect against regressions.

### 4. Pincode dataset corrections

The embedded `bharataddress/data/pincodes.json` is built from `kishorek/India-Codes`. If you find a wrong district/state for a pincode, the fix lives upstream — open an issue there too.

## Development setup

```bash
git clone https://github.com/Neelagiri65/bharataddress
cd bharataddress
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
pytest
```

## Code style

- Python ≥3.10
- No new runtime dependencies
- Type hints on all public functions
- Pure functions in the preprocessor and parser (no global state beyond the lazy-loaded pincode table)
- British English in user-facing strings; American spellings in code identifiers are fine

## Commit messages

`type: short description` — `feat`, `fix`, `docs`, `test`, `refactor`, `chore`. Keep commits small and atomic.

## Code of Conduct

Be kind. Be specific. Assume good faith. We're building a public good for Indian developers — keep it that way.
