"""Persistent extracted drafts and atomic review audit; no raw save bytes."""

import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade():
    """Add persistent save drafts with a link to the run created by review."""
    op.create_table(
        "save_imports",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("payload", sa.JSON(), nullable=False),
        sa.Column("review", sa.JSON(), nullable=True),
        sa.Column("reviewed_run_id", sa.String(80), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade():
    """Remove the save review table when reverting to the snapshot-only schema."""
    op.drop_table("save_imports")
