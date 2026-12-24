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

directory (district only; reported, never a gate)
    Gold and prediction are each resolved BY STATE through the directory
    build's own tables (scripts/directory: the closed district list and the
    alias overlay), after the written forms "District", "Dist" and "(D)" are
    removed. They match when the strict canonical rule matches or when both
    resolve to the same district of the same state.
lineage (district only; reported, never a gate)
    "Lineage-compatible": the directory rule, or one of the two districts was
    carved out of the other according to the sourced entries of
    scripts/directory/district_lineage.json. An address that names the parent
    of the table's district, or the reverse, counts here and only here. It is
    never folded into the canonical figure.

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
import sys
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


# Harness alias groups, by canonical key: every spelling of one district.
_DISTRICT_GROUPS = {_district_key(_name): [_name, *_variants]
                    for _name, _variants in DISTRICT_ALIASES.items()}
_WRITTEN_FORM = re.compile(r"\((?:d|dt|dist|distt|district)\.?\)|\b(?:district|distt|dist|dt)\b\.?",
                           re.IGNORECASE)


class DirectoryNames:
    """District names resolved by state through the directory build's tables.

    Used by the 'directory' and 'lineage' tracks and by the LGD-confirmed
    subset. The strict 'canonical' track does not use it.
    """

    def __init__(self, include_unverified: bool = False):
        directory = str(REPO_ROOT / "scripts" / "directory")
        if directory not in sys.path:
            sys.path.insert(0, directory)
        import aliases as A  # noqa: E402 - the build's own name tables

        self.A = A
        self.table = A.load_district_table()
        self.lineage = A.load_district_lineage(table=self.table)
        # Unverified lineage entries count only when this is set, and the
        # figure must then be labelled as including them.
        self.include_unverified = include_unverified

    def state(self, value) -> str | None:
        canon = canon_state(value)
        return self.A.canonical_state(canon) if canon else None

    def district(self, states, value) -> tuple[str, str] | None:
        """(state, canonical district) under the first of `states` that knows the name."""
        if norm_lenient(value) is None:
            return None
        text = str(value)
        forms = [text, _WRITTEN_FORM.sub(" ", text)]
        forms += _DISTRICT_GROUPS.get(canon_district(value), [])
        for state_value in states:
            state = self.state(state_value)
            if state is None:
                continue
            for form in forms:
                found = self.table.resolve(state, form)
                if found is not None:
                    return state, found
        return None

    def match_directory(self, gold_state, gold, pred_state, pred) -> bool:
        if match_canon_district(gold, pred):
            return True
        g = self.district([gold_state, pred_state], gold)
        return g is not None and g == self.district([pred_state, gold_state], pred)

    def match_lineage(self, gold_state, gold, pred_state, pred) -> bool:
        if match_canon_district(gold, pred):
            return True
        g = self.district([gold_state, pred_state], gold)
        p = self.district([pred_state, gold_state], pred)
        if g is None or p is None or g[0] != p[0]:
            return False
        return g == p or self.lineage.related(g[0], g[1], p[1], self.include_unverified)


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
    return score_outcomes([outcome(g, p, match) for g, p in zip(golds, preds)], indices)


def score_outcomes(outcomes: list[int], indices: list[list[int]]) -> dict:
    """The figures of score_field, from outcomes already decided row by row."""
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


def district_tracks(rows: Sequence[dict], preds: Sequence[dict], names: DirectoryNames,
                    indices: list[list[int]]) -> dict:
    """The 'directory' and 'lineage' tracks for the district field."""
    tracks = {}
    for label, rule in (("directory", names.match_directory), ("lineage", names.match_lineage)):
        outcomes = []
        for row, pred in zip(rows, preds):
            gold_state, pred_state = row["gold"].get("state"), pred.get("state")
            outcomes.append(outcome(
                row["gold"].get("district"), pred.get("district"),
                lambda g, p, gs=gold_state, ps=pred_state: rule(gs, g, ps, p)))
        tracks[label] = score_outcomes(outcomes, indices)
    return tracks


def lgd_confirmed_rows(rows: Sequence[dict], names: DirectoryNames,
                       reference: dict) -> tuple[list[int], dict]:
    """Indices of the rows whose labelled district the reference confirms.

    `reference` is {pincode: [(state or None, district), ...]}, as loaded by
    scripts/directory/aliases.load_pincode_district_reference. A row is kept
    when its LABELLED pincode is in the reference, its labelled district
    resolves to a district through the directory tables, and that district is
    one of those the reference lists for the pincode (resolved the same way).
    The parser's output plays no part in the choice of rows.
    """
    keep, pins = [], set()
    counts = collections.Counter()
    for i, row in enumerate(rows):
        gold = row["gold"]
        if norm_lenient(gold.get("district")) is None:
            continue
        counts["rows_with_a_labelled_district"] += 1
        pin = str(gold.get("pincode") or "").strip()
        entries = reference.get(pin)
        if not entries:
            continue
        counts["pincode_in_reference"] += 1
        ref_states = [state for state, _ in entries if state]
        label = names.district([gold.get("state"), *ref_states], gold.get("district"))
        if label is None:
            continue
        counts["label_resolves_to_a_district"] += 1
        resolved, _ = names.A.reference_districts(names.table, entries, label[0])
        if label in resolved:
            counts["confirmed"] += 1
            keep.append(i)
            pins.add(pin)
    counts["confirmed_pincodes"] = len(pins)
    order = ("rows_with_a_labelled_district", "pincode_in_reference",
             "label_resolves_to_a_district", "confirmed", "confirmed_pincodes")
    return keep, {k: counts[k] for k in order}


def score_lgd_confirmed(rows: Sequence[dict], preds: Sequence[dict], names: DirectoryNames,
                        reference: dict, resamples: int = 2000, seed: int = 0) -> dict:
    """District recall on the LGD-confirmed rows: canonical, directory and lineage tracks."""
    keep, counts = lgd_confirmed_rows(rows, names, reference)
    sub_rows, sub_preds = [rows[i] for i in keep], [preds[i] for i in keep]
    indices = bootstrap_indices(len(keep), resamples, seed) if keep else []
    golds = [row["gold"].get("district") for row in sub_rows]
    values = [pred.get("district") for pred in sub_preds]
    district = {"canonical": score_field(golds, values, match_canon_district, indices)}
    district.update(district_tracks(sub_rows, sub_preds, names, indices))
    return {"rows": len(keep), "pincodes": counts["confirmed_pincodes"], "counts": counts,
            "includes_unverified_lineage": bool(names.include_unverified),
            "district": district}


def score_rows(rows: Sequence[dict], preds: Sequence[dict], resamples: int = 2000, seed: int = 0,
               names: DirectoryNames | None = None) -> dict:
    """Score parallel lists of rows (each with a ``gold`` dict) and predictions.

    With `names`, the district field also gets the 'directory' and 'lineage'
    tracks. The exact, lenient and canonical tracks are the same either way.
    """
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
        if label == "district" and names is not None:
            tracks.update(district_tracks(rows, preds, names, indices))
        result["fields"][label] = tracks
    return result
