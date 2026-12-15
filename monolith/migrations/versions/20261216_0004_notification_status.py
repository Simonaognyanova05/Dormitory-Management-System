"""notifications keep the status and reason, so the web can word them in either language

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-16
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0004"
down_revision: str | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# The English messages written so far, by status (notifications.service.MESSAGES).
MESSAGES = {
    "under_review": "Your application is under review.",
    "needs_correction": "Your application was returned for correction.",
    "approved": "Your application was approved.",
    "rejected": "Your application was rejected.",
}


def upgrade() -> None:
    op.add_column("notifications", sa.Column("status", sa.String(length=20), nullable=True), schema="dorm")
    op.add_column("notifications", sa.Column("reason", sa.Text(), nullable=True), schema="dorm")
    for status, message in MESSAGES.items():
        op.execute(
            sa.text(
                "UPDATE dorm.notifications SET status = :status, "
                "reason = NULLIF(substring(message from char_length(:message) + 10), '') "
                "WHERE message = :message OR message LIKE :prefix"
            ).bindparams(status=status, message=message, prefix=message + " Reason: %")
        )


def downgrade() -> None:
    op.drop_column("notifications", "reason", schema="dorm")
    op.drop_column("notifications", "status", schema="dorm")
