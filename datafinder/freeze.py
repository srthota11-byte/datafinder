"""Freeze and reconcile the current eligible Phase 2B catalog."""

import argparse
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from .catalog import CURRENT
from .harvest import ADAPTER_VERSION
from .ingest import summary, utc_now
from .schema import HarvestQueue, Run, engine_for

CATALOG_ROWS = text(f"""
    SELECT d.source, d.source_id, r.id, r.ordinal, r.content_hash, r.canonical
    {CURRENT} ORDER BY d.source, d.source_id
""")


def catalog_rows(connection):
    return connection.execute(CATALOG_ROWS).mappings().all()


def frozen_entries(rows):
    return [
        {
            "source": row.source,
            "id": row.source_id,
            "ordinal": row.ordinal,
            "sha256": row.content_hash,
        }
        for row in rows
    ]


def digest(entries):
    encoded = json.dumps(entries, separators=(",", ":"), sort_keys=True).encode()
    return hashlib.sha256(encoded).hexdigest()


def local_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(data, indent=2, sort_keys=True, ensure_ascii=False) + "\n"
    )
    path.chmod(0o600)


def coverage(rows):
    fields = (
        "description",
        "creators",
        "publisher",
        "language",
        "tags",
        "subjects",
        "license",
        "version",
        "byte_size",
        "files",
        "row_count",
        "modality",
        "task",
    )
    result = {}
    for source in ("zenodo", "figshare"):
        subset = [row.canonical for row in rows if row.source == source]
        years, formats, accesses, languages, topics, creators, publishers = (
            Counter() for _ in range(7)
        )
        for doc in subset:
            year = (doc.get("dates", {}).get("published") or {}).get(
                "value", "unknown"
            )[:4]
            years[year] += 1
            formats.update(
                {
                    file["format"]
                    for file in doc.get("files") or []
                    if file.get("format")
                    and file["format"] not in {"undefined", "unknown"}
                }
            )
            accesses[doc.get("access", "unknown")] += 1
            languages[doc.get("language", "unknown")] += 1
            topics.update(
                {
                    tag.casefold()
                    for tag in (doc.get("tags") or []) + (doc.get("subjects") or [])
                }
            )
            creators.update(set(doc.get("creators") or []))
            if doc.get("publisher"):
                publishers[doc["publisher"]] += 1
        result[source] = {
            "count": len(subset),
            "year": dict(years),
            "access": dict(accesses),
            "language_declared": dict(languages),
            "declared_file_format_top20": dict(formats.most_common(20)),
            "supplied_topic_top20": dict(topics.most_common(20)),
            "creators": {
                "distinct_declared_names": len(creators),
                "highest_records_per_name": max(creators.values(), default=0),
            },
            "publishers": {
                "distinct_declared_labels": len(publishers),
                "highest_records_per_label": max(publishers.values(), default=0),
            },
            "missing": {
                field: sum(not _known(record.get(field)) for record in subset)
                for field in fields
            },
        }
    return result


def _known(value):
    return value not in (None, "", [], {})


def overlap(rows):
    concepts, by_doi = Counter(), defaultdict(set)
    zenodo_without_concept = 0
    for row in rows:
        ids = row.canonical["identifiers"]
        doi = ids.get("doi")
        if doi:
            by_doi[doi.lower()].add(row.source)
        if row.source == "zenodo":
            concept = ids.get("concept_record_id") or ids.get("concept_doi")
            if concept:
                concepts[concept.lower()] += 1
            else:
                zenodo_without_concept += 1
    return {
        "cross_source_primary_doi_groups": sum(
            len(sources) > 1 for sources in by_doi.values()
        ),
        "zenodo_concepts_observed": len(concepts),
        "zenodo_without_concept": zenodo_without_concept,
        "zenodo_multi_record_concepts": sum(count > 1 for count in concepts.values()),
        "zenodo_extra_records_within_concepts": sum(
            count - 1 for count in concepts.values()
        ),
        "zenodo_max_records_per_concept": max(concepts.values(), default=0),
    }


def freeze(engine, pilot):
    baseline = {
        (provider["source"], entry["source_id"]): entry["sha256"]
        for provider in pilot["sources"]
        for entry in provider["outcomes"]
        if entry["status"] == "accepted"
    }
    with engine.connect() as connection:
        connection.execute(
            text("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
        )
        rows = catalog_rows(connection)
        original = dict(
            ((record.source, record.source_id), record.content_hash)
            for record in connection.execute(
                text("""
                    SELECT d.source,d.source_id,r.content_hash FROM datasets d JOIN revisions r ON r.dataset_id=d.id
                    WHERE r.ordinal=1
                """)
            )
        )
        if any(original.get(key) != sha for key, sha in baseline.items()):
            raise ValueError("historical_phase2a_catalog_did_not_reconcile")
    entries = frozen_entries(rows)
    current = {(row.source, row.source_id): row.content_hash for row in rows}
    per_source = Counter(key[0] for key in current)
    with Session(engine) as session:
        scopes = session.execute(
            select(Run.source, Run.scope, HarvestQueue.statistics)
            .outerjoin(HarvestQueue)
            .where(Run.scope.like("phase2b-%"))
            .order_by(Run.started_at, Run.id)
        ).all()
    reports = []
    seen = dict(baseline)
    actions = Counter()
    for source, scope, stats in scopes:
        report = summary(engine, source, scope)
        report["discovery"] = stats
        counter = Counter()
        for outcome in report["outcomes"]:
            if outcome["status"] == "accepted":
                key = source, outcome["source_id"]
                old = seen.get(key)
                kind = (
                    "new_identity"
                    if old is None
                    else "unchanged_replay"
                    if old == outcome["sha256"]
                    else "new_revision"
                )
                counter[kind] += 1
                actions[kind] += 1
                seen[key] = outcome["sha256"]
        report["acceptance_actions"] = dict(counter)
        reports.append(report)
    return {
        "version": 1,
        "adapter_version": ADAPTER_VERSION,
        "created_at": utc_now().isoformat(),
        "entries": entries,
        "catalog_sha256": digest(entries),
        "count": len(entries),
        "counts_by_source": dict(per_source),
        "added_since_phase2a": dict(
            Counter(key[0] for key in set(current) - set(baseline))
        ),
        "pilot_current_unchanged": sum(
            current.get(key) == sha for key, sha in baseline.items()
        ),
        "pilot_historical_reconciled": len(baseline),
        "acceptance_actions": dict(actions),
        "overlap": overlap(rows),
        "coverage": coverage(rows),
        "windows": reports,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--pilot", type=Path, default=Path(".local/phase1-manifest.json")
    )
    parser.add_argument(
        "--output", type=Path, default=Path(".local/phase2b-manifest.json")
    )
    args = parser.parse_args()
    if Path(".local").resolve() not in args.output.resolve().parents:
        parser.error("output must be inside .local/")
    engine = engine_for()
    if engine.url.database != "datafinder_phase2b":
        parser.error("use the disposable datafinder_phase2b database")
    try:
        artifact = freeze(engine, json.loads(args.pilot.read_text()))
    finally:
        engine.dispose()
    local_json(args.output, artifact)
    print(
        {
            key: artifact[key]
            for key in (
                "count",
                "catalog_sha256",
                "counts_by_source",
                "added_since_phase2a",
            )
        }
    )


if __name__ == "__main__":
    main()
