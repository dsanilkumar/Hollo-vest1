from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from operations_app.core.config import get_settings
from operations_app.core.database import engine


def main():

    settings = get_settings()

    print("=" * 50)
    print("HOLLOVEST AI")
    print("Database Connection Test")
    print("=" * 50)

    try:

        with engine.connect() as connection:

            database_name = connection.execute(
                text("SELECT current_database()")
            ).scalar_one()

            database_user = connection.execute(
                text("SELECT current_user")
            ).scalar_one()

            database_version = connection.execute(
                text("SELECT version()")
            ).scalar_one()

            print("Status: Connection successful")
            print(f"Application: {settings.app_name}")
            print(f"Environment: {settings.app_env}")
            print(f"Database: {database_name}")
            print(f"User: {database_user}")
            print(f"Host: {settings.db_host}")
            print(f"Port: {settings.db_port}")
            print(f"Version: {database_version}")

            print("=" * 50)

        return 0

    except SQLAlchemyError as error:

        print("Status: Connection failed")
        print(f"Error: {error}")
        print("=" * 50)

        return 1

    finally:

        engine.dispose()


if __name__ == "__main__":

    raise SystemExit(main())