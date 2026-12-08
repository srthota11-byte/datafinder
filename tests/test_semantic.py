import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from datafinder.api import create_app
from datafinder.embeddings import build
from tests.catalog_fixture import seed
from tests.fake_encoder import FixtureEncoder


@pytest.fixture
def seeded(engine):
    seed(engine)
    return engine


def params(ranker, **changes):
    return {"q": "coastal", "ranker": ranker, **changes}


def hits(client, ranker, **changes):
    response = client.get("/v1/datasets", params=params(ranker, **changes))
    assert response.status_code == 200, response.text
    return response.json()


def ids(page):
    return [entry["source_record_id"] for entry in page["items"]]


def test_disabled_and_unavailable_modes_preserve_identifier_browse_and_lexical(
    seeded, monkeypatch
):
    monkeypatch.delenv("DATAFINDER_SEMANTIC", raising=False)
    with TestClient(create_app(seeded)) as client:
        assert client.get("/v1/capabilities").json()["experimental_rankers"] == []
        assert client.get("/v1/datasets", params=params("semantic")).status_code == 503
        assert client.get("/v1/datasets", params=params("hybrid")).status_code == 503
        assert ids(hits(client, "hybrid", q="101")) == ["101"]
        assert len(ids(hits(client, "semantic", q=""))) == 6
        assert ids(hits(client, "fts"))
    with TestClient(create_app(seeded, encoder=FixtureEncoder())) as client:
        assert client.get("/v1/capabilities").json()["experimental_rankers"] == []
        assert (
            "no current embeddings"
            in client.get("/v1/datasets", params=params("semantic")).json()["detail"]
        )


def test_repeatable_exact_and_rrf_order_and_shared_filters(seeded):
    encoder = FixtureEncoder()
    assert build(seeded, encoder, batch_size=2, max_batches=1)["writes"] == 2
    assert build(seeded, encoder, batch_size=2)["writes"] == 4
    assert build(seeded, encoder)["writes"] == 0
    with TestClient(create_app(seeded, encoder=encoder)) as client:
        assert client.get("/v1/capabilities").json()["experimental_rankers"] == [
            "semantic",
            "hybrid",
        ]
        semantic = hits(client, "semantic")
        assert semantic["total"] == 6
        assert semantic["items"][-1]["source_record_id"] == "104"
        assert semantic["items"][-1]["score"] == pytest.approx(0.8)
        hybrid = hits(client, "hybrid")
        assert hybrid == hits(client, "hybrid")
        assert hybrid["items"][0]["score"] <= 2 / 61 + 1e-15
        assert len(hybrid["items"][0]["match_fields"]) > 1
        assert hybrid["items"][0]["score"] >= hybrid["items"][-1]["score"]
        for ranker in ("semantic", "hybrid"):
            strict = hits(
                client,
                ranker,
                source="figshare",
                license="CC-BY-4.0",
                format="text/csv",
            )
            assert set(ids(strict)) == {"103", "105"}
            permissive = hits(
                client,
                ranker,
                source="figshare",
                license="CC-BY-4.0",
                format="text/csv",
                include_unknown=["license", "format"],
            )
            rows = {entry["source_record_id"]: entry for entry in permissive["items"]}
            assert set(rows) == {"101", "103", "104", "105"}
            assert rows["101"]["unknown_filters"] == ["license", "format"]
            assert rows["104"]["unknown_filters"] == ["license"]


def test_missing_stale_input_and_historical_embeddings(seeded):
    encoder = FixtureEncoder()
    build(seeded, encoder)
    with seeded.begin() as connection:
        # An active model may have a stale hash or only historical data for one record.
        connection.execute(
            text("""
            UPDATE revision_embeddings SET input_hash = 'stale'
            WHERE revision_id IN (
              SELECT r.id FROM revisions r JOIN datasets d ON d.id = r.dataset_id WHERE d.source_id='103'
            )
        """)
        )
        connection.execute(
            text("""
            INSERT INTO revision_embeddings (revision_id, encoder_key, model_revision, input_hash, embedding)
            SELECT old.id, e.encoder_key, e.model_revision,
                encode(sha256(convert_to(datafinder_embedding_text(old.canonical), 'UTF8')), 'hex'), e.embedding
            FROM revisions old
            JOIN datasets d ON d.id=old.dataset_id
            JOIN revisions latest ON latest.dataset_id=d.id AND latest.ordinal=2
            JOIN revision_embeddings e ON e.revision_id=latest.id
            WHERE d.source_id='105' AND old.ordinal=1
        """)
        )
        connection.execute(
            text("""
            DELETE FROM revision_embeddings WHERE revision_id IN (
                SELECT r.id FROM revisions r JOIN datasets d ON d.id=r.dataset_id
                WHERE d.source_id='105' AND r.ordinal=2
            )
        """)
        )
    with TestClient(create_app(seeded, encoder=encoder)) as client:
        assert not {"103", "105"} & set(ids(hits(client, "semantic")))
        assert {"103", "105"} <= set(ids(hits(client, "fts")))
        assert {"103", "105"} <= set(ids(hits(client, "hybrid")))
    assert build(seeded, encoder)["writes"] == 2
    assert build(seeded, encoder)["writes"] == 0


def test_filter_is_applied_before_candidate_limit(seeded, monkeypatch):
    encoder = FixtureEncoder()
    build(seeded, encoder)
    monkeypatch.setattr("datafinder.catalog.CANDIDATE_DEPTH", 2)
    with TestClient(create_app(seeded, encoder=encoder)) as client:
        assert hits(client, "semantic")["total"] == 2
        assert ids(hits(client, "semantic", license="MIT")) == ["106"]
        assert ids(hits(client, "hybrid", license="MIT")) == ["106"]
