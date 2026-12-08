"""Export and load the reviewed Phase 4A demo without live provider requests."""

import argparse
import hashlib
import json
from pathlib import Path

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from .catalog import DatasetDetail, detail
from .freeze import catalog_rows, digest, frozen_entries, local_json
from .ingest import save_record
from .loading import LoadingGrant
from .portability import RecordRef, loading_recipe
from .profile_contract import ProfileFile
from .profiles import current_row, profiles_for
from .schema import Dataset, ProfileAttempt, ProfileGrant, engine_for

REVIEWED = {
    ("figshare", "33459775"): set(),
    ("zenodo", "15388336"): {
        "2d66dada-e9f4-4443-9396-2debdfce3af9",
        "a3063279-9251-4889-ad5b-9af4246e9236",
        "8f177007-2ebc-4622-a0ca-f5ecd4392018",
        "28d73b0d-3554-4211-9721-eb3e3bf2a109",
    },
    ("zenodo", "8337358"): {"f4b70d4c-bb0f-4533-a993-6b553adbd6ea"},
    ("zenodo", "8341366"): {"9907f441-bffb-499d-839c-71f20a079655"},
}
SOURCE = "datafinder_phase4a"
TARGET = "datafinder_phase4a_demo"
PROJECTION = {
    "description",
    "creators",
    "publisher",
    "tags",
    "subjects",
    "modality",
    "task",
    "row_count",
    "documentation_signals",
    "files",
}


def public_metadata(record):
    return record.model_copy(
        update={
            **dict.fromkeys(PROJECTION),
            "identifiers": {"doi": record.identifiers["doi"]},
            "formats": sorted(record.formats) if record.source == "figshare" else [],
        }
    ).model_dump(mode="json")


def public_file(file):
    data = file.model_dump(mode="json")
    profile = data["report"]
    metrics = profile["metrics"]
    metrics.update(columns=[], target_column=None, target_group_counts=None)
    if "demo_summary_only" not in metrics["limitations"]:
        metrics["limitations"].append("demo_summary_only")
    profile["acquisition_seconds"] = None
    return data


def read_snapshot(engine):
    if engine.url.database != SOURCE:
        raise ValueError("export_requires_phase4a_product_copy")
    entries = []
    with engine.begin() as connection:
        connection.execute(
            text("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
        )
        catalog = frozen_entries(catalog_rows(connection))
        for (source, record_id), file_ids in sorted(REVIEWED.items()):
            record = detail(connection, source, record_id)
            current = current_row(connection, source, record_id)
            profiles = []
            for file in profiles_for(connection, source, record_id).files:
                if file.file_id not in file_ids or file.status != "completed":
                    continue
                if not loading_recipe(
                    connection,
                    RecordRef(source=source, source_record_id=record_id),
                    record,
                    file,
                ):
                    raise ValueError("reviewed_file_missing_current_verified_grant")
                saved = connection.scalar(
                    select(ProfileGrant.attestation)
                    .join(ProfileAttempt, ProfileAttempt.id == ProfileGrant.attempt_id)
                    .where(
                        ProfileAttempt.revision_id == current.revision_id,
                        ProfileAttempt.file_id == file.file_id,
                        ProfileAttempt.file_sha256 == file.file_sha256,
                        ProfileAttempt.finished_at == file.finished_at,
                    )
                )
                grant = LoadingGrant.model_validate(saved)
                profiles.append(
                    {"file": public_file(file), "grant": grant.model_dump(mode="json")}
                )
            if {item["file"]["file_id"] for item in profiles} != file_ids:
                raise ValueError("reviewed_profile_set_mismatch")
            entries.append({"record": public_metadata(record), "profiles": profiles})
    return {
        "schema_version": 1,
        "product_catalog_sha256": digest(catalog),
        "entries": entries,
    }


def canonical_metadata(record):
    return {
        "source": record.source,
        "source_id": record.source_record_id,
        "canonical_url": record.canonical_url,
        "title": record.title,
        "metadata_reuse": record.metadata_reuse,
        "dates": {
            "published": record.published.model_dump() if record.published else None
        },
        "access": record.access,
        "byte_size": record.size_bytes,
        "version": record.source_version,
        "identifiers": record.identifiers,
        "license": {"label": record.file_license_evidence.label}
        if record.file_license_evidence
        else None,
        "files": [{"format": fmt} for fmt in record.formats],
    }


def import_snapshot(engine, payload, checksum):
    if engine.url.database != TARGET:
        raise ValueError("import_requires_disposable_demo_database")
    if hashlib.sha256(payload).hexdigest() != checksum:
        raise ValueError("demo_snapshot_sha256_mismatch")
    snapshot = json.loads(payload)
    if snapshot["schema_version"] != 1:
        raise ValueError("unsupported_demo_snapshot")
    records = {}
    for entry in snapshot["entries"]:
        record = DatasetDetail.model_validate(entry["record"])
        ref = (record.source, record.source_record_id)
        if (
            ref not in REVIEWED
            or ref in records
            or public_metadata(record) != entry["record"]
        ):
            raise ValueError("unexpected_demo_record")
        if not record.canonical_url or record.file_license_status not in {
            "declared",
            "unknown",
        }:
            raise ValueError("unexpected_demo_rights")
        files = {}
        for item in entry["profiles"]:
            file = ProfileFile.model_validate(item["file"])
            grant = LoadingGrant.model_validate(item["grant"])
            if (
                file.status != "completed"
                or file.report is None
                or file.finished_at is None
                or file.file_id not in REVIEWED[ref]
                or file.file_id in files
                or public_file(file) != item["file"]
                or grant.model_dump(mode="json") != item["grant"]
                or record.access != "open"
                or record.file_license_evidence is None
                or grant.attribution.source_landing != record.canonical_url
                or grant.attribution.version_doi != record.identifiers["doi"]
                or grant.attribution.license_id
                != record.file_license_evidence.reviewed_id
                or grant.checksum_sha256 != file.file_sha256
                or grant.options.mode != file.report.metrics.scope
                or grant.options.limits != file.report.limits
            ):
                raise ValueError("unexpected_demo_profile")
            files[file.file_id] = (file, grant)
        if files.keys() != REVIEWED[ref]:
            raise ValueError("incomplete_demo_profiles")
        records[ref] = record, files
    if records.keys() != REVIEWED.keys():
        raise ValueError("incomplete_demo_records")
    with Session(engine) as session, session.begin():
        session.execute(text("SELECT pg_advisory_xact_lock(440005)"))
        if session.scalar(select(func.count()).select_from(Dataset)):
            raise ValueError("demo_import_requires_empty_catalog")
        for record, files in records.values():
            canonical = canonical_metadata(record)
            revision = save_record(
                session,
                canonical,
                {"origin": "reviewed_phase4a_demo"},
                digest(canonical),
            )
            for file, grant in files.values():
                row = ProfileAttempt(
                    revision_id=revision,
                    input_key=file.file_sha256,
                    configuration_hash=digest(grant.options.model_dump(mode="json")),
                    **file.model_dump(exclude={"report"}),
                    report=file.report.model_dump(mode="json"),
                )
                session.add(row)
                session.flush()
                session.add(
                    ProfileGrant(
                        attempt_id=row.id, attestation=grant.model_dump(mode="json")
                    )
                )
        session.flush()
        catalog = frozen_entries(catalog_rows(session.connection()))
        if len(catalog) != len(REVIEWED):
            raise ValueError("demo_catalog_eligibility_mismatch")
    return {
        "count": len(catalog),
        "catalog_sha256": digest(catalog),
        "snapshot_sha256": checksum,
        "profiles": sum(len(value) for value in REVIEWED.values()),
        "product_catalog_sha256": snapshot["product_catalog_sha256"],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=("export", "import"))
    parser.add_argument("snapshot", type=Path)
    parser.add_argument("--sha256")
    args = parser.parse_args()
    if not args.snapshot.resolve().is_relative_to(Path(".local").absolute()):
        parser.error("demo snapshot must be under .local/")
    if args.operation == "import" and not args.sha256:
        parser.error("import requires a separately verified snapshot SHA-256")
    engine = engine_for()
    try:
        if args.operation == "export":
            if args.snapshot.exists():
                parser.error("use a new path to export the reviewed snapshot")
            local_json(args.snapshot, read_snapshot(engine))
            output = {
                "snapshot_sha256": hashlib.sha256(
                    args.snapshot.read_bytes()
                ).hexdigest()
            }
        else:
            output = import_snapshot(engine, args.snapshot.read_bytes(), args.sha256)
        print(json.dumps(output, indent=2))
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
