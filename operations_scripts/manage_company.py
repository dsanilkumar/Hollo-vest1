import argparse
import sys

from pydantic import ValidationError
from sqlalchemy.exc import SQLAlchemyError

from operations_app.core.contracts import ServiceType
from operations_app.core.database import SessionLocal

from operations_app.operations.schemas import OrganizationCreate
from operations_app.operations.schemas import BranchCreate
from operations_app.operations.schemas import DepartmentCreate

from operations_app.operations.services import create_organization
from operations_app.operations.services import create_branch
from operations_app.operations.services import create_department
from operations_app.operations.services import list_branches
from operations_app.operations.services import list_departments
from operations_app.operations.services import get_organization_by_slug

from operations_app.operations.services import RecordConflictError
from operations_app.operations.services import OrganizationNotFoundError


def build_parser():

    parser = argparse.ArgumentParser(
        description="Hollovest Company Management"
    )

    parser.add_argument(
        "--organization",
        default="ivory-construction"
    )

    commands = parser.add_subparsers(
        dest="command",
        required=True
    )

    company = commands.add_parser(
        "create-company"
    )

    company.add_argument(
        "--name",
        required=True
    )

    branch = commands.add_parser(
        "add-branch"
    )

    branch.add_argument(
        "--name",
        required=True
    )

    branch.add_argument(
        "--code",
        required=True
    )

    branch.add_argument(
        "--city",
        required=True
    )

    branch.add_argument(
        "--address",
        required=True
    )

    department = commands.add_parser(
        "add-department"
    )

    department.add_argument(
        "--name",
        required=True
    )

    department.add_argument(
        "--code",
        required=True
    )

    department.add_argument(
        "--service",
        required=True,
        choices=[
            item.value
            for item in ServiceType
        ]
    )

    commands.add_parser(
        "show-company"
    )

    return parser


def main():

    args = build_parser().parse_args()

    try:

        with SessionLocal() as db:

            if args.command == "create-company":

                organization = create_organization(
                    db,
                    OrganizationCreate(
                        name=args.name,
                        slug=args.organization
                    )
                )

                print("=" * 50)
                print("Company created successfully")
                print(f"Name: {organization.name}")
                print(f"ID: {organization.id}")
                print(f"Slug: {organization.slug}")
                print("=" * 50)

                return 0

            organization = get_organization_by_slug(
                db,
                args.organization
            )

            if organization is None:

                raise OrganizationNotFoundError(
                    "Create the company first"
                )

            if args.command == "add-branch":

                branch = create_branch(
                    db,
                    organization.id,
                    BranchCreate(
                        name=args.name,
                        code=args.code,
                        city=args.city,
                        address=args.address
                    )
                )

                print("=" * 50)
                print("Branch created successfully")
                print(f"Name: {branch.name}")
                print(f"Code: {branch.code}")
                print(f"City: {branch.city}")
                print(f"ID: {branch.id}")
                print("=" * 50)

            elif args.command == "add-department":

                department = create_department(
                    db,
                    organization.id,
                    DepartmentCreate(
                        name=args.name,
                        code=args.code,
                        service_type=args.service
                    )
                )

                print("=" * 50)
                print("Department created successfully")
                print(f"Name: {department.name}")
                print(f"Code: {department.code}")
                print(f"Service: {department.service_type}")
                print(f"ID: {department.id}")
                print("=" * 50)

            elif args.command == "show-company":

                branches = list_branches(
                    db,
                    organization.id
                )

                departments = list_departments(
                    db,
                    organization.id
                )

                print("=" * 50)
                print("HOLLOVEST AI")
                print("Company Information")
                print("=" * 50)

                print(f"Company: {organization.name}")
                print(f"ID: {organization.id}")
                print(f"Slug: {organization.slug}")

                print(f"\nBranches: {len(branches)}")

                for branch in branches:

                    print(
                        f"- {branch.code}: "
                        f"{branch.name}, {branch.city}"
                    )

                print(
                    f"\nDepartments: {len(departments)}"
                )

                for department in departments:

                    print(
                        f"- {department.code}: "
                        f"{department.name}"
                    )

                print("=" * 50)

        return 0

    except (
        ValidationError,
        RecordConflictError,
        OrganizationNotFoundError
    ) as error:

        print(
            f"Error: {error}",
            file=sys.stderr
        )

        return 1

    except SQLAlchemyError:

        print(
            "Database operation failed. "
            "Check database connectivity and migrations.",
            file=sys.stderr
        )

        return 1


if __name__ == "__main__":

    sys.exit(main())
