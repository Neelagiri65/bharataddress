"""Tests for the held-out scoring harness in ``scripts/heldout/``.

Every address and label below is synthetic and was written for this file. No
row of any third-party set appears here, and none may be added.

Run with: ``PYTHONPATH=. python3 -m pytest tests/test_heldout_harness.py -q``
"""
from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
HELDOUT = REPO_ROOT / "scripts" / "heldout"


def _load(name: str):
    spec = importlib.util.spec_from_file_location(f"heldout_{name}", HELDOUT / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


scoring = _load("scoring")


def test_exact_and_lenient_matching():
    assert scoring.match_exact(" Pune, ", "pune")
    assert not scoring.match_exact("Pune", "Pune City")
    assert scoring.match_lenient("Pune", "Pune City")
    assert scoring.match_lenient("Pune City", "pune")
    assert not scoring.match_lenient("Pune", None)
    assert scoring.match_lenient(None, None)


def test_canonical_state_maps_gold_and_prediction_the_same_way():
    assert scoring.match_canon_state("KA", "Karnataka")
    assert scoring.match_canon_state("Orissa", "Odisha")
    assert scoring.match_canon_state("Pondicherry", "Puducherry")
    assert not scoring.match_canon_state("Karnataka", "Kerala")
    # Canonical is equality, not substring.
    assert not scoring.match_canon_state("Karnataka", "North Karnataka")


def test_canonical_district_maps_renames_and_spacing():
    assert scoring.match_canon_district("Gurgaon", "Gurugram")
    assert scoring.match_canon_district("Belgaum District", "Belagavi")
    assert scoring.match_canon_district("Ranga Reddy", "Rangareddy")
    assert not scoring.match_canon_district("Pune", "Nashik")
    assert not scoring.match_canon_district("Pune", "Pune Rural")


def test_counting_rules_and_support():
    golds = ["Pune", "Pune", "Pune", None, None]
    preds = ["Pune", "Nashik", None, "Pune", None]
    indices = scoring.bootstrap_indices(len(golds), 200, seed=0)
    result = scoring.score_field(golds, preds, scoring.match_exact, indices)
    # match, mismatch (FP and FN), gold only (FN), prediction only (FP), neither
    assert (result["tp"], result["fp"], result["fn"]) == (1, 2, 2)
    assert result["support"] == 3 and result["predicted"] == 3
    assert result["precision"] == pytest.approx(0.333, abs=1e-3)
    assert result["recall"] == pytest.approx(0.333, abs=1e-3)
    low, high = result["f1_ci"]
    assert 0.0 <= low <= result["f1"] <= high <= 1.0


def test_bootstrap_is_deterministic():
    assert scoring.bootstrap_indices(7, 5, seed=0) == scoring.bootstrap_indices(7, 5, seed=0)
    assert scoring.bootstrap_indices(7, 5, seed=0) != scoring.bootstrap_indices(7, 5, seed=1)


def test_score_rows_has_three_tracks_for_state_and_district():
    rows = [
        {"gold": {"state": "KA", "district": "Bangalore", "pincode": "560001"}},
        {"gold": {"state": "Kerala", "district": "Trivandrum", "pincode": "695001"}},
    ]
    preds = [
        {"state": "Karnataka", "district": "Bengaluru", "pincode": "560001"},
        {"state": "Kerala", "district": "Thiruvananthapuram", "pincode": "695001"},
    ]
    result = scoring.score_rows(rows, preds, resamples=50, seed=0)
    assert set(result["fields"]["state"]) == {"exact", "lenient", "canonical"}
    assert set(result["fields"]["district"]) == {"exact", "lenient", "canonical"}
    assert set(result["fields"]["pincode"]) == {"exact", "lenient"}
    assert result["fields"]["state"]["exact"]["recall"] == 0.5
    assert result["fields"]["state"]["canonical"]["recall"] == 1.0
    assert result["fields"]["district"]["exact"]["recall"] == 0.0
    assert result["fields"]["district"]["canonical"]["recall"] == 1.0


def test_refuses_paths_inside_the_repository(tmp_path):
    with pytest.raises(SystemExit):
        scoring.refuse_if_inside_repo(HELDOUT / "anything.jsonl", "data")
    with pytest.raises(SystemExit):
        scoring.refuse_if_inside_repo(REPO_ROOT / "tests" / "data" / "gold_200.jsonl", "data")
    outside = tmp_path / "rows.jsonl"
    assert scoring.refuse_if_inside_repo(outside, "data") == outside.resolve()


def test_refuses_a_symlink_that_points_into_the_repository(tmp_path):
    link = tmp_path / "link.jsonl"
    try:
        link.symlink_to(REPO_ROOT / "tests" / "data" / "gold_200.jsonl")
    except OSError:
        pytest.skip("symbolic links are not available here")
    with pytest.raises(SystemExit):
        scoring.refuse_if_inside_repo(link, "data")


def _run_score(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(HELDOUT / "score.py"), *args],
        capture_output=True, text=True, cwd=str(REPO_ROOT),
    )


def test_score_cli_refuses_a_data_file_inside_the_repository():
    done = _run_score(str(REPO_ROOT / "tests" / "data" / "gold_200.jsonl"))
    assert done.returncode != 0
    assert "inside the repository" in done.stderr


def test_score_cli_runs_on_synthetic_rows_and_prints_no_address(tmp_path):
    rows = [
        {"id": "s1", "raw": "12 Zzyx Enclave, Sector 31, Gurgaon 122001",
         "gold": {"state": "HR", "pincode": "122001", "district": "Gurugram"},
         "meta": {"source_type": "synthetic"}},
        {"id": "s2", "raw": "4 Qwvx Villa, MG Road, Bangalore 560001",
         "gold": {"state": "Karnataka", "pincode": "560001", "district": "Bengaluru"},
         "meta": {"source_type": "synthetic"}},
    ]
    data = tmp_path / "rows.jsonl"
    data.write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")
    out = tmp_path / "result.json"

    done = _run_score(str(data), "--resamples", "50", "--json", str(out))
    assert done.returncode == 0, done.stderr
    assert "rows: 2" in done.stdout
    for marker in ("Zzyx", "Qwvx"):
        assert marker not in done.stdout and marker not in out.read_text(encoding="utf-8")
    result = json.loads(out.read_text(encoding="utf-8"))
    assert result["results"]["all"]["fields"]["pincode"]["exact"]["tp"] == 2
    assert result["results"]["all"]["fields"]["state"]["canonical"]["tp"] == 2

    inside = _run_score(str(data), "--json", str(HELDOUT / "result.json"))
    assert inside.returncode != 0
    assert not (HELDOUT / "result.json").exists()


# --------------------------------------------------------------------------
# Directory-resolved and lineage-compatible district tracks; LGD-confirmed rows
#
# Every row, label and reference entry below is synthetic. The lineage table
# is written here, so these tests do not depend on which entries of
# scripts/directory/district_lineage.json have been sourced.

def _names(include_unverified=False):
    names = scoring.DirectoryNames()
    A = names.A
    src = {"source": "https://example.invalid/synthetic", "evidence": "synthetic",
           "retrieved": "2026-01-02", "year": 2001}
    names.lineage = A.DistrictLineage({"entries": [
        {"state": "Andhra Pradesh", "district": "Anakapalli",
         "parents": ["Visakhapatnam"], **src},
        {"state": "Andhra Pradesh", "district": "Alluri Sitharama Raju",
         "parents": ["Visakhapatnam", "East Godavari"], **src},
        {"state": "Assam", "district": "Kamrup Metro", "parents": ["Kamrup"],
         "year": 2001, "source": A.UNVERIFIED},
    ]}, names.table)
    assert names.lineage.problems == []
    names.include_unverified = include_unverified
    return names


def _row(state, district, pincode="530001"):
    return {"gold": {"state": state, "district": district, "pincode": pincode}}


LINEAGE_CASES = [
    # gold state, gold district, predicted state, predicted district
    ("AP", "Visakhapatanam:Dist", "Andhra Pradesh", "Visakhapatnam"),   # spelling: directory
    ("Andhra Pradesh", "Visakhapatnam", "Andhra Pradesh", "Anakapalli"),  # parent / child
    ("Andhra Pradesh", "Anakapalli", "Andhra Pradesh", "Visakhapatnam"),  # child / parent
    ("Andhra Pradesh", "Anakapalli", "Andhra Pradesh", "Alluri Sitharama Raju"),  # siblings
    ("Assam", "Kamrup", "Assam", "Kamrup Metro"),                       # unverified entry
    ("Haryana", "Gurgaon", "Haryana", "Gurugram"),                      # strict already
    ("Andhra Pradesh", "Guntur", "Andhra Pradesh", "Krishna"),          # unrelated
]


def _score_cases(names):
    rows = [_row(gs, gd) for gs, gd, _, _ in LINEAGE_CASES]
    preds = [{"state": ps, "district": pd} for _, _, ps, pd in LINEAGE_CASES]
    return rows, preds, scoring.score_rows(rows, preds, resamples=50, seed=0, names=names)


def test_strict_canonical_track_is_untouched_by_the_new_tracks():
    rows, preds, with_names = _score_cases(_names())
    plain = scoring.score_rows(rows, preds, resamples=50, seed=0)
    assert set(plain["fields"]["district"]) == {"exact", "lenient", "canonical"}
    assert set(with_names["fields"]["district"]) == {
        "exact", "lenient", "canonical", "directory", "lineage"}
    assert set(with_names["fields"]["state"]) == {"exact", "lenient", "canonical"}
    for track in ("exact", "lenient", "canonical"):
        assert with_names["fields"]["district"][track] == plain["fields"]["district"][track]
    # Strict: only the rename the harness table knows. Never a parent for a child.
    assert plain["fields"]["district"]["canonical"]["tp"] == 1


def test_lineage_compatible_recall_is_reported_separately():
    _, _, result = _score_cases(_names())
    district = result["fields"]["district"]
    assert district["canonical"]["tp"] == 1
    assert district["directory"]["tp"] == 2       # + the spelling, resolved by state
    assert district["lineage"]["tp"] == 4         # + parent/child both ways
    assert district["lineage"]["support"] == len(LINEAGE_CASES)
    low, high = district["lineage"]["recall_ci"]
    assert 0.0 <= low <= district["lineage"]["recall"] <= high <= 1.0
    # Siblings, unrelated districts and the unverified pair stay misses.
    _, _, loose = _score_cases(_names(include_unverified=True))
    assert loose["fields"]["district"]["lineage"]["tp"] == 5
    assert loose["fields"]["district"]["directory"]["tp"] == 2
    assert loose["fields"]["district"]["canonical"]["tp"] == 1


def test_directory_names_resolve_by_state_and_label_forms():
    names = _names()
    ap = "Andhra Pradesh"
    assert names.district(["AP"], "ANANTHAPURAMU(D)") == (ap, "Ananthapuramu")
    assert names.district([ap], "Visakhapatanam, Dist") == (ap, "Visakhapatnam")
    assert names.district([None, ap], "Alluri Sitharama Raju District") == (
        ap, "Alluri Sitharama Raju")
    assert names.district(["Karnataka"], "Bangalore") == ("Karnataka", "Bengaluru Urban")
    assert names.district(["Kerala"], "Visakhapatnam") is None
    assert names.district([None], "Guntur") is None
    assert names.district(["Assam"], "Kamrup") == ("Assam", "Kamrup")
    assert names.district(["Assam"], "Kamrup Metropolitan") == ("Assam", "Kamrup Metro")
    # The same name in two states is two districts.
    assert names.district(["Bihar"], "Aurangabad") != names.district(["Maharashtra"], "Aurangabad")


def test_lgd_confirmed_rows_and_their_recall():
    names = _names()
    ap = "Andhra Pradesh"
    reference = {
        "531001": [(ap, "Anakapalli"), (ap, "Visakhapatnam")],
        "531002": [(ap, "Anakapalli")],
        "522001": [(None, "Guntur")],
    }
    rows = [
        _row(ap, "Visakhapatnam", "531001"),   # confirmed; prediction is the child
        _row(ap, "Anakapalli", "531001"),      # confirmed; prediction equal
        _row(ap, "Visakhapatnam", "531002"),   # the reference lists another district
        _row(ap, "Guntur", "522001"),          # confirmed, reference without a state
        _row(ap, "Guntur", "522999"),          # pincode not in the reference
        _row(ap, "Nowhere", "522001"),         # label is not a district
        _row(ap, None, "522001"),              # no labelled district
    ]
    preds = [
        {"state": ap, "district": "Anakapalli"},
        {"state": ap, "district": "Anakapalli"},
        {"state": ap, "district": "Anakapalli"},
        {"state": ap, "district": "Krishna"},
        {"state": ap, "district": "Guntur"},
        {"state": ap, "district": "Guntur"},
        {"state": ap, "district": "Guntur"},
    ]
    keep, counts = scoring.lgd_confirmed_rows(rows, names, reference)
    assert keep == [0, 1, 3]
    assert counts == {"rows_with_a_labelled_district": 6, "pincode_in_reference": 5,
                      "label_resolves_to_a_district": 4, "confirmed": 3,
                      "confirmed_pincodes": 2}
    result = scoring.score_lgd_confirmed(rows, preds, names, reference, resamples=50, seed=0)
    assert result["rows"] == 3 and result["pincodes"] == 2 and result["counts"] == counts
    assert set(result["district"]) == {"canonical", "directory", "lineage"}
    assert result["district"]["canonical"]["tp"] == 1
    assert result["district"]["canonical"]["recall"] == pytest.approx(0.333, abs=1e-3)
    assert result["district"]["lineage"]["tp"] == 2
    assert result["district"]["lineage"]["recall_ci"][0] is not None


def test_score_cli_reports_lgd_confirmed_recall_by_source_group(tmp_path):
    rows = [
        {"id": "s1", "raw": "12 Zzyx Enclave, Sector 31, Gurgaon 122001",
         "gold": {"state": "HR", "pincode": "122001", "district": "Gurgaon"},
         "meta": {"source_type": "synthetic"}},
        {"id": "s2", "raw": "4 Qwvx Villa, MG Road, Bangalore 560001",
         "gold": {"state": "Karnataka", "pincode": "560001", "district": "Mysore"},
         "meta": {"source_type": "synthetic"}},
    ]
    data = tmp_path / "rows.jsonl"
    data.write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")
    reference = tmp_path / "reference.csv"
    reference.write_text("pincode,district,state\n122001,Gurugram,Haryana\n"
                         "560001,Bengaluru Urban,Karnataka\n", encoding="utf-8")
    out = tmp_path / "result.json"

    done = _run_score(str(data), "--resamples", "50", "--json", str(out),
                      "--lgd-pincode-districts", str(reference))
    assert done.returncode == 0, done.stderr
    assert "LGD-confirmed" in done.stdout and "lineage" in done.stdout
    for marker in ("Zzyx", "Qwvx"):
        assert marker not in done.stdout and marker not in out.read_text(encoding="utf-8")
    result = json.loads(out.read_text(encoding="utf-8"))["results"]
    for group in ("all", "synthetic"):
        confirmed = result[group]["lgd_confirmed"]
        assert confirmed["rows"] == 1 and confirmed["pincodes"] == 1
        assert confirmed["counts"]["rows_with_a_labelled_district"] == 2
        assert set(result[group]["fields"]["district"]) >= {"canonical", "directory", "lineage"}

    plain = _run_score(str(data), "--resamples", "50")
    assert plain.returncode == 0 and "LGD-confirmed" not in plain.stdout

    inside = _run_score(str(data), "--lgd-pincode-districts",
                        str(REPO_ROOT / "scripts" / "directory" / "district_reference.json"))
    assert inside.returncode != 0 and "inside the repository" in inside.stderr
