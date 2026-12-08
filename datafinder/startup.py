"""Prepare a dedicated local release database before the API starts."""

import argparse

from alembic import command
from alembic.config import Config
from sqlalchemy import text

from .schema import engine_for

FIXTURE_RECORDS = {("figshare", str(i)) for i in range(101, 106)} | {("zenodo", "106")}


def validate_database(name, mode):
    suffixes = (
        ("_browser_test",) if mode == "fixture" else ("_phase4a", "_phase4a_demo")
    )
    if not name or not name.endswith(suffixes):
        raise ValueError(
            f"Use a dedicated {mode} database ending in {' or '.join(suffixes)}."
        )


def prepare(engine, mode):
    validate_database(engine.url.database, mode)
    with engine.connect() as lock:
        lock.execute(text("SELECT pg_advisory_lock(440004)"))
        try:
            _prepare_locked(engine, mode)
        finally:
            lock.execute(text("SELECT pg_advisory_unlock(440004)"))


def _prepare_locked(engine, mode):
    with engine.connect() as connection:
        config = Config("alembic.ini")
        config.attributes["connection"] = connection
        command.upgrade(config, "head")
    if mode == "product":
        return
    from tests.catalog_fixture import seed
    from tests.fake_encoder import FixtureEncoder
    from tests.profile_fixture import attach

    # Use an independent read so the lock holder never sees a stale seed snapshot.
    with engine.connect() as connection:
        records = set(
            connection.execute(text("SELECT source, source_id FROM datasets"))
        )
    if not records:
        seed(engine)
    elif records != FIXTURE_RECORDS:
        raise ValueError("fixture_database_has_unexpected_catalog")
    attach(engine)
    from .embeddings import build

    build(engine, FixtureEncoder())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("fixture", "product"))
    args = parser.parse_args()
    engine = engine_for()
    try:
        prepare(engine, args.mode)
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
