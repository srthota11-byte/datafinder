"""Persist bounded discovery queues and exact vector representations."""

import sqlalchemy as sa
from alembic import op
from pgvector.sqlalchemy import Vector
from sqlalchemy.dialects.postgresql import JSONB

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "harvest_queues",
        sa.Column(
            "run_id",
            sa.BigInteger(),
            sa.ForeignKey("ingestion_runs.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("entries", JSONB(), nullable=False),
        sa.Column("statistics", JSONB(), nullable=False),
    )
    op.create_table(
        "revision_embeddings",
        sa.Column(
            "revision_id",
            sa.BigInteger(),
            sa.ForeignKey("revisions.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("encoder_key", sa.String(100), primary_key=True),
        sa.Column("model_revision", sa.String(64), primary_key=True),
        sa.Column("input_hash", sa.String(64), nullable=False),
        sa.Column("embedding", Vector(384), nullable=False),
    )
    op.execute("""
        CREATE FUNCTION datafinder_embedding_text(metadata jsonb) RETURNS text
        LANGUAGE sql IMMUTABLE PARALLEL SAFE SET search_path = pg_catalog AS $$
            SELECT coalesce(metadata->>'title','') || E'\\n' ||
                array_to_string(ARRAY(SELECT jsonb_array_elements_text(
                    nullif(metadata->'tags','null') )), ', ') || E'\\n' ||
                array_to_string(ARRAY(SELECT jsonb_array_elements_text(
                    nullif(metadata->'subjects','null') )), ', ') || E'\\n' ||
                coalesce(metadata->>'description','')
        $$
    """)


def downgrade():
    op.execute("DROP FUNCTION datafinder_embedding_text(jsonb)")
    op.drop_table("revision_embeddings")
    op.drop_table("harvest_queues")
