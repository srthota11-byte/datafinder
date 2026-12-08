import math

import pytest

from datafinder.evaluation import (
    METRICS,
    RANKERS,
    evaluate,
    frozen_ranks,
    query_metrics,
    read_judgments,
)


QUERY = {
    "q1": {"kind": "constraints", "params": {"q": "fixture", "license": ["CC0-1.0"]}}
}
CANDIDATES = {"zenodo:1", "zenodo:2", "zenodo:3", "zenodo:4"}
HEADER = "split,query_id,candidate_id,grade,constraint_compliance,reviewer_notes\n"


def test_hand_scored_metrics_and_zero_gain_policy():
    grades = {"a": 3, "b": 2, "c": 1, "u": None}
    result = query_metrics(["u", "b", "c"], grades)
    ideal = 7 + 3 / math.log2(3) + 1 / 2
    assert result == pytest.approx(
        dict(
            zip(METRICS, ((3 / math.log2(3) + 0.5) / ideal, 0.1, 0.5, 0.5), strict=True)
        )
    )
    zero = query_metrics(["a"], {"a": 0, "b": None})
    assert list(zero.values()) == [None, 0.0, None, None]
    assert all(value is None for value in query_metrics([], {"a": None}).values())
    assert query_metrics(["a"], {"a": 1})["ndcg_at_10"] == 1.0
    assert query_metrics([], {"a": 3})["mrr_at_10"] == 0.0


def test_spreadsheet_reordering_and_aggregate_privacy(tmp_path):
    path = tmp_path / "labels.csv"
    path.write_text(
        HEADER
        + "heldout,q1,zenodo:4,unjudged,,\nheldout,q1,zenodo:2,2,no,private notes\n"
        "heldout,q1,zenodo:3,1,unknown,\nheldout,q1,zenodo:1,3,yes,\n"
    )
    labels = read_judgments(
        path, {("q1", candidate) for candidate in CANDIDATES}, QUERY
    )
    ranks = {"q1": {ranker: ["zenodo:1", "zenodo:2"] for ranker in RANKERS}}
    ranks["q1"]["fts"] = ["zenodo:4", "zenodo:3"]
    result, private = evaluate(QUERY, ranks, labels, synthetic=True)
    assert result["status"] == "synthetic_fixture"
    assert result["pool"] == {"candidates": 4, "judged": 3, "unjudged": 1}
    scored = result["groups"]["all"]["rankers"]["fts"]
    assert result["judgment_coverage"] == {
        "pooled_candidate_fraction": 0.75,
        "queries_with_topical_judgments": 1,
    }
    assert scored["judgment_coverage_at_10"] == 0.5
    assert scored["unjudged_at_10_rate"] == 0.5
    assert scored["mean_returned_depth"] == 2
    assert scored["constraints_at_10"]["unknown_evidence"] == 1
    assert scored["constraints_at_10"]["unjudged"] == 1
    pair = "fts_minus_substring"
    assert private["all"][pair]["precision_at_10"] == {"q1": -0.2}
    assert result["groups"]["all"]["paired"][pair]["precision_at_10"]["ci95"] is None
    assert (
        "q1" not in str(result)
        and "zenodo:" not in str(result)
        and "private notes" not in str(result)
    )


@pytest.mark.parametrize(
    ("rows", "problem"),
    [
        ("", "missing_candidate_rows"),
        (
            "heldout,q1,zenodo:1,2,yes,\nheldout,q1,zenodo:1,2,yes,\n",
            "duplicate_candidate",
        ),
        ("development,q1,zenodo:1,2,yes,\n", "invalid_split"),
        ("heldout,q9,zenodo:1,2,yes,\n", "unexpected_query_or_candidate"),
        ("heldout,q1,zenodo:8,2,yes,\n", "unexpected_query_or_candidate"),
        ("heldout,q1,zenodo:1,4,yes,\n", "invalid_grade"),
        ("heldout,q1,zenodo:1,2,not_applicable,\n", "invalid_constraint_status"),
        ("heldout,q1,zenodo:1,2,yes,extra,wrong\n", "invalid_csv_width"),
    ],
)
def test_bad_labels(rows, problem, tmp_path):
    path = tmp_path / "labels.csv"
    path.write_text(HEADER + rows)
    with pytest.raises(ValueError, match=problem):
        read_judgments(path, {("q1", "zenodo:1")}, QUERY)


def test_saved_ranks_reject_duplicates_and_gaps():
    catalog = {("zenodo", "1"), ("zenodo", "2")}
    row = {
        "query_id": "q1",
        "candidate_id": "zenodo:1",
        "rankers": [{"ranker": "fts", "rank": 2}],
    }
    with pytest.raises(ValueError, match="noncontiguous"):
        frozen_ranks(QUERY, [row], catalog)
    row["rankers"][0]["rank"] = 1
    duplicate = {**row, "candidate_id": "zenodo:2"}
    with pytest.raises(ValueError, match="invalid_frozen_rank"):
        frozen_ranks(QUERY, [row, duplicate], catalog)


def test_bootstrap_is_paired_and_repeatable():
    from datafinder.evaluation import paired_summary

    data = {"fixture-a": -0.5, "fixture-b": 0, "fixture-c": 0.25}
    result = paired_summary(data)
    assert result == paired_summary(data)
    assert result["mean_delta"] == pytest.approx(-1 / 12)
    assert result["queries"] == 3
    assert result["ci95"] == [-0.5, 0.25]
    assert (result["wins"], result["ties"], result["losses"]) == (1, 1, 1)


def test_frozen_artifact_tampering_stops_before_parsing(tmp_path, monkeypatch):
    from datafinder import evaluation

    relative = "frozen.json"
    (tmp_path / relative).write_text("{}")
    monkeypatch.setattr(evaluation, "FROZEN", {relative: "0" * 64})
    with pytest.raises(ValueError, match="frozen_hash_mismatch"):
        evaluation.verify_frozen(tmp_path)
