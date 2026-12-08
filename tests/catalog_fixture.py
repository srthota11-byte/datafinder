"""Synthetic, intentionally small catalog for API tests and Playwright CI."""

import os

from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from datafinder.canonical import normalize
from datafinder.ingest import save_record
from datafinder.schema import engine_for


def article(
    source_id,
    title,
    *,
    description="Research archive",
    license_label="CC BY 4.0",
    file_format="text/csv",
    file_bytes=4,
    dataset_bytes=10,
    access="open",
):
    return {
        "id": source_id,
        "defined_type": 3,
        "title": title,
        "description": description,
        "url_public_html": f"https://figshare.com/articles/dataset/Synthetic/{source_id}",
        "doi": f"10.1234/synthetic.{source_id}",
        "size": dataset_bytes,
        "is_public": True,
        "is_embargoed": access == "embargoed",
        "download_disabled": False if access else None,
        "license": {"name": license_label} if license_label else None,
        "files": [
            {
                "name": "fixture.dat",
                "size": file_bytes,
                "mimetype": file_format,
                "is_link_only": False,
            }
        ],
    }


def seed(engine):
    records = [
        (
            "figshare",
            article(
                101,
                "Coastal survey archive",
                dataset_bytes=None,
                file_format=None,
                access=None,
                license_label=None,
            ),
        ),
        (
            "figshare",
            article(
                102,
                "Coastal survey archive",
                dataset_bytes=40,
                file_format="application/zip",
                license_label="Apache 2.0",
            ),
        ),
        (
            "figshare",
            article(103, "Coastal Survey methods", dataset_bytes=5, file_bytes=100),
        ),
        (
            "figshare",
            article(
                104,
                "River instruments",
                description="Methods for coastal surveys. ÉCOLE.",
                license_label="Repository-specific license",
            ),
        ),
        (
            "figshare",
            article(
                105,
                "Obsolete seismograph",
                description="Retired instrument",
                dataset_bytes=1,
                license_label="Apache 2.0",
                file_format="image/tiff",
            ),
        ),
        ("figshare", article(105, "Coastal survey archive", dataset_bytes=40)),
        (
            "zenodo",
            {
                "id": 106,
                "conceptrecid": "88",
                "doi": "10.1234/synthetic.106",
                "conceptdoi": "10.1234/synthetic.88",
                "metadata": {
                    "title": "Coastal survey archive",
                    "resource_type": {"type": "dataset"},
                    "access_right": "restricted",
                    "license": {"id": "mit-license"},
                },
                "files": [{"key": "fixture.dat", "type": "text/csv", "size": 512}],
            },
        ),
    ]
    with Session(engine) as session, session.begin():
        for source, detail in records:
            canonical, snapshot, fingerprint = normalize(
                source, str(detail["id"]), detail
            )
            canonical["private_field"] = "synthetic secret"
            canonical["identifiers"]["account_id"] = "synthetic account"
            revision_id = save_record(session, canonical, snapshot, fingerprint)
            if canonical["files"]:
                session.execute(
                    text("""
                    UPDATE revisions SET canonical = jsonb_set(canonical, '{files,0,download_url}', to_jsonb(CAST(:url AS text)))
                    WHERE id = :revision
                """),
                    {
                        "url": "https://private.example/synthetic",
                        "revision": revision_id,
                    },
                )


if __name__ == "__main__":
    url = make_url(os.environ["DATAFINDER_DATABASE_URL"])
    if not url.database or not url.database.endswith("_browser_test"):
        raise SystemExit("Use a dedicated database ending in _browser_test.")
    engine = engine_for(url)
    with engine.connect() as connection:
        if connection.scalar(text("SELECT count(*) FROM datasets")):
            raise SystemExit("The browser test fixture database must be empty.")
    seed(engine)
    engine.dispose()
