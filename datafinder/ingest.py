"""Checkpointed page transactions and source-scoped request accounting."""

import time
from collections import Counter
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from .audit import check_detail
from .canonical import normalize, object_or_empty, record_id, Rejection
from .providers import Network, PROVIDERS, RequestFailure
from .schema import Attempt, Audit, Checkpoint, Dataset, File, Outcome, Revision, Run

MAPPER_VERSION = 1
LOCK_NAMESPACE = 1162105158
SOURCE_LOCK_IDS = {"zenodo": 1, "figshare": 2, "expansion": 3}


def utc_now():
    return datetime.now(timezone.utc)


@contextmanager
def source_writer(engine, source):
    # Use a session lock on this dedicated connection across page commits.
    with engine.connect() as connection:
        args = {"namespace": LOCK_NAMESPACE, "source": SOURCE_LOCK_IDS[source]}
        locked = connection.scalar(
            text("SELECT pg_try_advisory_lock(:namespace, :source)"), args
        )
        connection.commit()
        if not locked:
            raise ValueError("source_writer_busy")
        try:
            with Session(connection) as session:
                yield session
        finally:
            if not connection.invalidated:
                connection.rollback()
                connection.execute(
                    text("SELECT pg_advisory_unlock(:namespace, :source)"), args
                )
                connection.commit()


class RequestJournal:
    def __init__(self, session, run, limits):
        self.session = session
        self.run = run
        self.limits = limits

    def cooldown(self, now):
        deadline = self.session.scalar(
            select(func.max(Run.next_request_at)).where(Run.source == self.run.source)
        )
        return (deadline - now).total_seconds() if deadline else 0

    def start(self, page, operation, source_id, now, pace):
        if self.run.request_count >= self.limits.request_cap:
            raise RequestFailure("request_cap")
        self.run.request_count += 1
        self.run.next_request_at = now + timedelta(seconds=pace)
        attempt = Attempt(
            run_id=self.run.id,
            sequence=self.run.request_count,
            page=page,
            operation=operation,
            source_id=source_id,
            started_at=now,
        )
        self.session.add(attempt)
        self.session.commit()
        return attempt

    def finish(self, attempt, result, now, delay):
        attempt.result = result
        if delay:
            remaining = (
                datetime.max.replace(tzinfo=timezone.utc) - now
            ).total_seconds()
            deadline = now + timedelta(seconds=min(delay, remaining - 1))
            self.run.next_request_at = max(self.run.next_request_at, deadline)
        self.session.commit()


def save_record(session, canonical, snapshot, fingerprint):
    source, source_id = canonical["source"], canonical["source_id"]
    dataset = session.scalar(
        select(Dataset).filter_by(source=source, source_id=source_id)
    )
    if dataset is None:
        dataset = Dataset(source=source, source_id=source_id)
        session.add(dataset)
        session.flush()
    latest = session.scalar(
        select(Revision)
        .filter_by(dataset_id=dataset.id)
        .order_by(Revision.ordinal.desc())
        .limit(1)
    )
    if latest and latest.content_hash == fingerprint:
        return latest.id
    revision = Revision(
        dataset_id=dataset.id,
        ordinal=latest.ordinal + 1 if latest else 1,
        content_hash=fingerprint,
        canonical=canonical,
        evidence=snapshot,
    )
    session.add(revision)
    session.flush()
    session.add_all(
        File(revision_id=revision.id, position=position, **file)
        for position, file in enumerate(canonical["files"] or [], start=1)
    )
    return revision.id


def process_page(provider, network, session, run_id, page, page_size, seen):
    rows = provider.page(network, page, page_size)
    return process_rows(rows, provider, network, session, run_id, page, seen)


def process_rows(
    rows, provider, network, session, run_id, page, seen, *, stop_on_denial=False
):
    results = []
    for position, row in enumerate(rows, start=1):
        source_id = record_id(object_or_empty(row).get("id"))
        outcome = Outcome(
            run_id=run_id, page=page, position=position, source_id=source_id
        )
        results.append((outcome, None))
        if source_id is None:
            outcome.status, outcome.reason = "invalid", "invalid_listing_id"
            continue
        if source_id in seen:
            outcome.status, outcome.reason = "skipped", "duplicate_id"
            continue
        seen.add(source_id)
        try:
            detail = provider.detail(network, page, source_id)
            record = normalize(network.journal.run.source, source_id, detail)
        except RequestFailure as error:
            if (
                error.transient
                or error.code == "request_cap"
                or (stop_on_denial and error.code in {"http_401", "http_403"})
            ):
                raise
            outcome.status, outcome.reason = "failed", error.code
        except Rejection as error:
            outcome.reason = str(error)
            outcome.status = (
                "skipped" if outcome.reason == "institutional_tenant" else "invalid"
            )
        else:
            outcome.status = "accepted"
            results[-1] = (outcome, record)
    # Requests have their own journal transactions. No page writes occur until here.
    for outcome, record in results:
        if record:
            outcome.revision_id = save_record(session, *record)
        session.add(outcome)
    return bool(rows)


def run_audit(
    provider,
    network,
    session,
    run,
    audit_count,
    *,
    compare=check_detail,
    stop_on_denial=False,
):
    if not audit_count:
        return
    chosen = session.execute(
        select(Outcome, Revision)
        .join(Revision, Revision.id == Outcome.revision_id)
        .where(Outcome.run_id == run.id)
        .order_by(Outcome.page, Outcome.position)
        .limit(audit_count)
    ).all()
    for outcome, revision in chosen:
        if session.get(Audit, (run.id, revision.id)) is not None:
            continue
        try:
            raw = provider.detail(network, outcome.page, outcome.source_id, audit=True)
        except RequestFailure as error:
            if (
                error.transient
                or error.code == "request_cap"
                or (stop_on_denial and error.code in {"http_401", "http_403"})
            ):
                raise
            checks = {"detail": error.code}
        else:
            checks = compare(run.source, outcome.source_id, raw, revision.canonical)
        session.add(Audit(run_id=run.id, revision_id=revision.id, checks=checks))
        session.commit()


def ingest(
    engine, source, scope, limits, client, *, resume=False, network_factory=Network
):
    provider = PROVIDERS[source]
    config = {
        **limits.model_dump(),
        "query": provider.query(limits.page_size),
        "endpoint": provider.base,
        "mapper_version": MAPPER_VERSION,
        "min_request_spacing_seconds": provider.pace,
    }
    with source_writer(engine, source) as session:
        run = session.scalar(select(Run).filter_by(source=source, scope=scope))
        if run is None:
            if resume:
                raise ValueError("run_not_found")
            run = Run(source=source, scope=scope, config=config)
            session.add(run)
            session.flush()
            session.add(Checkpoint(run_id=run.id))
            session.commit()
        elif not resume:
            raise ValueError("run_exists_use_resume")
        elif run.config != config:
            raise ValueError("resume_config_mismatch")
        elif run.status == "complete":
            return run.id
        checkpoint = session.get(Checkpoint, run.id)
        seen = set(
            session.scalars(
                select(Outcome.source_id).where(
                    Outcome.run_id == run.id, Outcome.source_id.is_not(None)
                )
            )
        )
        network = network_factory(
            client, provider.pace, RequestJournal(session, run, limits)
        )
        started = time.monotonic()
        run.status, run.stop_reason = "running", None
        session.commit()
        try:
            while not checkpoint.stop:
                page = checkpoint.next_page
                nonempty = process_page(
                    provider, network, session, run.id, page, limits.page_size, seen
                )
                checkpoint.next_page += 1
                checkpoint.stop = not nonempty or page >= limits.pages
                session.commit()
            run_audit(provider, network, session, run, limits.audit_count)
        except RequestFailure as error:
            session.rollback()
            run.stop_reason = error.code
            run.status = "paused" if error.transient else "blocked"
        except KeyboardInterrupt:
            session.rollback()
            run.stop_reason = "interrupted"
            run.status = "paused"
        else:
            run.status = "complete"
        run.stopped_at = utc_now()
        run.elapsed_seconds += time.monotonic() - started
        session.commit()
        return run.id


COVERAGE_FIELDS = (
    "canonical_url",
    "title",
    "description",
    "creators",
    "publisher",
    "dates",
    "version",
    "identifiers",
    "tags",
    "subjects",
    "modality",
    "task",
    "byte_size",
    "row_count",
    "documentation",
    "license",
    "access",
    "access_evidence",
    "files",
    "file_size",
    "file_format",
)


def coverage(canonicals):
    counts = dict.fromkeys(COVERAGE_FIELDS, 0)
    for record in canonicals:
        files = record["files"] or []
        availability = {
            **record,
            "access": None if record["access"] == "unknown" else record["access"],
            "file_size": any(file["byte_size"] is not None for file in files),
            "file_format": any(file["format"] for file in files),
        }
        for field in COVERAGE_FIELDS:
            if (
                availability[field] not in (None, "", [], {})
                and availability[field] is not False
            ):
                counts[field] += 1
    return {"denominator": len(canonicals), "populated": counts}


def summary(engine, source, scope):
    with Session(engine) as session, session.begin():
        session.execute(
            text("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
        )
        run = session.scalar(select(Run).filter_by(source=source, scope=scope))
        if run is None:
            raise ValueError("run_not_found")
        checkpoint = session.get(Checkpoint, run.id)
        rows = session.execute(
            select(Outcome, Revision)
            .outerjoin(Revision, Revision.id == Outcome.revision_id)
            .where(Outcome.run_id == run.id)
            .order_by(Outcome.page, Outcome.position)
        ).all()
        counts = dict.fromkeys(("accepted", "invalid", "skipped", "failed"), 0)
        outcomes = []
        canonicals = []
        for outcome, revision in rows:
            counts[outcome.status] += 1
            outcomes.append(
                {
                    "page": outcome.page,
                    "position": outcome.position,
                    "source_id": outcome.source_id,
                    "status": outcome.status,
                    "reason": outcome.reason,
                    "sha256": revision.content_hash if revision else None,
                    **(
                        {"match_evidence": outcome.match_evidence}
                        if outcome.match_evidence
                        else {}
                    ),
                }
            )
            if revision:
                canonicals.append(revision.canonical)
        attempts = [
            {
                "sequence": entry.sequence,
                "page": entry.page,
                "operation": entry.operation,
                "source_id": entry.source_id,
                "result": entry.result,
                "started_at": entry.started_at.isoformat(),
            }
            for entry in session.scalars(
                select(Attempt).filter_by(run_id=run.id).order_by(Attempt.sequence)
            )
        ]
        audits = [
            {
                "source_id": revision.canonical["source_id"],
                "sha256": revision.content_hash,
                "checks": audit.checks,
            }
            for audit, revision in session.execute(
                select(Audit, Revision)
                .join(Revision, Revision.id == Audit.revision_id)
                .where(Audit.run_id == run.id)
                .order_by(Revision.id)
            )
        ]
        return {
            "source": source,
            "scope": scope,
            "configuration": run.config,
            "status": run.status,
            "stop_reason": run.stop_reason,
            "started_at": run.started_at.isoformat(),
            "stopped_at": run.stopped_at.isoformat() if run.stopped_at else None,
            "manifest_generated_at": utc_now().isoformat(),
            "elapsed_seconds": round(run.elapsed_seconds, 3),
            "accepted_per_second": round(counts["accepted"] / run.elapsed_seconds, 3)
            if run.elapsed_seconds
            else None,
            "next_page": checkpoint.next_page,
            "committed_listing_pages": checkpoint.next_page - 1,
            "nonempty_committed_pages": sorted(
                {outcome["page"] for outcome in outcomes}
            ),
            "counts": counts,
            "listed_outcome_denominator": len(rows),
            "reasons": dict(
                Counter(outcome["reason"] for outcome in outcomes if outcome["reason"])
            ),
            "http_attempt_denominator": run.request_count,
            "http_non_success_or_unconfirmed": sum(
                attempt["result"] != "ok" for attempt in attempts
            ),
            "http_attempts_by_operation": dict(
                Counter(attempt["operation"] for attempt in attempts)
            ),
            "coverage": coverage(canonicals),
            "outcomes": outcomes,
            "http_attempts": attempts,
            "audits": audits,
        }
