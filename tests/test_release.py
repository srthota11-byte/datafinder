import hashlib
import json
from pathlib import Path
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from datafinder import api, demo, startup
from datafinder.catalog import DatasetDetail


def test_catalog_ca_file_is_available_for_the_engine_lifetime(monkeypatch):
    pem = "-----BEGIN CERTIFICATE-----\nfixture\n-----END CERTIFICATE-----\n"
    monkeypatch.setenv("DATAFINDER_DATABASE_CA_PEM", pem)
    engine = Mock()
    make_engine = Mock(return_value=engine)
    monkeypatch.setattr(api, "engine_for", make_engine)

    with TestClient(api.create_app()):
        cert = Path(make_engine.call_args.kwargs["connect_args"]["sslrootcert"])
        assert cert.read_text() == pem
        engine.dispose.assert_not_called()

    engine.dispose.assert_called_once()
    assert not cert.exists()


def test_startup_refuses_earlier_and_wrong_mode_databases():
    for name in (None, "datafinder_phase3b", "datafinder_phase2b"):
        for mode in ("fixture", "product"):
            with pytest.raises(ValueError, match="dedicated"):
                startup.validate_database(name, mode)
    startup.validate_database("datafinder_ci_browser_test", "fixture")
    startup.validate_database("datafinder_phase4a", "product")
    with pytest.raises(ValueError, match="dedicated"):
        startup.validate_database("datafinder_phase4a", "fixture")


def test_demo_projection_and_checksum_gated_import(engine, monkeypatch):
    ref = ("figshare", "103")
    monkeypatch.setattr(demo, "TARGET", engine.url.database)
    monkeypatch.setattr(demo, "REVIEWED", {ref: set()})
    record = DatasetDetail(
        source=ref[0],
        source_record_id=ref[1],
        canonical_url="https://figshare.com/articles/dataset/Example/103",
        title="Example",
        description="leave this out",
        published=None,
        metadata_reuse="CC0-1.0",
        file_license_evidence=None,
        access="open",
        size_bytes=0,
        formats=["text/csv"],
        file_license_status="unknown",
        creators=["leave this out"],
        publisher=None,
        source_version="1",
        identifiers={"doi": "10.6084/m9.figshare.103.v1", "account": "leave this out"},
        tags=None,
        subjects=None,
        row_count=None,
        modality=None,
        task=None,
        documentation_signals=None,
        files=None,
    )
    entry = {"record": demo.public_metadata(record), "profiles": []}
    payload = json.dumps(
        {"schema_version": 1, "product_catalog_sha256": "fixture", "entries": [entry]}
    ).encode()
    checksum = hashlib.sha256(payload).hexdigest()
    assert b"leave this out" not in payload
    with pytest.raises(ValueError, match="snapshot_sha256_mismatch"):
        demo.import_snapshot(engine, payload + b" ", checksum)
    result = demo.import_snapshot(engine, payload, checksum)
    assert result["count"] == 1 and result["profiles"] == 0
    with engine.connect() as connection:
        assert (
            connection.scalar(text("SELECT canonical->>'byte_size' FROM revisions"))
            == "0"
        )
        assert connection.scalar(text("SELECT count(*) FROM ingestion_runs")) == 0
    with pytest.raises(ValueError, match="empty_catalog"):
        demo.import_snapshot(engine, payload, checksum)
