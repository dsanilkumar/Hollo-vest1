from uuid import UUID

from sqlalchemy import select
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from operations_app.auth.models import User
from operations_app.auth.roles import UserRole

from operations_app.auth.management import add_audit_log
from operations_app.auth.management import PermissionDeniedError

from operations_app.operations.models import Organization
from operations_app.operations.models import Branch
from operations_app.operations.models import Department

from operations_app.operations.schemas import BranchCreate
from operations_app.operations.schemas import DepartmentCreate

from operations_app.operations.company_schemas import CompanyUpdate
from operations_app.operations.company_schemas import BranchUpdate
from operations_app.operations.company_schemas import DepartmentUpdate


class CompanyNotFoundError(Exception):
    pass


class CompanyConflictError(Exception):
    pass


ADMIN_ROLES = {
    UserRole.SUPER_ADMIN.value,
    UserRole.COMPANY_ADMIN.value
}


def ensure_company_admin(actor: User):

    if actor.role not in ADMIN_ROLES:

        raise PermissionDeniedError(
            "Administrator access required"
        )


def get_accessible_organizations(
    db: Session,
    actor: User
):

    ensure_company_admin(actor)

    statement = select(Organization)

    if actor.role != UserRole.SUPER_ADMIN.value:

        statement = statement.where(
            Organization.id == actor.organization_id
        )

    statement = statement.where(
        Organization.is_active.is_(True)
    ).order_by(Organization.name)

    return list(
        db.scalars(statement)
    )


def get_company(
    db: Session,
    actor: User,
    organization_id: UUID
):

    ensure_company_admin(actor)

    if (
        actor.role != UserRole.SUPER_ADMIN.value
        and actor.organization_id != organization_id
    ):

        raise CompanyNotFoundError(
            "Organization not found"
        )

    organization = db.get(
        Organization,
        organization_id
    )

    if (
        organization is None
        or not organization.is_active
    ):

        raise CompanyNotFoundError(
            "Organization not found"
        )

    return organization


def commit_company_changes(db: Session):

    try:

        db.commit()

    except IntegrityError as error:

        db.rollback()

        raise CompanyConflictError(
            "A record with these details already exists"
        ) from error


def serialize_company(organization):

    return {
        "id": str(organization.id),
        "name": organization.name,
        "slug": organization.slug,
        "is_active": organization.is_active
    }


def serialize_branch(branch):

    return {
        "id": str(branch.id),
        "organization_id": str(
            branch.organization_id
        ),
        "name": branch.name,
        "code": branch.code,
        "city": branch.city,
        "address": branch.address,
        "is_active": branch.is_active
    }


def serialize_department(department):

    return {
        "id": str(department.id),
        "organization_id": str(
            department.organization_id
        ),
        "name": department.name,
        "code": department.code,
        "service_type": department.service_type,
        "is_active": department.is_active
    }


def get_company_information(
    db: Session,
    actor: User,
    organization_id: UUID
):

    organization = get_company(
        db,
        actor,
        organization_id
    )

    branches = list(
        db.scalars(
            select(Branch)
            .where(
                Branch.organization_id
                == organization.id
            )
            .order_by(Branch.name)
        )
    )

    departments = list(
        db.scalars(
            select(Department)
            .where(
                Department.organization_id
                == organization.id
            )
            .order_by(Department.name)
        )
    )

    return {
        "company": serialize_company(
            organization
        ),
        "stats": {
            "total_branches": len(branches),
            "active_branches": sum(
                branch.is_active
                for branch in branches
            ),
            "inactive_branches": sum(
                not branch.is_active
                for branch in branches
            ),
            "total_departments": len(departments),
            "active_departments": sum(
                department.is_active
                for department in departments
            ),
            "inactive_departments": sum(
                not department.is_active
                for department in departments
            )
        },
        "branches": [
            serialize_branch(branch)
            for branch in branches
        ],
        "departments": [
            serialize_department(department)
            for department in departments
        ]
    }


def update_company(
    db: Session,
    actor: User,
    organization_id: UUID,
    data: CompanyUpdate
):

    organization = get_company(
        db,
        actor,
        organization_id
    )

    previous_name = organization.name

    organization.name = data.name

    add_audit_log(
        db,
        action="company_updated",
        actor=actor,
        organization_id=organization.id,
        details={
            "previous_name": previous_name,
            "new_name": organization.name
        }
    )

    commit_company_changes(db)

    db.refresh(organization)

    return serialize_company(
        organization
    )


def get_company_branch(
    db: Session,
    organization_id: UUID,
    branch_id: UUID
):

    statement = (
        select(Branch)
        .where(
            Branch.id == branch_id,
            Branch.organization_id
            == organization_id
        )
        .with_for_update()
        .execution_options(
            populate_existing=True
        )
    )

    branch = db.scalar(statement)

    if branch is None:

        raise CompanyNotFoundError(
            "Branch not found"
        )

    return branch


def get_company_department(
    db: Session,
    organization_id: UUID,
    department_id: UUID
):

    statement = (
        select(Department)
        .where(
            Department.id == department_id,
            Department.organization_id
            == organization_id
        )
        .with_for_update()
        .execution_options(
            populate_existing=True
        )
    )

    department = db.scalar(statement)

    if department is None:

        raise CompanyNotFoundError(
            "Department not found"
        )

    return department


def add_company_branch(
    db: Session,
    actor: User,
    organization_id: UUID,
    data: BranchCreate
):

    organization = get_company(
        db,
        actor,
        organization_id
    )

    branch = Branch(
        organization_id=organization.id,
        **data.model_dump(),
        is_active=True
    )

    try:

        db.add(branch)

        db.flush()

        add_audit_log(
            db,
            action="branch_created",
            actor=actor,
            organization_id=organization.id,
            details={
                "branch_id": str(branch.id),
                "branch_name": branch.name,
                "branch_code": branch.code
            }
        )

        db.commit()

    except IntegrityError as error:

        db.rollback()

        raise CompanyConflictError(
            "Branch code already exists or conflicts"
        ) from error

    db.refresh(branch)

    return serialize_branch(branch)


def update_company_branch(
    db: Session,
    actor: User,
    organization_id: UUID,
    branch_id: UUID,
    data: BranchUpdate
):

    organization = get_company(
        db,
        actor,
        organization_id
    )

    branch = get_company_branch(
        db,
        organization.id,
        branch_id
    )

    if not data.is_active:

        active_accounts = db.scalar(
            select(func.count())
            .select_from(User)
            .where(
                User.organization_id
                == organization.id,
                User.branch_id == branch.id,
                User.is_active.is_(True)
            )
        ) or 0

        if active_accounts > 0:

            raise CompanyConflictError(
                "This branch has active user accounts. "
                "Deactivate or reassign those accounts first."
            )

    if not data.is_active:
        from operations_app.operations.business_models import Employee, Device, Visit, Appointment, Assignment, LeadApproval
        for model, condition in [(Employee,Employee.is_active.is_(True)), (Device,Device.is_active.is_(True)), (Visit,Visit.status.in_(['waiting','assigned'])), (Appointment,Appointment.status=='scheduled'), (Assignment,Assignment.status=='active'), (LeadApproval,LeadApproval.status.in_(['pending','more_information']))]:
            if db.scalar(select(model.id).where(model.organization_id==organization.id,model.branch_id==branch.id,condition).limit(1)):
                raise CompanyConflictError('Resolve active branch operations before deactivation')

    previous = serialize_branch(branch)

    for field, value in data.model_dump().items():

        setattr(
            branch,
            field,
            value
        )

    add_audit_log(
        db,
        action="branch_updated",
        actor=actor,
        organization_id=organization.id,
        details={
            "branch_id": str(branch.id),
            "previous": previous,
            "updated": serialize_branch(branch)
        }
    )

    commit_company_changes(db)

    db.refresh(branch)

    return serialize_branch(branch)


def add_company_department(
    db: Session,
    actor: User,
    organization_id: UUID,
    data: DepartmentCreate
):

    organization = get_company(
        db,
        actor,
        organization_id
    )

    department = Department(
        organization_id=organization.id,
        name=data.name,
        code=data.code,
        service_type=data.service_type.value,
        is_active=True
    )

    try:

        db.add(department)

        db.flush()

        add_audit_log(
            db,
            action="department_created",
            actor=actor,
            organization_id=organization.id,
            details={
                "department_id": str(department.id),
                "department_name": department.name,
                "department_code": department.code
            }
        )

        db.commit()

    except IntegrityError as error:

        db.rollback()

        raise CompanyConflictError(
            "Department code already exists or conflicts"
        ) from error

    db.refresh(department)

    return serialize_department(department)


def update_company_department(
    db: Session,
    actor: User,
    organization_id: UUID,
    department_id: UUID,
    data: DepartmentUpdate
):

    organization = get_company(
        db,
        actor,
        organization_id
    )

    department = get_company_department(
        db,
        organization.id,
        department_id
    )

    if not data.is_active:
        from operations_app.operations.business_models import Employee
        if db.scalar(select(Employee.id).where(Employee.organization_id == organization.id, Employee.department_id == department.id, Employee.is_active.is_(True)).limit(1)):
            raise CompanyConflictError("Deactivate or move active employee profiles before deactivating this department")

    previous = serialize_department(department)

    department.name = data.name

    department.code = data.code

    department.service_type = (
        data.service_type.value
    )

    department.is_active = data.is_active

    add_audit_log(
        db,
        action="department_updated",
        actor=actor,
        organization_id=organization.id,
        details={
            "department_id": str(department.id),
            "previous": previous,
            "updated": serialize_department(
                department
            )
        }
    )

    commit_company_changes(db)

    db.refresh(department)

    return serialize_department(department)