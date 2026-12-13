import pytest
from sqlalchemy.orm import Session

from datafinder.catalog import SearchParams, detail, search, verified_landing_url
from datafinder.expansion import canonicalize
from datafinder.freeze import digest
from datafinder.ingest import save_record
from datafinder.portability import create_export, selected_records

CODE = "AG.LND.ARBL.ZS"
DATABANK = "https://databank.worldbank.org/metadataglossary/world-development-indicators/series/"
GBIF_ID = "02cb399f-3283-49fa-bce0-627c7f83083f"
PUBLISHER = "https://ipt.jbrj.gov.br/reflora/resource?r=esa_herbarium"


@pytest.mark.parametrize(("source", "identifier", "url"), [
    ("worldbank", CODE, DATABANK + "AG.LND.ARBL.HA"),
    ("worldbank", CODE, DATABANK + CODE + "?redirect=https://example.org"),
    ("worldbank", CODE, DATABANK.replace("databank.", "databank.evil.") + CODE),
    ("gbif", GBIF_ID, "http://ipt.jbrj.gov.br/reflora/resource?r=esa_herbarium"),
    ("gbif", GBIF_ID, PUBLISHER + "&redirect=https://example.org"),
    ("gbif", GBIF_ID, PUBLISHER.replace("ipt.jbrj.gov.br", "user@ipt.jbrj.gov.br")),
    ("gbif", GBIF_ID, PUBLISHER.replace("/resource?", "/download?")),
    ("zenodo", "6820319", PUBLISHER),
])
def test_rejects_unapproved_landing_shapes(source, identifier, url):
    assert verified_landing_url(source, identifier, url) is None


def test_verified_alternates_are_exported_without_changing_identity(engine):
    wb = {"id": CODE, "name": "Arable land (% of land area)", "source": {"id": "2"},
          "sourceOrganization": "World Bank"}
    gbif = {"key": GBIF_ID, "title": "Verified herbarium record",
            "license": "https://creativecommons.org/licenses/by/4.0/",
            "publishingOrganizationTitle": "Botanical Institute"}
    selections = [
        ("worldbank", wb, DATABANK + CODE),
        ("gbif", gbif, PUBLISHER),
    ]
    pairs = []
    with Session(engine) as session, session.begin():
        for source, raw, alternate in selections:
            identifier, canonical, evidence, _ = canonicalize(source, raw, "https://example.test")
            canonical["verified_landing_url"] = alternate
            save_record(session, canonical, evidence, digest(canonical))
            pairs.append((source, identifier, alternate))

    with engine.connect() as connection:
        for source, identifier, alternate in pairs:
            hit = search(connection, SearchParams(q=identifier, source=[source])).items[0]
            assert hit.source_record_id == identifier
            assert hit.canonical_url == alternate
            assert detail(connection, source, identifier).canonical_url == alternate
        choices = selected_records(*[f"{source}:{identifier}" for source, identifier, _ in pairs])
        export = create_export(connection, choices)
        assert [side.dataset.canonical_url for side in export.records] == [x[2] for x in pairs]
        assert all(side.profile.status == "missing" for side in export.records)
