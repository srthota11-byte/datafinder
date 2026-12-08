"""Bind a verified loading recipe and attribution to a completed profile."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "profile_grants",
        sa.Column(
            "attempt_id",
            sa.BigInteger(),
            sa.ForeignKey("profile_attempts.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("attestation", JSONB(), nullable=False),
    )


def downgrade():
    op.drop_table("profile_grants")
