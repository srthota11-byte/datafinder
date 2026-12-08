"""Reconcile a frozen catalog and measure the two lexical retrieval paths."""

import argparse
import hashlib
import json
import math
import platform
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from itertools import combinations

from sqlalchemy import text

from .catalog import CURRENT, SearchParams, prepare_vector, search, search_statement
from .schema import engine_for
from .encoder import DEFAULT_PATH, MiniLM
from .embeddings import peak_rss_bytes
from .freeze import catalog_rows, digest, frozen_entries
from .vector_query import CANDIDATE_DEPTH, RRF_K

RANKERS = ("substring", "fts")
EXPERIMENTAL_RANKERS = ("semantic", "hybrid")
WARMUP = 2
ITERATIONS = 8
WORKERS = 4
LIMIT = 10
INDEXES = (
    "ix_revisions_search_vector",
    "revisions_dataset_id_ordinal_key",
    "revision_files_pkey",
    "revision_embeddings_pkey",
)


def reconcile(connection, path):
    manifest_bytes = path.read_bytes()
    manifest = json.loads(manifest_bytes)
    if "entries" in manifest:
        current = frozen_entries(catalog_rows(connection))
        if manifest["entries"] != current or manifest["catalog_sha256"] != digest(
            current
        ):
            raise ValueError("Catalog does not match the frozen Phase 2B revisions.")
        return {
            "count": len(current),
            "per_source": dict(Counter(row["source"] for row in current)),
            "sha256": manifest["catalog_sha256"],
            "manifest_file_sha256": hashlib.sha256(manifest_bytes).hexdigest(),
        }
    expected = sorted(
        (source["source"], row["source_id"], row["sha256"])
        for source in manifest["sources"]
        for row in source["outcomes"]
        if row["status"] == "accepted"
    )
    actual = [
        tuple(row)
        for row in connection.execute(
            text(f"""
            SELECT d.source, d.source_id, r.content_hash {CURRENT} ORDER BY 1, 2
        """)
        )
    ]
    if not expected or actual != expected or len(set(expected)) != len(expected):
        raise ValueError(
            "Catalog does not match the acceptance rows of the frozen manifest."
        )
    return {
        "count": len(actual),
        "per_source": dict(Counter(row[0] for row in actual)),
        "sha256": hashlib.sha256(
            json.dumps(actual, separators=(",", ":")).encode()
        ).hexdigest(),
        "manifest_file_sha256": hashlib.sha256(manifest_bytes).hexdigest(),
    }


def execute(engine, params, encoder=None):
    started = time.perf_counter_ns()
    timing = {}
    try:
        with engine.connect() as connection:
            connection.execute(text("SET TRANSACTION READ ONLY"))
            result = search(connection, params, encoder=encoder, timing=timing)
    except Exception as error:
        return {
            "error": type(error).__name__,
            "latency_ms": (time.perf_counter_ns() - started) / 1e6,
        }
    latency = (time.perf_counter_ns() - started) / 1e6
    return {
        "latency_ms": latency,
        "encoding_ms": timing.get("encoding_ms"),
        "other_service_ms": latency - timing.get("encoding_ms", 0),
        "total": result.total,
        "candidates": [
            {
                "source": row.source,
                "id": row.source_record_id,
                "score": row.score,
                "match_fields": row.match_fields,
                "unknown_filters": row.unknown_filters,
            }
            for row in result.items
        ],
    }


def percentile(values, fraction):
    return round(values[math.ceil(len(values) * fraction) - 1], 3) if values else None


def metrics(samples, wall):
    successes = [sample for sample in samples if "error" not in sample]
    elapsed = sorted(sample["latency_ms"] for sample in samples)
    encoding = sorted(
        sample["encoding_ms"]
        for sample in successes
        if sample["encoding_ms"] is not None
    )
    other = sorted(sample["other_service_ms"] for sample in successes)
    return {
        "encoding_count": len(encoding),
        "encoding_p50_ms": percentile(encoding, 0.5),
        "encoding_p95_ms": percentile(encoding, 0.95),
        "other_service_p50_ms": percentile(other, 0.5),
        "other_service_p95_ms": percentile(other, 0.95),
        "requests": len(samples),
        "errors": len(samples) - len(successes),
        "error_types": dict(
            Counter(sample["error"] for sample in samples if "error" in sample)
        ),
        "returned_rows_in_pages": sum(
            len(sample["candidates"]) for sample in successes
        ),
        "queries_with_no_results": sum(sample["total"] == 0 for sample in successes),
        "p50_ms": percentile(elapsed, 0.50),
        "p95_ms": percentile(elapsed, 0.95),
        "wall_seconds": round(wall, 6),
        "queries_per_second": round(len(samples) / wall, 2),
    }


def explain(connection, params, encoder=None):
    statement, binds = search_statement(
        params, vector=prepare_vector(params, encoder), encoder=encoder
    )
    return connection.execute(
        text("EXPLAIN (ANALYZE, BUFFERS, SETTINGS, FORMAT JSON) " + statement.text),
        binds,
    ).scalar_one()


def sensitivity(engine, queries, encoder, baseline):
    original = [
        [(row["source"], row["id"]) for row in entry["candidates"]]
        for entry in baseline["candidate_rankings_first_serial_pass"]
    ]
    report = []
    with engine.connect() as connection:
        connection.execute(text("SET TRANSACTION READ ONLY"))
        for depth, constant in ((20, RRF_K), (CANDIDATE_DEPTH, 20)):
            differences = 0
            intersections = []
            for query, reference in zip(queries, original, strict=True):
                params = SearchParams(
                    ranker="hybrid", page_size=LIMIT, **query["params"]
                )
                response = search(
                    connection,
                    params,
                    encoder=encoder,
                    candidate_depth=depth,
                    rrf_k=constant,
                )
                altered = [(row.source, row.source_record_id) for row in response.items]
                differences += altered != reference
                intersections.append(len(set(altered) & set(reference)))
            report.append(
                {
                    "depth": depth,
                    "rrf_k": constant,
                    "query_top10_order_differences": differences,
                    "mean_shared_top10": sum(intersections) / len(intersections),
                }
            )
    return report


def run(engine, manifest_path, workload_path, encoder=None):
    workload_bytes = workload_path.read_bytes()
    workload = json.loads(workload_bytes)
    queries = workload["queries"]
    with engine.connect() as connection:
        environment = {
            "postgresql": connection.scalar(text("SELECT version()")),
            "settings": dict(
                connection.execute(
                    text("""
                SELECT name, setting FROM pg_settings
                WHERE name IN ('work_mem', 'shared_buffers', 'max_parallel_workers_per_gather',
                               'default_text_search_config', 'lc_ctype', 'enable_seqscan')
                ORDER BY name
            """)
                ).all()
            ),
            "index_bytes": dict(
                connection.execute(
                    text("""
                SELECT indexname, pg_relation_size(to_regclass(quote_ident(indexname)))
                FROM pg_indexes WHERE schemaname = current_schema() AND indexname = ANY(:indexes)
            """),
                    {"indexes": list(INDEXES)},
                ).all()
            ),
            "revisions_table_bytes": connection.scalar(
                text("SELECT pg_relation_size('revisions')")
            ),
            "machine": platform.platform(),
            "architecture": platform.machine(),
            "database_ctype": connection.scalar(
                text(
                    "SELECT datctype FROM pg_database WHERE datname = current_database()"
                )
            ),
            "python": platform.python_version(),
            "embedding_table_bytes": connection.scalar(
                text("SELECT pg_relation_size(to_regclass('revision_embeddings'))")
            ),
            "embedding_total_bytes": connection.scalar(
                text(
                    "SELECT pg_total_relation_size(to_regclass('revision_embeddings'))"
                )
            ),
        }
        catalog = reconcile(connection, manifest_path)
    report = {
        "configuration": {
            "workload_version": workload["version"],
            "workload_file_sha256": hashlib.sha256(workload_bytes).hexdigest(),
            "unique_queries": len(queries),
            "page_size": LIMIT,
            "iterations": ITERATIONS,
            "serial_workers": 1,
            "concurrent_workers": WORKERS,
            "warmup_passes_per_ranker_and_mode": WARMUP,
            "default_sort": "relevance",
            "text_configuration": "pg_catalog.english",
            "substring_case_collation": "pg_catalog.pg_c_utf8",
            "measurement_boundary": "Connection checkout, SET TRANSACTION READ ONLY, SQL, public model construction, connection release. No HTTP.",
        },
        "catalog": catalog,
        "environment": environment,
        "baselines": {},
    }
    if encoder:
        report["configuration"].update(
            candidate_depth=CANDIDATE_DEPTH,
            rrf_k=RRF_K,
            encoder_key=encoder.key,
            model_revision=encoder.revision,
            model_startup_seconds=encoder.startup_seconds,
        )
    for ranker in RANKERS + (EXPERIMENTAL_RANKERS if encoder else ()):
        params = [
            SearchParams(ranker=ranker, page_size=LIMIT, **query["params"])
            for query in queries
        ]
        for entry in params * WARMUP:
            execute(engine, entry, encoder)
        started = time.perf_counter()
        serial = [execute(engine, entry, encoder) for entry in params * ITERATIONS]
        serial_report = metrics(serial, time.perf_counter() - started)

        with ThreadPoolExecutor(max_workers=WORKERS) as pool:

            def query(entry):
                return execute(engine, entry, encoder)

            list(pool.map(query, params * WARMUP))
            started = time.perf_counter()
            concurrent = list(pool.map(query, params * ITERATIONS))
            concurrent_report = metrics(concurrent, time.perf_counter() - started)

        candidates = []
        expectations = []
        for query, sample in zip(queries, serial):
            result = {
                key: value
                for key, value in sample.items()
                if key not in {"latency_ms", "encoding_ms", "other_service_ms"}
            }
            candidates.append(
                {
                    "id": query["id"],
                    "kind": query["kind"],
                    "params": query["params"],
                    **result,
                }
            )
            if (
                query.get("expected_empty")
                or (ranker in RANKERS and query.get("expected_empty_lexical"))
            ) and sample.get("total") != 0:
                expectations.append(query["id"])
            expected = query.get("expected_id")
            retrieved = [
                [row["source"], row["id"]] for row in sample.get("candidates", [])
            ]
            if expected and retrieved != [expected]:
                expectations.append(query["id"])

        with engine.connect() as connection:
            plans = {
                queries[index]["id"]: explain(connection, params[index], encoder)
                for index in (0, 9)
            }
            if reconcile(connection, manifest_path) != catalog:
                raise ValueError("Catalog changed during the benchmark.")
        report["baselines"][ranker] = {
            "serial": serial_report,
            "concurrent": concurrent_report,
            "candidate_rankings_first_serial_pass": candidates,
            "expectation_failures": expectations,
            "explain_analyze_buffers": plans,
        }
    ordered = report["baselines"]
    for name, values in ordered.items():
        values["no_result_rate_serial"] = (
            values["serial"]["queries_with_no_results"] / values["serial"]["requests"]
        )
    report["environment"]["peak_process_rss_bytes"] = peak_rss_bytes()
    report["top10_overlap"] = {}
    for left, right in combinations(ordered, 2):
        pairs = zip(
            ordered[left]["candidate_rankings_first_serial_pass"],
            ordered[right]["candidate_rankings_first_serial_pass"],
            strict=True,
        )
        overlaps = []
        for a, b in pairs:
            a_ids = {(item["source"], item["id"]) for item in a.get("candidates", [])}
            b_ids = {(item["source"], item["id"]) for item in b.get("candidates", [])}
            overlaps.append(len(a_ids & b_ids))
        report["top10_overlap"][f"{left}/{right}"] = {
            "mean_shared": sum(overlaps) / len(overlaps),
            "per_query": overlaps,
        }
    if encoder:
        report["development_sensitivity"] = sensitivity(
            engine, queries, encoder, ordered["hybrid"]
        )
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--catalog-manifest", type=Path, required=True)
    parser.add_argument(
        "--queries", type=Path, default=Path("benchmarks/dev-queries-v1.json")
    )
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--semantic", action="store_true")
    parser.add_argument("--model-directory", type=Path, default=DEFAULT_PATH)
    args = parser.parse_args()
    if Path(".local").resolve() not in args.output.resolve().parents:
        parser.error("output must be under .local/")
    engine = engine_for()
    try:
        report = run(
            engine,
            args.catalog_manifest,
            args.queries,
            MiniLM(args.model_directory) if args.semantic else None,
        )
    finally:
        engine.dispose()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
    args.output.chmod(0o600)
    for name, result in report["baselines"].items():
        print(
            name,
            json.dumps(
                {
                    key: result[key]
                    for key in ("serial", "concurrent", "expectation_failures")
                }
            ),
        )
    return int(
        any(
            row["serial"]["errors"]
            or row["concurrent"]["errors"]
            or row["expectation_failures"]
            for row in report["baselines"].values()
        )
    )


if __name__ == "__main__":
    raise SystemExit(main())
