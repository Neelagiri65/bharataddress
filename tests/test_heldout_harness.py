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
