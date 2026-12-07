"""create persistent login rate limits

Revision ID: 5cf0c5f93ff6
Revises: 81205748a956
Create Date: 2026-12-02 19:12:58.869624

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa



revision: str = '5cf0c5f93ff6'
down_revision: Union[str, Sequence[str], None] = '81205748a956'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""

    op.create_table('login_rate_limits',
    sa.Column('key', sa.String(length=80), nullable=False),
    sa.Column('failed_attempts', sa.Integer(), nullable=False),
    sa.Column('window_started_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('blocked_until', sa.DateTime(timezone=True), nullable=True),
    sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
    sa.CheckConstraint('failed_attempts >= 0', name='ck_login_attempts_nonnegative'),
    sa.PrimaryKeyConstraint('key')
    )
    op.create_index(op.f('ix_login_rate_limits_updated_at'), 'login_rate_limits', ['updated_at'], unique=False)



def downgrade() -> None:
    """Downgrade schema."""

    op.drop_index(op.f('ix_login_rate_limits_updated_at'), table_name='login_rate_limits')
    op.drop_table('login_rate_limits')

