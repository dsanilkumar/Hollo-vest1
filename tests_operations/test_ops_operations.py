from uuid import uuid4

import pytest

from sqlalchemy import text
from sqlalchemy.orm import Session

from operations_app.core.config import get_settings
from operations_app.core.database import engine

from operations_app.operations.models import Organization
from operations_app.operations.models import Branch
from operations_app.operations.models import Department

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


@pytest.fixture
def db():

    settings = get_settings()

    if (
        settings.app_env != "testing"
        or settings.db_name != "holloenterprise_test"
    ):

        pytest.fail(
            "Tests require the dedicated testing database"
        )

    with engine.connect() as connection:

        actual_database = connection.execute(
            text("SELECT current_database()")
        ).scalar_one()

        connection.rollback()

        if actual_database != "holloenterprise_test":

            pytest.fail(
                "Unsafe database connection detected"
            )

        transaction = connection.begin()

        session = Session(
            bind=connection,
            join_transaction_mode="create_savepoint",
            expire_on_commit=False
        )

        try:

            yield session

        finally:

            session.close()

            if transaction.is_active:

                transaction.rollback()


@pytest.fixture
def organization(db):

    return create_organization(
        db,
        OrganizationCreate(
            name="Test Organization",
            slug=f"test-{uuid4().hex}"
        )
    )


def test_create_organization(db, organization):

    stored = db.get(
        Organization,
        organization.id
    )

    assert stored is not None
    assert stored.name == "Test Organization"
    assert stored.is_active is True


def test_get_organization_by_slug(db, organization):

    stored = get_organization_by_slug(
        db,
        organization.slug
    )

    assert stored is not None
    assert stored.id == organization.id


def test_duplicate_organization(db, organization):

    with pytest.raises(RecordConflictError):

        create_organization(
            db,
            OrganizationCreate(
                name="Duplicate Organization",
                slug=organization.slug
            )
        )


def test_create_branch(db, organization):

    branch = create_branch(
        db,
        organization.id,
        BranchCreate(
            name="Test Branch",
            code="BR001",
            city="Test City",
            address="Test Office Address"
        )
    )

    stored = db.get(
        Branch,
        branch.id
    )

    assert stored is not None
    assert stored.code == "BR001"
    assert stored.organization_id == organization.id
    assert stored.is_active is True


def test_duplicate_branch(db, organization):

    data = BranchCreate(
        name="Test Branch",
        code="BR001",
        city="Test City",
        address="Test Office Address"
    )

    create_branch(
        db,
        organization.id,
        data
    )

    with pytest.raises(RecordConflictError):

        create_branch(
            db,
            organization.id,
            data
        )


def test_list_branches(db, organization):

    create_branch(
        db,
        organization.id,
        BranchCreate(
            name="Test Branch",
            code="BR001",
            city="Test City",
            address="Test Address"
        )
    )

    branches = list_branches(
        db,
        organization.id
    )

    assert len(branches) == 1
    assert branches[0].code == "BR001"


def test_create_department(db, organization):

    department = create_department(
        db,
        organization.id,
        DepartmentCreate(
            name="Real Estate",
            code="RE",
            service_type="real_estate"
        )
    )

    stored = db.get(
        Department,
        department.id
    )

    assert stored is not None
    assert stored.code == "RE"
    assert stored.service_type == "real_estate"


def test_duplicate_department(db, organization):

    data = DepartmentCreate(
        name="Real Estate",
        code="RE",
        service_type="real_estate"
    )

    create_department(
        db,
        organization.id,
        data
    )

    with pytest.raises(RecordConflictError):

        create_department(
            db,
            organization.id,
            data
        )


def test_list_departments(db, organization):

    create_department(
        db,
        organization.id,
        DepartmentCreate(
            name="Construction",
            code="CON",
            service_type="construction"
        )
    )

    departments = list_departments(
        db,
        organization.id
    )

    assert len(departments) == 1
    assert departments[0].code == "CON"


def test_branch_organization_isolation(
    db,
    organization
):

    other = create_organization(
        db,
        OrganizationCreate(
            name="Other Organization",
            slug=f"other-{uuid4().hex}"
        )
    )

    create_branch(
        db,
        organization.id,
        BranchCreate(
            name="Private Branch",
            code="BR001",
            city="Test City",
            address="Test Address"
        )
    )

    other_branches = list_branches(
        db,
        other.id
    )

    assert len(other_branches) == 0


def test_department_organization_isolation(
    db,
    organization
):

    other = create_organization(
        db,
        OrganizationCreate(
            name="Other Organization",
            slug=f"other-{uuid4().hex}"
        )
    )

    create_department(
        db,
        organization.id,
        DepartmentCreate(
            name="Real Estate",
            code="RE",
            service_type="real_estate"
        )
    )

    other_departments = list_departments(
        db,
        other.id
    )

    assert len(other_departments) == 0


def test_missing_organization(db):

    with pytest.raises(OrganizationNotFoundError):

        create_branch(
            db,
            uuid4(),
            BranchCreate(
                name="Invalid Branch",
                code="BR001",
                city="Test City",
                address="Test Address"
            )
        )


def test_inactive_organization(db, organization):

    organization.is_active = False

    db.commit()

    with pytest.raises(OrganizationNotFoundError):

        list_branches(
            db,
            organization.id
        )


def test_inactive_branch_not_listed(
    db,
    organization
):

    branch = create_branch(
        db,
        organization.id,
        BranchCreate(
            name="Inactive Branch",
            code="BR001",
            city="Test City",
            address="Test Address"
        )
    )

    branch.is_active = False

    db.commit()

    branches = list_branches(
        db,
        organization.id
    )

    assert len(branches) == 0


def test_same_branch_code_different_organizations(
    db,
    organization
):

    other = create_organization(
        db,
        OrganizationCreate(
            name="Other Organization",
            slug=f"other-{uuid4().hex}"
        )
    )

    data = BranchCreate(
        name="Test Branch",
        code="BR001",
        city="Test City",
        address="Test Address"
    )

    first = create_branch(
        db,
        organization.id,
        data
    )

    second = create_branch(
        db,
        other.id,
        data
    )

    assert first.id != second.id
    assert first.code == second.code
    assert first.organization_id != second.organization_id
