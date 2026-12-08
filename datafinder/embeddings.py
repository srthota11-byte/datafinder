"""Restartable embeddings for an immutable eligible revision and input."""

import argparse
import json
import resource
from pathlib import Path
from time import perf_counter

from sqlalchemy import text

from .catalog import CURRENT
from .encoder import DEFAULT_PATH, MiniLM
from .schema import engine_for
from .vector_query import INPUT_HASH, INPUT_TEXT, vector_literal

WRITE = text("""
    INSERT INTO revision_embeddings (revision_id, encoder_key, model_revision, input_hash, embedding)
    VALUES (:id, :key, :revision, :input_hash, CAST(:embedding AS vector(384)))
    ON CONFLICT (revision_id, encoder_key, model_revision) DO UPDATE
    SET input_hash = EXCLUDED.input_hash, embedding = EXCLUDED.embedding
    WHERE revision_embeddings.input_hash <> EXCLUDED.input_hash
""")


def peak_rss_bytes():
    import sys

    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return peak if sys.platform == "darwin" else peak * 1024


def build(engine, encoder, *, batch_size=24, max_batches=None):
    if not 1 <= batch_size <= 128:
        raise ValueError("invalid_embedding_batch_size")
    after = 0
    written = batches = 0
    encoding_s = 0.0
    started = perf_counter()
    while max_batches is None or batches < max_batches:
        with engine.connect() as connection:
            rows = (
                connection.execute(
                    text(f"""
                SELECT r.id, {INPUT_TEXT} AS input, {INPUT_HASH} AS input_hash
                {CURRENT}
                AND r.id > :after AND NOT EXISTS (
                    SELECT 1 FROM revision_embeddings e
                    WHERE e.revision_id = r.id AND e.encoder_key = :key
                    AND e.model_revision = :revision AND e.input_hash = {INPUT_HASH}
                ) ORDER BY r.id LIMIT :batch_size
            """),
                    {
                        "after": after,
                        "key": encoder.key,
                        "revision": encoder.revision,
                        "batch_size": batch_size,
                    },
                )
                .mappings()
                .all()
            )
        if not rows:
            break
        encode_start = perf_counter()
        embeddings = encoder.encode([row.input for row in rows])
        encoding_s += perf_counter() - encode_start
        payload = [
            {
                "id": row.id,
                "input_hash": row.input_hash,
                "key": encoder.key,
                "revision": encoder.revision,
                "embedding": vector_literal(vector),
            }
            for row, vector in zip(rows, embeddings, strict=True)
        ]
        with engine.begin() as connection:
            # A later catalog revision has its own ID. The query checks the input hash again.
            result = connection.execute(WRITE, payload)
            written += result.rowcount
        after = rows[-1].id
        batches += 1
    elapsed = perf_counter() - started
    return {
        "writes": written,
        "batches": batches,
        "batch_size": batch_size,
        "elapsed_seconds": elapsed,
        "encoding_seconds": encoding_s,
        "documents_per_second": written / elapsed,
        "peak_process_rss_bytes": peak_rss_bytes(),
        "startup_seconds": getattr(encoder, "startup_seconds", None),
        "model_revision": encoder.revision,
        "encoder_key": encoder.key,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, default=DEFAULT_PATH)
    parser.add_argument("--batch-size", type=int, default=24)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if args.output and Path(".local").resolve() not in args.output.resolve().parents:
        parser.error("output must be inside .local/")
    engine = engine_for()
    if not (
        engine.url.database.startswith("datafinder_phase2b")
        or engine.url.database == "datafinder_phase3b"
    ):
        parser.error("use a disposable Phase 2B or Phase 3B database")
    try:
        result = build(engine, MiniLM(args.directory), batch_size=args.batch_size)
    finally:
        engine.dispose()
    encoded = json.dumps(result, indent=2) + "\n"
    if args.output:
        args.output.write_text(encoded)
        args.output.chmod(0o600)
    print(encoded, end="")


if __name__ == "__main__":
    main()
