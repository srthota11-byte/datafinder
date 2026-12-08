"""Compare an actual small revision batch with rebuilding the same scratch catalog."""

import argparse
import json
from pathlib import Path

import numpy as np
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from .embeddings import build
from .encoder import DEFAULT_PATH, MiniLM
from .freeze import catalog_rows, local_json
from .harvest import fingerprint
from .ingest import save_record
from .schema import Revision, engine_for


def changed_vectors(connection, ids, encoder):
    return {
        row.id: np.asarray(json.loads(row.vector), dtype=np.float32)
        for row in connection.execute(
            text("""
            SELECT revision_id AS id, embedding::text AS vector FROM revision_embeddings
            WHERE revision_id = ANY(:ids) AND encoder_key = :key AND model_revision = :revision
        """),
            {"ids": ids, "key": encoder.key, "revision": encoder.revision},
        )
    }


def trial(engine, encoder, count):
    with engine.connect() as connection:
        rows = catalog_rows(connection)
        current = connection.scalar(
            text("""
            SELECT count(*) FROM revision_embeddings WHERE encoder_key=:key AND model_revision=:revision
        """),
            {"key": encoder.key, "revision": encoder.revision},
        )
    if current != len(rows) or not 1 <= count <= min(50, len(rows)):
        raise ValueError("scratch_copy_requires_a_complete_current_vector_set")
    chosen = [
        row
        for index, row in enumerate(rows)
        if row.source_id and index % max(len(rows) // count, 1) == 0
    ][:count]
    with Session(engine) as session, session.begin():
        new_ids = []
        for row in chosen:
            canonical = {
                **row.canonical,
                "title": row.canonical["title"] + " [measurement copy]",
            }
            snapshot = {
                **session.scalar(
                    select(Revision.evidence).where(Revision.id == row.id)
                ),
                "scratch_trial": True,
            }
            new_ids.append(
                save_record(session, canonical, snapshot, fingerprint(canonical))
            )
    encoder.encode(["local performance warmup"] * 4)
    incremental = build(engine, encoder, batch_size=24)
    with engine.begin() as connection:
        before = changed_vectors(connection, new_ids, encoder)
        # This command is restricted to the specifically named disposable scratch database.
        connection.execute(text("TRUNCATE revision_embeddings"))
    encoder.encode(["local performance warmup"] * 4)
    complete = build(engine, encoder, batch_size=24)
    with engine.connect() as connection:
        after = changed_vectors(connection, new_ids, encoder)
    if (
        incremental["writes"] != count
        or complete["writes"] != len(rows)
        or before.keys() != after.keys()
    ):
        raise ValueError("embedding_workload_counts_did_not_match")
    difference = max(float(np.max(np.abs(before[key] - after[key]))) for key in before)
    if difference > 1e-5:
        raise ValueError("changed_batch_vectors_disagree_with_full_rebuild")
    return {
        "catalog_size": len(rows),
        "changed_rows": count,
        "incremental": incremental,
        "complete": complete,
        "max_absolute_difference": difference,
        "conditions": "One warmed MiniLM session, CPU, PostgreSQL, batch size 24 and the same modified scratch catalog.",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--changed", type=int, default=20)
    parser.add_argument(
        "--output", type=Path, default=Path(".local/phase2b-embedding-trial.json")
    )
    args = parser.parse_args()
    if Path(".local").resolve() not in args.output.resolve().parents:
        parser.error("output must be under .local/")
    engine = engine_for()
    if engine.url.database != "datafinder_phase2b_compare":
        parser.error(
            "only the disposable datafinder_phase2b_compare database is allowed"
        )
    try:
        result = trial(engine, MiniLM(DEFAULT_PATH), args.changed)
    finally:
        engine.dispose()
    local_json(args.output, result)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
