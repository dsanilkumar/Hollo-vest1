from typing import Sequence, Union

from alembic import op

import sqlalchemy as sa


revision: str = "f6f8760cd4ed"

down_revision: Union[str, Sequence[str], None] = "40efc8af561a"

branch_labels: Union[str, Sequence[str], None] = None

depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:

    op.create_unique_constraint(
        "uq_branch_organization_id",
        "branches",
        ["organization_id", "id"]
    )

    op.create_table(
        "users",

        sa.Column(
            "id",
            sa.Uuid(),
            nullable=False
        ),

        sa.Column(
            "organization_id",
            sa.Uuid(),
            nullable=True
        ),

        sa.Column(
            "branch_id",
            sa.Uuid(),
            nullable=True
        ),

        sa.Column(
            "full_name",
            sa.String(length=150),
            nullable=False
        ),

        sa.Column(
            "email",
            sa.String(length=254),
            nullable=False
        ),

        sa.Column(
            "password_hash",
            sa.String(length=500),
            nullable=False
        ),

        sa.Column(
            "role",
            sa.String(length=30),
            nullable=False
        ),

        sa.Column(
            "is_active",
            sa.Boolean(),
            nullable=False
        ),

        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False
        ),

        sa.Column(
            "last_login_at",
            sa.DateTime(timezone=True),
            nullable=True
        ),

        sa.CheckConstraint(
            "role IN ('super_admin', 'company_admin', "
            "'team_leader', 'employee', 'receptionist')",
            name="ck_users_valid_role"
        ),

        sa.CheckConstraint(
            "(role = 'super_admin' "
            "AND organization_id IS NULL "
            "AND branch_id IS NULL) "
            "OR "
            "(role <> 'super_admin' "
            "AND organization_id IS NOT NULL)",
            name="ck_users_organization_scope"
        ),

        sa.CheckConstraint(
            "role NOT IN "
            "('team_leader', 'employee', 'receptionist') "
            "OR branch_id IS NOT NULL",
            name="ck_users_branch_required"
        ),

        sa.ForeignKeyConstraint(
            ["organization_id", "branch_id"],
            ["branches.organization_id", "branches.id"],
            name="fk_users_organization_branch"
        ),

        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"]
        ),

        sa.PrimaryKeyConstraint("id"),

        sa.UniqueConstraint("email")
    )

    op.create_index(
        op.f("ix_users_organization_id"),
        "users",
        ["organization_id"],
        unique=False
    )

    op.create_index(
        op.f("ix_users_branch_id"),
        "users",
        ["branch_id"],
        unique=False
    )

    op.create_table(
        "user_sessions",

        sa.Column(
            "id",
            sa.Uuid(),
            nullable=False
        ),

        sa.Column(
            "user_id",
            sa.Uuid(),
            nullable=False
        ),

        sa.Column(
            "token_hash",
            sa.String(length=64),
            nullable=False
        ),

        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False
        ),

        sa.Column(
            "expires_at",
            sa.DateTime(timezone=True),
            nullable=False
        ),

        sa.Column(
            "revoked_at",
            sa.DateTime(timezone=True),
            nullable=True
        ),

        sa.CheckConstraint(
            "expires_at > created_at",
            name="ck_session_valid_expiration"
        ),

        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            ondelete="CASCADE"
        ),

        sa.PrimaryKeyConstraint("id"),

        sa.UniqueConstraint("token_hash")
    )

    op.create_index(
        op.f("ix_user_sessions_user_id"),
        "user_sessions",
        ["user_id"],
        unique=False
    )

    op.create_index(
        op.f("ix_user_sessions_expires_at"),
        "user_sessions",
        ["expires_at"],
        unique=False
    )


def downgrade() -> None:

    op.drop_index(
        op.f("ix_user_sessions_expires_at"),
        table_name="user_sessions"
    )

    op.drop_index(
        op.f("ix_user_sessions_user_id"),
        table_name="user_sessions"
    )

    op.drop_table("user_sessions")

    op.drop_index(
        op.f("ix_users_branch_id"),
        table_name="users"
    )

    op.drop_index(
        op.f("ix_users_organization_id"),
        table_name="users"
    )

    op.drop_table("users")

    op.drop_constraint(
        "uq_branch_organization_id",
        "branches",
        type_="unique"
    )