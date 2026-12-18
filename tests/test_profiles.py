import hashlib
import json
from datetime import date

import httpx
import pyarrow as pa
import pyarrow.parquet as pq
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from datafinder import api
from datafinder.catalog import DETAIL
from datafinder.ingest import save_record
from datafinder.profile_acquire import (
    ApprovedFile,
    ProfileFailure,
    detect_format,
    download,
    stage_fixture,
)
from datafinder.profile_contract import Limits, ParseOptions
from datafinder.profile_runtime import parse_staged
from datafinder.profiles import execute, file_writer
from datafinder.schema import ProfileAttempt
from tests.catalog_fixture import seed

CSV = (
    "temperature,group,personEmail\n"
    "1,alpha,one@example.org\n"
    "1,alpha,one@example.org\n"
    "3,alpha,two@example.org\n"
    "NA,unique-value,three@example.org\n"
    '5,"NA",four@example.org\n'
    "malformed,wide,row,secret-cell\n"
).encode()


@pytest.fixture
def data(tmp_path):
    file = tmp_path / "fixture.csv"
    file.write_bytes(CSV)
    return file


def test_csv_full_known_metrics_and_redaction(data):
    report = parse_staged(data, "csv", ParseOptions(target_column=2))
    m = report.metrics
    value, group, sensitive = m.columns
    assert (m.scope, m.observed_rows, m.observed_columns, m.malformed_rows_skipped) == (
        "full",
        5,
        3,
        1,
    )
    assert value.data_type == "integer" and value.null_count == 1
    assert (
        value.numeric.mean == 2.5
        and value.numeric.minimum == 1
        and value.numeric.maximum == 5
    )
    assert value.missing_fraction == pytest.approx(0.2)
    assert (
        group.data_type == "text" and group.cardinality == 3 and group.null_count == 0
    )
    assert group.frequent_group_counts == [3] and group.groups_suppressed
    assert m.target_group_counts == [3]
    assert (
        sensitive.redacted
        and sensitive.cardinality is None
        and sensitive.numeric is None
    )
    assert m.duplicate_fraction == pytest.approx(0.2)
    encoded = report.model_dump_json()
    for withheld in (
        "personEmail",
        "example.org",
        "alpha",
        "unique-value",
        "secret-cell",
    ):
        assert withheld not in encoded


def test_csv_type_inference_failure_and_prefix_scope(data):
    prefix = parse_staged(
        data, "csv", ParseOptions(mode="prefix", limits=Limits(rows=2))
    ).metrics
    assert prefix.observed_rows == 2 and "prefix_only" in prefix.limitations
    assert prefix.target_group_counts is None
    with pytest.raises(ProfileFailure, match="row_limit"):
        parse_staged(data, "csv", ParseOptions(limits=Limits(rows=2)))
    with pytest.raises(ProfileFailure, match="invalid_target"):
        parse_staged(data, "csv", ParseOptions(target_column=3))
    data.write_bytes(b"value\n" + b"1\n" * 70_000 + b"late-text\n")
    with pytest.raises(ProfileFailure, match="parse_error"):
        parse_staged(data, "csv", ParseOptions())
    data.write_bytes(b"value\n\xff\n")
    with pytest.raises(ProfileFailure, match="unsupported_schema|parse_error"):
        parse_staged(data, "csv", ParseOptions())


def test_parquet_structure_limits_and_declared_dimensions(tmp_path):
    path = tmp_path / "sample.parquet"
    pq.write_table(
        pa.table({"measurement": [1, None, 5, 5], "group": ["a", "b", "a", "a"]}), path
    )
    m = parse_staged(path, "parquet", ParseOptions()).metrics
    assert (m.parquet_declared_rows, m.observed_rows, m.observed_columns) == (4, 4, 2)
    assert m.duplicate_fraction == pytest.approx(0.25)
    assert m.columns[0].null_count == 1
    partial = parse_staged(
        path, "parquet", ParseOptions(mode="prefix", limits=Limits(rows=2))
    ).metrics
    assert (
        partial.scope == "prefix"
        and partial.observed_rows == 2
        and partial.parquet_declared_rows == 4
    )
    for limits, code in [
        (Limits(rows=2), "row_limit"),
        (Limits(columns=1), "column_limit"),
        (Limits(decoded_bytes=1), "decoded_limit"),
    ]:
        with pytest.raises(ProfileFailure, match=code):
            parse_staged(path, "parquet", ParseOptions(limits=limits))
    path.write_bytes(b"this is not a parquet file")
    with pytest.raises(ProfileFailure, match="structure_limit"):
        parse_staged(path, "parquet", ParseOptions())
    pq.write_table(pa.table({"nested": [[1, 2], [3]]}), path)
    with pytest.raises(ProfileFailure, match="unsupported_schema"):
        parse_staged(path, "parquet", ParseOptions())


def test_parquet_external_chunk_reference_is_rejected(tmp_path):
    path = tmp_path / "chunk.parquet"
    pq.write_table(pa.table({"reading": [1, 2]}), path)
    metadata = pq.read_metadata(path)
    metadata.set_file_path("external-chunk.parquet")
    index = tmp_path / "reference.parquet"
    metadata.write_metadata_file(index)
    with pytest.raises(ProfileFailure, match="structure_limit"):
        parse_staged(index, "parquet", ParseOptions())


def test_unsupported_file_and_worker_wall_memory_limits(data):
    with pytest.raises(ProfileFailure, match="unsupported_format"):
        detect_format("data.csv.zip")
    with pytest.raises(ProfileFailure, match="wall_time_limit"):
        parse_staged(data, "csv", ParseOptions(limits=Limits(wall_seconds=0.001)))
    with pytest.raises(ProfileFailure, match="memory_limit"):
        parse_staged(data, "csv", ParseOptions(limits=Limits(rss_bytes=5 * 1024**2)))
    with pytest.raises(ProfileFailure, match="input_limit"):
        stage_fixture(data, data.parent / "staged", 2)
    assert not (data.parent / "staged").exists()


@pytest.fixture
def approval():
    return ApprovedFile(
        approval_id="unit-csv",
        source="zenodo",
        record_id="1001",
        revision_sha256="a" * 64,
        landing_page="https://zenodo.org/records/1001",
        record_doi="10.5281/zenodo.1001",
        source_version="v1",
        file_id="00000000-0000-0000-0000-000000000001",
        file_name="observations.csv",
        file_format="csv",
        declared_bytes=len(CSV),
        declared_type_basis="provider_type",
        provider_checksum="md5:" + hashlib.md5(CSV).hexdigest(),
        approved_on=date(2026, 12, 6),
        permission="CC-BY-4.0",
        license_url="https://creativecommons.org/licenses/by/4.0/",
        scope="named_public_file_in_versioned_record",
        public_access_confirmed=True,
        personal_or_sensitive_review="cleared_by_public_documentation",
        approval_note="Synthetic source approval baseline.",
    )


@pytest.mark.parametrize(
    "location",
    [
        "https://private.invalid/anything",
        "https://zenodo.org@private.invalid/content",
        "https://zenodo.org:443/records/1001/files/observations.csv",
        "http://zenodo.org/records/1001/files/observations.csv",
        "https://zenodo.org/records/1002/files/observations.csv",
        "https://zenodo.org/records/1001/files/observations.csv?token=secret",
    ],
)
def test_redirect_destination_blocks_before_second_request(
    approval, tmp_path, location
):
    calls = []

    def handler(request):
        calls.append(request.url)
        return httpx.Response(302, headers={"location": location})

    path = tmp_path / "staged"
    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        with pytest.raises(ProfileFailure, match="blocked_destination"):
            download(client, approval, path, 4096)
    assert len(calls) == 1 and not path.exists()


def test_stream_checksum_and_bounded_transient_retry(approval, timing, tmp_path):
    statuses = iter([503, 302, 200])

    def handler(_request):
        status = next(statuses)
        return httpx.Response(
            status,
            content=CSV if status == 200 else b"",
            headers={"location": "/records/1001/files/observations.csv"}
            if status == 302
            else {},
        )

    path = tmp_path / "staged"
    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        digest, size = download(
            client, approval, path, 4096, clock=timing.monotonic, sleep=timing.sleep
        )
    assert digest == hashlib.sha256(CSV).hexdigest() and size == len(CSV)
    assert timing.monotonic() >= 4.2
    wrong = approval.model_copy(update={"provider_checksum": "md5:" + "0" * 32})
    with httpx.Client(
        transport=httpx.MockTransport(lambda _: httpx.Response(200, content=CSV))
    ) as client:
        with pytest.raises(ProfileFailure, match="checksum_mismatch"):
            download(client, wrong, path, 4096)
    assert not path.exists()


def test_interruption_replay_stale_and_api_redaction(engine, data):
    seed(engine)
    with engine.connect() as connection:
        record = (
            connection.execute(DETAIL, {"source": "figshare", "source_id": "103"})
            .mappings()
            .one()
        )
    identity = {
        "revision_id": record.revision_id,
        "file_id": "fixture-103",
        "file_name": "fixture.csv",
        "file_format": "csv",
        "source_version": "v1",
    }
    key = hashlib.sha256(CSV).hexdigest()

    def interrupt(*_args, **_kwargs):
        raise KeyboardInterrupt

    endpoint = "/v1/datasets/figshare/103/profiles"

    def search_has_profile(client):
        response = client.get("/v1/datasets", params={"q": "103", "source": "figshare"})
        assert response.status_code == 200
        return response.json()["items"][0]["profile_available"]

    with file_writer(engine, record.revision_id, identity["file_id"]) as session:
        attempt, replayed = execute(
            session, identity, key, ParseOptions(), data, runner=interrupt
        )
        assert (
            attempt.status == "interrupted" and not replayed and attempt.report is None
        )
    with TestClient(api.create_app(engine)) as client:
        assert search_has_profile(client) is False
        assert client.get(endpoint).json()["files"][0]["status"] == "interrupted"
        assert client.get("/v1/datasets/figshare/101/profiles").json() == {"files": []}
    with file_writer(engine, record.revision_id, identity["file_id"]) as session:
        attempt, replayed = execute(session, identity, key, ParseOptions(), data)
        assert not replayed and attempt.status == "completed"
        saved, replayed = execute(
            session, identity, key, ParseOptions(), data, runner=interrupt
        )
        assert replayed and saved.id == attempt.id
        altered = dict(saved.report)
        altered["private_locator"] = "file:///secret"
        altered["metrics"]["raw_rows"] = [{"private_key": "never"}]
        saved.report = altered
        session.commit()
        assert len(session.scalars(select(ProfileAttempt)).all()) == 1
    with TestClient(api.create_app(engine)) as client:
        assert search_has_profile(client) is True
        result = client.get(endpoint)
        assert (
            result.status_code == 200
            and result.json()["files"][0]["status"] == "completed"
        )
        assert "private_locator" not in result.text and "private_key" not in result.text
        with Session(engine) as session, session.begin():
            canonical = {**record.canonical, "title": "Superseding revision"}
            for file in canonical["files"]:
                file.pop("download_url", None)
            save_record(
                session,
                canonical,
                {},
                hashlib.sha256(json.dumps(canonical).encode()).hexdigest(),
            )
        assert search_has_profile(client) is False
        history = client.get(endpoint).json()["files"][0]
        assert history["status"] == "stale" and history["report"] is None


def test_failed_worker_can_be_retried_without_exposing_raw_failure(engine, data):
    seed(engine)
    with engine.connect() as connection:
        revision = (
            connection.execute(DETAIL, {"source": "figshare", "source_id": "103"})
            .mappings()
            .one()
            .revision_id
        )
    identity = {
        "revision_id": revision,
        "file_id": "fixture-103",
        "file_name": "fixture.csv",
        "file_format": "csv",
        "source_version": "v1",
    }
    key = hashlib.sha256(CSV).hexdigest()

    def crash(*_args, **_kwargs):
        raise RuntimeError("/private/staging from parser: raw@example.org")

    with file_writer(engine, revision, identity["file_id"]) as session:
        entry, _ = execute(session, identity, key, ParseOptions(), data, runner=crash)
        assert entry.status == "failed" and entry.error_code == "worker_failed"
    with TestClient(api.create_app(engine)) as client:
        result = client.get("/v1/datasets/figshare/103/profiles")
        assert result.json()["files"][0]["report"] is None
        assert "raw@" not in result.text and "worker_failed" not in result.text


def test_reviewed_hydroshare_file_redirect_is_bound_to_the_exact_published_object():
    from hashlib import sha256

    from datafinder.profile_acquire import ApprovedFile, download_location, verify_destination

    record = "f" * 32
    path = "observations/daily.csv"
    entry = ApprovedFile(
        approval_id="rainfall",
        source="hydroshare",
        record_id=record,
        revision_sha256="a" * 64,
        landing_page=f"https://www.hydroshare.org/resource/{record}/",
        record_doi=f"10.4211/hs.{record}",
        source_version="2026-12-18",
        file_id=sha256(path.encode()).hexdigest()[:32],
        file_name="daily.csv",
        file_path=path,
        file_format="csv",
        declared_bytes=100,
        declared_type_basis="documented_file_extension",
        provider_checksum="md5:" + "b" * 32,
        approved_on=date(2026, 12, 18),
        permission="CC-BY-4.0",
        license_url="https://creativecommons.org/licenses/by/4.0/",
        scope="named_public_file_in_versioned_record",
        public_access_confirmed=True,
        personal_or_sensitive_review="cleared_by_public_documentation",
        approval_note="Public, immutable rainfall measurements.",
    )
    verify_destination(entry, download_location(entry))
    url = (
        "https://storage.googleapis.com/hydroshare-403701-prod-cloud-native-published/"
        f"{record}/data/contents/{path}"
        "?X-Amz-Algorithm=a&X-Amz-Credential=b&X-Amz-Date=c&X-Amz-Expires=10"
        "&X-Amz-SignedHeaders=d&X-Amz-Signature=e"
    )
    verify_destination(entry, url)
    for invalid in (
        url.replace("daily.csv", "unreviewed.csv"),
        url.replace("storage.googleapis.com", "unreviewed.example"),
        url + "&X-Amz-Signature=extra",
        url.split("?")[0],
    ):
        with pytest.raises(ProfileFailure, match="blocked_destination"):
            verify_destination(entry, invalid)
