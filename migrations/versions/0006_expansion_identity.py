"""Allow provider-native IDs and retain overlap evidence."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade():
    for table in ("datasets", "outcomes", "request_attempts"):
        op.alter_column(
            table, "source_id", existing_type=sa.String(20), type_=sa.String(64)
        )
    op.add_column(
        "outcomes", sa.Column("match_evidence", postgresql.JSONB(), nullable=True)
    )


def downgrade():
    # PostgreSQL refuses to narrow the column when any remaining IDs are too large.
    for table in ("request_attempts", "outcomes", "datasets"):
        op.alter_column(
            table, "source_id", existing_type=sa.String(64), type_=sa.String(20)
        )
    op.drop_column("outcomes", "match_evidence")
