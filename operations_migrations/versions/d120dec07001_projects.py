"""Add persistent projects and tasks without changing existing records."""
from alembic import op
import sqlalchemy as sa
revision = 'd120dec07001'
down_revision = 'c120dec04016'
branch_labels = None
depends_on = None

def common():
    return [sa.Column('id',sa.Uuid(),primary_key=True),sa.Column('organization_id',sa.Uuid(),sa.ForeignKey('organizations.id'),nullable=False),sa.Column('created_at',sa.DateTime(timezone=True),server_default=sa.func.now(),nullable=False)]

def upgrade():
    op.create_table('projects', *common(), sa.Column('title',sa.String(150),nullable=False),sa.Column('customer_id',sa.Uuid()),sa.Column('service',sa.String(30),nullable=False),sa.Column('description',sa.Text(),nullable=False),sa.Column('due_date',sa.DateTime(timezone=True)),sa.Column('status',sa.String(20),nullable=False),sa.CheckConstraint("status IN ('planned','active','on_hold','completed')",name='ck_project_status'))
    op.create_index('ix_projects_organization_id','projects',['organization_id'])
    op.create_table('project_tasks', *common(),sa.Column('project_id',sa.Uuid(),sa.ForeignKey('projects.id'),nullable=False),sa.Column('employee_id',sa.Uuid(),sa.ForeignKey('employees.id')),sa.Column('title',sa.String(150),nullable=False),sa.Column('description',sa.Text(),nullable=False),sa.Column('due_date',sa.DateTime(timezone=True)),sa.Column('progress',sa.Integer(),nullable=False),sa.Column('status',sa.String(20),nullable=False),sa.CheckConstraint('progress BETWEEN 0 AND 100',name='ck_task_progress'),sa.CheckConstraint("(status='done' AND progress=100) OR (status IN ('todo','in_progress','blocked') AND progress<100)",name='ck_task_status'))
    op.create_index('ix_project_tasks_organization_id','project_tasks',['organization_id'])
    op.create_index('ix_project_tasks_project_id','project_tasks',['project_id'])

def downgrade():
    op.drop_table('project_tasks')
    op.drop_table('projects')
