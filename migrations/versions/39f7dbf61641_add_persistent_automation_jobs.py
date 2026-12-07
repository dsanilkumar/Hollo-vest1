"""add persistent automation jobs

Revision ID: 39f7dbf61641
Revises: d81258599b0b
Create Date: 2026-12-03 15:44:20.506308

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa



revision: str = '39f7dbf61641'
down_revision: Union[str, Sequence[str], None] = 'd81258599b0b'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""

    op.create_table('automation_jobs',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('organization_id', sa.Uuid(), nullable=False),
    sa.Column('enquiry_id', sa.Uuid(), nullable=False),
    sa.Column('job_type', sa.String(length=50), nullable=False),
    sa.Column('status', sa.String(length=20), nullable=False),
    sa.Column('attempts', sa.Integer(), nullable=False),
    sa.Column('max_attempts', sa.Integer(), nullable=False),
    sa.Column('scheduled_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('started_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('completed_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('locked_until', sa.DateTime(timezone=True), nullable=True),
    sa.Column('lock_token', sa.Uuid(), nullable=True),
    sa.Column('last_error', sa.Text(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("status IN ('pending', 'running', 'completed', 'retry', 'failed', 'cancelled')", name='ck_automation_status'),
    sa.CheckConstraint('attempts >= 0', name='ck_automation_attempts'),
    sa.CheckConstraint('max_attempts > 0', name='ck_automation_max_attempts'),
    sa.ForeignKeyConstraint(['enquiry_id'], ['enquiries.id'], ),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('enquiry_id', 'job_type', name='uq_automation_enquiry_job')
    )
    op.create_index(op.f('ix_automation_jobs_enquiry_id'), 'automation_jobs', ['enquiry_id'], unique=False)
    op.create_index(op.f('ix_automation_jobs_organization_id'), 'automation_jobs', ['organization_id'], unique=False)
    op.create_index('ix_automation_status_schedule', 'automation_jobs', ['status', 'scheduled_at'], unique=False)



def downgrade() -> None:
    """Downgrade schema."""

    op.drop_index('ix_automation_status_schedule', table_name='automation_jobs')
    op.drop_index(op.f('ix_automation_jobs_organization_id'), table_name='automation_jobs')
    op.drop_index(op.f('ix_automation_jobs_enquiry_id'), table_name='automation_jobs')
    op.drop_table('automation_jobs')

