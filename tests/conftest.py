from datetime import datetime, timedelta, timezone

import os
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy.engine import make_url

from datafinder.schema import engine_for

from datafinder.providers import Network


@pytest.fixture
def timing():
    class Clock:
        seconds = 0.0

        def monotonic(self):
            return self.seconds

        def now(self):
            return datetime(2040, 1, 1, tzinfo=timezone.utc) + timedelta(
                seconds=self.seconds
            )

        def sleep(self, seconds):
            self.seconds += seconds

        def network(self, client, pace, journal):
            return Network(
                client,
                pace,
                journal,
                monotonic=self.monotonic,
                sleep=self.sleep,
                now=self.now,
            )

    return Clock()


@pytest.fixture
def figshare():
    def detail(source_id=101, **changes):
        return {
            "id": source_id,
            "defined_type": 3,
            "title": f"Fixture {source_id}",
            "url_public_html": f"https://figshare.com/articles/dataset/Fixture/{source_id}",
            "version": 1,
            "doi": f"10.1234/dataset.{source_id}",
            "description": "<p>Public <strong>fixture</strong>.</p>",
            "authors": [
                {
                    "full_name": "Example Author",
                    "id": 499,
                    "email": "person@example.org",
                }
            ],
            "files": [
                {
                    "name": "README.md",
                    "size": 4,
                    "is_link_only": False,
                    "mimetype": "text/markdown",
                }
            ],
            "size": 4,
            "is_public": True,
            "is_embargoed": False,
            "download_disabled": False,
            "license": {
                "name": "CC0",
                "url": "https://creativecommons.org/publicdomain/zero/1.0/",
            },
            **changes,
        }

    return detail


@pytest.fixture
def zenodo():
    def detail(source_id=101, **changes):
        return {
            "id": source_id,
            "conceptrecid": "100",
            "doi": f"10.1234/dataset.{source_id}",
            "conceptdoi": "10.1234/dataset.100",
            "links": {"self_html": f"https://zenodo.org/records/{source_id}"},
            "metadata": {
                "title": "Fixture",
                "resource_type": {"type": "dataset"},
                "description": "<p>Fixture text</p>",
                "access_right": "open",
                "publication_date": "2026-03",
                "version": "v1",
                "license": {"id": "cc-by-4.0"},
                "keywords": ["fixture"],
            },
            "files": [{"key": "fixture.csv", "size": 2, "type": "csv"}],
            **changes,
        }

    return detail


@pytest.fixture
def engine():
    value = os.environ.get("DATAFINDER_TEST_DATABASE_URL")
    if not value:
        pytest.fail(
            "Set DATAFINDER_TEST_DATABASE_URL to the disposable PostgreSQL test database"
        )
    url = make_url(value)
    if not url.database or not url.database.endswith("_test"):
        pytest.fail("Tests require a PostgreSQL database with a name ending in _test")
    schema = f"test_{uuid4().hex}"
    connection_factory = engine_for(url)
    with connection_factory.begin() as connection:
        connection.exec_driver_sql(f"CREATE SCHEMA {schema}")
    scoped = engine_for(
        url.update_query_dict({"options": f"-csearch_path={schema},public"})
    )
    try:
        config = Config("alembic.ini")
        with scoped.connect() as connection:
            config.attributes["connection"] = connection
            command.upgrade(config, "head")
        yield scoped
    finally:
        scoped.dispose()
        with connection_factory.begin() as connection:
            connection.exec_driver_sql(f"DROP SCHEMA {schema} CASCADE")
        connection_factory.dispose()
