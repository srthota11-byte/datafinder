"""Score the immutable Phase 2B held-out ranks without a database or encoder."""

import argparse
import csv
import hashlib
import json
import math
import random
from collections import Counter
from io import StringIO
from itertools import combinations
from pathlib import Path
from tempfile import NamedTemporaryFile
from statistics import mean

K = 10
BINARY_GRADE = 2
SEED = 42026
RESAMPLES = 5000
RANKERS = ("substring", "fts", "semantic", "hybrid")
METRICS = ("ndcg_at_10", "precision_at_10", "judged_pool_recall_at_10", "mrr_at_10")
CATALOG_SHA256 = "c0ec8e74364005617222e06d53040c487283b84e3f665e89af933de433f71536"
PACKET = ".local/phase2b-annotation"
BLIND = f"{PACKET}/review/heldout-blind.csv"
PROVENANCE = f"{PACKET}/private/heldout-rank-provenance.json"
WORKLOAD = "benchmarks/phase2b-heldout-v1.json"
FROZEN = {
    ".local/phase2b-manifest.json": "b6e3672587bf626f7857f7c7ede91230ef8f05a0506bae5c85e3e45fd169a3e9",
    ".local/phase2b-benchmark.json": "ad8c80e97f3ccfb0533954d57e70b5d5f0e232c4397cbfbbfb1fd3a572862084",
    f"{PACKET}/review/development-blind.csv": "9611650852ba4adcf0a34fd5da57ec0cb64c37a192393b80fa7b27271549300b",
    BLIND: "e997610d006bb9378d9e01d9cf101f84bb629e9680b02bb9b0becfd10a0e69da",
    f"{PACKET}/private/development-rank-provenance.json": "ab70679974a245ed5a2adc9619188766b62869c2b6233c3d6f80cac336c440bc",
    PROVENANCE: "8cc85279da8980c11bef849b60a01ca297ce653e63b59d79d0f9e9a18097925d",
    f"{PACKET}/private/packet-summary.json": "244b3541ab89ed1468c827f281b47ce371dcc8813ec48b25a74d33e4ec60d168",
    f"{PACKET}/private/ranking-freeze.json": "399e115b378ed2b275badd5f5a11e5245ac79c21a445eb615fa10edc13904abc",
    "benchmarks/phase2b-dev-v1.json": "005ec87345a35d207cffc7e98be127f3ffd8254e9fbf477a9af2efe275de31ab",
    WORKLOAD: "8555ae68ed36c3e40bb5948eac93f515bfc6966916cc4ddd62d6e73dfe66dced",
}
REQUIRED = {"query_id", "candidate_id", "grade", "constraint_compliance"}
OPTIONAL = {
    "split",
    "query",
    "review_hint",
    "constraints",
    "title",
    "description",
    "source_link",
    "criteria_evidence",
    "reviewer_notes",
}
CONTROL_PARAMS = {"q", "sort", "include_unknown"}
CONSTRAINTS = {
    "yes": "confirmed_compliance",
    "no": "confirmed_failure",
    "unknown": "unknown_evidence",
    "": "unjudged",
}


def read_csv(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        yield from roster_rows(stream)


def roster_rows(stream):
    reader = csv.DictReader(stream, strict=True)
    columns = reader.fieldnames or []
    if (
        len(set(columns)) != len(columns)
        or REQUIRED - set(columns)
        or set(columns) - REQUIRED - OPTIONAL
    ):
        raise ValueError("invalid_judgment_columns")
    for number, row in enumerate(reader, 2):
        if None in row or None in row.values():
            raise ValueError(f"invalid_csv_width_at_row_{number}")
        yield number, row


def identity(row):
    return row["query_id"].strip(), row["candidate_id"].strip()


def has_constraints(query):
    return bool(query["params"].keys() - CONTROL_PARAMS)


def verify_frozen(root):
    content = {}
    for name, expected in FROZEN.items():
        payload = (root / name).read_bytes()
        if hashlib.sha256(payload).hexdigest() != expected:
            raise ValueError(f"frozen_hash_mismatch: {name}")
        content[name] = payload
    manifest = json.loads(content[".local/phase2b-manifest.json"])
    freeze = json.loads(content[f"{PACKET}/private/ranking-freeze.json"])
    entries = manifest["entries"]
    fingerprints = json.dumps(entries, separators=(",", ":"), sort_keys=True).encode()
    if (
        hashlib.sha256(fingerprints).hexdigest() != CATALOG_SHA256
        or manifest["catalog_sha256"] != CATALOG_SHA256
        or freeze["catalog"]["sha256"] != CATALOG_SHA256
        or len(entries) != 1021
        or freeze["pool_depth"] != K
        or freeze["rankers"] != list(RANKERS)
    ):
        raise ValueError("frozen_manifest_inconsistent")
    queries = {query["id"]: query for query in json.loads(content[WORKLOAD])["queries"]}
    pool = {(item["source"], item["id"]) for item in entries}
    ranks, expected = frozen_ranks(queries, json.loads(content[PROVENANCE]), pool)
    blind = list(roster_rows(StringIO(content[BLIND].decode("utf-8-sig"), newline="")))
    if len(blind) != len(expected) or {identity(row) for _, row in blind} != expected:
        raise ValueError("frozen_blind_pool_mismatch")
    if any(
        row["grade"] or row["constraint_compliance"] or row["reviewer_notes"]
        for _, row in blind
    ):
        raise ValueError("frozen_blind_packet_is_labeled")
    return queries, ranks, expected


def frozen_ranks(queries, provenance, catalog):
    indexed = {qid: {ranker: {} for ranker in RANKERS} for qid in queries}
    expected = set()
    for row in provenance:
        qid, candidate = row["query_id"], row["candidate_id"]
        key = (qid, candidate)
        if (
            qid not in queries
            or tuple(candidate.split(":")) not in catalog
            or key in expected
        ):
            raise ValueError("invalid_frozen_candidate")
        expected.add(key)
        seen = set()
        for entry in row["rankers"]:
            ranker, rank = entry["ranker"], entry["rank"]
            if (
                ranker not in RANKERS
                or type(rank) is not int
                or not 1 <= rank <= K
                or rank in indexed[qid][ranker]
                or ranker in seen
            ):
                raise ValueError("invalid_frozen_rank")
            indexed[qid][ranker][rank] = candidate
            seen.add(ranker)
    for qid, rankers in indexed.items():
        for ranker, results in rankers.items():
            if sorted(results) != list(range(1, len(results) + 1)):
                raise ValueError("noncontiguous_frozen_rank")
            indexed[qid][ranker] = [results[position] for position in sorted(results)]
    return indexed, expected


def read_judgments(path, expected, queries):
    judgments = {}
    for number, row in read_csv(path):
        if "split" in row and row["split"].strip().casefold() != "heldout":
            raise ValueError(f"invalid_split_at_row_{number}")
        key = identity(row)
        if key not in expected:
            raise ValueError(f"unexpected_query_or_candidate_at_row_{number}")
        if key in judgments:
            raise ValueError(f"duplicate_candidate_at_row_{number}")
        grade = row["grade"].strip().casefold()
        compliance = row["constraint_compliance"].strip().casefold()
        constrained = has_constraints(queries[key[0]])
        allowed = CONSTRAINTS if constrained else {"", "not_applicable"}
        if grade not in {"", "unjudged", "0", "1", "2", "3"}:
            raise ValueError(f"invalid_grade_at_row_{number}")
        if compliance not in allowed:
            raise ValueError(f"invalid_constraint_status_at_row_{number}")
        judgments[key] = (int(grade) if grade.isdigit() else None, compliance)
    if expected - judgments.keys():
        raise ValueError(f"missing_candidate_rows: {len(expected - judgments.keys())}")
    return judgments


def dcg(grades):
    return sum((2**grade - 1) / math.log2(i + 2) for i, grade in enumerate(grades))


def query_metrics(results, grades):
    pool = [grade for grade in grades.values() if grade is not None]
    returned = [grades[candidate] for candidate in results]
    ideal = dcg(sorted(pool, reverse=True)[:K])
    relevant = sum(grade >= BINARY_GRADE for grade in pool)
    hits = [
        i
        for i, grade in enumerate(returned, 1)
        if grade is not None and grade >= BINARY_GRADE
    ]
    return dict(
        zip(
            METRICS,
            (
                dcg(grade or 0 for grade in returned) / ideal if ideal else None,
                len(hits) / K if pool else None,
                len(hits) / relevant if relevant else None,
                (1 / hits[0] if hits else 0.0) if relevant else None,
            ),
            strict=True,
        )
    )


def paired_summary(differences):
    if not differences:
        return {
            "queries": 0,
            "mean_delta": None,
            "ci95": None,
            "wins": 0,
            "ties": 0,
            "losses": 0,
        }
    rng = random.Random(SEED)
    values = list(differences.values())
    samples = (
        sorted(mean(rng.choices(values, k=len(values))) for _ in range(RESAMPLES))
        if len(values) >= 2
        else []
    )
    return {
        "queries": len(values),
        "mean_delta": mean(values),
        "ci95": [samples[int((len(samples) - 1) * p)] for p in (0.025, 0.975)]
        if samples
        else None,
        "wins": sum(value > 0 for value in values),
        "ties": sum(value == 0 for value in values),
        "losses": sum(value < 0 for value in values),
    }


def breakdown(query_ids, queries, ranks, grades_by_query, compliance_by_query):
    aggregates, per_ranker = {}, {}
    for ranker in RANKERS:
        scores, constraints = {}, Counter()
        returned = judged = known_targets = known_hits = 0
        for qid in query_ids:
            results = ranks[qid][ranker]
            grades = grades_by_query[qid]
            scores[qid] = query_metrics(results, grades)
            returned += len(results)
            judged += sum(grades[candidate] is not None for candidate in results)
            if has_constraints(queries[qid]):
                constraints.update(
                    CONSTRAINTS[compliance_by_query[qid][candidate]]
                    for candidate in results
                )
            if queries[qid]["kind"] == "known-item":
                targets = set(queries[qid].get("independent_ids", []))
                known_targets += bool(targets)
                known_hits += bool(targets.intersection(results))
        metrics = {}
        for name in METRICS:
            values = [
                scores[qid][name] for qid in query_ids if scores[qid][name] is not None
            ]
            metrics[name] = {
                "mean": mean(values) if values else None,
                "queries": len(values),
            }
        aggregates[ranker] = {
            "metrics": metrics,
            "returned": returned,
            "mean_returned_depth": returned / len(query_ids) if query_ids else None,
            "judged_returned": judged,
            "judgment_coverage_at_10": judged / returned if returned else None,
            "unjudged_at_10_rate": (returned - judged) / returned if returned else None,
            "constraints_at_10": {
                key: constraints[key] for key in CONSTRAINTS.values()
            },
            "known_item_frozen_target_hits": known_hits,
            "known_item_queries_with_target": known_targets,
        }
        per_ranker[ranker] = scores
    pairs, private = {}, {}
    for first, second in combinations(RANKERS, 2):
        key = f"{second}_minus_{first}"
        private[key] = {}
        for metric in METRICS:
            private[key][metric] = {
                qid: per_ranker[second][qid][metric] - per_ranker[first][qid][metric]
                for qid in query_ids
                if per_ranker[second][qid][metric] is not None
                and per_ranker[first][qid][metric] is not None
            }
        pairs[key] = {
            metric: paired_summary(values) for metric, values in private[key].items()
        }
    return {
        "query_count": len(query_ids),
        "rankers": aggregates,
        "paired": pairs,
    }, private


def evaluate(queries, ranks, judgments, *, synthetic=False):
    grades, compliance = {qid: {} for qid in queries}, {qid: {} for qid in queries}
    for (qid, candidate), (grade, constraint) in judgments.items():
        grades[qid][candidate] = grade
        compliance[qid][candidate] = constraint
    known = sorted(
        qid for qid, query in queries.items() if query["kind"] == "known-item"
    )
    groups = {
        "all": sorted(queries),
        "known_item": known,
        "other": sorted(queries.keys() - set(known)),
    }
    grouped, private = {}, {}
    for name, ids in groups.items():
        grouped[name], private[name] = breakdown(
            ids, queries, ranks, grades, compliance
        )
    judged = sum(grade is not None for grade, _ in judgments.values())
    return {
        "schema_version": 1,
        "split": "synthetic" if synthetic else "heldout",
        "catalog_sha256": None if synthetic else CATALOG_SHA256,
        "status": "synthetic_fixture"
        if synthetic
        else ("scored" if judged else "pending_human_judgments"),
        "pool": {
            "candidates": len(judgments),
            "judged": judged,
            "unjudged": len(judgments) - judged,
        },
        "judgment_coverage": {
            "pooled_candidate_fraction": judged / len(judgments) if judgments else None,
            "queries_with_topical_judgments": sum(
                any(grade is not None for grade in pool.values())
                for pool in grades.values()
            ),
        },
        "method": {
            "depth": K,
            "graded_gain": "2^grade - 1",
            "binary_min_grade": BINARY_GRADE,
            "precision_denominator": K,
            "recall_denominator": "judged binary-relevant pool",
            "bootstrap": {"paired": True, "seed": SEED, "resamples": RESAMPLES},
        },
        "groups": grouped,
    }, private


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--labels",
        type=Path,
        help="Separate complete row roster under .local, with blanks for skipped judgments.",
    )
    parser.add_argument("--verify-only", action="store_true")
    args = parser.parse_args()
    root = Path.cwd()
    private = (root / ".local/phase4a-evaluation").resolve()
    try:
        queries, ranks, expected = verify_frozen(root)
        if args.verify_only:
            if args.labels:
                raise ValueError("labels_not_allowed_with_verify_only")
            print(
                json.dumps(
                    {
                        "verified_files": FROZEN,
                        "catalog_sha256": CATALOG_SHA256,
                        "queries": len(queries),
                        "candidates": len(expected),
                    },
                    indent=2,
                )
            )
            return
        if args.labels:
            path = args.labels.resolve(strict=True)
            if not path.is_relative_to(root / ".local") or any(
                path.samefile(root / frozen) for frozen in FROZEN
            ):
                raise ValueError("use_a_separate_judgment_csv_under_local")
            judgments = read_judgments(path, expected, queries)
        else:
            judgments = {key: (None, "") for key in expected}
        report, pairs = evaluate(queries, ranks, judgments)
        if not private.is_relative_to(root / ".local"):
            raise ValueError("evaluation_directory_must_be_local")
        private.mkdir(mode=0o700, parents=True, exist_ok=True)
        output = private / "paired-query-deltas.json"
        with NamedTemporaryFile(
            mode="w", dir=private, encoding="utf-8", delete=False
        ) as stream:
            json.dump(pairs, stream, indent=2, sort_keys=True)
            stream.write("\n")
        Path(stream.name).replace(output)
        print(json.dumps(report, indent=2, sort_keys=True))
    except (OSError, ValueError, csv.Error) as exc:
        parser.exit(2, f"Evaluation stopped: {exc}\n")


if __name__ == "__main__":
    main()
