"""Add phases 12–15 customer journey tables."""
from alembic import op
import sqlalchemy as sa

revision = "46bd87a15015"
down_revision = "95fa3bb299ee"
branch_labels = None
depends_on = None

def upgrade():

    op.create_table('appointment_requests',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('organization_id', sa.Uuid(), nullable=False),
    sa.Column('customer_id', sa.Uuid(), nullable=False),
    sa.Column('enquiry_id', sa.Uuid(), nullable=False),
    sa.Column('request_id', sa.Uuid(), nullable=False),
    sa.Column('mode', sa.String(length=20), nullable=False),
    sa.Column('preferred_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('location', sa.String(length=200), nullable=False),
    sa.Column('note', sa.Text(), nullable=False),
    sa.Column('status', sa.String(length=20), nullable=False),
    sa.Column('decision_by', sa.Uuid(), nullable=True),
    sa.Column('decision_note', sa.Text(), nullable=True),
    sa.Column('decided_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("mode IN ('branch_visit','phone','video')", name='ck_appointment_mode'),
    sa.CheckConstraint("status IN ('requested','confirmed','declined','cancelled')", name='ck_appointment_status'),
    sa.ForeignKeyConstraint(['customer_id'], ['customers.id'], ),
    sa.ForeignKeyConstraint(['decision_by'], ['users.id'], ),
    sa.ForeignKeyConstraint(['enquiry_id'], ['enquiries.id'], ),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('customer_id', 'request_id', name='uq_appointment_customer_request')
    )
    op.create_index(op.f('ix_appointment_requests_customer_id'), 'appointment_requests', ['customer_id'], unique=False)
    op.create_index(op.f('ix_appointment_requests_enquiry_id'), 'appointment_requests', ['enquiry_id'], unique=False)
    op.create_index(op.f('ix_appointment_requests_organization_id'), 'appointment_requests', ['organization_id'], unique=False)
    op.create_index(op.f('ix_appointment_requests_status'), 'appointment_requests', ['status'], unique=False)
    op.create_table('follow_up_plans',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('organization_id', sa.Uuid(), nullable=False),
    sa.Column('customer_id', sa.Uuid(), nullable=False),
    sa.Column('enquiry_id', sa.Uuid(), nullable=False),
    sa.Column('status', sa.String(length=20), nullable=False),
    sa.Column('next_day', sa.Integer(), nullable=False),
    sa.Column('next_due_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('channels', sa.JSON(), nullable=False),
    sa.Column('reason', sa.String(length=100), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("status IN ('active','waiting','completed','stopped','escalated')", name='ck_follow_up_plan_status'),
    sa.CheckConstraint('next_day BETWEEN 1 AND 4', name='ck_follow_up_next_day'),
    sa.ForeignKeyConstraint(['customer_id'], ['customers.id'], ),
    sa.ForeignKeyConstraint(['enquiry_id'], ['enquiries.id'], ),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('enquiry_id', name='uq_follow_up_plan_enquiry')
    )
    op.create_index(op.f('ix_follow_up_plans_customer_id'), 'follow_up_plans', ['customer_id'], unique=False)
    op.create_index(op.f('ix_follow_up_plans_enquiry_id'), 'follow_up_plans', ['enquiry_id'], unique=False)
    op.create_index(op.f('ix_follow_up_plans_next_due_at'), 'follow_up_plans', ['next_due_at'], unique=False)
    op.create_index(op.f('ix_follow_up_plans_organization_id'), 'follow_up_plans', ['organization_id'], unique=False)
    op.create_index(op.f('ix_follow_up_plans_status'), 'follow_up_plans', ['status'], unique=False)
    op.create_table('lead_reviews',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('organization_id', sa.Uuid(), nullable=False),
    sa.Column('customer_id', sa.Uuid(), nullable=False),
    sa.Column('enquiry_id', sa.Uuid(), nullable=False),
    sa.Column('status', sa.String(length=20), nullable=False),
    sa.Column('signal', sa.String(length=30), nullable=False),
    sa.Column('source', sa.String(length=30), nullable=False),
    sa.Column('is_simulated', sa.Boolean(), nullable=False),
    sa.Column('decision_by', sa.Uuid(), nullable=True),
    sa.Column('decision_note', sa.Text(), nullable=True),
    sa.Column('decided_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("status IN ('pending','approved','rejected','withdrawn')", name='ck_lead_review_status'),
    sa.ForeignKeyConstraint(['customer_id'], ['customers.id'], ),
    sa.ForeignKeyConstraint(['decision_by'], ['users.id'], ),
    sa.ForeignKeyConstraint(['enquiry_id'], ['enquiries.id'], ),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('enquiry_id', name='uq_lead_review_enquiry')
    )
    op.create_index(op.f('ix_lead_reviews_customer_id'), 'lead_reviews', ['customer_id'], unique=False)
    op.create_index(op.f('ix_lead_reviews_enquiry_id'), 'lead_reviews', ['enquiry_id'], unique=False)
    op.create_index(op.f('ix_lead_reviews_organization_id'), 'lead_reviews', ['organization_id'], unique=False)
    op.create_index(op.f('ix_lead_reviews_status'), 'lead_reviews', ['status'], unique=False)
    op.create_table('follow_up_steps',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('plan_id', sa.Uuid(), nullable=False),
    sa.Column('day', sa.Integer(), nullable=False),
    sa.Column('scheduled_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('status', sa.String(length=20), nullable=False),
    sa.Column('channels', sa.JSON(), nullable=False),
    sa.Column('reason', sa.String(length=100), nullable=True),
    sa.Column('processed_at', sa.DateTime(timezone=True), nullable=True),
    sa.CheckConstraint("status IN ('scheduled','queued','skipped','cancelled')", name='ck_follow_up_step_status'),
    sa.CheckConstraint('day BETWEEN 1 AND 3', name='ck_follow_up_step_day'),
    sa.ForeignKeyConstraint(['plan_id'], ['follow_up_plans.id'], ),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('plan_id', 'day', name='uq_follow_up_plan_day')
    )
    op.create_index(op.f('ix_follow_up_steps_plan_id'), 'follow_up_steps', ['plan_id'], unique=False)
    op.create_table('voice_sessions',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('organization_id', sa.Uuid(), nullable=False),
    sa.Column('customer_id', sa.Uuid(), nullable=False),
    sa.Column('enquiry_id', sa.Uuid(), nullable=False),
    sa.Column('dispatch_id', sa.Uuid(), nullable=True),
    sa.Column('request_id', sa.Uuid(), nullable=False),
    sa.Column('status', sa.String(length=20), nullable=False),
    sa.Column('opening', sa.Text(), nullable=False),
    sa.Column('outcome', sa.String(length=30), nullable=True),
    sa.Column('is_simulated', sa.Boolean(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('ended_at', sa.DateTime(timezone=True), nullable=True),
    sa.CheckConstraint("status IN ('active','completed','cancelled')", name='ck_voice_session_status'),
    sa.ForeignKeyConstraint(['customer_id'], ['customers.id'], ),
    sa.ForeignKeyConstraint(['dispatch_id'], ['communication_dispatches.id'], ),
    sa.ForeignKeyConstraint(['enquiry_id'], ['enquiries.id'], ),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('customer_id', 'request_id', name='uq_voice_customer_request'),
    sa.UniqueConstraint('dispatch_id')
    )
    op.create_index(op.f('ix_voice_sessions_customer_id'), 'voice_sessions', ['customer_id'], unique=False)
    op.create_index(op.f('ix_voice_sessions_enquiry_id'), 'voice_sessions', ['enquiry_id'], unique=False)
    op.create_index(op.f('ix_voice_sessions_organization_id'), 'voice_sessions', ['organization_id'], unique=False)
    op.create_table('voice_turns',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('session_id', sa.Uuid(), nullable=False),
    sa.Column('request_id', sa.Uuid(), nullable=False),
    sa.Column('customer_text', sa.Text(), nullable=False),
    sa.Column('assistant_text', sa.Text(), nullable=False),
    sa.Column('reply_provider', sa.String(length=20), nullable=False),
    sa.Column('classification', sa.String(length=30), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['session_id'], ['voice_sessions.id'], ),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('session_id', 'request_id', name='uq_voice_turn_request')
    )
    op.create_index(op.f('ix_voice_turns_session_id'), 'voice_turns', ['session_id'], unique=False)


def downgrade():

    op.drop_index(op.f('ix_voice_turns_session_id'), table_name='voice_turns')
    op.drop_table('voice_turns')
    op.drop_index(op.f('ix_voice_sessions_organization_id'), table_name='voice_sessions')
    op.drop_index(op.f('ix_voice_sessions_enquiry_id'), table_name='voice_sessions')
    op.drop_index(op.f('ix_voice_sessions_customer_id'), table_name='voice_sessions')
    op.drop_table('voice_sessions')
    op.drop_index(op.f('ix_follow_up_steps_plan_id'), table_name='follow_up_steps')
    op.drop_table('follow_up_steps')
    op.drop_index(op.f('ix_lead_reviews_status'), table_name='lead_reviews')
    op.drop_index(op.f('ix_lead_reviews_organization_id'), table_name='lead_reviews')
    op.drop_index(op.f('ix_lead_reviews_enquiry_id'), table_name='lead_reviews')
    op.drop_index(op.f('ix_lead_reviews_customer_id'), table_name='lead_reviews')
    op.drop_table('lead_reviews')
    op.drop_index(op.f('ix_follow_up_plans_status'), table_name='follow_up_plans')
    op.drop_index(op.f('ix_follow_up_plans_organization_id'), table_name='follow_up_plans')
    op.drop_index(op.f('ix_follow_up_plans_next_due_at'), table_name='follow_up_plans')
    op.drop_index(op.f('ix_follow_up_plans_enquiry_id'), table_name='follow_up_plans')
    op.drop_index(op.f('ix_follow_up_plans_customer_id'), table_name='follow_up_plans')
    op.drop_table('follow_up_plans')
    op.drop_index(op.f('ix_appointment_requests_status'), table_name='appointment_requests')
    op.drop_index(op.f('ix_appointment_requests_organization_id'), table_name='appointment_requests')
    op.drop_index(op.f('ix_appointment_requests_enquiry_id'), table_name='appointment_requests')
    op.drop_index(op.f('ix_appointment_requests_customer_id'), table_name='appointment_requests')
    op.drop_table('appointment_requests')

