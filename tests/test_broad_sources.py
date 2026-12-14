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
