"""Apply or roll back the reviewed batch in the disposable rehearsal database."""

import argparse
import hashlib
import json
from pathlib import Path

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from datafinder.broad_sources import matching_landing
from datafinder.expansion_sources import catalog_dois
from datafinder.freeze import catalog_rows
from datafinder.ingest import save_record
from datafinder.loading import LoadingGrant
from datafinder.profile_contract import ProfileFile
from datafinder.profiles import configuration_hash, matches_named_grant
from datafinder.schema import (
    Dataset,
    ProfileAttempt,
    ProfileGrant,
    Revision,
    engine_for,
)


def read_local(path):
    if Path(".local").resolve() not in path.resolve().parents:
        raise ValueError("release manifests must be under .local/")
    return json.loads(path.read_text())


def catalog_key(row):
    return row.source, row.source_id


def apply_metadata(session, action, baseline, entries):
    current = {catalog_key(row): row for row in catalog_rows(session)}
    expected = {
        (row["source"], row["source_id"]): row["revision_hash"] for row in entries
    }
    if len(expected) != len(entries) or baseline.keys() & expected.keys():
        raise ValueError("identity_overlap")
    if any(key not in baseline and key not in expected for key in current):
        raise ValueError("unexpected_rehearsal_identity")
    if any(
        key not in current or current[key].content_hash != digest
        for key, digest in baseline.items()
    ):
        raise ValueError("starting_catalog_mismatch")
    for key, digest in expected.items():
        if key in current and current[key].content_hash != digest:
            raise ValueError("batch_hash_mismatch")
    doi_owner = {
        doi: key for key, row in current.items() for doi in catalog_dois(row.canonical)
    }
    changes = 0
    for entry in entries:
        source, record_id = key = entry["source"], entry["source_id"]
        canonical = entry["canonical"]
        digest = hashlib.sha256(
            json.dumps(canonical, sort_keys=True, ensure_ascii=False).encode()
        ).hexdigest()
        if (
            digest != entry["revision_hash"]
            or key != (canonical["source"], canonical["source_id"])
            or canonical["files"] is not None
            or canonical["license"] is not None
            or canonical["access"] != "unknown"
            or not matching_landing(source, record_id, canonical["canonical_url"])
        ):
            raise ValueError("unreviewed_metadata")
        if action == "apply":
            identifiers = catalog_dois(canonical)
            if any(doi in doi_owner and doi_owner[doi] != key for doi in identifiers):
                raise ValueError("doi_overlap")
            doi_owner.update({doi: key for doi in identifiers})
            if key not in current:
                save_record(session, canonical, entry["provenance"], digest)
                changes += 1
        elif key in current:
            dataset = session.scalar(
                select(Dataset).filter_by(source=source, source_id=record_id)
            )
            revisions = session.scalars(
                select(Revision).filter_by(dataset_id=dataset.id)
            ).all()
            if len(revisions) != 1 or session.scalar(
                select(ProfileAttempt.id)
                .filter_by(revision_id=revisions[0].id)
                .limit(1)
            ):
                raise ValueError("withdraw_profiles_first_or_review_revision_history")
            session.delete(dataset)
            changes += 1
    return changes


def apply_profiles(session, action, entries):
    current = {catalog_key(row): row for row in catalog_rows(session)}
    changes = 0
    for entry in entries:
        source, record_id = entry["source"], entry["source_id"]
        row = current.get((source, record_id))
        if row is None or row.content_hash != entry["revision_hash"]:
            raise ValueError("unmatched_profile_revision")
        payload = ProfileFile.model_validate(entry["file"])
        grant = LoadingGrant.model_validate(entry["grant"])
        if (
            payload.status != "completed"
            or payload.report is None
            or payload.finished_at is None
            or payload.report.isolation != "macos_deny_network"
            or not matches_named_grant(
                grant,
                source,
                record_id,
                row.canonical["canonical_url"],
                row.canonical["identifiers"].get("doi"),
                payload.file_sha256,
                payload.report,
            )
        ):
            raise ValueError("unreviewed_profile")
        if configuration_hash(grant.options) != entry["configuration_hash"]:
            raise ValueError("profile_configuration_mismatch")
        identity = dict(
            revision_id=row.id,
            file_id=payload.file_id,
            input_key=payload.file_sha256,
            configuration_hash=entry["configuration_hash"],
        )
        existing = session.scalar(select(ProfileAttempt).filter_by(**identity))
        report = payload.report.model_dump(mode="json")
        attestation = grant.model_dump(mode="json")
        if existing is not None:
            stored = session.get(ProfileGrant, existing.id)
            if (
                existing.status != "completed"
                or existing.report != report
                or stored is None
                or stored.attestation != attestation
                or existing.finished_at != payload.finished_at
                or existing.file_sha256 != payload.file_sha256
                or existing.file_name != payload.file_name
            ):
                raise ValueError("profile_attempt_conflict")
            if action == "rollback":
                session.delete(existing)
                changes += 1
        elif action == "apply":
            file = payload.model_dump(exclude={"file_id", "report"})
            attempt = ProfileAttempt(**identity, **file, report=report)
            session.add(attempt)
            session.flush()
            session.add(ProfileGrant(attempt_id=attempt.id, attestation=attestation))
            changes += 1
    return changes


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("batch", choices=("metadata", "profiles"))
    parser.add_argument("action", choices=("apply", "rollback"))
    parser.add_argument("manifest", type=Path)
    args = parser.parse_args()
    manifest = read_local(args.manifest)
    engine = engine_for()
    if engine.url.database not in {"datafinder_cross_release", "datafinder_rc_staged"}:
        raise ValueError("requires_disposable_release_database")
    with Session(engine) as session, session.begin():
        if not session.scalar(
            text("""
            SELECT inet_server_addr() IS NULL OR inet_server_addr() IN ('127.0.0.1'::inet, '::1'::inet)
        """)
        ):
            raise ValueError("requires_local_postgres")
        session.execute(
            text("SELECT pg_advisory_xact_lock(hashtext('datafinder-cross-release'))")
        )
        if args.batch == "metadata":
            baseline = {
                (item["source"], item["source_id"]): item["revision_hash"]
                for item in manifest["baseline"]
            }
            changed = apply_metadata(
                session, args.action, baseline, manifest["records"]
            )
        else:
            changed = apply_profiles(session, args.action, manifest["profiles"])
        session.flush()
        total = len(catalog_rows(session))
        profiles = session.scalar(
            text("SELECT count(*) FROM profile_attempts WHERE status = 'completed'")
        )
    print(
        json.dumps(
            {
                "batch": args.batch,
                "action": args.action,
                "changed": changed,
                "searchable": total,
                "completed_profiles": profiles,
            }
        )
    )


if __name__ == "__main__":
    main()
