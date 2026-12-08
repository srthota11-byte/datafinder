"""Freeze a ranking configuration and generate blind, validated review packets."""

import argparse
import csv
import hashlib
import json
import random
from collections import Counter
from pathlib import Path

from sqlalchemy import text

from .benchmark import EXPERIMENTAL_RANKERS, RANKERS, reconcile
from .catalog import SearchParams, public_summary, search
from .encoder import DEFAULT_PATH, ENCODER_KEY, MODEL_REVISION, MiniLM
from .freeze import catalog_rows, local_json
from .schema import engine_for
from .vector_query import CANDIDATE_DEPTH, RRF_K

DEV = Path("benchmarks/phase2b-dev-v1.json")
HELDOUT = Path("benchmarks/phase2b-heldout-v1.json")
SEED = 28062026
POOL_DEPTH = 10
BLIND_FIELDS = (
    "query_id",
    "query",
    "review_hint",
    "constraints",
    "candidate_id",
    "title",
    "description",
    "source_link",
    "criteria_evidence",
    "grade",
    "constraint_compliance",
    "reviewer_notes",
)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def verify_splits(dev, heldout):
    for workload in (dev, heldout):
        ids = [query["id"] for query in workload["queries"]]
        if len(set(ids)) != len(ids):
            raise ValueError("duplicate_query_id")
    selectors = (
        lambda query: query["id"],
        lambda query: query["group"],
        lambda query: " ".join(query["params"].get("q", "").casefold().split()),
    )
    for selector in selectors:
        if (
            {selector(query) for query in dev["queries"]}
            & {selector(query) for query in heldout["queries"]}
        ) - {""}:
            raise ValueError("split_overlap")


def configuration(connection, manifest_path, benchmark_path):
    dev = json.loads(DEV.read_text())
    heldout = json.loads(HELDOUT.read_text())
    verify_splits(dev, heldout)
    catalog = reconcile(connection, manifest_path)
    baseline = json.loads(benchmark_path.read_text())
    if (
        baseline["catalog"]["sha256"] != catalog["sha256"]
        or baseline["configuration"]["workload_file_sha256"] != sha(DEV)
        or set(baseline["baselines"]) != set(RANKERS + EXPERIMENTAL_RANKERS)
        or baseline["configuration"]["encoder_key"] != ENCODER_KEY
        or baseline["configuration"]["model_revision"] != MODEL_REVISION
        or baseline["configuration"]["rrf_k"] != RRF_K
        or baseline["configuration"]["candidate_depth"] != CANDIDATE_DEPTH
    ):
        raise ValueError("development_benchmark_not_frozen")
    return {
        "catalog": catalog,
        "dev_queries_sha256": sha(DEV),
        "heldout_queries_sha256": sha(HELDOUT),
        "development_benchmark_sha256": sha(benchmark_path),
        "rankers": list(RANKERS + EXPERIMENTAL_RANKERS),
        "encoder_key": ENCODER_KEY,
        "model_revision": MODEL_REVISION,
        "rrf_k": RRF_K,
        "candidate_depth": CANDIDATE_DEPTH,
        "pool_depth": POOL_DEPTH,
        "seed": SEED,
        "default_sort": "relevance",
    }


def spreadsheet_text(value):
    # Keep provider and query text inert even when CSV is opened in spreadsheet software.
    return (
        "'" + value
        if value.lstrip().startswith(("=", "+", "-", "@"))
        or value.startswith(("\t", "\r", "\n"))
        else value
    )


def validate_packet(path, expected_rows):
    with path.open(encoding="utf-8", newline="") as stream:
        reader = csv.DictReader(stream)
        if tuple(reader.fieldnames or ()) != BLIND_FIELDS:
            raise ValueError("unexpected_blind_columns")
        actual = list(reader)
    if actual != expected_rows or len(
        {(r["query_id"], r["candidate_id"]) for r in actual}
    ) != len(actual):
        raise ValueError("blind_packet_roundtrip_or_duplicate_failure")
    if any(
        row[key]
        for row in actual
        for key in ("grade", "constraint_compliance", "reviewer_notes")
    ):
        raise ValueError("annotation_labels_must_start_blank")


def independent_candidates(connection, query, catalog):
    manual = query.get("independent_ids", [])
    title_terms = query.get("independent_title_terms", [])
    if not manual and not title_terms:
        return {}
    constraints = {
        key: value for key, value in query["params"].items() if key not in {"q", "sort"}
    }
    allowed = catalog.keys()
    if constraints:
        allowed = set()
        params = SearchParams(page_size=50, sort="title", **constraints)
        for page in range(1, 1001):
            results = search(connection, params.model_copy(update={"page": page}))
            allowed.update(
                f"{item.source}:{item.source_record_id}" for item in results.items
            )
            if page * 50 >= results.total:
                break
    found = {
        candidate: "independent_known_source_id"
        for candidate in manual
        if candidate in allowed
    }
    added = 0
    for key in sorted(allowed):
        if added >= 2:
            break
        candidate = catalog[key]
        if key not in found and any(
            term.casefold() in candidate.title.casefold() for term in title_terms
        ):
            found[key] = "independent_exact_title_scan"
            added += 1
    return found


def produce(connection, workload, split, catalog, encoder, output):
    rng = random.Random(SEED + (1 if split == "heldout" else 0))
    blind, provenance = [], []
    summaries = []
    for entry in workload["queries"]:
        candidates = {}
        for ranker in RANKERS + EXPERIMENTAL_RANKERS:
            query_params = dict(entry["params"])
            query_params["sort"] = "relevance"
            result = search(
                connection,
                SearchParams(ranker=ranker, page_size=POOL_DEPTH, **query_params),
                encoder=encoder,
            )
            for position, row in enumerate(result.items, 1):
                key = f"{row.source}:{row.source_record_id}"
                item = candidates.setdefault(
                    key, {"rankers": [], "unknown_filters": set()}
                )
                item["rankers"].append({"ranker": ranker, "rank": position})
                item["unknown_filters"].update(row.unknown_filters)
        for candidate, method in independent_candidates(
            connection, entry, catalog
        ).items():
            candidates.setdefault(candidate, {"rankers": [], "unknown_filters": set()})[
                "independent"
            ] = method
        order = sorted(candidates)
        rng.shuffle(order)
        summaries.append(
            {
                "query_id": entry["id"],
                "kind": entry["kind"],
                "candidate_count": len(order),
            }
        )
        for candidate in order:
            row = catalog[candidate]
            origin = candidates[candidate]
            provenance.append(
                {
                    "query_id": entry["id"],
                    "candidate_id": candidate,
                    "rankers": origin["rankers"],
                    "independent": origin.get("independent"),
                    "unknown_filters": sorted(origin["unknown_filters"]),
                }
            )
            description = row.description or ""
            criteria = {
                "source": row.source,
                "source_reported_file_access": row.access,
                "declared_file_license": row.file_license_evidence.model_dump()
                if row.file_license_evidence
                else None,
                "file_formats": row.formats,
                "dataset_bytes": row.size_bytes,
            }
            blind.append(
                {
                    "query_id": entry["id"],
                    "query": spreadsheet_text(
                        entry.get(
                            "prompt",
                            entry["params"].get("q") or "Browse eligible datasets",
                        )
                    ),
                    "review_hint": entry["review_hint"],
                    "candidate_id": candidate,
                    "constraints": json.dumps(
                        {
                            key: value
                            for key, value in entry["params"].items()
                            if key not in {"q", "sort"}
                        },
                        sort_keys=True,
                    ),
                    "title": spreadsheet_text(row.title),
                    "description": spreadsheet_text(
                        description[:1600]
                        + (" [Excerpt]" if len(description) > 1600 else "")
                    ),
                    "source_link": row.canonical_url or "",
                    "criteria_evidence": json.dumps(criteria, sort_keys=True),
                    "grade": "",
                    "constraint_compliance": "",
                    "reviewer_notes": "",
                }
            )
    path = output / "review" / f"{split}-blind.csv"
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=BLIND_FIELDS)
        writer.writeheader()
        writer.writerows(blind)
    path.chmod(0o600)
    validate_packet(path, blind)
    local_json(output / "private" / f"{split}-rank-provenance.json", provenance)
    return {
        "queries": len(workload["queries"]),
        "candidates": len(blind),
        "zero_candidate_queries": sum(
            summary["candidate_count"] == 0 for summary in summaries
        ),
        "independent_candidates": sum(
            item["independent"] is not None for item in provenance
        ),
        "independent_only_candidates": sum(
            item["independent"] is not None and not item["rankers"]
            for item in provenance
        ),
        "estimated_review_minutes": [
            round(len(blind) + 10),
            round(1.5 * len(blind) + 10),
        ],
        "by_kind": dict(Counter(query["kind"] for query in workload["queries"])),
        "per_query": summaries,
        "roundtrip_verified": True,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("freeze", "generate"))
    parser.add_argument(
        "--manifest", type=Path, default=Path(".local/phase2b-manifest.json")
    )
    parser.add_argument(
        "--benchmark", type=Path, default=Path(".local/phase2b-benchmark.json")
    )
    parser.add_argument(
        "--output", type=Path, default=Path(".local/phase2b-annotation")
    )
    parser.add_argument("--model-directory", type=Path, default=DEFAULT_PATH)
    args = parser.parse_args()
    if Path(".local").resolve() not in args.output.resolve().parents:
        parser.error("output must be inside .local/")
    frozen_path = args.output / "private" / "ranking-freeze.json"
    engine = engine_for()
    try:
        with engine.connect() as connection:
            connection.execute(
                text("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
            )
            config = configuration(connection, args.manifest, args.benchmark)
            if args.action == "freeze":
                if (
                    frozen_path.exists()
                    and json.loads(frozen_path.read_text()) != config
                ):
                    raise ValueError("existing_freeze_has_different_inputs")
                local_json(frozen_path, config)
                print("Ranking configuration frozen")
                return
            if json.loads(frozen_path.read_text()) != config:
                raise ValueError("inputs_changed_after_ranking_freeze")
            catalog = {
                f"{row.source}:{row.source_id}": public_summary(
                    row.source, row.source_id, row.canonical
                )
                for row in catalog_rows(connection)
            }
            encoder = MiniLM(args.model_directory)
            reports = {
                split: produce(
                    connection,
                    json.loads(workload.read_text()),
                    split,
                    catalog,
                    encoder,
                    args.output,
                )
                for split, workload in (("development", DEV), ("heldout", HELDOUT))
            }
        local_json(args.output / "private" / "packet-summary.json", reports)
        print(
            {
                key: {
                    field: value[field]
                    for field in (
                        "queries",
                        "candidates",
                        "independent_only_candidates",
                        "estimated_review_minutes",
                    )
                }
                for key, value in reports.items()
            }
        )
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
