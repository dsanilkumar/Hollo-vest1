from uuid import UUID

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from operations_app.operations.models import Organization
from operations_app.operations.models import Branch
from operations_app.operations.models import Department

from operations_app.operations.schemas import OrganizationCreate
from operations_app.operations.schemas import BranchCreate
from operations_app.operations.schemas import DepartmentCreate


class RecordConflictError(Exception):
    pass


class OrganizationNotFoundError(Exception):
    pass


def save_record(db: Session, record):

    db.add(record)

    try:

        db.commit()

    except IntegrityError as exc:

        db.rollback()

        raise RecordConflictError(
            "Record conflicts with existing database data"
        ) from exc

    db.refresh(record)

    return record


def create_organization(
    db: Session,
    data: OrganizationCreate
) -> Organization:

    organization = Organization(
        name=data.name,
        slug=data.slug
    )

    return save_record(db, organization)


def get_organization_by_slug(
    db: Session,
    slug: str
) -> Organization | None:

    statement = select(Organization).where(
        Organization.slug == slug,
        Organization.is_active.is_(True)
    )

    return db.scalar(statement)


def require_organization(
    db: Session,
    organization_id: UUID
) -> Organization:

    organization = db.get(
        Organization,
        organization_id
    )

    if organization is None or not organization.is_active:

        raise OrganizationNotFoundError(
            "Active organization not found"
        )

    return organization


def create_branch(
    db: Session,
    organization_id: UUID,
    data: BranchCreate
) -> Branch:

    require_organization(
        db,
        organization_id
    )

    branch = Branch(
        organization_id=organization_id,
        **data.model_dump()
    )

    return save_record(db, branch)


def list_branches(
    db: Session,
    organization_id: UUID
) -> list[Branch]:

    require_organization(
        db,
        organization_id
    )

    statement = select(Branch).where(
        Branch.organization_id == organization_id,
        Branch.is_active.is_(True)
    ).order_by(Branch.name)

    return list(db.scalars(statement).all())


def create_department(
    db: Session,
    organization_id: UUID,
    data: DepartmentCreate
) -> Department:

    require_organization(
        db,
        organization_id
    )

    department = Department(
        organization_id=organization_id,
        name=data.name,
        code=data.code,
        service_type=data.service_type.value
    )

    return save_record(db, department)


def list_departments(
    db: Session,
    organization_id: UUID
) -> list[Department]:

    require_organization(
        db,
        organization_id
    )

    statement = select(Department).where(
        Department.organization_id == organization_id,
        Department.is_active.is_(True)
    ).order_by(Department.name)

    return list(db.scalars(statement).all())
