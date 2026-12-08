"""SQL fragments and bounds for exact cosine and reciprocal rank fusion."""

CANDIDATE_DEPTH = 100
RRF_K = 60
INPUT_TEXT = "datafinder_embedding_text(r.canonical)"
INPUT_HASH = f"encode(sha256(convert_to({INPUT_TEXT}, 'UTF8')), 'hex')"
EMBEDDING_MATCH = f"""e.revision_id = r.id AND e.encoder_key = :encoder_key
    AND e.model_revision = :model_revision AND e.input_hash = {INPUT_HASH}"""


def vector_literal(values):
    return "[" + ",".join(format(value, ".9g") for value in values) + "]"


def pool_sql(ranker):
    semantic_order = "distance, source, source_id"
    semantic = f"""
        SELECT *, row_number() OVER (ORDER BY {semantic_order}) AS semantic_rank
        FROM filtered WHERE distance IS NOT NULL ORDER BY {semantic_order} LIMIT :candidate_depth
    """
    if ranker == "semantic":
        return f""", semantic AS ({semantic}), pool AS (
            SELECT source, source_id, id, canonical, license_status, dataset_bytes, unknown_filters,
                (1.0 - distance) AS score, ARRAY['embedding_similarity'] AS match_fields
            FROM semantic
        )"""
    return f""", semantic AS ({semantic}), lexical AS (
        SELECT id, row_number() OVER (ORDER BY score DESC, source, source_id) AS lexical_rank
        FROM filtered WHERE score IS NOT NULL
        ORDER BY score DESC, source, source_id LIMIT :candidate_depth
    ), union_ids AS (
        SELECT coalesce(l.id, s.id) AS id, l.lexical_rank, s.semantic_rank
        FROM lexical l FULL JOIN semantic s ON s.id = l.id
    ), pool AS (
        SELECT f.source, f.source_id, f.id, f.canonical, f.license_status, f.dataset_bytes, f.unknown_filters,
            coalesce(1.0 / (:rrf_k + u.lexical_rank), 0) + coalesce(1.0 / (:rrf_k + u.semantic_rank), 0) AS score,
            (CASE WHEN u.lexical_rank IS NOT NULL THEN f.match_fields ELSE ARRAY[]::text[] END)
            || (CASE WHEN u.semantic_rank IS NOT NULL THEN ARRAY['embedding_similarity'] ELSE ARRAY[]::text[] END)
            AS match_fields
        FROM union_ids u JOIN filtered f ON f.id = u.id
    )"""
