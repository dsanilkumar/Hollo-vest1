"""create security audit logs

Revision ID: 81205748a956
Revises: f6f8760cd4ed
Create Date: 2026-12-02 18:55:56.414409

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa



revision: str = '81205748a956'
down_revision: Union[str, Sequence[str], None] = 'f6f8760cd4ed'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""

    op.create_table('security_audit_logs',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('organization_id', sa.Uuid(), nullable=True),
    sa.Column('actor_user_id', sa.Uuid(), nullable=True),
    sa.Column('target_user_id', sa.Uuid(), nullable=True),
    sa.Column('action', sa.String(length=60), nullable=False),
    sa.Column('outcome', sa.String(length=20), nullable=False),
    sa.Column('details', sa.JSON(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['actor_user_id'], ['users.id'], ),
    sa.ForeignKeyConstraint(['organization_id'], ['organizations.id'], ),
    sa.ForeignKeyConstraint(['target_user_id'], ['users.id'], ),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_security_audit_logs_action'), 'security_audit_logs', ['action'], unique=False)
    op.create_index(op.f('ix_security_audit_logs_actor_user_id'), 'security_audit_logs', ['actor_user_id'], unique=False)
    op.create_index(op.f('ix_security_audit_logs_created_at'), 'security_audit_logs', ['created_at'], unique=False)
    op.create_index(op.f('ix_security_audit_logs_organization_id'), 'security_audit_logs', ['organization_id'], unique=False)
    op.create_index(op.f('ix_security_audit_logs_target_user_id'), 'security_audit_logs', ['target_user_id'], unique=False)



def downgrade() -> None:
    """Downgrade schema."""

    op.drop_index(op.f('ix_security_audit_logs_target_user_id'), table_name='security_audit_logs')
    op.drop_index(op.f('ix_security_audit_logs_organization_id'), table_name='security_audit_logs')
    op.drop_index(op.f('ix_security_audit_logs_created_at'), table_name='security_audit_logs')
    op.drop_index(op.f('ix_security_audit_logs_actor_user_id'), table_name='security_audit_logs')
    op.drop_index(op.f('ix_security_audit_logs_action'), table_name='security_audit_logs')
    op.drop_table('security_audit_logs')

