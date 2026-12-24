"""Tests for gate 12: agreement with an LGD pincode-to-district reference.

The reference files below are SYNTHETIC, written from the synthetic fixture
of tests/test_directory_build.py. No row of any real Local Government
Directory file or snapshot is in this repository, and none may be added.
"""
from __future__ import annotations

import csv
import gzip
import json
import subprocess
import sys

import pytest

from test_directory_build import (A, B, G, SCRIPTS, fixture_rows, gate, load, run_build,
                                  write_csv)


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("lgd")
    src, out, report = run_build(tmp, fixture_rows())
    return {"src": src, "out": out, "tmp": tmp, "pincodes": load(out, "pincodes.json")}


def reference_rows(pincodes, wrong=(), absent=(), extra=()):
    """(pincode, district, state) rows that agree with the table except where told."""
    rows = []
    for pin, rec in sorted(pincodes.items()):
        if pin in absent:
            continue
        district = "Nowhere District" if pin in wrong else rec["district"]
        rows.append((pin, district, rec["state"]))
    return rows + list(extra)


def write_reference(path, rows, header=("pincode", "district", "state")):
    opener = gzip.open if str(path).endswith(".gz") else open
    with opener(path, "wt", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(header)
        w.writerows(r[:len(header)] for r in rows)
    return path


def run12(built, rows, name="ref.csv", **kw):
    path = write_reference(built["tmp"] / name, rows, **kw)
    return gate(G.run_gates(built["out"], built["src"], lgd_pincode_districts=path),
                "lgd-agreement")


# ---------------------------------------------------------------- the floor

def test_the_floor_is_fixed_in_code():
    # Set on 2026-12-24. This test exists so that lowering the floor to make
    # a build pass also means editing a test that says not to.
    assert G.MIN_LGD_DISTRICT_AGREEMENT == 0.93


def test_gate_12_is_last_and_skipped_without_a_reference(built):
    results = G.run_gates(built["out"], built["src"])
    assert [r["id"] for r in results] == list(range(1, 13))
    g = results[-1]
    assert g["name"] == "lgd-agreement"
    assert g["status"] == "SKIPPED" and g["passed"] is False
    assert "--lgd-pincode-districts" in g["detail"]
    # The eleven others still pass and say so.
    assert all(r["passed"] and r["status"] == "PASS" for r in results[:-1])
    assert not G.release_ready(results)


def test_gate_12_passes_when_the_table_agrees(built):
    g = run12(built, reference_rows(built["pincodes"]))
    assert g["status"] == "PASS" and g["passed"], g
    n = len(built["pincodes"])
    assert f"{n:,} of {n:,}" in g["detail"]


def test_gate_12_fails_below_the_floor_and_passes_at_it(built):
    pins = sorted(built["pincodes"])
    n = len(pins)
    most = int(n * (1 - G.MIN_LGD_DISTRICT_AGREEMENT))  # most disagreements still allowed
    assert (n - most) / n >= G.MIN_LGD_DISTRICT_AGREEMENT > (n - most - 1) / n
    ok = run12(built, reference_rows(built["pincodes"], wrong=pins[:most]), "ok.csv")
    assert ok["passed"], ok
    bad = run12(built, reference_rows(built["pincodes"], wrong=pins[:most + 1]), "bad.csv")
    assert bad["status"] == "FAIL" and not bad["passed"], bad


def test_absent_pincodes_leave_the_denominator_and_are_counted(built):
    pins = sorted(built["pincodes"])
    absent, wrong = pins[:5], pins[5:7]
    g = run12(built, reference_rows(built["pincodes"], wrong=wrong, absent=absent))
    covered = len(pins) - 5
    assert f"{covered - 2:,} of {covered:,}" in g["detail"]
    assert "5 table pincodes absent from the reference" in g["detail"]
    assert g["counts"] == {"covered": covered, "agree": covered - 2, "absent": 5,
                           "no_reference_name_resolved": 2, "unresolved_names": 1,
                           "reference_only_pincodes": 0}


def test_any_listed_district_counts_and_names_go_through_the_alias_tables(built):
    p = built["pincodes"]
    assert p["431902"]["district"] == "Chhatrapati Sambhajinagar"
    assert p["211902"]["district"] == "Prayagraj"
    rows = reference_rows(p, absent=("431902", "211902", "560902"))
    rows += [("431902", "AURANGABAD", "Maharashtra"),       # old name, through the overlay
             ("211902", "Allahabad", "UTTAR PRADESH"),
             ("560902", "Bengaluru Rural", "Karnataka"),    # two districts listed:
             ("560902", "Bangalore", "Karnataka")]          # the table's is the second
    g = run12(built, rows)
    assert g["passed"] and g["counts"]["agree"] == g["counts"]["covered"] == len(p), g


def test_a_district_of_another_state_does_not_count(built):
    p = built["pincodes"]
    assert p["824902"]["state"] == "Bihar" and p["824902"]["district"] == "Aurangabad"
    rows = reference_rows(p, absent=("824902",)) + [("824902", "Aurangabad", "Maharashtra")]
    g = run12(built, rows)
    assert g["counts"]["agree"] == g["counts"]["covered"] - 1


def test_state_column_is_optional_and_headers_are_matched_loosely(built):
    rows = reference_rows(built["pincodes"])
    g = run12(built, rows, "nostate.csv", header=("Pincode", "District Name"))
    assert g["passed"], g
    g = run12(built, rows, "lgdstyle.csv.gz", header=("pincode", "district_name", "state_name"))
    assert g["passed"], g


def test_json_reference_in_both_shapes(built):
    p = built["pincodes"]
    as_list = [{"pincode": pin, "district": r["district"], "state": r["state"]}
               for pin, r in p.items()]
    as_map = {pin: [r["district"], {"district": "Nowhere District", "state": r["state"]}]
              for pin, r in p.items()}
    for name, payload in (("list.json", as_list), ("map.json", as_map)):
        path = built["tmp"] / name
        path.write_text(json.dumps(payload), encoding="utf-8")
        g = gate(G.run_gates(built["out"], built["src"], lgd_pincode_districts=path),
                 "lgd-agreement")
        assert g["passed"], g


def test_a_reference_that_covers_too_little_cannot_pass(built):
    pins = sorted(built["pincodes"])
    few = reference_rows(built["pincodes"], absent=pins[3:])
    g = run12(built, few)
    assert g["status"] == "FAIL" and "covers" in g["detail"], g
    empty = run12(built, [], "empty.csv")
    assert empty["status"] == "FAIL"


def test_a_file_without_the_columns_fails_the_gate(built):
    g = run12(built, [("110901", "x")], "bad.csv", header=("code", "name"))
    assert g["status"] == "FAIL" and "could not run" in g["detail"]


def test_reference_rows_that_cannot_be_used_are_counted(built):
    rows = reference_rows(built["pincodes"],
                          extra=[("12345", "Short", "Delhi"), ("999999", "Elsewhere", "Delhi"),
                                 ("110901", "NA", "Delhi")])
    g = run12(built, rows)
    assert g["passed"]
    assert g["counts"]["reference_only_pincodes"] == 1


# ---------------------------------------------------------------- command line

def _gates(*args):
    return subprocess.run([sys.executable, str(SCRIPTS / "gates.py"), *map(str, args)],
                          capture_output=True, text=True)


def test_command_line_without_a_reference_is_not_release_ready(built):
    r = _gates("--out-dir", built["out"], "--input", built["src"], "--baseline", "none")
    assert r.returncode == 2, r.stdout + r.stderr
    assert "SKIP  gate 12 lgd-agreement" in r.stdout
    assert "11 of 12 gates passed, 0 failed, 1 skipped" in r.stdout
    assert "NOT RELEASE-READY" in r.stdout
    assert "PASS  gate 12" not in r.stdout


def test_command_line_with_a_reference(built):
    ref = write_reference(built["tmp"] / "cli.csv", reference_rows(built["pincodes"]))
    r = _gates("--out-dir", built["out"], "--input", built["src"], "--baseline", "none",
               "--lgd-pincode-districts", ref)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "PASS  gate 12 lgd-agreement" in r.stdout
    assert "12 of 12 gates passed" in r.stdout and "NOT RELEASE-READY" not in r.stdout

    pins = sorted(built["pincodes"])
    bad = write_reference(built["tmp"] / "cli_bad.csv",
                          reference_rows(built["pincodes"], wrong=pins[:10]))
    r = _gates("--out-dir", built["out"], "--input", built["src"], "--baseline", "none",
               "--lgd-pincode-districts", bad)
    assert r.returncode == 1 and "FAIL  gate 12" in r.stdout
    assert "NOT RELEASE-READY" in r.stdout


def test_command_line_refuses_a_reference_inside_the_repository(built):
    inside = SCRIPTS / "district_reference.json"
    r = _gates("--out-dir", built["out"], "--input", built["src"], "--baseline", "none",
               "--lgd-pincode-districts", inside)
    assert r.returncode not in (0, 1, 2) or "inside the repository" in r.stderr
    assert "inside the repository" in r.stderr


def test_a_failed_gate_outranks_a_skipped_one(built, tmp_path):
    src, out, _ = run_build(tmp_path, fixture_rows())
    (out / "localities.json").write_text("{}", encoding="utf-8")
    r = _gates("--out-dir", out, "--input", src, "--baseline", "none")
    assert r.returncode == 1 and "FAIL" in r.stdout and "NOT RELEASE-READY" in r.stdout
