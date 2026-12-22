"""Add durable email-job state keyed by the RabbitMQ event ID.

Workers can record attempts, sent status, and last failure independently from
the API process that enqueues the message.

Revision ID: abd686db5e35
Revises: 1d5f34642df2
Create Date: 2026-12-22 10:23:21.167232
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "abd686db5e35"
down_revision: Union[str, Sequence[str], None] = "1d5f34642df2"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Create durable email job status rows and enforce one row per event ID."""
    op.create_table(
        "email_jobs",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("event_id", sa.String(length=26), nullable=False),
        sa.Column("recipient", sa.String(length=255), nullable=False),
        sa.Column("subject", sa.String(length=255), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column(
            "attempt_count",
            sa.Integer(),
            server_default="0",
            nullable=False
        ),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.TIMESTAMP(),
            server_default=sa.text("now()"),
            nullable=False
        ),
        sa.Column("sent_at", sa.DateTime(), nullable=True),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("event_id")
    )


def downgrade() -> None:
    """Remove the email job table."""
    op.drop_table("email_jobs")