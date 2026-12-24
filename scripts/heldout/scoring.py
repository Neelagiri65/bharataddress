"""Matching rules and scoring for the held-out evaluation. Standard library only.

Three ways of comparing a gold value with a predicted value:

exact
    Equal after trimming, removing edge punctuation and lower-casing. This is
    the third-party set's own rule.
lenient
    Two-way, case-insensitive substring match: the rule used by
    ``scripts/evaluate.py``. It rewards over-long predictions, so read it as an
    upper bound.
canonical
    State and district only. The GOLD label is mapped through the alias tables
    below to a canonical name, the prediction is mapped the same way, and the
    two must be equal. The reference is what the address's label says. It is
    never what the project's own pincode table says for that pincode: that
    would score 100% by construction.

Counting (the same as ``scripts/evaluate.py``): both present and matching is a
true positive; both present and different is a false positive and a false
negative; gold only is a false negative; prediction only is a false positive.

Intervals are percentile bootstrap intervals over rows.

The alias tables hold public facts only: postal abbreviations, spelling
variants and official renames. They must never be extended by looking at which
rows of a held-out set fail. That would be tuning on the set.
"""
from __future__ import annotations

import collections
import math
import random
import re
from pathlib import Path
from typing import Callable, Iterable, Sequence

REPO_ROOT = Path(__file__).resolve().parents[2]


# --------------------------------------------------------------------------
# Guard: data stays outside the repository
# --------------------------------------------------------------------------


def _is_inside(path: Path, root: Path) -> bool:
    try:
        path.relative_to(root)
    except ValueError:
        return False
    return True


def refuse_if_inside_repo(path: str | Path, what: str, extra_roots: Iterable[Path] = ()) -> Path:
    """Return the resolved path, or exit if it lies inside the repository.

    Applied to every path argument, inputs and outputs alike: inputs hold
    third-party address rows, and outputs sit beside them. Symbolic links are
    resolved first, so a link from inside the repository is caught too.
    """
    resolved = Path(path).expanduser().resolve()
    for root in (REPO_ROOT, *extra_roots):
        root = Path(root).resolve()
        if resolved == root or _is_inside(resolved, root):
            raise SystemExit(
                f"refusing to run: the {what} path is inside the repository ({root}).\n"
                "Held-out data and anything derived from it must stay outside the "
                "repository. See scripts/heldout/README.md."
            )
    return resolved


# --------------------------------------------------------------------------
# Normalisation and matching
# --------------------------------------------------------------------------


def norm_exact(value) -> str | None:
    if not value:
        return None
    text = str(value).strip().strip(",.;:").lower()
    return text or None


def norm_lenient(value) -> str | None:
    if value is None:
        return None
    text = str(value).strip().lower()
    return text or None


def match_exact(gold, pred) -> bool:
    return norm_exact(gold) == norm_exact(pred)


def match_lenient(gold, pred) -> bool:
    gold, pred = norm_lenient(gold), norm_lenient(pred)
    if gold is None and pred is None:
        return True
    if gold is None or pred is None:
        return False
    return gold in pred or pred in gold


# Canonical state name -> codes and spelling variants seen in addresses.
STATE_ALIASES = {
    "andhra pradesh": ["ap"],
    "arunachal pradesh": ["ar"],
    "assam": ["as"],
    "bihar": ["br"],
    "chhattisgarh": ["cg", "ct", "chattisgarh", "chhatisgarh"],
    "goa": ["ga"],
    "gujarat": ["gj"],
    "haryana": ["hr"],
    "himachal pradesh": ["hp"],
    "jharkhand": ["jh"],
    "karnataka": ["ka"],
    "kerala": ["kl"],
    "madhya pradesh": ["mp"],
    "maharashtra": ["mh"],
    "manipur": ["mn"],
    "meghalaya": ["ml"],
    "mizoram": ["mz"],
    "nagaland": ["nl"],
    "odisha": ["or", "od", "orissa"],
    "punjab": ["pb"],
    "rajasthan": ["rj"],
    "sikkim": ["sk"],
    "tamil nadu": ["tn", "tamilnadu"],
    "telangana": ["tg", "ts"],
    "tripura": ["tr"],
    "uttar pradesh": ["up"],
    "uttarakhand": ["uk", "ua", "uttaranchal"],
    "west bengal": ["wb"],
    "delhi": ["dl", "new delhi", "nct of delhi"],
    "jammu and kashmir": ["jk", "jammu & kashmir", "j&k"],
    "ladakh": ["la"],
    "chandigarh": ["ch"],
    "puducherry": ["py", "pondicherry"],
    "andaman and nicobar islands": [
        "an", "andaman & nicobar islands", "andaman and nicobar", "andaman & nicobar",
        "andaman nicobar", "a&n islands", "andaman and nicobar island",
        "andaman & nicobar island",
    ],
    "dadra and nagar haveli and daman and diu": [
        "dn", "dd", "dadra and nagar haveli", "daman and diu", "dadra & nagar haveli",
        "daman & diu",
    ],
    "lakshadweep": ["ld"],
}
_STATE_CANON = {}
for _name, _variants in STATE_ALIASES.items():
    _STATE_CANON[_name] = _name
    for _variant in _variants:
        _STATE_CANON[_variant] = _name


def canon_state(value) -> str | None:
    text = norm_exact(value)
    if text is None:
        return None
    text = re.sub(r"\s+", " ", text.replace(".", ""))
    return _STATE_CANON.get(text, text)


# Canonical district name -> former official names and common spellings.
# Official renames and long-standing variant spellings only. Names that belong
# to different districts in different states (Bijapur, Aurangabad, Bilaspur and
# the like) are left out on purpose: this table is not keyed by state.
DISTRICT_ALIASES = {
    "bengaluru urban": ["bangalore", "bengaluru", "bangalore urban"],
    "bengaluru rural": ["bangalore rural"],
    "belagavi": ["belgaum"],
    "ballari": ["bellary"],
    "kalaburagi": ["gulbarga"],
    "mysuru": ["mysore"],
    "shivamogga": ["shimoga"],
    "tumakuru": ["tumkur"],
    "chikkamagaluru": ["chikmagalur"],
    "gurugram": ["gurgaon"],
    "nuh": ["mewat"],
    "prayagraj": ["allahabad"],
    "ayodhya": ["faizabad"],
    "thiruvananthapuram": ["trivandrum"],
    "kollam": ["quilon"],
    "alappuzha": ["alleppey"],
    "thrissur": ["trichur"],
    "palakkad": ["palghat"],
    "kannur": ["cannanore"],
    "kozhikode": ["calicut"],
    "kolkata": ["calcutta"],
    "mumbai": ["bombay"],
    "chennai": ["madras"],
    "puducherry": ["pondicherry"],
    "narmadapuram": ["hoshangabad"],
    "dharashiv": ["osmanabad"],
    "ahilyanagar": ["ahmednagar", "ahmadnagar"],
    "ananthapuramu": ["anantapur", "ananthapur", "anantapuramu"],
    "ysr kadapa": ["kadapa", "cuddapah", "ysr", "y s r", "ysr district"],
    "sri potti sriramulu nellore": ["nellore", "spsr nellore"],
    "thoothukkudi": ["tuticorin", "thoothukudi", "tuticorin thoothukudi"],
    "tiruchirappalli": ["trichy", "tiruchirapalli", "trichinopoly"],
    "kancheepuram": ["kanchipuram"],
    "kamrup metropolitan": ["kamrup metro", "kamrup m"],
    "nagaon": ["nowgong"],
    "sivasagar": ["sibsagar"],
    "dima hasao": ["north cachar hills"],
    "mahabubnagar": ["mahbubnagar"],
    "ranga reddy": ["rangareddy", "rangareddi", "k v rangareddy"],
    "sahibzada ajit singh nagar": ["sas nagar", "mohali", "s a s nagar"],
    "east godavari": ["godavari east"],
    "west godavari": ["godavari west"],
}


def _district_key(value) -> str | None:
    text = norm_exact(value)
    if text is None:
        return None
    text = text.replace("&", " and ")
    text = re.sub(r"\b(district|dist|dt)\b\.?", " ", text)
    text = re.sub(r"[^a-z0-9]", "", text)
    return text or None


_DISTRICT_CANON = {}
for _name, _variants in DISTRICT_ALIASES.items():
    _DISTRICT_CANON[_district_key(_name)] = _district_key(_name)
    for _variant in _variants:
        _DISTRICT_CANON[_district_key(_variant)] = _district_key(_name)


def canon_district(value) -> str | None:
    key = _district_key(value)
    if key is None:
        return None
    return _DISTRICT_CANON.get(key, key)


def match_canon_state(gold, pred) -> bool:
    return canon_state(gold) == canon_state(pred)


def match_canon_district(gold, pred) -> bool:
    return canon_district(gold) == canon_district(pred)


# --------------------------------------------------------------------------
# Scoring
# --------------------------------------------------------------------------

TP, MISMATCH, GOLD_ONLY, PRED_ONLY, NEITHER = range(5)


def outcome(gold, pred, match: Callable) -> int:
    gold_present = norm_lenient(gold) is not None
    pred_present = norm_lenient(pred) is not None
    if gold_present and pred_present:
        return TP if match(gold, pred) else MISMATCH
    if gold_present:
        return GOLD_ONLY
    if pred_present:
        return PRED_ONLY
    return NEITHER


def _prf(tp: int, fp: int, fn: int) -> tuple[float, float, float]:
    precision = tp / (tp + fp) if tp + fp else math.nan
    recall = tp / (tp + fn) if tp + fn else math.nan
    f1 = 2 * tp / (2 * tp + fp + fn) if 2 * tp + fp + fn else math.nan
    return precision, recall, f1


def _counts(outcomes: Iterable[int]) -> tuple[int, int, int]:
    tally = collections.Counter(outcomes)
    tp = tally[TP]
    return tp, tally[MISMATCH] + tally[PRED_ONLY], tally[MISMATCH] + tally[GOLD_ONLY]


def _percentile_interval(values: Sequence[float]) -> list[float | None]:
    kept = sorted(v for v in values if not math.isnan(v))
    if not kept:
        return [None, None]

    def at(q: float) -> float:
        position = q * (len(kept) - 1)
        low, high = math.floor(position), math.ceil(position)
        return kept[low] + (kept[high] - kept[low]) * (position - low)

    return [round(at(0.025), 3), round(at(0.975), 3)]


def bootstrap_indices(n: int, resamples: int, seed: int) -> list[list[int]]:
    """Row indices for each resample. Shared by every field so results are paired."""
    rng = random.Random(seed)
    population = range(n)
    return [rng.choices(population, k=n) for _ in range(resamples)]


def score_field(golds: Sequence, preds: Sequence, match: Callable, indices: list[list[int]]) -> dict:
    """Precision, recall and F1 with support counts and bootstrap intervals."""
    outcomes = [outcome(g, p, match) for g, p in zip(golds, preds)]
    tp, fp, fn = _counts(outcomes)
    precision, recall, f1 = _prf(tp, fp, fn)
    boot_p, boot_r, boot_f = [], [], []
    pick = outcomes.__getitem__
    for sample in indices:
        b_tp, b_fp, b_fn = _counts(map(pick, sample))
        p, r, f = _prf(b_tp, b_fp, b_fn)
        boot_p.append(p)
        boot_r.append(r)
        boot_f.append(f)

    def rounded(x: float) -> float | None:
        return None if math.isnan(x) else round(x, 3)

    return {
        "support": tp + fn,
        "predicted": tp + fp,
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "precision": rounded(precision),
        "recall": rounded(recall),
        "f1": rounded(f1),
        "precision_ci": _percentile_interval(boot_p),
        "recall_ci": _percentile_interval(boot_r),
        "f1_ci": _percentile_interval(boot_f),
    }


# (label, gold field in the third-party schema, bharataddress field)
FIELD_MAP = [
    ("houseNumber", "houseNumber", "building_number"),
    ("houseName", "houseName", "building_name"),
    ("poi", "poi", "landmark"),
    ("subLocality", "subLocality", "sub_locality"),
    ("locality", "locality", "locality"),
    ("city", "city", "city"),
    ("district", "district", "district"),
    ("state", "state", "state"),
    ("pincode", "pincode", "pincode"),
]
CANONICAL_MATCHERS = {"state": match_canon_state, "district": match_canon_district}


def score_rows(rows: Sequence[dict], preds: Sequence[dict], resamples: int = 2000, seed: int = 0) -> dict:
    """Score parallel lists of rows (each with a ``gold`` dict) and predictions."""
    if len(rows) != len(preds):
        raise ValueError("rows and predictions differ in length")
    indices = bootstrap_indices(len(rows), resamples, seed) if rows else []
    result: dict = {"n": len(rows), "fields": {}}
    for label, gold_field, pred_field in FIELD_MAP:
        golds = [row["gold"].get(gold_field) for row in rows]
        values = [pred.get(pred_field) for pred in preds]
        tracks = {
            "exact": score_field(golds, values, match_exact, indices),
            "lenient": score_field(golds, values, match_lenient, indices),
        }
        if label in CANONICAL_MATCHERS:
            tracks["canonical"] = score_field(golds, values, CANONICAL_MATCHERS[label], indices)
        result["fields"][label] = tracks
    return result
