"""Replay the sealed workload and report timing, filter checks and human coverage."""

import argparse
import json
import platform
import random
from collections import Counter
from pathlib import Path

from sqlalchemy import text

from datafinder.benchmark import execute, metrics, reconcile
from datafinder.catalog import SearchParams
from datafinder.encoder import MiniLM
from datafinder.evaluation import (
    BLIND,
    FROZEN,
    K,
    evaluate,
    identity,
    read_csv,
    read_judgments,
    verify_frozen,
)
from datafinder.schema import engine_for

RANKERS = ("fts", "semantic", "hybrid")
REPEATS = 5
ORDER_SEED = 42026


def filter_evidence(params, evidence):
    """Classify a returned candidate using the sealed packet's declared evidence."""
    declared_license = (evidence["declared_file_license"] or {}).get("reviewed_id")
    access = evidence["source_reported_file_access"]
    formats = {value.strip().lower() for value in evidence["file_formats"]}
    size = evidence["dataset_bytes"]
    checks = {
        "source": (params.source, evidence["source"] in params.source, False),
        "license": (
            params.license,
            declared_license in params.license,
            declared_license is None,
        ),
        "access": (params.access, access in params.access, access == "unknown"),
        "format": (
            params.format,
            bool(formats.intersection(params.format)),
            not formats,
        ),
        "size": (
            params.max_bytes is not None,
            size is not None
            and params.max_bytes is not None
            and size <= params.max_bytes,
            size is None,
        ),
    }
    required = [
        (key, match, unknown)
        for key, (active, match, unknown) in checks.items()
        if active
    ]
    if not required:
        return "unconstrained"
    if any(
        not match and not (unknown and key in params.include_unknown)
        for key, match, unknown in required
    ):
        return "filter_violation"
    return (
        "unknown_allowed" if any(unknown for _, _, unknown in required) else "confirmed"
    )


def run(engine, frozen_root, model_path, labels):
    queries, frozen_ranks, roster = verify_frozen(frozen_root)
    evidence = {
        identity(row): json.loads(row["criteria_evidence"])
        for _, row in read_csv(frozen_root / BLIND)
    }
    with engine.connect() as connection:
        connection.execute(text("SET TRANSACTION READ ONLY"))
        snapshot = reconcile(connection, frozen_root / ".local/phase2b-manifest.json")
        database = connection.scalar(text("SHOW server_version"))
    encoder = MiniLM(model_path)
    workload = [
        (qid, ranker, SearchParams(**entry["params"], page_size=K, ranker=ranker))
        for qid, entry in queries.items()
        for ranker in RANKERS
    ]
    for _, _, params in workload:
        if "error" in execute(engine, params, encoder):
            raise RuntimeError("warmup_failed")
    rng = random.Random(ORDER_SEED)
    samples = {ranker: [] for ranker in RANKERS}
    discrepancies = Counter()
    checks = {ranker: Counter() for ranker in RANKERS}
    for repeat in range(REPEATS):
        order = workload.copy()
        rng.shuffle(order)
        for qid, ranker, params in order:
            result = execute(engine, params, encoder)
            samples[ranker].append(result)
            if "error" in result:
                discrepancies[ranker] += 1
                continue
            candidates = [
                f"{item['source']}:{item['id']}" for item in result["candidates"]
            ]
            if candidates != frozen_ranks[qid][ranker]:
                discrepancies[ranker] += 1
            if repeat == 0:
                for candidate in candidates:
                    row = evidence.get((qid, candidate))
                    status = (
                        filter_evidence(params, row)
                        if row is not None
                        else "outside_blind_pool"
                    )
                    checks[ranker][status] += 1
    judgments = (
        read_judgments(labels, roster, queries)
        if labels
        else {key: (None, "") for key in roster}
    )
    evaluation, _ = evaluate(queries, frozen_ranks, judgments)
    report = {
        "snapshot": snapshot,
        "scope": "Warm serial local search service. Includes pool checkout, read-only transaction, query encoding when used, PostgreSQL and result construction. Excludes HTTP, UI and model startup.",
        "queries": len(queries),
        "repeats": REPEATS,
        "warmup_passes": 1,
        "order_seed": ORDER_SEED,
        "environment": {
            "machine": platform.platform(),
            "postgresql": database,
            "model_revision": encoder.revision,
        },
        "judging_status": evaluation["status"],
        "pool": evaluation["pool"],
        "rankers": {},
    }
    for ranker, calls in samples.items():
        wall = sum(call["latency_ms"] for call in calls) / 1000
        measurement = metrics(calls, wall)
        report["rankers"][ranker] = {
            "requests": measurement["requests"],
            "errors": measurement["errors"],
            "p50_ms": measurement["p50_ms"],
            "p95_ms": measurement["p95_ms"],
            "different_top10_calls": discrepancies[ranker],
            "mechanical_constraints_at_10": dict(checks[ranker]),
            "human_frozen_evaluation": evaluation["groups"]["all"]["rankers"][ranker],
        }
    return report, any(discrepancies.values()) or any(
        checks[r]["filter_violation"] for r in RANKERS
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--frozen-root", type=Path, required=True)
    parser.add_argument("--model-directory", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--labels", type=Path)
    args = parser.parse_args()
    local = Path(".local").resolve()
    originals = [(args.frozen_root / name).resolve() for name in FROZEN]
    if (
        not args.output.resolve().is_relative_to(local)
        or args.output.resolve() in originals
    ):
        parser.error("output must be a separate file under .local/")
    if args.labels and (
        not args.labels.resolve().is_relative_to(local)
        or args.labels.resolve() in originals
        or any(args.labels.samefile(original) for original in originals)
    ):
        parser.error("labels must be a separate working file under .local/")
    if args.output.exists() or (
        args.labels and args.output.resolve() == args.labels.resolve()
    ):
        parser.error("output must be a new file")
    engine = engine_for()
    try:
        report, failed = run(
            engine, args.frozen_root, args.model_directory, args.labels
        )
    finally:
        engine.dispose()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("x", encoding="utf-8") as output:
        json.dump(report, output, indent=2)
        output.write("\n")
    args.output.chmod(0o600)
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
