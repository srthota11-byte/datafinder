"""Classify current license evidence and store bounded profile summaries."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade():
    op.create_index("ix_field_audits_revision_id", "field_audits", ["revision_id"])
    op.execute("""
        CREATE FUNCTION datafinder_license_evidence(queried_revision bigint) RETURNS text
        LANGUAGE sql STABLE AS $$
            SELECT CASE coalesce(max(CASE
                WHEN checks->>'license_resolution' = 'confirmed_contradiction' THEN 3
                WHEN checks->>'license_resolution' = 'non_comparable'
                     OR checks->>'license_label' = 'not_comparable' THEN 2
                WHEN checks->>'license_resolution' = 'unresolved'
                     OR checks->>'license_label' = 'mismatch' THEN 1
                ELSE 0 END), 0)
                WHEN 3 THEN 'confirmed_contradiction'
                WHEN 2 THEN 'non_comparable'
                WHEN 1 THEN 'unresolved'
                ELSE 'declared' END
            FROM field_audits WHERE revision_id = queried_revision
        $$
    """)
    op.create_table(
        "profile_attempts",
        sa.Column("id", sa.BigInteger(), sa.Identity(), primary_key=True),
        sa.Column(
            "revision_id",
            sa.BigInteger(),
            sa.ForeignKey("revisions.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("file_id", sa.String(64), nullable=False),
        sa.Column("file_name", sa.String(180), nullable=False),
        sa.Column("file_format", sa.String(10), nullable=False),
        sa.Column("source_version", sa.String()),
        sa.Column("input_key", sa.String(64), nullable=False),
        sa.Column("file_sha256", sa.String(64)),
        sa.Column("configuration_hash", sa.String(64), nullable=False),
        sa.Column("status", sa.String(15), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True)),
        sa.Column("error_code", sa.String(40)),
        sa.Column("report", JSONB()),
        sa.UniqueConstraint(
            "revision_id", "file_id", "input_key", "configuration_hash"
        ),
        sa.CheckConstraint(
            "status IN ('running', 'completed', 'failed', 'interrupted')"
        ),
        sa.CheckConstraint("(status = 'completed') = (report IS NOT NULL)"),
    )
    op.create_index(
        "ix_profile_attempts_revision_id", "profile_attempts", ["revision_id"]
    )


def downgrade():
    op.drop_table("profile_attempts")
    op.execute("DROP FUNCTION datafinder_license_evidence(bigint)")
    op.drop_index("ix_field_audits_revision_id", table_name="field_audits")
