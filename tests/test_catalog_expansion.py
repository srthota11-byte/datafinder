from types import SimpleNamespace

import httpx
from sqlalchemy import select

from datafinder.catalog import SearchParams, detail, search
from datafinder.expansion import canonicalize, expansion
from datafinder.ingest import summary
from datafinder.portability import selected_records
from datafinder.schema import Dataset, Revision


def dryad(identifier, title, *, version=1, doi=None):
    return {
        "id": identifier,
        "identifier": doi or f"doi:10.5061/dryad.sample{identifier}",
        "title": title,
        "versionNumber": version,
        "visibility": "public",
        "curationStatus": "Published",
        "license": "https://spdx.org/licenses/CC0-1.0.html",
        "authors": [
            {
                "firstName": "Example",
                "lastName": "Author",
                "email": "private@example.com",
            }
        ],
    }


def test_checkpoint_repeat_overlap_and_revision(engine, timing):
    pages = {
        1: [dryad(400, "Prairie soil"), dryad(410, "Salt marsh")],
        2: [dryad(400, "Prairie soil"), dryad(500, "Creek survey")],
        3: [
            dryad(501, "SAME DOI", doi="HTTPS://DOI.ORG/10.5061/DRYAD.SAMPLE400"),
            dryad(502, "Prairie soil", doi="10.5061/dryad.uncertain"),
        ],
    }
    limits = SimpleNamespace(
        pages=3,
        page_size=2,
        request_cap=8,
        target=4,
        audit_count=0,
        refresh=False,
        query=None,
    )
    asked = []

    def respond(request):
        page = int(request.url.params["page"])
        asked.append(page)
        return httpx.Response(200, json={"_embedded": {"stash:datasets": pages[page]}})

    def factory(client, pace, journal):
        return timing.network(client, pace, journal)

    with httpx.Client(transport=httpx.MockTransport(respond)) as client:
        expansion(
            engine,
            "dryad",
            "pilot",
            limits,
            client,
            pause_after_page=1,
            network_factory=factory,
        )
        paused = summary(engine, "dryad", "pilot")
        assert paused["stop_reason"] == "interrupted"
        assert paused["counts"]["accepted"] == 2
        assert paused["next_page"] == 2
        expansion(engine, "dryad", "pilot", limits, client, network_factory=factory)
        expansion(engine, "dryad", "pilot", limits, client, network_factory=factory)
        assert asked == [1, 2, 3]
        report = summary(engine, "dryad", "pilot")
        assert report["status"] == "complete"
        assert report["reasons"] == {
            "net_new": 3,
            "duplicate_in_run": 1,
            "exact_doi_overlap": 1,
            "uncertain_title_overlap": 1,
        }
        assert report["outcomes"][-2]["match_evidence"]["match"] == ["dryad", "400"]

        pages[1] = [
            dryad(400, "Revised prairie soil", version=2),
            dryad(606, "New discovery"),
        ]
        refresh = SimpleNamespace(**(vars(limits) | {"refresh": True, "pages": 1}))
        expansion(engine, "dryad", "refresh", refresh, client, network_factory=factory)
        assert summary(engine, "dryad", "refresh")["reasons"] == {
            "existing_identity": 1,
            "outside_refresh_roster": 1,
        }
    with engine.connect() as connection:
        versions = connection.execute(
            select(Revision.ordinal, Revision.canonical)
            .join(Dataset)
            .where(Dataset.source_id == "400")
            .order_by(Revision.ordinal)
        ).all()
        assert [(ordinal, metadata["version"]) for ordinal, metadata in versions] == [
            (1, "1"),
            (2, "2"),
        ]
        assert "private@example.com" not in str(versions)
        base = {"q": "prairie soil", "source": ["dryad"], "license": ["CC0-1.0"]}
        assert search(connection, SearchParams(**base)).total == 0
        hit = search(
            connection, SearchParams(**base, include_unknown=["license"])
        ).items[0]
        assert hit.title == "Revised prairie soil"
        assert hit.unknown_filters == ["license"]
        assert detail(connection, "dryad", "400").dataset_license["label"] == "CC0-1.0"
        # The refreshed first page omitted another record, so it remains searchable.
        assert detail(connection, "dryad", "410") is not None


def test_metadata_projections_and_provider_ids():
    nasa = {
        "meta": {
            "concept-id": "C987-GES_DISC",
            "concept-type": "collection",
            "provider-id": "GES_DISC",
            "deleted": False,
        },
        "umm": {
            "EntryTitle": "Ocean temperature",
            "UseConstraints": {
                "Description": "NASA data policy at https://earthdata.nasa.gov/"
            },
        },
    }
    # The policy evidence is evaluated before the canonical sanitizer strips hyperlinks.
    nasa["umm"]["UseConstraints"]["Description"] += " for NASA data."
    gbif = {
        "key": "7ddf754f-d193-4cc9-b351-99906754a03b",
        "title": "Bird checklist",
        "license": "http://creativecommons.org/licenses/by/4.0/legalcode",
        "publishingOrganizationTitle": "Museum",
    }
    worldbank = {
        "id": "SP.POP.TOTL",
        "name": "Population, total",
        "source": {"id": "2"},
        "sourceOrganization": "Census Bureau",
        "sourceNote": "Third-party prose",
    }
    openml = {
        "id": "61",
        "name": "iris",
        "format": "ARFF",
        "status": "active",
        "visibility": "public",
        "licence": "CC BY 4.0",
    }
    for source, record, kind in [
        ("nasa", nasa, "collection"),
        ("gbif", gbif, "dataset"),
        ("worldbank", worldbank, "indicator"),
        ("openml", openml, "dataset"),
    ]:
        source_id, result, evidence, _ = canonicalize(
            source, record, "https://example.invalid"
        )
        choices = selected_records(f"{source}:{source_id}", "zenodo:1")
        assert choices[0][0].source_record_id == source_id
        assert result["record_kind"] == kind
        assert result["license"] is None
        assert result["files"] is None
        assert result["access"] == "unknown"
        assert evidence["metadata_only"]
    assert canonicalize("worldbank", worldbank, "")[1]["description"] is None
