import hashlib
import json
from datetime import date
from runpy import run_path

import pyarrow as pa
import pyarrow.parquet as pq
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from datafinder.api import create_app
from datafinder.canonical import normalize
from datafinder.ingest import save_record
from datafinder.loading import Attribution, python_loader, validate_and_record
from datafinder.portability import PortableExport, SelectionError, selected_records
from datafinder.profile_acquire import ApprovedFile
from datafinder.profile_contract import Limits, ParseOptions
from datafinder.profiles import execute, file_writer

RECORD = "755"
CSV_FILE = "00000000-0000-0000-0000-000000000001"
PARQUET_FILE = "00000000-0000-0000-0000-000000000002"


def base_record():
    canonical, evidence, fingerprint = normalize(
        "zenodo",
        RECORD,
        {
            "id": int(RECORD),
            "doi": f"10.5281/zenodo.{RECORD}",
            "metadata": {
                "title": "Synthetic public observations",
                "version": "v1",
                "access_right": "open",
                "license": {"id": "cc-by-4.0"},
                "resource_type": {"type": "dataset"},
            },
        },
    )
    canonical["byte_size"] = 0
    canonical["private_note"] = "do not export internal metadata"
    return canonical, evidence, fingerprint


def approval(file_path, file_id):
    kind = file_path.suffix[1:]
    return ApprovedFile(
        approval_id=f"synthetic-{kind}",
        source="zenodo",
        record_id=RECORD,
        revision_sha256="a" * 64,
        landing_page=f"https://zenodo.org/records/{RECORD}",
        record_doi=f"10.5281/zenodo.{RECORD}",
        source_version="v1",
        file_id=file_id,
        file_name=file_path.name,
        file_format=kind,
        declared_bytes=file_path.stat().st_size,
        declared_type_basis="provider_type",
        provider_checksum=None,
        approved_on=date(2026, 12, 7),
        permission="CC-BY-4.0",
        license_url="https://creativecommons.org/licenses/by/4.0/",
        scope="named_public_file_in_versioned_record",
        public_access_confirmed=True,
        personal_or_sensitive_review="cleared_by_public_documentation",
        approval_note="Deliberately synthetic fixture for a local approved source contract test.",
        attribution="Example curator, public synthetic temperature observations, version 1.",
    )


def record_sample(
    engine, revision, file_path, file_id, options, *, compile_loader=True
):
    digest = hashlib.sha256(file_path.read_bytes()).hexdigest()
    permit = approval(file_path, file_id)
    with file_writer(engine, revision, file_id) as session:
        attempt, _ = execute(
            session,
            {**permit.model_dump(), "revision_id": revision},
            digest,
            options,
            file_path,
        )
        assert attempt.status == "completed"
        if compile_loader:
            checked = validate_and_record(session, attempt, permit, options, file_path)
            assert checked["status"] == "verified"
    return digest


@pytest.mark.parametrize(
    "pair",
    [
        ("zenodo:0", None),
        ("zenodo:001", None),
        ("other:1", None),
        ("zenodo:8", "zenodo:8"),
        ("figshare:1/2", None),
    ],
)
def test_invalid_or_duplicate_record_tokens(pair):
    with pytest.raises(SelectionError):
        selected_records(*pair)


def test_compare_keeps_missing_side_and_report_units_round_trip(engine, tmp_path):
    with Session(engine) as session, session.begin():
        revision = save_record(session, *base_record())
    path = tmp_path / "sample.csv"
    path.write_bytes(b"value,group\n10,A\n10,A\n12,B\n")
    full_sha = record_sample(engine, revision, path, CSV_FILE, ParseOptions())
    pqpath = tmp_path / "sample.parquet"
    pq.write_table(pa.table({"value": [1, None, 2, 3]}), pqpath)
    prefix_sha = record_sample(
        engine,
        revision,
        pqpath,
        PARQUET_FILE,
        ParseOptions(mode="prefix", limits=Limits(rows=2)),
    )
    with TestClient(create_app(engine)) as client:
        url = "/v1/portability"
        assert (
            client.get(
                url, params={"left": f"zenodo:{RECORD}", "right": f"zenodo:{RECORD}"}
            ).status_code
            == 422
        )
        assert (
            client.get(
                url, params={"left": f"zenodo:{RECORD}", "left_file": "../secrets"}
            ).status_code
            == 422
        )
        p = {
            "left": f"zenodo:{RECORD}",
            "right": "figshare:998",
            "left_file": PARQUET_FILE,
        }
        response = client.get(url, params=p)
        assert response.status_code == 200, response.text
        body = response.json()
        assert (
            PortableExport.model_validate_json(response.text).model_dump(mode="json")
            == body
        )
        assert body["schema_version"] == 1 and body["kind"] == "comparison"
        known, missing = body["records"]
        assert missing["status"] == "unavailable" and missing["dataset"] is None
        assert (
            known["dataset"]["size_bytes"] == 0
            and known["dataset"]["source_version"] == "v1"
        )
        assert known["profile"]["report"]["file_sha256"] == prefix_sha
        assert (
            known["profile"]["report"]["report"]["metrics"]["parquet_declared_rows"]
            == 4
        )
        assert known["profile"]["report"]["report"]["metrics"]["observed_rows"] == 2
        assert known["profile"]["report"]["report"]["metrics"]["scope"] == "prefix"
        assert (
            known["profile"]["report"]["report"]["input_bytes"] == pqpath.stat().st_size
        )
        assert known["profile"]["loader"]["version_doi"] == f"10.5281/zenodo.{RECORD}"
        assert (
            "prefix_only"
            in known["profile"]["report"]["report"]["metrics"]["limitations"]
        )
        assert not any(
            key in response.text
            for key in (
                "private_note",
                "private_locator",
                "download_url",
                "raw_rows",
                "staged-input",
            )
        )
        other = client.get(
            url, params={"left": f"zenodo:{RECORD}", "left_file": CSV_FILE}
        ).json()["records"][0]["profile"]
        assert other["report"]["file_sha256"] == full_sha
        assert other["report"]["report"]["metrics"]["scope"] == "full"
        assert other["report"]["report"]["metrics"][
            "duplicate_fraction"
        ] == pytest.approx(1 / 3)
        assert (
            client.get(url, params={**p, "left_file": "wrong-id"}).json()["records"][0][
                "profile"
            ]["status"]
            == "file_unavailable"
        )
        with Session(engine) as session, session.begin():
            canonical, evidence, _ = base_record()
            canonical["title"] = "New restricted revision"
            canonical["access"] = "restricted"
            save_record(
                session,
                canonical,
                evidence,
                hashlib.sha256(json.dumps(canonical).encode()).hexdigest(),
            )
        stale = client.get(url, params=p).json()["records"][0]["profile"]
        assert (
            stale["status"] == "stale"
            and stale["report"] is None
            and stale["loader"] is None
        )


def test_loader_requires_approval_and_rejects_wrong_bytes(engine, tmp_path):
    with Session(engine) as session, session.begin():
        revision = save_record(session, *base_record())
    path = tmp_path / "values.csv"
    content = b"value\n3\n7\n"
    path.write_bytes(content)
    digest = record_sample(
        engine, revision, path, CSV_FILE, ParseOptions(), compile_loader=False
    )
    with TestClient(create_app(engine)) as client:
        profile = client.get(
            "/v1/portability", params={"left": f"zenodo:{RECORD}"}
        ).json()["records"][0]["profile"]
        assert profile["status"] == "completed" and profile["loader"] is None
    citation = Attribution(
        source_landing=f"https://zenodo.org/records/{RECORD}",
        version_doi=f"10.5281/zenodo.{RECORD}",
        attribution="Example author, synthetic fixture.",
        license_id="CC-BY-4.0",
        license_url="https://creativecommons.org/licenses/by/4.0/",
        scope="named_public_file_in_versioned_record",
        approved_on=date(2026, 12, 7),
    )
    code = python_loader(
        file_name=path.name,
        file_id=CSV_FILE,
        file_format="csv",
        checksum=digest,
        input_bytes=len(content),
        parser_version=pa.__version__,
        options=ParseOptions(),
        attribution=citation,
    )
    loader = tmp_path / "loader.py"
    loader.write_text(code, encoding="utf-8")
    load = run_path(str(loader))["load"]
    assert load(path).column("value").to_pylist() == [3, 7]
    path.write_bytes(content.replace(b"3", b"9"))
    with pytest.raises(ValueError, match="SHA-256"):
        load(path)
