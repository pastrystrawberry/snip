"""Add asynchronous report job metadata and tenant/requester constraints.

Rows track queue state, MinIO object location, expiry and errors; the API stores
the job before publishing its ID to the report worker.

Revision ID: f51c6e45902a
Revises: 4c3d16876bdf
Create Date: 2026-12-21 23:08:20.868055
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'f51c6e45902a'
down_revision: Union[str, Sequence[str], None] = '4c3d16876bdf'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Create report lifecycle storage with tenant/requester relationships and index."""
    op.create_table(
        'reports',
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('tenant_id', sa.BigInteger(), nullable=False),
        sa.Column('requested_by', sa.BigInteger(), nullable=False),
        sa.Column(
            'status',
            sa.Enum(
                'queued', 'running', 'ready', 'failed',
                name='reportstatus'
            ),
            nullable=False
        ),
        sa.Column('file_path', sa.String(length=500), nullable=True),
        sa.Column('download_token_hash', sa.CHAR(length=64), nullable=True),
        sa.Column('expires_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('error_message', sa.Text(), nullable=True),
        sa.Column(
            'created_at',
            sa.TIMESTAMP(timezone=True),
            server_default=sa.text('now()'),
            nullable=False
        ),
        sa.Column('completed_at', sa.DateTime(timezone=True), nullable=True),

        sa.ForeignKeyConstraint(
            ['tenant_id'],
            ['tenants.id'],
            name='fk_reports_tenant_id'
        ),
        sa.ForeignKeyConstraint(
            ['requested_by', 'tenant_id'],
            ['users.id', 'users.tenant_id'],
            name='fk_report_requested_by_tenant'
        ),

        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('download_token_hash')
    )

    op.create_index(
        op.f('ix_reports_tenant_id'),
        'reports',
        ['tenant_id'],
        unique=False
    )


def downgrade() -> None:
    """Drop report index and table."""
    op.drop_index(
        op.f('ix_reports_tenant_id'),
        table_name='reports'
    )
    op.drop_table('reports')