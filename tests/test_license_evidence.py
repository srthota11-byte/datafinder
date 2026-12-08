import hashlib
import json

from fastapi.testclient import TestClient

from datafinder.api import create_app
from datafinder.catalog import DETAIL
from datafinder.embeddings import build
from datafinder.ingest import save_record, utc_now
from datafinder.schema import Audit, Run
from sqlalchemy.orm import Session
from tests.catalog_fixture import seed
from tests.fake_encoder import FixtureEncoder


def test_revision_specific_license_status_across_all_rankers(engine):
    seed(engine)
    with engine.connect() as connection:
        rows = {
            source_id: connection.execute(
                DETAIL, {"source": "figshare", "source_id": source_id}
            )
            .mappings()
            .one()
            for source_id in ("102", "103", "104")
        }
    with Session(engine) as session, session.begin():
        run = Run(
            source="figshare", scope="license-review", config={}, started_at=utc_now()
        )
        session.add(run)
        session.flush()
        session.add_all(
            [
                Audit(
                    run_id=run.id,
                    revision_id=rows["103"].revision_id,
                    checks={"license_label": "mismatch"},
                ),
                Audit(
                    run_id=run.id,
                    revision_id=rows["104"].revision_id,
                    checks={"license_label": "not_comparable"},
                ),
                Audit(
                    run_id=run.id,
                    revision_id=rows["102"].revision_id,
                    checks={"license_resolution": "confirmed_contradiction"},
                ),
            ]
        )
    encoder = FixtureEncoder()
    build(engine, encoder)

    def license_hits(client, ranker, include=False):
        params = {
            "q": "coastal",
            "source": "figshare",
            "license": "CC-BY-4.0",
            "ranker": ranker,
        }
        if include:
            params["include_unknown"] = "license"
        result = client.get("/v1/datasets", params=params)
        assert result.status_code == 200, result.text
        return {hit["source_record_id"]: hit for hit in result.json()["items"]}

    with TestClient(create_app(engine, encoder=encoder)) as client:
        for ranker in ("substring", "fts", "semantic", "hybrid"):
            assert set(license_hits(client, ranker)) == {"105"}
            inclusive = license_hits(client, ranker, True)
            assert inclusive["103"]["unknown_filters"] == ["license"]
            assert inclusive["103"]["file_license_evidence"] == {
                "label": "CC BY 4.0",
                "reviewed_id": None,
                "scope": "source record",
            }
        for source_id, status in {
            "102": "confirmed_contradiction",
            "103": "unresolved",
            "104": "non_comparable",
        }.items():
            assert (
                client.get(f"/v1/datasets/figshare/{source_id}").json()[
                    "file_license_status"
                ]
                == status
            )
        with Session(engine) as session, session.begin():
            canonical = {**rows["103"].canonical, "title": "Coastal survey replacement"}
            for file in canonical["files"]:
                file.pop("download_url", None)
            save_record(
                session,
                canonical,
                {},
                hashlib.sha256(json.dumps(canonical).encode()).hexdigest(),
            )
        build(engine, encoder)
        for ranker in ("substring", "fts", "semantic", "hybrid"):
            assert set(license_hits(client, ranker)) == {"103", "105"}
        assert (
            client.get("/v1/datasets/figshare/103").json()["file_license_status"]
            == "declared"
        )
