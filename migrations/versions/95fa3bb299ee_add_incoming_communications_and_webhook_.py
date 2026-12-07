"""add incoming communications and webhook events

Revision ID: 95fa3bb299ee
Revises: ab0ca7eb0a1c
Create Date: 2026-12-03 17:23:30.097169

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa



revision: str = '95fa3bb299ee'
down_revision: Union[str, Sequence[str], None] = 'ab0ca7eb0a1c'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""

    op.create_table('communication_webhook_events',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('organization_id', sa.Uuid(), nullable=False),
    sa.Column('provider', sa.String(length=50), nullable=False),
    sa.Column('event_key', sa.String(length=128), nullable=False),
    sa.Column('event_type', sa.String(length=50), nullable=False),
    sa.Column('status', sa.String(length=30), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('organization_id', 'provider', 'event_key', name='uq_communication_webhook_event')
    )
    op.create_index(op.f('ix_communication_webhook_events_organization_id'), 'communication_webhook_events', ['organization_id'], unique=False)
    op.create_table('incoming_communications',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('organization_id', sa.Uuid(), nullable=False),
    sa.Column('customer_id', sa.Uuid(), nullable=False),
    sa.Column('enquiry_id', sa.Uuid(), nullable=True),
    sa.Column('channel', sa.String(length=30), nullable=False),
    sa.Column('provider', sa.String(length=50), nullable=False),
    sa.Column('external_message_id', sa.String(length=255), nullable=False),
    sa.Column('content', sa.Text(), nullable=False),
    sa.Column('classification', sa.String(length=30), nullable=False),
    sa.Column('requires_review', sa.Boolean(), nullable=False),
    sa.Column('is_simulated', sa.Boolean(), nullable=False),
    sa.Column('received_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("classification IN ('interested', 'not_interested', 'opt_out', 'question', 'contact_request', 'unclear')", name='ck_incoming_classification'),
    sa.ForeignKeyConstraint(['customer_id'], ['customers.id'], ),
    sa.ForeignKeyConstraint(['enquiry_id'], ['enquiries.id'], ),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('organization_id', 'provider', 'external_message_id', name='uq_incoming_provider_message')
    )
    op.create_index(op.f('ix_incoming_communications_customer_id'), 'incoming_communications', ['customer_id'], unique=False)
    op.create_index(op.f('ix_incoming_communications_enquiry_id'), 'incoming_communications', ['enquiry_id'], unique=False)
    op.create_index(op.f('ix_incoming_communications_organization_id'), 'incoming_communications', ['organization_id'], unique=False)



def downgrade() -> None:
    """Downgrade schema."""

    op.drop_index(op.f('ix_incoming_communications_organization_id'), table_name='incoming_communications')
    op.drop_index(op.f('ix_incoming_communications_enquiry_id'), table_name='incoming_communications')
    op.drop_index(op.f('ix_incoming_communications_customer_id'), table_name='incoming_communications')
    op.drop_table('incoming_communications')
    op.drop_index(op.f('ix_communication_webhook_events_organization_id'), table_name='communication_webhook_events')
    op.drop_table('communication_webhook_events')

