"""Rename the tenant company-name column to match the ORM/API field.

The migration preserves existing values and updates only the column name; the
downgrade restores the historical spelling for reversibility.

Revision ID: 7a28664f77d8
Revises: ed23a70a3681
Create Date: 2026-12-13 00:12:56.969669

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '7a28664f77d8'
down_revision: Union[str, Sequence[str], None] = 'ed23a70a3681'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

def upgrade() -> None:
    """Rename the tenant column while preserving existing stored values."""
    # Keep stored tenant names while bringing the database identifier into line with the model.
    op.alter_column(
        "tenants",
        "companyname",
        new_column_name="company_name",
        existing_type=sa.String(length=255),
        existing_nullable=False
    )


def downgrade() -> None:
    """Restore the legacy tenant column name."""
    op.alter_column(
        "tenants",
        "company_name",
        new_column_name="companyname",
        existing_type=sa.String(length=255),
        existing_nullable=False
    )