"""Compare the checked-in public benchmark data with local aggregate artifacts."""

import json
from pathlib import Path

from datafinder.evaluation import CATALOG_SHA256, RANKERS, verify_frozen


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def expected_evidence():
    queries, ranks, candidates = verify_frozen(Path.cwd())
    frozen = read(".local/phase4a-evaluation-aggregate.json")
    bench = read(".local/phase2b-benchmark.json")
    http = read(".local/phase4a-http-lexical.json")
    demo = read(".local/phase4a-demo-import.json")
    preservation = read(".local/phase4a-preservation.json")
    records = preservation["datafinder_phase4a"]
    known = [query for query in queries.values() if query["kind"] == "known-item"]
    shared = sum(
        all(
            ranks[query["id"]][ranker]
            and ranks[query["id"]][ranker][0] in query["independent_ids"]
            for ranker in RANKERS
        )
        for query in known
    )
    if (
        frozen["catalog_sha256"] != CATALOG_SHA256
        or frozen["status"] != "pending_human_judgments"
        or frozen["pool"]
        != {"candidates": len(candidates), "judged": 0, "unjudged": len(candidates)}
        or http["runtime"]["experimental_rankers"]
        or demo["product_catalog_sha256"] != records["catalog_sha256"]
    ):
        raise ValueError("unexpected_evidence_scope")
    snapshot = read(".local/phase4a-demo.json")
    reports = [
        item["file"] for entry in snapshot["entries"] for item in entry["profiles"]
    ]
    return {
        "frozen": {
            "count": bench["catalog"]["count"],
            "fingerprint": CATALOG_SHA256,
            "queries": len(queries),
            **frozen["pool"],
            "knownItems": len(known),
            "knownItemHits": shared,
        },
        "product": {
            "count": records["count"],
            "fingerprint": records["catalog_sha256"],
            **records["by_source"],
        },
        "demo": {
            "count": demo["count"],
            "fingerprint": demo["catalog_sha256"],
            **{
                source: sum(
                    entry["record"]["source"] == source for entry in snapshot["entries"]
                )
                for source in ("zenodo", "figshare")
            },
        },
        "profiles": {
            "fullCsv": sum(
                file["file_format"] == "csv"
                and file["report"]["metrics"]["scope"] == "full"
                for file in reports
            ),
            "prefixParquet": sum(
                file["file_format"] == "parquet"
                and file["report"]["metrics"]["scope"] == "prefix"
                for file in reports
            ),
            "figshare": sum(
                len(entry["profiles"])
                for entry in snapshot["entries"]
                if entry["record"]["source"] == "figshare"
            ),
        },
        "service": [
            {
                "ranker": ranker,
                "workers": workers,
                **{
                    field: measurements[key][field]
                    for field in ("requests", "p50_ms", "p95_ms", "queries_per_second")
                },
            }
            for ranker, measurements in bench["baselines"].items()
            for workers, key in ((1, "serial"), (4, "concurrent"))
        ],
        "http": [
            {
                "workers": int(workers),
                **{
                    key: result[key]
                    for key in (
                        "requests",
                        "errors",
                        "p50_ms",
                        "p95_ms",
                        "successful_requests_per_second",
                    )
                },
            }
            for workers, result in http["results"].items()
        ],
        "machine": f"{http['host']['cpu']} · {http['host']['os']} {http['host']['machine']}",
    }


if __name__ == "__main__":
    if expected_evidence() != read("frontend/app/benchmarks/evidence.json"):
        raise SystemExit(
            "Public benchmark evidence differs from the verified aggregates."
        )
    print("Public benchmark evidence matches verified aggregates.")
