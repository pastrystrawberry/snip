"""Add per-short-link rate-limit configuration."""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "d53f335664c9"
down_revision: Union[str, Sequence[str], None] = "ec0bdc0ae515"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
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
    op.drop_column("urls", "rate_limit_window")
    op.drop_column("urls", "max_requests")
    op.drop_column("urls", "rate_limit_en")
