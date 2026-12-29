import csv

from bharataddress import parse_batch, parse_csv


def test_parse_batch_returns_list_in_order():
    out = parse_batch([
        "Sector 31, Gurgaon 122001",
        "Anna Salai, Chennai 600002",
    ])
    assert len(out) == 2
    assert out[0].pincode == "122001"
    assert out[1].pincode == "600002"


def test_parse_batch_handles_empty_and_non_string():
    out = parse_batch(["", None, "Sector 31, Gurgaon 122001"])  # type: ignore[list-item]
    assert len(out) == 3
    assert out[2].pincode == "122001"


def test_parse_csv_writes_parsed_columns(tmp_path):
    src = tmp_path / "in.csv"
    with src.open("w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["id", "address"])
        w.writerow(["1", "Sector 31, Gurgaon 122001"])
        w.writerow(["2", "Anna Salai, Chennai 600002"])

    out_path = parse_csv(src, column="address")
    assert out_path.exists()
    with out_path.open("r", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    assert len(rows) == 2
    assert rows[0]["parsed_pincode"] == "122001"
    assert rows[0]["parsed_state"] == "Haryana"
    assert rows[1]["parsed_pincode"] == "600002"


def test_parse_csv_missing_column_raises(tmp_path):
    src = tmp_path / "in.csv"
    src.write_text("id,foo\n1,bar\n", encoding="utf-8")
    try:
        parse_csv(src, column="address")
    except ValueError:
        return
    raise AssertionError("expected ValueError")


# --- issues and the stated state / city in batch output ----------------------
#
# Addresses written for this file. The second names Karnataka with a Mumbai
# pincode; the third carries a second pincode and a number that is in no
# directory.

LEGACY_COLUMNS = [
    "parsed_building_number", "parsed_building_name", "parsed_landmark", "parsed_sub_locality",
    "parsed_locality", "parsed_city", "parsed_district", "parsed_state", "parsed_pincode",
    "parsed_digipin", "parsed_confidence",
]
NEW_COLUMNS = ["parsed_issues", "parsed_stated_state", "parsed_stated_city", "parsed_former_districts",
               "parsed_pincode_city", "parsed_unverified_pincode", "parsed_stated_district",
               "parsed_street", "parsed_unplaced"]
BATCH_ROWS = [
    ("1", "Sector 31, Gurgaon 122001"),
    ("2", "12 MG Road, Bangalore, Karnataka 400001"),
    ("3", "Nariman Point, Mumbai 400021, deliver to Camp, Pune 411001, PIN 999999"),
    ("4", ""),
]


def _write_rows(path):
    with path.open("w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["id", "address"])
        w.writerows(BATCH_ROWS)


def test_parse_csv_keeps_existing_columns_in_order_and_appends_the_new_ones(tmp_path):
    src = tmp_path / "in.csv"
    _write_rows(src)
    with parse_csv(src).open("r", encoding="utf-8", newline="") as fh:
        header = next(csv.reader(fh))
    assert header == ["id", "address"] + LEGACY_COLUMNS + NEW_COLUMNS


def test_parse_csv_carries_issue_codes_and_what_the_text_states(tmp_path):
    src = tmp_path / "in.csv"
    _write_rows(src)
    with parse_csv(src).open("r", encoding="utf-8", newline="") as fh:
        rows = list(csv.DictReader(fh))
    clean, contradiction, several, empty = rows
    assert (clean["parsed_issues"], clean["parsed_stated_state"], clean["parsed_stated_city"]) == (
        "", "", "Gurgaon")
    assert contradiction["parsed_state"] == "Maharashtra"
    assert contradiction["parsed_issues"] == "pincode_state_mismatch;pincode_city_mismatch"
    assert contradiction["parsed_stated_state"] == "Karnataka"
    assert contradiction["parsed_stated_city"] == "Bangalore"
    assert several["parsed_issues"] == "multiple_pincodes;pincode_not_in_directory"
    assert (empty["parsed_issues"], empty["parsed_stated_state"], empty["parsed_stated_city"]) == ("", "", "")


def test_parse_csv_issue_column_matches_parse(tmp_path):
    from bharataddress import parse

    src = tmp_path / "in.csv"
    _write_rows(src)
    with parse_csv(src).open("r", encoding="utf-8", newline="") as fh:
        rows = list(csv.DictReader(fh))
    for row, (_, address) in zip(rows, BATCH_ROWS):
        assert row["parsed_issues"] == ";".join(i["code"] for i in parse(address).issues)


class _Frame:
    """The few DataFrame operations parse_dataframe uses. pandas is not a
    dependency of the library or of the test suite, so a stand-in is used."""

    def __init__(self, data):
        self._data = {name: list(values) for name, values in data.items()}

    @property
    def columns(self):
        return list(self._data)

    def copy(self):
        return _Frame(self._data)

    def __getitem__(self, name):
        class _Series(list):
            def tolist(self):
                return list(self)

        return _Series(self._data[name])

    def __setitem__(self, name, values):
        self._data[name] = list(values)


def test_parse_dataframe_appends_the_same_columns(monkeypatch):
    import sys
    import types

    from bharataddress import parse_dataframe

    monkeypatch.setitem(sys.modules, "pandas", types.ModuleType("pandas"))
    frame = _Frame({"id": [i for i, _ in BATCH_ROWS], "address": [a for _, a in BATCH_ROWS]})
    out = parse_dataframe(frame)
    assert frame.columns == ["id", "address"]  # the input is not changed
    assert out.columns == ["id", "address"] + LEGACY_COLUMNS + NEW_COLUMNS
    assert out["parsed_issues"].tolist() == [
        "", "pincode_state_mismatch;pincode_city_mismatch", "multiple_pincodes;pincode_not_in_directory", ""]
    assert out["parsed_stated_state"].tolist() == [None, "Karnataka", None, None]
    assert out["parsed_stated_city"].tolist()[:2] == ["Gurgaon", "Bangalore"]
    assert out["parsed_state"].tolist()[1] == "Maharashtra"
