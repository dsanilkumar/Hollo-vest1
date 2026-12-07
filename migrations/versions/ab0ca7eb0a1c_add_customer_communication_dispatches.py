"""add customer communication dispatches

Revision ID: ab0ca7eb0a1c
Revises: 39f7dbf61641
Create Date: 2026-12-03 16:35:42.556482

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa



revision: str = 'ab0ca7eb0a1c'
down_revision: Union[str, Sequence[str], None] = '39f7dbf61641'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""

    op.create_table('communication_dispatches',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('organization_id', sa.Uuid(), nullable=False),
    sa.Column('customer_id', sa.Uuid(), nullable=False),
    sa.Column('enquiry_id', sa.Uuid(), nullable=False),
    sa.Column('channel', sa.String(length=30), nullable=False),
    sa.Column('purpose', sa.String(length=100), nullable=False),
    sa.Column('recipient', sa.String(length=255), nullable=False),
    sa.Column('content', sa.Text(), nullable=False),
    sa.Column('provider', sa.String(length=50), nullable=False),
    sa.Column('external_message_id', sa.String(length=255), nullable=True),
    sa.Column('status', sa.String(length=30), nullable=False),
    sa.Column('scheduled_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('processed_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('last_error', sa.Text(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("channel IN ('whatsapp', 'phone', 'email', 'sms')", name='ck_communication_channel'),
    sa.CheckConstraint("status IN ('pending', 'processing', 'simulated', 'submitted', 'sent', 'delivered', 'read', 'failed', 'cancelled', 'unknown')", name='ck_communication_status'),
    sa.ForeignKeyConstraint(['customer_id'], ['customers.id'], ),
    sa.ForeignKeyConstraint(['enquiry_id'], ['enquiries.id'], ),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('enquiry_id', 'channel', 'purpose', name='uq_communication_enquiry_channel_purpose'),
    sa.UniqueConstraint('external_message_id')
    )
    op.create_index(op.f('ix_communication_dispatches_customer_id'), 'communication_dispatches', ['customer_id'], unique=False)
    op.create_index(op.f('ix_communication_dispatches_enquiry_id'), 'communication_dispatches', ['enquiry_id'], unique=False)
    op.create_index(op.f('ix_communication_dispatches_organization_id'), 'communication_dispatches', ['organization_id'], unique=False)
    op.create_index('ix_communication_status_schedule', 'communication_dispatches', ['status', 'scheduled_at'], unique=False)



def downgrade() -> None:
    """Downgrade schema."""

    op.drop_index('ix_communication_status_schedule', table_name='communication_dispatches')
    op.drop_index(op.f('ix_communication_dispatches_organization_id'), table_name='communication_dispatches')
    op.drop_index(op.f('ix_communication_dispatches_enquiry_id'), table_name='communication_dispatches')
    op.drop_index(op.f('ix_communication_dispatches_customer_id'), table_name='communication_dispatches')
    op.drop_table('communication_dispatches')

