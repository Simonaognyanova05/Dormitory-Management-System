"""applicant snapshot

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-13
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "applications",
        sa.Column("applicant_snapshot", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        schema="dorm",
    )


def downgrade() -> None:
    op.drop_column("applications", "applicant_snapshot", schema="dorm")
