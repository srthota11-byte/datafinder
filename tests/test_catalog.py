import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from datafinder.api import create_app
from tests.catalog_fixture import seed


@pytest.fixture
def client(engine):
    seed(engine)
    with TestClient(create_app(engine)) as http:
        yield http


def get_page(client, **params):
    response = client.get("/v1/datasets", params=params)
    assert response.status_code == 200, response.text
    return response.json()


def ids(page):
    return [hit["source_record_id"] for hit in page["items"]]


@pytest.mark.parametrize("ranker", ["substring", "fts"])
def test_rankers_return_weighted_evidence(client, ranker):
    results = get_page(client, q="CoASTAL", ranker=ranker)
    assert results["total"] == 6
    assert ids(results)[-1] == "104"
    assert results["items"][0]["match_fields"] == ["title"]
    assert results["items"][-1]["match_fields"] == ["description"]
    assert results["items"][0]["score"] > results["items"][-1]["score"]
    assert get_page(client, q="surveys", ranker=ranker)["total"] == (
        1 if ranker == "substring" else 6
    )
    assert get_page(client, q="%", ranker=ranker)["total"] == 0


@pytest.mark.parametrize("ranker", ["substring", "fts"])
def test_latest_revision_and_exact_lookup(client, ranker):
    assert not ids(get_page(client, q="seismograph", ranker=ranker))
    assert ids(get_page(client, q="105", ranker=ranker)) == ["105"]
    assert ids(
        get_page(client, q="https://doi.org/10.1234/SYNTHETIC.105", ranker=ranker)
    ) == ["105"]
    assert ids(get_page(client, q="doi:10.1234/synthetic.88", ranker=ranker)) == ["106"]
    assert not ids(get_page(client, q="10.1234/synthetic.10", ranker=ranker))
    assert not ids(get_page(client, q="105", ranker=ranker, format="image/tiff"))
    assert not ids(get_page(client, q="105", ranker=ranker, license="Apache-2.0"))
    assert (
        client.get("/v1/datasets/figshare/105").json()["title"]
        == "Coastal survey archive"
    )


@pytest.mark.parametrize("ranker", ["substring", "fts"])
def test_strict_and_unknown_filters_compose_without_admitting_nonmatches(
    client, ranker
):
    assert set(
        ids(get_page(client, ranker=ranker, source="figshare", license="CC-BY-4.0"))
    ) == {"103", "105"}
    options = {
        "ranker": ranker,
        "source": "figshare",
        "license": "CC-BY-4.0",
        "format": "TEXT/CSV",
    }
    page = get_page(client, **options, include_unknown=["license", "format"])
    rows = {item["source_record_id"]: item for item in page["items"]}
    assert set(rows) == {"101", "103", "104", "105"}
    assert rows["101"]["unknown_filters"] == ["license", "format"]
    assert rows["104"]["unknown_filters"] == ["license"]
    assert rows["104"]["file_license_evidence"] == {
        "label": "Repository-specific license",
        "reviewed_id": None,
        "scope": "source record",
    }
    assert rows["103"]["unknown_filters"] == []
    assert set(ids(get_page(client, access="open", include_unknown="access"))) == {
        "101",
        "102",
        "103",
        "104",
        "105",
    }
    assert set(
        ids(
            get_page(
                client, source=["figshare", "zenodo"], license=["MIT", "Apache-2.0"]
            )
        )
    ) == {"102", "106"}


def test_dataset_byte_scope_and_sort(client):
    assert set(ids(get_page(client, max_bytes=5))) == {"103"}
    page = get_page(client, max_bytes=5, include_unknown="size", sort="size_asc")
    assert ids(page) == ["103", "101", "106"]
    assert page["items"][1]["unknown_filters"] == ["size"]
    detail = client.get("/v1/datasets/figshare/103").json()
    assert detail["size_bytes"] == 5
    assert detail["files"][0]["size_bytes"] == 100


def test_literal_substring_uses_unicode_case_mapping(client):
    assert ids(get_page(client, q="école", ranker="substring")) == ["104"]


def test_pagination_ties_empty_and_stopword(client):
    assert get_page(client, q="and the", ranker="fts")["total"] == 0
    assert get_page(client, q="  ")["total"] == 6
    first = get_page(client, q="coastal", sort="title", page_size=2, page=1)
    second = get_page(client, q="coastal", sort="title", page_size=2, page=2)
    assert ids(first) == ["101", "102"]
    assert ids(second) == ["105", "106"]
    empty = get_page(client, page=9, page_size=2)
    assert empty["total"] == 6
    assert empty["items"] == []


@pytest.mark.parametrize(
    "params",
    [
        {"q": "x" * 201},
        {"q": "\0"},
        {"ranker": "random"},
        {"page": 0},
        {"page_size": 51},
        {"format": "with spaces"},
        {"max_bytes": -1},
        {"row_count": 1},
    ],
)
def test_invalid_inputs(client, params):
    assert client.get("/v1/datasets", params=params).status_code == 422


def test_eligibility_is_consistent_and_response_is_allowlisted(client, engine):
    with engine.begin() as connection:
        connection.execute(
            text("""
            UPDATE revisions SET canonical = jsonb_set(canonical, '{canonical_url}', '"https://tenant.example/private"')
            WHERE dataset_id = (SELECT id FROM datasets WHERE source = 'figshare' AND source_id = '102')
        """)
        )
    assert client.get("/health").json() == {"status": "ok"}
    assert client.get("/v1/datasets/figshare/102").status_code == 404
    assert client.get("/v1/datasets/other/102").status_code == 422
    assert client.get("/v1/datasets/zenodo/123").status_code == 404
    assert ids(get_page(client, q="102")) == []
    counts = client.get("/v1/capabilities").json()["source_counts"]
    assert counts == {"figshare": 4, "zenodo": 1}
    assert sum(counts.values()) == get_page(client)["total"]
    assert get_page(client, source="openml")["total"] == 0
    hit = get_page(client, q="103")["items"][0]
    payload = client.get("/v1/datasets/figshare/103").json()
    assert set(payload) == {
        "source",
        "source_record_id",
        "canonical_url",
        "title",
        "description",
        "published",
        "metadata_reuse",
        "file_license_evidence",
        "access",
        "size_bytes",
        "formats",
        "creators",
        "publisher",
        "source_version",
        "identifiers",
        "tags",
        "subjects",
        "row_count",
        "modality",
        "task",
        "documentation_signals",
        "files",
        "file_license_status",
    }
    assert set(hit) == {
        "source",
        "source_record_id",
        "canonical_url",
        "title",
        "description",
        "published",
        "metadata_reuse",
        "file_license_evidence",
        "access",
        "size_bytes",
        "formats",
        "score",
        "match_fields",
        "unknown_filters",
        "record_kind",
        "profile_available",
    }
    assert set(payload["files"][0]) == {
        "name",
        "format",
        "size_bytes",
        "row_count",
        "access",
    }
    assert payload["identifiers"] == {"doi": "10.1234/synthetic.103"}
    assert "synthetic secret" not in str(payload)
