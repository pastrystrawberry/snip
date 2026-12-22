"""add event id to url clicks

Revision ID: 4c3d16876bdf
Revises: d53f335664c9
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "4c3d16876bdf"
down_revision: Union[str, Sequence[str], None] = "d53f335664c9"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "url_clicks",
        sa.Column("event_id", sa.String(length=26), nullable=True)
    )

    op.create_unique_constraint(
        "uq_url_clicks_event_id",
        "url_clicks",
        ["event_id"]
    )


def downgrade() -> None:
    op.drop_constraint(
        "uq_url_clicks_event_id",
        "url_clicks",
        type_="unique"
    )

    op.drop_column("url_clicks", "event_id")