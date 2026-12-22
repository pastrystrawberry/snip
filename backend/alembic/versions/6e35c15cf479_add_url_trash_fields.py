"""Add soft-delete timestamp and unique token for delayed URL deletion.

The token lets the deletion worker reject a delayed message after a URL has
been restored, without needing to remove that message from RabbitMQ.

Revision ID: 6e35c15cf479
Revises: abd686db5e35
Create Date: 2026-12-22 23:29:53.894290
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '6e35c15cf479'
down_revision: Union[str, Sequence[str], None] = 'abd686db5e35'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Add nullable trash state and a unique token used to reject stale queue events."""
    op.add_column(
        'urls',
        sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True)
    )

    op.add_column(
        'urls',
        sa.Column('deletion_token', sa.String(length=36), nullable=True)
    )

    op.create_unique_constraint(
        'uq_urls_deletion_token',
        'urls',
        ['deletion_token']
    )


def downgrade() -> None:
    """Drop the deletion token constraint and both Trash columns."""
    op.drop_constraint(
        'uq_urls_deletion_token',
        'urls',
        type_='unique'
    )

    op.drop_column('urls', 'deletion_token')
    op.drop_column('urls', 'deleted_at')