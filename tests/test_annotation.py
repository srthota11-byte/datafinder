import csv
from pathlib import Path

import pytest

from datafinder.annotation import (
    BLIND_FIELDS,
    spreadsheet_text,
    validate_packet,
    verify_splits,
)


def test_csv_roundtrip_and_empty_labels(tmp_path: Path):
    path = tmp_path / "review.csv"
    row = dict.fromkeys(BLIND_FIELDS, "")
    row.update(
        query_id="probe",
        candidate_id="zenodo:1",
        title=spreadsheet_text(" =1+1"),
        description='plain text with "quotes", a comma\nand a new line',
    )
    assert row["title"] == "' =1+1"
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=BLIND_FIELDS)
        writer.writeheader()
        writer.writerow(row)
    validate_packet(path, [row])
    with path.open("a", newline="", encoding="utf-8") as stream:
        csv.DictWriter(stream, fieldnames=BLIND_FIELDS).writerow(row)
    with pytest.raises(ValueError, match="duplicate"):
        validate_packet(path, [row, row])


def test_query_split_rejects_shared_intent():
    dev = {
        "queries": [
            {"id": "A", "group": "same intent", "params": {"q": "specific words"}}
        ]
    }
    alternate = {
        "queries": [{"id": "B", "group": "same intent", "params": {"q": "paraphrase"}}]
    }
    with pytest.raises(ValueError, match="split_overlap"):
        verify_splits(dev, alternate)
    alternate["queries"][0]["group"] = "different intent"
    verify_splits(dev, alternate)
