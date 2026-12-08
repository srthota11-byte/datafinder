"""Bounded OAI discovery, durable queues, and metadata-only expansion."""

import argparse
import hashlib
import json
import re
import time
from collections import Counter
from datetime import date, datetime, timedelta
from pathlib import Path
from xml.etree.ElementTree import ParseError

import httpx
from defusedxml import ElementTree
from defusedxml.common import DefusedXmlException
from sqlalchemy import select
from sqlalchemy.orm import Session

from .__main__ import USER_AGENT, emit
from .audit import check_detail
from .canonical import Rejection, clean, figshare_url, normalize, record_id
from .ingest import (
    RequestJournal,
    process_rows,
    run_audit,
    save_record,
    source_writer,
    summary,
    utc_now,
)
from .providers import Limits, Network, PROVIDERS, REQUEST_TIMEOUT, RequestFailure
from .schema import Checkpoint, Dataset, HarvestQueue, Outcome, Run, engine_for

OAI = "{http://www.openarchives.org/OAI/2.0/}"
DATACITE = "{http://datacite.org/schema/kernel-4}"
ADAPTER_VERSION = 1
DISCOVERY_PAGES = 16
WINDOWS = (
    "2023-02-01",
    "2023-09-01",
    "2024-04-01",
    "2025-02-01",
    "2025-09-01",
    "2026-05-01",
)
ZENODO_RESERVE = ("2022-06-01", "2024-11-01")
RUN_LIMITS = Limits(request_cap=120)
SOURCES = {
    "zenodo": (
        "https://zenodo.org/oai2d",
        "ListRecords",
        "oai_datacite",
        "openaire_data",
        "oai:zenodo.org:",
    ),
    "figshare": (
        "https://api.figshare.com/v2/oai",
        "ListIdentifiers",
        "oai_dc",
        "item_type_3",
        "oai:figshare.com:article/",
    ),
}
ACCESS = {
    "info:eu-repo/semantics/openAccess": "open",
    "info:eu-repo/semantics/embargoedAccess": "embargoed",
    "info:eu-repo/semantics/restrictedAccess": "restricted",
    "info:eu-repo/semantics/closedAccess": "closed",
}
ACCESS.update(
    {
        f"http://purl.org/coar/access_right/{code}": state
        for code, state in {
            "c_abf2": "open",
            "c_f1cf": "embargoed",
            "c_16ec": "restricted",
            "c_14cb": "closed",
        }.items()
    }
)


def decode_xml(payload):
    try:
        return ElementTree.fromstring(
            bytes(payload), forbid_dtd=True, forbid_entities=True, forbid_external=True
        )
    except (ParseError, DefusedXmlException, RecursionError):
        raise RequestFailure("invalid_oai_xml") from None


def text_at(element, path):
    return element.findtext("/".join(DATACITE + node for node in path.split("/")))


def children_at(element, path):
    return element.findall("/".join(DATACITE + node for node in path.split("/")))


def fingerprint(value):
    return hashlib.sha256(
        json.dumps(
            value, sort_keys=True, ensure_ascii=False, separators=(",", ":")
        ).encode()
    ).hexdigest()


def map_zenodo(element, source_id):
    item = element.find(f"{OAI}metadata//{DATACITE}resource")
    if item is None:
        raise Rejection("missing_datacite")
    kind = item.find(DATACITE + "resourceType")
    if kind is None or kind.get("resourceTypeGeneral") != "Dataset":
        raise Rejection("wrong_dataset_type")
    descriptions = children_at(item, "descriptions/description")
    description = " ".join(
        row.text
        for row in descriptions
        if row.text and row.get("descriptionType") == "Abstract"
    )
    rights = children_at(item, "rightsList/rights")
    grants = [
        row
        for row in rights
        if row.get("rightsURI") not in ACCESS
        and (row.get("rightsIdentifier") or row.text)
    ]
    stated = next(
        (row.get("rightsURI") for row in rights if row.get("rightsURI") in ACCESS), None
    )
    license_evidence = (
        {
            "id": grants[0].get("rightsIdentifier") or grants[0].text,
            "url": grants[0].get("rightsURI"),
        }
        if grants
        else None
    )
    concept = next(
        (
            row.text
            for row in children_at(item, "relatedIdentifiers/relatedIdentifier")
            if row.get("relationType") == "IsVersionOf"
            and row.get("relatedIdentifierType") == "DOI"
        ),
        None,
    )
    match = re.fullmatch(
        r"10\.5281/zenodo\.([1-9][0-9]{0,19})", concept or "", re.IGNORECASE
    )
    dates = {
        node.get("dateType"): node.text for node in children_at(item, "dates/date")
    }
    raw = {
        "id": source_id,
        "conceptrecid": match.group(1) if match else None,
        "conceptdoi": concept,
        "doi": text_at(item, "identifier"),
        "created": dates.get("Created"),
        "updated": dates.get("Updated"),
        "metadata": {
            "resource_type": {"type": "dataset"},
            "title": text_at(item, "titles/title"),
            "description": description,
            "creators": [
                {"name": text_at(row, "creatorName")}
                for row in children_at(item, "creators/creator")
            ],
            "publisher": text_at(item, "publisher"),
            "publication_date": dates.get("Issued") or text_at(item, "publicationYear"),
            "version": text_at(item, "version"),
            "keywords": [row.text for row in children_at(item, "subjects/subject")],
            "license": license_evidence,
            "access_right": ACCESS.get(stated),
        },
    }
    canonical, evidence, _ = normalize("zenodo", source_id, raw)
    if stated:
        canonical["access_evidence"]["datacite_rights_uri"] = stated
        evidence["access_evidence"]["value"] = canonical["access_evidence"]
    language = clean(text_at(item, "language"))
    if language and re.fullmatch(r"[A-Za-z]{2,3}(?:-[A-Za-z0-9]{2,8})*", language):
        canonical["language"] = language
        evidence["language"] = {"path": "language", "value": language}
    paths = {
        "title": "titles/title",
        "description": "descriptions/description[Abstract]",
        "creators": "creators/creator/creatorName",
        "publisher": "publisher",
        "dates": "dates/date and publicationYear",
        "version": "version",
        "tags": "subjects/subject",
        "license": "rightsList/rights",
        "access": "rightsList/rights/@rightsURI",
        "access_evidence": "rightsList/rights/@rightsURI",
        "identifiers": "identifier, relatedIdentifiers/relatedIdentifier[IsVersionOf]",
        "canonical_url": "OAI header identifier (derived published URL)",
    }
    for key, item_evidence in evidence.items():
        item_evidence["path"] = "OAI DataCite: " + paths.get(key, item_evidence["path"])
    return [canonical, evidence, fingerprint(canonical)]


def discover(network, source, first, last, target):
    endpoint, verb, prefix, set_name, id_prefix = SOURCES[source]
    lower, upper = f"{first}T00:00:00Z", f"{last}T23:59:59Z"
    initial = {
        "verb": verb,
        "metadataPrefix": prefix,
        "set": set_name,
        "from": lower,
        "until": upper,
    }
    restarts = 0
    for replay in range(2):
        entries, seen, tokens = [], set(), set()
        counts = Counter()
        params = initial
        for page in range(1, DISCOVERY_PAGES + 1):
            try:
                root = network.get(
                    endpoint, page, "oai", params=params, decoder=decode_xml
                )
            except RequestFailure as error:
                if (
                    params is not initial
                    and source == "zenodo"
                    and error.code == "http_422"
                ):
                    restarts += 1
                    break
                raise
            if root.tag != OAI + "OAI-PMH":
                raise RequestFailure("not_oai_document")
            error = root.find(OAI + "error")
            if error is not None:
                code = error.get("code")
                if code == "badResumptionToken" and params is not initial:
                    restarts += 1
                    break
                if code == "noRecordsMatch" and params is initial:
                    return entries, {
                        "pages": page,
                        "token_replays": restarts,
                        "stop": "feed_end",
                        **counts,
                    }
                raise RequestFailure("oai_provider_error")
            listing = root.find(OAI + verb)
            if listing is None:
                raise RequestFailure("missing_oai_listing")
            nodes = listing.findall(
                OAI + ("record" if source == "zenodo" else "header")
            )
            for node in nodes:
                header = node.find(OAI + "header") if source == "zenodo" else node
                if header is None:
                    counts["invalid_header"] += 1
                    continue
                identifier = header.findtext(OAI + "identifier", "")
                source_id = (
                    record_id(identifier.removeprefix(id_prefix))
                    if identifier.startswith(id_prefix)
                    else None
                )
                stamp = header.findtext(OAI + "datestamp", "")
                if source_id is None or not re.fullmatch(
                    r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ", stamp
                ):
                    counts["invalid_header"] += 1
                    continue
                if not lower <= stamp <= upper:
                    counts["out_of_window"] += 1
                    continue
                if source_id in seen:
                    counts["duplicate_header"] += 1
                    continue
                seen.add(source_id)
                entry = {
                    "id": source_id,
                    "datestamp": stamp,
                    "deleted": header.get("status") == "deleted",
                }
                if (
                    source == "figshare"
                    and not entry["deleted"]
                    and "item_type_3"
                    not in [member.text for member in header.findall(OAI + "setSpec")]
                ):
                    entry["rejection"] = "wrong_oai_set"
                if source == "zenodo" and not entry["deleted"]:
                    try:
                        entry["record"] = map_zenodo(node, source_id)
                    except Rejection as rejected:
                        entry["rejection"] = str(rejected)
                entries.append(entry)
                if len(entries) == target:
                    return entries, {
                        "pages": page,
                        "token_replays": restarts,
                        "stop": "target",
                        **counts,
                    }
            token = (listing.findtext(OAI + "resumptionToken") or "").strip()
            if not token:
                return entries, {
                    "pages": page,
                    "token_replays": restarts,
                    "stop": "feed_end",
                    **counts,
                }
            if token in tokens or len(token) > 8192:
                raise RequestFailure("invalid_oai_token")
            tokens.add(token)
            params = {"verb": verb, "resumptionToken": token}
        else:
            return entries, {
                "pages": DISCOVERY_PAGES,
                "token_replays": restarts,
                "stop": "page_cap",
                **counts,
            }
    raise RequestFailure("oai_token_expired_twice", transient=True)


def discover_figshare_rest(network, first, last, target):
    lower, upper = f"{first}T00:00:00Z", f"{last}T23:59:59Z"
    since = (
        (datetime.fromisoformat(lower) - timedelta(seconds=1))
        .isoformat()
        .replace("+00:00", "Z")
    )
    seen = set()
    entries = []
    counts = Counter()
    latest = lower
    for page in range(1, 11):
        params = {
            "item_type": 3,
            "published_since": since,
            "order": "published_date",
            "order_direction": "asc",
            "page_size": 100,
            "page": page,
        }
        rows = network.get(
            PROVIDERS["figshare"].base, page, "dated_list", params=params
        )
        if not isinstance(rows, list) or len(rows) > 100:
            raise RequestFailure("invalid_dated_listing")
        if not rows:
            return entries, {"pages": page, "stop": "feed_end", **counts}
        for row in rows:
            counts["seen_rows"] += 1
            if not isinstance(row, dict):
                counts["invalid_listing_row"] += 1
                continue
            source_id = record_id(row.get("id"))
            stamp = row.get("published_date")
            if (
                source_id is None
                or not isinstance(stamp, str)
                or not re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ", stamp)
            ):
                counts["invalid_listing_row"] += 1
                continue
            if source_id in seen:
                counts["duplicate_listing_id"] += 1
                continue
            seen.add(source_id)
            if stamp < lower:
                counts["out_of_window"] += 1
                continue
            if stamp < latest:
                raise RequestFailure("dated_listing_out_of_order")
            latest = stamp
            if stamp > upper:
                return entries, {"pages": page, "stop": "upper_bound", **counts}
            if row.get("defined_type") != 3:
                counts["wrong_listing_type"] += 1
                continue
            try:
                figshare_url(row.get("url_public_html"), source_id)
            except Rejection as rejected:
                counts[f"listing_{str(rejected)}"] += 1
                continue
            entries.append({"id": source_id, "datestamp": stamp, "deleted": False})
            if len(entries) == target:
                return entries, {"pages": page, "stop": "target", **counts}
    return entries, {"pages": 10, "stop": "page_cap", **counts}


def withdrawal(session, source, entry):
    if source != "figshare":
        return "unsupported_withdrawal_signal"
    source_id = entry["id"]
    if (
        session.scalar(select(Dataset.id).filter_by(source=source, source_id=source_id))
        is None
    ):
        return "withdrawal_no_prior"
    canonical = {
        "source": source,
        "source_id": source_id,
        "files": None,
        "withdrawal": {
            "evidence": "oai_deleted_header",
            "datestamp": entry["datestamp"],
        },
    }
    save_record(session, canonical, canonical["withdrawal"], fingerprint(canonical))
    return "confirmed_withdrawal"


def audit_expansion(source, source_id, raw, canonical):
    checks = check_detail(source, source_id, raw, canonical)
    try:
        detail, _, _ = normalize(source, source_id, raw)
    except Rejection:
        return {**checks, "rest_eligibility": "rejected"}
    checks["format"] = (
        "match"
        if canonical["files"] == detail["files"] and canonical["files"]
        else "not_supplied_by_oai"
        if source == "zenodo" and detail["files"]
        else "unknown"
        if not canonical["files"] and not detail["files"]
        else "mismatch"
    )
    checks["license_scope"] = (
        "record_declaration" if canonical["license"] else "unknown"
    )
    if source == "zenodo" and not canonical["files"] and detail["files"]:
        checks["file_bytes"] = "not_supplied_by_oai"
    return checks


def harvest(
    engine,
    source,
    beginning,
    client,
    *,
    target=90,
    audit_count=2,
    network_factory=Network,
    figshare_rest=False,
):
    if not 1 <= target <= 90 or not 0 <= audit_count <= 2:
        raise ValueError("invalid_harvest_limits")
    first = date.fromisoformat(beginning)
    last = (first + timedelta(days=13)).isoformat()
    if figshare_rest and source != "figshare":
        raise ValueError("figshare_rest_requires_figshare")
    scope = f"phase2b-rest-{beginning}" if figshare_rest else f"phase2b-{beginning}"
    provider = PROVIDERS[source]
    config = {
        "adapter_version": ADAPTER_VERSION,
        "from": beginning,
        "until": last,
        "details": provider.base,
        "set": SOURCES[source][3],
        "endpoint": SOURCES[source][0],
        "target": target,
        "request_cap": 120,
        "audit_count": audit_count,
    }
    if figshare_rest:
        config.update(
            endpoint=provider.base, set=None, mechanism="published_since_ascending"
        )
    # A distinct scope for each immutable window bounds retries and resumes.
    with source_writer(engine, source) as session:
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
            return scope
        checkpoint = session.get(Checkpoint, run.id)
        network = network_factory(
            client, provider.pace, RequestJournal(session, run, RUN_LIMITS)
        )
        queue = session.get(HarvestQueue, run.id)
        start = time.monotonic()
        run.status, run.stop_reason = "running", None
        session.commit()
        try:
            if queue is None:
                entries, stats = (
                    discover_figshare_rest(network, beginning, last, target)
                    if figshare_rest
                    else discover(network, source, beginning, last, target)
                )
                queue = HarvestQueue(run_id=run.id, entries=entries, statistics=stats)
                session.add(queue)
                session.commit()
            while checkpoint.next_page <= len(queue.entries):
                position = checkpoint.next_page
                entry = queue.entries[position - 1]
                source_id = entry["id"]
                outcome = Outcome(
                    run_id=run.id, page=position, position=1, source_id=source_id
                )
                if entry["deleted"]:
                    outcome.status, outcome.reason = (
                        "skipped",
                        withdrawal(session, source, entry),
                    )
                    session.add(outcome)
                elif entry.get("rejection"):
                    outcome.status, outcome.reason = "invalid", entry["rejection"]
                    session.add(outcome)
                elif source == "zenodo":
                    outcome.status = "accepted"
                    outcome.revision_id = save_record(session, *entry["record"])
                    session.add(outcome)
                else:
                    process_rows(
                        [entry],
                        provider,
                        network,
                        session,
                        run.id,
                        position,
                        set(),
                        stop_on_denial=True,
                    )
                checkpoint.next_page += 1
                checkpoint.stop = checkpoint.next_page > len(queue.entries)
                session.commit()
            run_audit(
                provider,
                network,
                session,
                run,
                audit_count,
                compare=audit_expansion,
                stop_on_denial=True,
            )
        except (RequestFailure, KeyboardInterrupt) as exc:
            session.rollback()
            run.stop_reason = (
                exc.code if isinstance(exc, RequestFailure) else "interrupted"
            )
            run.status = (
                "paused"
                if not isinstance(exc, RequestFailure) or exc.transient
                else "blocked"
            )
        else:
            run.status = "complete"
        run.elapsed_seconds += time.monotonic() - start
        run.stopped_at = utc_now()
        session.commit()
    return scope


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", choices=SOURCES)
    parser.add_argument("--live", required=True, action="store_true")
    parser.add_argument("--window", choices=WINDOWS + ZENODO_RESERVE, action="append")
    parser.add_argument("--figshare-rest", action="store_true")
    args = parser.parse_args()
    if args.figshare_rest and args.source != "figshare":
        parser.error("--figshare-rest requires figshare")
    if args.source == "figshare" and set(args.window or []) & set(ZENODO_RESERVE):
        parser.error("reserve windows are defined only for Zenodo")
    engine = engine_for()
    if engine.url.database != "datafinder_phase2b":
        parser.error("live harvest requires the disposable datafinder_phase2b database")
    failures = 0
    with httpx.Client(
        headers={"User-Agent": USER_AGENT, "Accept-Encoding": "identity"},
        timeout=REQUEST_TIMEOUT,
    ) as client:
        for window in dict.fromkeys(args.window or WINDOWS):
            scope = harvest(
                engine,
                args.source,
                window,
                client,
                figshare_rest=args.figshare_rest,
                target=70 if window in ZENODO_RESERVE else 90,
            )
            report = summary(engine, args.source, scope)
            failures += report["status"] != "complete"
            with Session(engine) as session:
                queue = session.scalar(
                    select(HarvestQueue)
                    .join(Run)
                    .filter_by(source=args.source, scope=scope)
                )
                report["discovery"] = queue.statistics if queue else None
            emit(report, Path(f".local/{scope}-{args.source}.json"))
            if report["stop_reason"] in {"http_401", "http_403"}:
                break
    engine.dispose()
    return int(failures > 0)


if __name__ == "__main__":
    raise SystemExit(main())
