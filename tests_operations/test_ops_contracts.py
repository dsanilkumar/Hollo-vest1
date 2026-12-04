from datetime import datetime
from datetime import timezone
from uuid import uuid4

import pytest

from pydantic import ValidationError

from operations_app.core.contracts import CustomerRequirement
from operations_app.core.contracts import QualifiedLead
from operations_app.core.contracts import InventoryItem
from operations_app.core.contracts import EmployeeAvailability

from operations_app.operations.schemas import OrganizationCreate
from operations_app.operations.schemas import BranchCreate
from operations_app.operations.schemas import DepartmentCreate


def test_valid_requirement():

    requirement = CustomerRequirement(
        organization_id=uuid4(),
        service="real_estate",
        city="Bengaluru",
        locality="Indiranagar",
        area_sqft=1500,
        budget_max=12000000,
        description="Looking for a residential plot"
    )

    assert requirement.area_sqft == 1500
    assert requirement.budget_max == 12000000


def test_invalid_budget():

    with pytest.raises(ValidationError):

        CustomerRequirement(
            organization_id=uuid4(),
            service="real_estate",
            budget_min=2000000,
            budget_max=1000000,
            description="Invalid budget"
        )


def test_invalid_area():

    with pytest.raises(ValidationError):

        CustomerRequirement(
            organization_id=uuid4(),
            service="real_estate",
            area_sqft=-1000,
            description="Invalid area"
        )


def test_invalid_service():

    with pytest.raises(ValidationError):

        CustomerRequirement(
            organization_id=uuid4(),
            service="invalid_service",
            description="Invalid service"
        )


def test_valid_inventory():

    inventory = InventoryItem(
        inventory_id=uuid4(),
        organization_id=uuid4(),
        service="real_estate",
        title="Test Residential Plot",
        area_sqft=1500,
        price_inr=11000000,
        availability="available",
        verified_at=datetime.now(timezone.utc)
    )

    assert inventory.price_inr == 11000000
    assert inventory.availability.value == "available"


def test_valid_qualified_lead():

    organization_id = uuid4()

    requirement = CustomerRequirement(
        organization_id=organization_id,
        service="real_estate",
        description="Customer wants a plot"
    )

    lead = QualifiedLead(
        event_id=uuid4(),
        organization_id=organization_id,
        customer_id=uuid4(),
        enquiry_id=uuid4(),
        requirement=requirement,
        priority="hot",
        interest_score=85,
        summary="Customer requested a site visit",
        created_at=datetime.now(timezone.utc)
    )

    assert lead.interest_score == 85
    assert lead.priority.value == "hot"


def test_invalid_lead_score():

    organization_id = uuid4()

    requirement = CustomerRequirement(
        organization_id=organization_id,
        service="real_estate",
        description="Customer wants a plot"
    )

    with pytest.raises(ValidationError):

        QualifiedLead(
            event_id=uuid4(),
            organization_id=organization_id,
            customer_id=uuid4(),
            enquiry_id=uuid4(),
            requirement=requirement,
            priority="hot",
            interest_score=120,
            summary="Invalid interest score",
            created_at=datetime.now(timezone.utc)
        )


def test_organization_mismatch():

    requirement = CustomerRequirement(
        organization_id=uuid4(),
        service="real_estate",
        description="Customer wants a plot"
    )

    with pytest.raises(ValidationError):

        QualifiedLead(
            event_id=uuid4(),
            organization_id=uuid4(),
            customer_id=uuid4(),
            enquiry_id=uuid4(),
            requirement=requirement,
            priority="hot",
            interest_score=85,
            summary="Organization mismatch",
            created_at=datetime.now(timezone.utc)
        )


def test_employee_availability():

    employee = EmployeeAvailability(
        employee_id=uuid4(),
        organization_id=uuid4(),
        branch_id=uuid4(),
        employee_name="Test Employee",
        skills=["real_estate"],
        is_present=True,
        is_available=True,
        active_assignments=2,
        experience_years=5
    )

    assert employee.is_available is True
    assert employee.active_assignments == 2


def test_organization_schema():

    organization = OrganizationCreate(
        name="Ivory Construction",
        slug="ivory-construction"
    )

    assert organization.slug == "ivory-construction"


def test_invalid_organization_slug():

    with pytest.raises(ValidationError):

        OrganizationCreate(
            name="Ivory Construction",
            slug="Ivory Construction"
        )


def test_branch_schema():

    branch = BranchCreate(
        name="Test Branch",
        code="BR001",
        city="Test City",
        address="Test Office Address"
    )

    assert branch.code == "BR001"


def test_invalid_branch_code():

    with pytest.raises(ValidationError):

        BranchCreate(
            name="Test Branch",
            code="invalid code",
            city="Test City",
            address="Test Address"
        )


def test_department_schema():

    department = DepartmentCreate(
        name="Construction",
        code="CON",
        service_type="construction"
    )

    assert department.service_type.value == "construction"


def test_invalid_department_service():

    with pytest.raises(ValidationError):

        DepartmentCreate(
            name="Invalid Department",
            code="INV",
            service_type="unknown"
        )
