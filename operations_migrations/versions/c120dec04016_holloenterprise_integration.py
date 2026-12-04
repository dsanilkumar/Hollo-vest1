"""Add explicit pricing metadata and durable customer journey references."""
from alembic import op
import sqlalchemy as sa

revision = "c120dec04016"
down_revision = "b120dec03001"
branch_labels = None
depends_on = None

def upgrade():
    op.add_column("inventory", sa.Column("transaction_type", sa.String(20), nullable=True))
    op.add_column("inventory", sa.Column("bedrooms", sa.Integer(), nullable=True))
    op.add_column("inventory", sa.Column("price_basis", sa.String(20), nullable=True))
    op.create_check_constraint("ck_inventory_price_basis", "inventory", "price_basis IN ('total','monthly')")
    op.create_check_constraint("ck_inventory_transaction", "inventory", "transaction_type IN ('purchase','rent')")
    op.create_check_constraint("ck_inventory_bedrooms", "inventory", "bedrooms > 0")
    op.add_column("lead_approvals", sa.Column("customer_review_id", sa.Uuid(), nullable=True))
    op.create_unique_constraint("uq_lead_customer_review", "lead_approvals", ["customer_review_id"])
    op.add_column("customer_visits", sa.Column("enquiry_id", sa.Uuid(), nullable=True))
    op.add_column("appointments", sa.Column("customer_request_id", sa.Uuid(), nullable=True))
    op.create_unique_constraint("uq_appointment_customer_request_link", "appointments", ["customer_request_id"])

def downgrade():
    op.drop_constraint("uq_appointment_customer_request_link", "appointments", type_="unique")
    op.drop_column("appointments", "customer_request_id")
    op.drop_column("customer_visits", "enquiry_id")
    op.drop_constraint("uq_lead_customer_review", "lead_approvals", type_="unique")
    op.drop_column("lead_approvals", "customer_review_id")
    op.drop_constraint("ck_inventory_bedrooms", "inventory", type_="check")
    op.drop_constraint("ck_inventory_transaction", "inventory", type_="check")
    op.drop_constraint("ck_inventory_price_basis", "inventory", type_="check")
    op.drop_column("inventory", "price_basis")
    op.drop_column("inventory", "bedrooms")
    op.drop_column("inventory", "transaction_type")
