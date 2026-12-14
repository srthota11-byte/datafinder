"""Bounded, checkpointed metadata-only catalog expansion."""

import hashlib
import json
import re
import time
from urllib.parse import quote

from sqlalchemy import select

from .broad_sources import POLICIES as BROAD_POLICIES
from .broad_sources import reviewed_record
from .canonical import DatasetMetadata, Rejection
from .expansion_sources import (
    DRYAD_BASE,
    MAPPERS,
    OPENML_BASE,
    PACES,
    POLICIES,
    catalog_dois,
    page_rows,
)
from .ingest import RequestJournal, save_record, source_writer, utc_now
from .providers import Network, RequestFailure
from .schema import Audit, Checkpoint, Outcome, Revision, Run
from .source_ids import valid_id

TARGETS = {
    "dryad": 250,
    "openml": 250,
    "worldbank": 200,
    "nasa": 150,
    "gbif": 150,
    **dict.fromkeys(BROAD_POLICIES, 30),
}


def canonicalize(source, raw, endpoint):
    source_id, fields = MAPPERS[source](raw)
    if not fields["title"]:
        raise Rejection("missing_title")
    basis, terms = POLICIES[source]
    dataset_license = fields.pop("dataset_license", None)
    citation = fields.pop("citation", None)
    metadata = DatasetMetadata(
        source=source, source_id=source_id, metadata_reuse=basis, **fields
    ).model_dump()
    metadata.update(
        dataset_license=dataset_license,
        citation=citation,
        metadata_reuse_url=terms,
        record_kind={"worldbank": "indicator", "nasa": "collection"}.get(
            source, "dataset"
        ),
    )
    evidence = {
        "endpoint": endpoint,
        "metadata_reuse_url": terms,
        "metadata_only": True,
    }
    if source == "dryad":
        metadata["citation"] = ": ".join(
            filter(
                None,
                (
                    ", ".join(metadata["creators"] or []),
                    metadata["title"],
                    metadata["identifiers"]["doi"],
                ),
            )
        )
    fingerprint = hashlib.sha256(
        json.dumps(metadata, sort_keys=True, ensure_ascii=False).encode()
    ).hexdigest()
    return source_id, metadata, evidence, fingerprint


def expansion(
    engine,
    source,
    scope,
    limits,
    client,
    *,
    pause_after_page=None,
    network_factory=Network,
    review_manifest=None,
):
    from .freeze import catalog_rows

    config = {**vars(limits), "mapper": 1}
    reviewed = None
    if review_manifest is not None:
        manifest = review_manifest.read_bytes()
        config["review_manifest"] = hashlib.sha256(manifest).hexdigest()
        reviewed = json.loads(manifest)
        if (
            not isinstance(reviewed, list)
            or len(reviewed) > limits.pages * limits.page_size
        ):
            raise ValueError("invalid_review_manifest")
    with source_writer(engine, "expansion") as session:
        run = session.scalar(select(Run).filter_by(source=source, scope=scope))
        if run is None:
            run = Run(source=source, scope=scope, config=config)
            session.add(run)
            session.flush()
            session.add(Checkpoint(run_id=run.id))
            session.commit()
        elif run.config != config:
            raise ValueError("resume_config_mismatch")
        elif run.status == "complete":
            return run.id

        checkpoint = session.get(Checkpoint, run.id)
        existing = list(catalog_rows(session))
        identities = {(row.source, row.source_id) for row in existing}
        doi_owner = {
            doi: (row.source, row.source_id)
            for row in existing
            for doi in catalog_dois(row.canonical)
        }
        title_owner = {
            re.sub(r"[\W_]+", "", row.canonical["title"].casefold()): (
                row.source,
                row.source_id,
            )
            for row in existing
        }
        seen = set(session.scalars(select(Outcome.source_id).filter_by(run_id=run.id)))
        target = limits.target
        added = len([pair for pair in identities if pair[0] == source])
        network = network_factory(
            client, PACES.get(source, 1.2), RequestJournal(session, run, limits)
        )
        started = time.monotonic()
        run.status, run.stop_reason = "running", None
        session.commit()
        try:
            while not checkpoint.stop:
                page = checkpoint.next_page
                if pause_after_page is not None and page > pause_after_page:
                    raise KeyboardInterrupt
                if reviewed is None:
                    rows, endpoint = page_rows(
                        source, network, page, limits.page_size, limits.query
                    )
                else:
                    start = (page - 1) * limits.page_size
                    rows, endpoint = reviewed[start : start + limits.page_size], None
                if not isinstance(rows, list) or len(rows) > limits.page_size:
                    raise RequestFailure("invalid_listing")
                candidates = []
                for position, raw in enumerate(rows, 1):
                    record_endpoint = endpoint
                    if not isinstance(raw, dict):
                        candidates.append((position, None, "invalid_listing_row"))
                        continue
                    try:
                        if getattr(limits, "details", False):
                            raw, record_endpoint = openml_detail(
                                network, page, raw, identities, limits.query
                            )
                        item = (
                            canonicalize(source, raw, record_endpoint)
                            if reviewed is None
                            else reviewed_record(source, raw)
                        )
                    except Rejection as error:
                        candidates.append((position, None, str(error)))
                    except (KeyError, TypeError, AttributeError):
                        if reviewed is None:
                            raise
                        candidates.append(
                            (position, None, "invalid_review_manifest_row")
                        )
                    else:
                        candidates.append((position, item, None))
                for position, item, reason in candidates:
                    if added >= target and not limits.refresh:
                        break
                    result = Outcome(
                        run_id=run.id,
                        page=page,
                        position=position,
                        status="invalid",
                        reason=reason,
                    )
                    if item:
                        source_id, metadata, evidence, fingerprint = item
                        result.source_id = source_id
                        identity = (source, source_id)
                        doi = metadata["identifiers"].get("doi")
                        title_key = re.sub(r"[\W_]+", "", metadata["title"].casefold())
                        matched = doi_owner.get(doi) if doi else None
                        possible = title_owner.get(title_key)
                        if source_id in seen:
                            result.status, result.reason = "skipped", "duplicate_in_run"
                        elif matched and matched != identity:
                            result.status, result.reason = (
                                "skipped",
                                "exact_doi_overlap",
                            )
                            result.match_evidence = {
                                "match": list(matched),
                                "doi": doi,
                                "source_url": metadata["canonical_url"],
                            }
                        elif identity not in identities and limits.refresh:
                            result.status, result.reason = (
                                "skipped",
                                "outside_refresh_roster",
                            )
                        elif possible and identity not in identities:
                            result.status, result.reason = (
                                "skipped",
                                "uncertain_title_overlap",
                            )
                            result.match_evidence = {
                                "match": list(possible),
                                "source_url": metadata["canonical_url"],
                            }
                        elif identity in identities and not limits.refresh:
                            result.status, result.reason = (
                                "skipped",
                                "existing_source_id",
                            )
                        else:
                            result.revision_id = save_record(
                                session, metadata, evidence, fingerprint
                            )
                            result.status, result.reason = (
                                "accepted",
                                "existing_identity"
                                if identity in identities
                                else "net_new",
                            )
                            added += identity not in identities
                            identities.add(identity)
                            title_owner[title_key] = identity
                            if doi:
                                doi_owner[doi] = identity
                        seen.add(source_id)
                    session.add(result)
                checkpoint.next_page += 1
                checkpoint.stop = (
                    not rows
                    or page >= limits.pages
                    or (added >= target and not limits.refresh)
                )
                session.commit()
            if source == "dryad" and limits.audit_count:
                audit_dryad(session, run, network, limits.audit_count)
        except (RequestFailure, KeyboardInterrupt) as error:
            session.rollback()
            run.stop_reason = (
                "interrupted" if isinstance(error, KeyboardInterrupt) else error.code
            )
            run.status = (
                "paused"
                if isinstance(error, KeyboardInterrupt) or error.transient
                else "blocked"
            )
        else:
            run.status = "complete"
        run.stopped_at = utc_now()
        run.elapsed_seconds += time.monotonic() - started
        session.commit()
        return run.id


def openml_detail(network, page, raw, identities, query):
    source_id = str(raw.get("did", ""))
    if not valid_id("openml", source_id) or ("openml", source_id) not in identities:
        raise Rejection("outside_refresh_roster")
    endpoint = f"{OPENML_BASE}/{source_id}"
    try:
        detail = network.get(endpoint, page, "detail", source_id)
    except RequestFailure as error:
        if error.code == "http_404":
            raise Rejection("detail_unavailable") from None
        raise
    detail = detail.get("data_set_description") if isinstance(detail, dict) else None
    if not isinstance(detail, dict) or str(detail.get("id")) != source_id:
        raise Rejection("invalid_detail_id")
    tags = detail.get("tag")
    if query:
        detail["tag"] = [*(tags if isinstance(tags, list) else []), query]
    return {**raw, **detail}, endpoint


def audit_dryad(session, run, network, limit):
    candidates = session.execute(
        select(Outcome, Revision)
        .join(Revision, Revision.id == Outcome.revision_id)
        .where(Outcome.run_id == run.id)
        .order_by(Outcome.position, Outcome.page)
    ).all()[:limit]
    for outcome, revision in candidates:
        if session.get(Audit, (run.id, revision.id)):
            continue
        previous = revision.canonical
        url = f"{DRYAD_BASE}/{quote('doi:' + previous['identifiers']['doi'], safe='')}"
        raw = network.get(url, outcome.page, "audit", outcome.source_id)
        try:
            _, current, _, _ = canonicalize("dryad", raw, url)
            checks = {
                field: previous[field] == current[field]
                for field in (
                    "title",
                    "canonical_url",
                    "identifiers",
                    "version",
                    "dataset_license",
                    "access_evidence",
                )
            }
        except Rejection as error:
            checks = {"rejection": str(error)}
        session.add(Audit(run_id=run.id, revision_id=revision.id, checks=checks))
        session.commit()
