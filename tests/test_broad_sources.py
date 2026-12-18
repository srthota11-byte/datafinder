import json
from types import SimpleNamespace

import httpx
import pytest
from sqlalchemy import select

from datafinder.broad_sources import (
    POLICIES,
    discovered,
    landing_url,
    reviewed_dataset_license,
)
from datafinder.catalog import SearchParams, search
from datafinder.expansion import expansion
from datafinder.ingest import summary
from datafinder.portability import create_export, selected_records
from datafinder.schema import Dataset, Revision


def review(source_id, identifier=None):
    row = discovered(
        "uci",
        {
            "attributes": {
                "doi": identifier or f"10.24432/fixture{source_id}",
                "state": "findable",
                "url": f"https://archive.ics.uci.edu/dataset/{source_id}",
                "publisher": "UCI Machine Learning Repository",
                "titles": [{"title": f"Metadata test record {source_id}"}],
                "creators": [{"name": "Example Author"}],
                "publicationYear": 2024,
                "rightsList": [
                    {"rightsUri": "https://creativecommons.org/licenses/by/4.0/"}
                ],
            }
        },
        "https://api.datacite.org/dois",
    )
    row["review"] = {
        "result": "page_opened",
        "status": 200,
        "title_match": True,
        "final_url": landing_url("uci", source_id) + "/metadata+test+record",
    }
    return row


def test_reviewed_import_resume_revision_filter_and_export(engine, tmp_path):
    manifest = tmp_path / "review.json"
    first = review("101")
    other = review("102")
    wrong = review("103")
    wrong["review"]["final_url"] = landing_url("uci", "104")
    duplicate = review("104", first["doi"])
    manifest.write_text(json.dumps([first, other, wrong, duplicate]))
    limits = SimpleNamespace(
        pages=4, page_size=1, target=25, refresh=False, request_cap=1, audit_count=0
    )

    def unexpected_request(_request):
        raise AssertionError("A reviewed import must operate offline")

    with httpx.Client(transport=httpx.MockTransport(unexpected_request)) as client:
        run_id = expansion(
            engine,
            "uci",
            "review",
            limits,
            client,
            review_manifest=manifest,
            pause_after_page=1,
        )
        assert summary(engine, "uci", "review")["status"] == "paused"
        first["metadata"]["description"] = "Updated summary."
        modified = json.dumps([first, other, wrong, duplicate])
        original = manifest.read_text()
        manifest.write_text(modified)
        with pytest.raises(ValueError, match="resume_config_mismatch"):
            expansion(engine, "uci", "review", limits, client, review_manifest=manifest)
        manifest.write_text(original)
        assert (
            expansion(engine, "uci", "review", limits, client, review_manifest=manifest)
            == run_id
        )
        assert (
            expansion(engine, "uci", "review", limits, client, review_manifest=manifest)
            == run_id
        )
        report = summary(engine, "uci", "review")
        assert report["status"] == "complete"
        assert report["counts"]["accepted"] == 2
        assert report["counts"]["skipped"] == 1
        assert report["counts"]["invalid"] == 1
        assert report["http_attempt_denominator"] == 0

        manifest.write_text(json.dumps([first]))
        limits.refresh = True
        for scope in ("refresh", "refresh-repeat"):
            expansion(engine, "uci", scope, limits, client, review_manifest=manifest)
    with engine.connect() as conn:
        revisions = conn.scalars(
            select(Revision.ordinal)
            .join(Dataset)
            .where(Dataset.source == "uci", Dataset.source_id == "101")
            .order_by(Revision.ordinal)
        ).all()
        assert revisions == [1, 2]
        assert search(conn, SearchParams(source=["uci"])).total == 2
        filter_values = {"source": ["uci"], "license": ["CC-BY-4.0"]}
        assert search(conn, SearchParams(**filter_values)).total == 0
        assert (
            search(
                conn, SearchParams(**filter_values, include_unknown=["license"])
            ).total
            == 2
        )
        bundle = create_export(conn, selected_records("uci:101", "uci:102"))
        assert bundle.schema_version == 1
        side = bundle.records[0]
        assert side.dataset.description == "Updated summary."
        assert side.dataset.dataset_license["label"] == "CC-BY-4.0"
        assert side.dataset.file_license_evidence is None
        assert side.dataset.access == "unknown"
        assert side.dataset.metadata_reuse_url == POLICIES["uci"][1]
        assert side.profile.status == "missing"
        assert side.profile.selected_file_id is None


def test_dataset_licence_evidence_preserves_conflicts_and_conditional_terms():
    declaration = "Creative Commons Attribution 3.0 Unported (CC-BY-3.0)"
    assert reviewed_dataset_license("pangaea", None, [declaration]) == {
        "label": "CC-BY-3.0",
        "url": "https://creativecommons.org/licenses/by/3.0/",
    }
    assert (
        reviewed_dataset_license("pangaea", None, [declaration, "Moratorium active"])
        is None
    )
    assert (
        reviewed_dataset_license(
            "uci", {"label": "CC-BY-4.0"}, ["This dataset uses CC BY-SA"]
        )
        is None
    )


@pytest.mark.parametrize("source", ["uci", "hydroshare"])
def test_named_grant_profile_badge_matches_detail_and_comparison(
    engine, tmp_path, source
):
    from datetime import UTC, datetime
    from hashlib import sha256

    from fastapi.testclient import TestClient
    from sqlalchemy.orm import Session

    from datafinder.api import create_app
    from datafinder.broad_sources import reviewed_record
    from datafinder.ingest import save_record
    from datafinder.loading import Attribution, LoadingGrant
    from datafinder.profile_contract import ParseOptions
    from datafinder.profile_runtime import parse_staged
    from datafinder.schema import ProfileAttempt, ProfileGrant

    id = "101" if source == "uci" else "a" * 32
    if source == "uci":
        candidate = review(id)
    else:
        identifier = f"10.4211/hs.{id}"
        candidate = discovered(
            source,
            {
                "attributes": {
                    "doi": identifier,
                    "state": "findable",
                    "url": landing_url(source, id),
                    "publisher": "HydroShare",
                    "titles": [{"title": "Metadata test record"}],
                    "creators": [{"name": "Example Author"}],
                    "publicationYear": 2024,
                }
            },
            "https://api.datacite.org/dois",
        )
        candidate["review"] = {
            "result": "page_opened",
            "status": 200,
            "title_match": True,
            "final_url": candidate["url"],
        }
    _, canonical, evidence, revision_hash = reviewed_record(source, candidate)
    path = tmp_path / "sample.csv"
    path.write_bytes(b"rainfall\n0\n2\n")
    checksum = sha256(path.read_bytes()).hexdigest()
    options = ParseOptions()
    report = parse_staged(path, "csv", options)
    now = datetime.now(UTC)
    file_id = "reviewed-csv"
    with Session(engine) as session, session.begin():
        revision = save_record(session, canonical, evidence, revision_hash)
        attempt = ProfileAttempt(
            revision_id=revision,
            file_id=file_id,
            file_name=path.name,
            file_format="csv",
            source_version="v1",
            configuration_hash="a" * 64,
            input_key=checksum,
            file_sha256=checksum,
            status="completed",
            started_at=now,
            finished_at=now,
            report=report.model_dump(mode="json"),
        )
        session.add(attempt)
        session.flush()
        attempt_id = attempt.id

    grant = LoadingGrant(
        attribution=Attribution(
            source=source,
            record_id=id,
            source_landing=canonical["canonical_url"],
            version_doi=canonical["identifiers"]["doi"],
            attribution="Example Author",
            license_id="CC-BY-4.0",
            license_url="https://creativecommons.org/licenses/by/4.0/",
            scope="named_public_file_in_versioned_record",
            approved_on=now.date(),
        ),
        options=options,
        checksum_sha256=checksum,
        verification="bounded_worker",
    )
    with TestClient(create_app(engine)) as client:

        def verify(available, status):
            search = client.get("/v1/datasets", params={"source": source}).json()[
                "items"
            ][0]
            detail = client.get(f"/v1/datasets/{source}/{id}/profiles").json()["files"][
                0
            ]
            comparison = client.get(
                "/v1/portability",
                params={
                    "left": f"{source}:{id}",
                    "left_file": file_id,
                    "right": "zenodo:755",
                },
            ).json()["records"][0]
            assert search["profile_available"] is available
            assert (
                search["access"] == "unknown"
                and search["file_license_evidence"] is None
            )
            assert detail["status"] == comparison["profile"]["status"] == status
            assert (
                bool(detail["report"])
                == bool(comparison["profile"]["loader"])
                == available
            )

        verify(False, "stale")
        with Session(engine) as session, session.begin():
            session.add(
                ProfileGrant(
                    attempt_id=attempt_id, attestation=grant.model_dump(mode="json")
                )
            )
        verify(True, "completed")
        with Session(engine) as session, session.begin():
            stored = session.get(ProfileGrant, attempt_id)
            stored.attestation = grant.model_copy(
                update={"checksum_sha256": "b" * 64}
            ).model_dump(mode="json")
        verify(False, "stale")
        with Session(engine) as session, session.begin():
            stored = session.get(ProfileGrant, attempt_id)
            stored.attestation = grant.model_dump(mode="json")
            save_record(
                session, {**canonical, "title": "New revision"}, evidence, "d" * 64
            )
        verify(False, "stale")
