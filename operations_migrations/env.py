from logging.config import fileConfig

from alembic import context

from sqlalchemy import create_engine
from sqlalchemy import pool

from operations_app.core.config import get_settings
from operations_app.core.database import Base

from operations_app.operations import models as operations_models
from operations_app.auth import models as auth_models
from operations_app.auth import audit_models
from operations_app.auth import rate_limit_models
from operations_app.operations import business_models


config = context.config

settings = get_settings()


if config.config_file_name is not None:

    fileConfig(
        config.config_file_name
    )


target_metadata = Base.metadata


def run_migrations_offline():

    context.configure(
        url=settings.database_url.render_as_string(
            hide_password=False
        ),
        target_metadata=target_metadata,
        literal_binds=True,
        compare_type=True,
        dialect_opts={
            "paramstyle": "named"
        }
    )

    with context.begin_transaction():
        context.execute("CREATE SCHEMA IF NOT EXISTS operations")
        context.execute("SET search_path TO operations")
        context.run_migrations()


def run_migrations_online():

    # Create the isolated staff schema before opening the migration connection.
    from sqlalchemy import text
    bootstrap = create_engine(settings.database_url, poolclass=pool.NullPool)
    try:
        with bootstrap.begin() as connection:
            connection.execute(text("CREATE SCHEMA IF NOT EXISTS operations"))
    finally:
        bootstrap.dispose()
    from operations_app.core.database import engine
    with engine.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata, compare_type=True)
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():

    run_migrations_offline()

else:

    run_migrations_online()