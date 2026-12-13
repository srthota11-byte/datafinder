"""Reconcile a local expansion and produce a metadata-only review candidate CSV."""

import argparse
import csv
import json
from collections import Counter, defaultdict
from pathlib import Path
from tempfile import NamedTemporaryFile

from sqlalchemy import select, text

from datafinder.annotation import spreadsheet_text
from datafinder.evaluation import verify_frozen
from datafinder.expansion import TARGETS
from datafinder.expansion_sources import catalog_dois, normalized_doi
from datafinder.freeze import catalog_rows, digest, frozen_entries, local_json
from datafinder.schema import Dataset, Outcome, Run, engine_for

COLUMNS = (
    "source",
    "source_id",
    "record_kind",
    "title",
    "source_url",
    "record_doi",
    "publisher",
    "citation",
    "metadata_reuse",
    "metadata_reuse_url",
    "dataset_license",
    "dataset_license_url",
    "file_license",
    "file_access",
    "admission_scope",
    "current_revision_sha256",
)


def candidate_rows(rows, scopes):
    grouped = defaultdict(lambda: defaultdict(list))
    for row in rows:
        grouped[row.source][scopes[(row.source, row.source_id)]].append(row)
    for source in TARGETS:
        pools = grouped[source]
        for pool in pools.values():
            pool.sort(
                key=lambda row: (
                    not bool(row.canonical.get("dataset_license")),
                    row.source_id,
                )
            )
        chosen = []
        while len(chosen) < 20 and any(pools.values()):
            for pool in pools.values():
                if pool and len(chosen) < 20:
                    chosen.append(pool.pop(0))
        if len(chosen) != 20:
            raise ValueError(
                f"{source}: only {len(chosen)} reviewed candidates available"
            )
        for row in chosen:
            record = row.canonical
            release = record.get("dataset_license") or {}
            fallback = ": ".join(
                filter(
                    None,
                    (
                        ", ".join(record.get("creators") or []),
                        record["title"],
                        record["identifiers"].get("doi") or record["canonical_url"],
                    ),
                )
            )
            yield {
                "source": row.source,
                "source_id": row.source_id,
                "record_kind": record["record_kind"],
                "title": record["title"],
                "source_url": record["canonical_url"],
                "record_doi": record["identifiers"].get("doi"),
                "publisher": record.get("publisher"),
                "citation": record.get("citation") or fallback,
                "metadata_reuse": record["metadata_reuse"],
                "metadata_reuse_url": record["metadata_reuse_url"],
                "dataset_license": release.get("label", "Unknown"),
                "dataset_license_url": release.get("url"),
                "file_license": "Unknown",
                "file_access": record.get("access", "unknown"),
                "admission_scope": scopes[(row.source, row.source_id)],
                "current_revision_sha256": row.content_hash,
            }


def build_report(connection, root):
    verify_frozen(root)
    product_addition = json.loads(
        (root / ".local/phase3b-catalog-delta.json").read_text()
    )
    frozen = json.loads((root / ".local/phase2b-manifest.json").read_text())
    expected_product = sorted(
        [
            *frozen["entries"],
            {
                "source": product_addition["source"],
                "id": product_addition["source_id"],
                "ordinal": product_addition["ordinal"],
                "sha256": product_addition["sha256"],
            },
        ],
        key=lambda row: (row["source"], row["id"]),
    )
    rows = catalog_rows(connection)
    baseline = frozen_entries(row for row in rows if row.source not in TARGETS)
    if baseline != expected_product:
        raise ValueError(
            "The original product rows differ from the frozen records and verified product delta."
        )

    additions = [row for row in rows if row.source in TARGETS]
    all_dois = Counter(doi for row in rows for doi in catalog_dois(row.canonical))
    if any(
        all_dois[normalized_doi(row.canonical["identifiers"].get("doi"))] > 1
        for row in additions
    ):
        raise ValueError("An expansion DOI overlaps the current catalog.")
    if any(
        row.canonical["files"] is not None or row.canonical["license"] is not None
        for row in additions
    ):
        raise ValueError("Expansion contains a file projection.")
    run_ids = select(Run.id).where(Run.source.in_(TARGETS))
    runs = [
        dict(row)
        for row in connection.execute(
            select(
                Run.source,
                Run.scope,
                Run.status,
                Run.stop_reason,
                Run.request_count,
                Run.config,
            )
            .where(Run.id.in_(run_ids))
            .order_by(Run.id)
        ).mappings()
    ]
    outcomes = (
        connection.execute(
            select(
                Run.source,
                Run.scope,
                Outcome.source_id,
                Outcome.reason,
                Outcome.match_evidence,
            )
            .join(Run, Run.id == Outcome.run_id)
            .where(Run.id.in_(run_ids))
        )
        .mappings()
        .all()
    )
    scopes = {
        (row.source, row.source_id): row.scope
        for row in outcomes
        if row.reason == "net_new"
    }
    profile_rows = connection.scalar(
        text("""
        SELECT count(*) FROM profile_attempts p JOIN revisions r ON r.id = p.revision_id
        JOIN datasets d ON d.id = r.dataset_id WHERE d.source = ANY(:sources)
    """),
        {"sources": list(TARGETS)},
    )
    if profile_rows:
        raise ValueError("Expansion unexpectedly contains measured profiles.")
    counts = Counter(row.source for row in additions)
    if len(additions) != len(scopes):
        raise ValueError("Net admissions and searchable additions differ.")
    report = {
        "starting_counts": dict(Counter(row["source"] for row in baseline)),
        "baseline_total": len(baseline),
        "baseline_product_sha256": digest(baseline),
        "frozen_corpus_sha256": frozen["catalog_sha256"],
        "final_searchable_total": len(rows),
        "net_additions": len(additions),
        "per_source": {
            source: {
                "target": target,
                "net": counts[source],
                "http_requests": sum(
                    run["request_count"] for run in runs if run["source"] == source
                ),
                "outcome_reasons": dict(
                    Counter(row.reason for row in outcomes if row.source == source)
                ),
            }
            for source, target in TARGETS.items()
        },
        "runs": runs,
        "overlaps": [dict(row) for row in outcomes if row.match_evidence],
        "new_file_profiles": profile_rows,
        "physical_dataset_rows": connection.scalar(
            select(text("count(*)")).select_from(Dataset)
        ),
    }
    return report, list(candidate_rows(additions, scopes))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path(".local/catalog-expansion"))
    args = parser.parse_args()
    root = Path.cwd()
    output = args.output.resolve()
    if not output.is_relative_to((root / ".local").resolve()):
        parser.error("output must be under .local")
    engine = engine_for()
    with engine.connect() as connection:
        connection.execute(
            text("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
        )
        report, candidates = build_report(connection, root)
    local_json(output / "reconciliation.json", report)
    with NamedTemporaryFile(
        "w", newline="", encoding="utf-8", dir=output, delete=False
    ) as stream:
        writer = csv.DictWriter(stream, fieldnames=COLUMNS)
        writer.writeheader()
        writer.writerows(
            {
                key: spreadsheet_text(str(value)) if value is not None else ""
                for key, value in row.items()
            }
            for row in candidates
        )
    Path(stream.name).replace(output / "public-review-candidates.csv")
    print(
        f"Verified {report['net_additions']} net additions and wrote {len(candidates)} review candidates."
    )


if __name__ == "__main__":
    main()
