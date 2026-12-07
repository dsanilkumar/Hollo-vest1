"""Add optional customer profile fields; preserve existing records."""
from alembic import op
import sqlalchemy as sa

revision = "e120dec07002"
down_revision = "46bd87a15015"
branch_labels = None
depends_on = None

def upgrade():
    for name, length in (("city",100),("address",300),("notes",1000)):
        op.add_column("customers", sa.Column(name, sa.String(length), nullable=True))

def downgrade():
    for name in ("notes","address","city"):
        op.drop_column("customers", name)
