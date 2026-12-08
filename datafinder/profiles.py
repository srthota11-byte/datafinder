"""Operator-only persistence and read-only public profile projection."""

from contextlib import contextmanager
from datetime import datetime, timezone
from hashlib import sha256

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from .catalog import DETAIL, reviewed_license
from .profile_acquire import ProfileFailure
from .profile_contract import CompletedProfile, PARSER_RECIPE, ProfileFile, ProfileList
from .profile_runtime import parse_staged
from .schema import ProfileAttempt, Revision

PUBLIC_ATTEMPTS = text("""
    SELECT DISTINCT ON (p.file_id) p.file_id, p.file_name, p.file_format, p.source_version,
        p.file_sha256, p.status, p.revision_id, p.started_at, p.finished_at, p.report
    FROM profile_attempts p JOIN revisions r ON r.id = p.revision_id
    WHERE r.dataset_id = :dataset_id
    ORDER BY p.file_id, (p.revision_id = :revision_id) DESC, r.ordinal DESC,
             p.started_at DESC, p.id DESC
    LIMIT 12
""")


def now():
    return datetime.now(timezone.utc)


def current_row(connection, source, record_id):
    return (
        connection.execute(DETAIL, {"source": source, "source_id": record_id})
        .mappings()
        .one_or_none()
    )


def approve_binding(connection, approval):
    row = current_row(connection, approval.source, approval.record_id)
    if row is None:
        raise ProfileFailure("record_unavailable")
    canonical = row.canonical
    license_data = canonical.get("license") or {}
    if (
        row.license_status != "declared"
        or canonical.get("access") != "open"
        or reviewed_license(license_data.get("label") or "") != approval.permission
    ):
        raise ProfileFailure("file_rights_unresolved")
    if (
        canonical.get("identifiers", {}).get("doi") != approval.record_doi
        or canonical.get("canonical_url") != approval.landing_page
        or (
            canonical.get("version") and canonical["version"] != approval.source_version
        )
    ):
        raise ProfileFailure("source_version_mismatch")
    current_hash = connection.scalar(
        select(Revision.content_hash).where(Revision.id == row.revision_id)
    )
    if current_hash != approval.revision_sha256:
        raise ProfileFailure("stale_approval")
    return row.revision_id


@contextmanager
def file_writer(engine, revision, file_id):
    with engine.connect() as connection:
        scope = {"lock": f"datafinder:profile:{revision}:{file_id}"}
        locked = connection.scalar(
            text("SELECT pg_try_advisory_lock(hashtextextended(:lock, 0))"), scope
        )
        connection.commit()
        if not locked:
            raise ProfileFailure("profile_already_running")
        try:
            with Session(connection, expire_on_commit=False) as session:
                yield session
        finally:
            if not connection.invalidated:
                connection.rollback()
                connection.execute(
                    text("SELECT pg_advisory_unlock(hashtextextended(:lock, 0))"), scope
                )
                connection.commit()


def configuration_hash(configuration):
    from pyarrow import __version__

    return sha256(
        f"{PARSER_RECIPE}:{__version__}:{configuration.model_dump_json()}".encode()
    ).hexdigest()


def attempt_data(row):
    return {
        "file_id": row.file_id,
        "file_name": row.file_name,
        "file_format": row.file_format,
        "source_version": row.source_version,
        "file_sha256": row.file_sha256,
        "status": row.status,
        "started_at": row.started_at,
        "finished_at": row.finished_at,
        "report": row.report,
    }


def execute(
    session,
    identity,
    data_key,
    configuration,
    path,
    *,
    acquisition_seconds=None,
    acquire_error=None,
    runner=parse_staged,
):
    digest = configuration_hash(configuration)
    row = session.scalar(
        select(ProfileAttempt).filter_by(
            revision_id=identity["revision_id"],
            file_id=identity["file_id"],
            input_key=data_key,
            configuration_hash=digest,
        )
    )
    if row is not None and row.status == "completed":
        return row, True
    fields = {
        key: identity[key]
        for key in (
            "revision_id",
            "file_id",
            "file_name",
            "file_format",
            "source_version",
        )
    }
    if row is None:
        row = ProfileAttempt(
            **fields,
            input_key=data_key,
            configuration_hash=digest,
            status="running",
            started_at=now(),
        )
        session.add(row)
    row.started_at = now()
    row.finished_at = None
    row.status = "running"
    row.error_code = None
    row.file_sha256 = data_key if path else None
    row.report = None
    session.commit()
    try:
        if acquire_error:
            raise acquire_error
        outcome = runner(
            path,
            identity["file_format"],
            configuration,
            declared_bytes=identity.get("declared_bytes"),
            acquisition_seconds=acquisition_seconds,
        )
        row.report = CompletedProfile.model_validate(outcome).model_dump(mode="json")
    except KeyboardInterrupt:
        row.status, row.error_code = "interrupted", "operator_interrupt"
    except ProfileFailure as error:
        row.status, row.error_code = "failed", error.code
    except Exception:
        row.status, row.error_code = "failed", "worker_failed"
    else:
        row.status = "completed"
    row.finished_at = now()
    session.commit()
    return row, False


def profiles_for(connection, source, record_id):
    current = current_row(connection, source, record_id)
    if current is None:
        return None
    rows = connection.execute(
        PUBLIC_ATTEMPTS,
        {"dataset_id": current.dataset_id, "revision_id": current.revision_id},
    ).mappings()
    files = []
    for row in rows:
        data = dict(row)
        if (
            row.revision_id != current.revision_id
            or current.license_status != "declared"
            or current.canonical.get("access") != "open"
        ):
            data["status"], data["report"] = "stale", None
        elif row.status != "completed":
            data["report"] = None
        files.append(ProfileFile.model_validate(data))
    return ProfileList(files=files)
