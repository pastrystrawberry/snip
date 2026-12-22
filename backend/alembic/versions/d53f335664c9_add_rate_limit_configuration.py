"""Add per-short-link rate-limit configuration with safe disabled defaults.

Existing rows receive disabled limits, ten requests, and a sixty-second window;
the redirect path consults Redis only when the new enable flag is true.
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "d53f335664c9"
down_revision: Union[str, Sequence[str], None] = "ec0bdc0ae515"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Add disabled-by-default request limits with defaults for existing links."""
    # Server defaults let existing URL rows satisfy the new NOT NULL columns.
    op.add_column(
        "urls",
        sa.Column(
            "rate_limit_en",
            sa.Boolean(),
            nullable=False,
            server_default=sa.false(),
        ),
    )
    op.add_column(
        "urls",
        sa.Column(
            "max_requests",
            sa.Integer(),
            nullable=False,
            server_default="10",
        ),
    )
    op.add_column(
        "urls",
        sa.Column(
            "rate_limit_window",
            sa.Integer(),
            nullable=False,
            server_default="60",
        ),
    )


def downgrade() -> None:
    """Remove all per-link rate-limit configuration columns."""
    op.drop_column("urls", "rate_limit_window")
    op.drop_column("urls", "max_requests")
    op.drop_column("urls", "rate_limit_en")
