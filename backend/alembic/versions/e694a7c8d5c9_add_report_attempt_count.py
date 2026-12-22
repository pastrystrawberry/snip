"""Track report-worker claims/retries in the reports table.

The non-null zero default allows current report rows to remain valid while the
worker increments the count during atomic queued-to-running claims.

Revision ID: e694a7c8d5c9
Revises: f51c6e45902a
Create Date: 2026-12-22 06:33:50.161232

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'e694a7c8d5c9'
down_revision: Union[str, Sequence[str], None] = 'f51c6e45902a'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Add a non-null zero-based counter to track report worker attempts."""
    op.add_column(
        "reports",
        sa.Column(
            "attempt_count",
            sa.Integer(),
            server_default="0",
            nullable=False
        )
    )


def downgrade() -> None:
    """Remove the report attempt counter."""
    op.drop_column("reports", "attempt_count")