"""Add the Phase 2A stored catalog search vector and its GIN index."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import TSVECTOR

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
        CREATE FUNCTION datafinder_search_vector(metadata jsonb) RETURNS tsvector
        LANGUAGE sql IMMUTABLE PARALLEL SAFE SET search_path = pg_catalog AS $$
            SELECT
                setweight(to_tsvector('pg_catalog.english', coalesce(metadata->>'title', '')), 'A') ||
                setweight(jsonb_to_tsvector('pg_catalog.english', coalesce(metadata->'tags', '[]'), '["string"]'), 'B') ||
                setweight(jsonb_to_tsvector('pg_catalog.english', coalesce(metadata->'subjects', '[]'), '["string"]'), 'B') ||
                setweight(to_tsvector('pg_catalog.english', coalesce(metadata->>'description', '')), 'D')
        $$
    """)
    op.add_column(
        "revisions",
        sa.Column(
            "search_vector",
            TSVECTOR(),
            sa.Computed("datafinder_search_vector(canonical)", persisted=True),
            nullable=False,
        ),
    )
    op.create_index(
        "ix_revisions_search_vector",
        "revisions",
        ["search_vector"],
        postgresql_using="gin",
    )


def downgrade():
    op.drop_index("ix_revisions_search_vector", table_name="revisions")
    op.drop_column("revisions", "search_vector")
    op.execute("DROP FUNCTION datafinder_search_vector(jsonb)")
