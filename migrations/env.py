from logging.config import fileConfig

from alembic import context

from app.core.config import settings

from app.core.database import Base, engine

import app.shared.models
import app.customer.models
import app.automation.models
import app.communications.models
import app.journey.models

config = context.config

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

        dialect_opts={

            "paramstyle": "named"

        },

        compare_type=True

    )

    with context.begin_transaction():

        context.run_migrations()

def run_migrations_online():

    with engine.connect() as connection:

        context.configure(

            connection=connection,

            target_metadata=target_metadata,

            compare_type=True

        )

        with context.begin_transaction():

            context.run_migrations()

if context.is_offline_mode():

    run_migrations_offline()

else:

    run_migrations_online()