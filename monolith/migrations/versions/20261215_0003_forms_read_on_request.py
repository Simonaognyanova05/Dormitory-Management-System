"""placement forms and address registrations are read on request (FR-17, FR-18)

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-15
"""
from collections.abc import Sequence

from alembic import op

revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TYPES = "('placement_form', 'address_registration')"


def upgrade() -> None:
    op.execute(
        f"UPDATE dorm.documents SET processing_status = 'not_started' "
        f"WHERE doc_type IN {TYPES} AND processing_status = 'not_applicable'"
    )


def downgrade() -> None:
    op.execute(
        f"UPDATE dorm.documents SET processing_status = 'not_applicable' "
        f"WHERE doc_type IN {TYPES} AND processing_status = 'not_started'"
    )
