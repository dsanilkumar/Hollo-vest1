import argparse
import sys

from getpass import getpass

from pydantic import ValidationError
from sqlalchemy.exc import SQLAlchemyError

from operations_app.core.config import get_settings
from operations_app.core.database import SessionLocal

from operations_app.auth.roles import UserRole
from operations_app.auth.schemas import UserCreate

from operations_app.auth.services import create_user
from operations_app.auth.services import AccountConflictError
from operations_app.auth.services import AccountValidationError

from operations_app.operations.services import get_organization_by_slug


def build_parser():

    parser = argparse.ArgumentParser(
        description="Create Hollovest staff administrator account"
    )

    parser.add_argument(
        "--name",
        required=True
    )

    parser.add_argument(
        "--email",
        required=True
    )

    parser.add_argument(
        "--role",
        choices=[
            "super_admin",
            "company_admin"
        ],
        default="company_admin"
    )

    parser.add_argument(
        "--organization",
        default="ivory-construction"
    )

    return parser


def main():

    args = build_parser().parse_args()

    settings = get_settings()

    print("=" * 50)
    print("HOLLOVEST")
    print("Administrator Account Setup")
    print("=" * 50)
    print(f"Environment: {settings.app_env}")
    print(f"Database: {settings.db_name}")

    password = getpass(
        "Enter administrator password: "
    )

    confirm_password = getpass(
        "Confirm administrator password: "
    )

    if password != confirm_password:

        print(
            "Passwords do not match",
            file=sys.stderr
        )

        return 1

    if len(password) < 12:

        print(
            "Password must contain at least 12 characters",
            file=sys.stderr
        )

        return 1

    if len(password) > 128:

        print(
            "Password cannot exceed 128 characters",
            file=sys.stderr
        )

        return 1

    if not password.strip():

        print(
            "Password cannot be blank",
            file=sys.stderr
        )

        return 1

    try:

        with SessionLocal() as db:

            role = UserRole(args.role)

            organization_id = None

            if role == UserRole.COMPANY_ADMIN:

                organization = get_organization_by_slug(
                    db,
                    args.organization
                )

                if organization is None:

                    raise AccountValidationError(
                        "Organization not found"
                    )

                organization_id = organization.id

            data = UserCreate(
                full_name=args.name,
                email=args.email,
                password=password,
                role=role,
                organization_id=organization_id
            )

            user = create_user(
                db,
                data
            )

            print("=" * 50)
            print("Administrator created successfully")
            print(f"Name: {user.full_name}")
            print(f"Email: {user.email}")
            print(f"Role: {user.role}")
            print(f"User ID: {user.id}")
            print("=" * 50)

        return 0

    except ValidationError as error:

        print(
            "Invalid account details",
            file=sys.stderr
        )

        for item in error.errors(
            include_input=False,
            include_context=False,
            include_url=False
        ):

            field = ".".join(
                str(value) for value in item["loc"]
            )

            print(
                f"{field}: {item['msg']}",
                file=sys.stderr
            )

        return 1

    except (
        AccountValidationError,
        AccountConflictError,
        ValueError
    ) as error:

        print(
            f"Error: {error}",
            file=sys.stderr
        )

        return 1

    except SQLAlchemyError as error:

        print(
            "Database operation failed",
            file=sys.stderr
        )

        print(
            f"Error type: {type(error).__name__}",
            file=sys.stderr
        )

        original = getattr(
            error,
            "orig",
            None
        )

        if original is not None:

            print(
                f"Database error type: {type(original).__name__}",
                file=sys.stderr
            )

            print(
                f"SQLSTATE: {getattr(original, 'sqlstate', 'Unavailable')}",
                file=sys.stderr
            )

            diagnostic = getattr(
                original,
                "diag",
                None
            )

            if diagnostic is not None:

                print(
                    f"Database message: {diagnostic.message_primary}",
                    file=sys.stderr
                )

        return 1


if __name__ == "__main__":

    sys.exit(main())