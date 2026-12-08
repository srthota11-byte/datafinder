import httpx
import pytest
from sqlalchemy import inspect, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from datafinder.ingest import ingest, source_writer, summary
from datafinder.providers import Limits
from datafinder.schema import Attempt, Checkpoint, Dataset, File, Revision


def run_fixture(engine, scope, timing, lists, details, *, resume=False, limits=None):
    if limits is None:
        limits = Limits(pages=2, page_size=5)

    def handler(request):
        assert request.url.host == "api.figshare.com"
        if request.url.path == "/v2/articles":
            return httpx.Response(200, json=lists[int(request.url.params["page"])])
        source_id = int(request.url.path.rsplit("/", 1)[1])
        value = details[source_id]
        if isinstance(value, BaseException):
            raise value
        if isinstance(value, int):
            return httpx.Response(value, text="private person@example.org")
        return httpx.Response(200, json=value)

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        return ingest(
            engine,
            "figshare",
            scope,
            limits,
            client,
            resume=resume,
            network_factory=timing.network,
        )


def revision_state(engine):
    with Session(engine) as session:
        return session.execute(
            select(
                Dataset.id,
                Dataset.source,
                Dataset.source_id,
                Revision.id,
                Revision.ordinal,
                Revision.content_hash,
                Revision.canonical,
                Revision.evidence,
            )
            .join(Revision)
            .order_by(Dataset.source_id, Revision.ordinal)
        ).all()


def test_clean_migration_uniqueness_foreign_keys_and_vector(engine):
    with engine.connect() as connection:
        assert (
            connection.scalar(text("SELECT version_num FROM alembic_version")) == "0005"
        )
        assert connection.scalar(
            text("SELECT extversion FROM pg_extension WHERE extname = 'vector'")
        )
        assert set(inspect(connection).get_table_names()) == {
            "alembic_version",
            "checkpoints",
            "datasets",
            "revisions",
            "revision_files",
            "ingestion_runs",
            "outcomes",
            "request_attempts",
            "field_audits",
            "harvest_queues",
            "revision_embeddings",
            "profile_attempts",
            "profile_grants",
        }
    with Session(engine) as session:
        session.add_all(
            [
                Dataset(source="zenodo", source_id="9"),
                Dataset(source="figshare", source_id="9"),
            ]
        )
        session.commit()
        session.add(Dataset(source="zenodo", source_id="9"))
        with pytest.raises(IntegrityError):
            session.commit()
        session.rollback()
        session.add(File(revision_id=999, position=1, byte_size=7))
        with pytest.raises(IntegrityError):
            session.commit()


def test_unchanged_replay_and_changed_revisions(engine, figshare, timing):
    listed = {1: [{"id": 101}], 2: []}
    run_fixture(engine, "initial", timing, listed, {101: figshare()})
    initial = revision_state(engine)
    assert len(initial) == 1
    run_fixture(engine, "replay", timing, listed, {101: figshare()})
    assert revision_state(engine) == initial
    run_fixture(
        engine, "changed", timing, listed, {101: figshare(title="Updated metadata")}
    )
    changed = revision_state(engine)
    assert len(changed) == 2
    assert changed[0] == initial[0]
    assert changed[1][0] == initial[0][0]
    assert changed[1][4] == 2
    assert changed[1][5] != changed[0][5]
    assert changed[1][6]["title"] == "Updated metadata"
    with Session(engine) as session:
        assert session.scalars(
            select(File.byte_size).order_by(File.revision_id)
        ).all() == [4, 4]


def test_duplicate_invalid_tenant_failed_detail_and_empty_page(
    engine, figshare, timing
):
    tenant = figshare(
        102, url_public_html="https://tenant.figshare.com/articles/dataset/Fixture/102"
    )
    run_id = run_fixture(
        engine,
        "rejects",
        timing,
        {
            1: [
                {"id": 101},
                {"id": 101},
                {"id": "email@example.org"},
                {"id": 102},
                {"id": 103},
            ],
            2: [],
        },
        {101: figshare(), 102: tenant, 103: 404},
    )
    manifest = summary(engine, "figshare", "rejects")
    assert manifest["counts"] == {
        "accepted": 1,
        "invalid": 1,
        "skipped": 2,
        "failed": 1,
    }
    assert manifest["reasons"] == {
        "duplicate_id": 1,
        "invalid_listing_id": 1,
        "institutional_tenant": 1,
        "http_404": 1,
    }
    assert manifest["http_attempt_denominator"] == 5
    assert manifest["http_non_success_or_unconfirmed"] == 1
    assert manifest["nonempty_committed_pages"] == [1]
    assert "example.org" not in str(manifest)
    with Session(engine) as session:
        assert session.get(Checkpoint, run_id).next_page == 3


@pytest.mark.parametrize(
    ("failure", "reason"),
    [
        (503, "http_503"),
        (KeyboardInterrupt(), "interrupted"),
    ],
)
def test_interrupted_page_recovery_matches_uninterrupted(
    engine, figshare, timing, failure, reason
):
    listed = {1: [{"id": 101}], 2: [{"id": 102}, {"id": 103}]}
    details = {source_id: figshare(source_id) for source_id in (101, 102, 103)}
    run_fixture(engine, "reference", timing, listed, details)
    expected = revision_state(engine)
    with engine.begin() as connection:
        connection.execute(
            text("TRUNCATE ingestion_runs, datasets RESTART IDENTITY CASCADE")
        )
    run_id = run_fixture(engine, "recovery", timing, listed, {**details, 103: failure})
    paused = summary(engine, "figshare", "recovery")
    assert paused["status"] == "paused"
    assert paused["stop_reason"] == reason
    assert paused["next_page"] == 2
    assert paused["listed_outcome_denominator"] == 1
    assert [row[2] for row in revision_state(engine)] == ["101"]
    assert (
        run_fixture(engine, "recovery", timing, listed, details, resume=True) == run_id
    )
    recovered = summary(engine, "figshare", "recovery")
    assert recovered["status"] == "complete"
    assert recovered["counts"]["accepted"] == 3
    assert recovered["http_non_success_or_unconfirmed"] == (3 if failure == 503 else 1)
    assert revision_state(engine) == expected
    assert run_fixture(engine, "recovery", timing, listed, {}, resume=True) == run_id
    assert (
        summary(engine, "figshare", "recovery")["http_attempt_denominator"]
        == recovered["http_attempt_denominator"]
    )


def test_request_budget_is_durable_across_resume(engine, figshare, timing):
    limits = Limits(pages=1, page_size=5, request_cap=2)
    listed = {1: [{"id": 101}, {"id": 102}]}
    details = {101: figshare(), 102: figshare(102)}
    run_fixture(engine, "cap", timing, listed, details, limits=limits)
    run_fixture(engine, "cap", timing, listed, {}, resume=True, limits=limits)
    report = summary(engine, "figshare", "cap")
    assert report["status"] == "blocked"
    assert report["stop_reason"] == "request_cap"
    assert report["http_attempt_denominator"] == 2
    assert report["next_page"] == 1
    assert revision_state(engine) == []
    with Session(engine) as session:
        assert len(session.scalars(select(Attempt)).all()) == 2


def test_writer_lock_rejects_competing_runs(engine):
    with source_writer(engine, "figshare"):
        with pytest.raises(ValueError, match="source_writer_busy"):
            with source_writer(engine, "figshare"):
                pytest.fail("competing writer obtained lock")
        with source_writer(engine, "zenodo"):
            pass
    with source_writer(engine, "figshare"):
        pass
