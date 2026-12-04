from datetime import timedelta
from uuid import uuid4
import os
import pytest
from sqlalchemy import select
from operations_app.core.security import utc_now
from operations_app.operations import business_models as m, business_schemas as s, business_service as svc
from operations_app.operations.schemas import DepartmentCreate
from operations_app.operations.services import create_department
from operations_app.core.contracts import CustomerRequirement
from test_ops_auth import db, organization, branch, admin, employee

pytestmark = pytest.mark.skipif(os.getenv('APP_ENV')!='testing' or os.getenv('DB_NAME')!='holloenterprise_test',reason='Requires dedicated PostgreSQL test database')


def test_business_postgres_workflow(db,organization,branch,admin,employee):
    org=organization.id
    dept=create_department(db,org,DepartmentCreate(name='Real estate',code='BIZRE',service_type='real_estate'))
    row=svc.save_inventory(db,admin,org,s.InventoryInput(code='PG-'+uuid4().hex,title='Test plot',service='real_estate',availability='available',area_sqft=1200,price_inr=5000000,verified=True))
    query=CustomerRequirement(organization_id=org,service='real_estate',description='Plot',area_sqft=1000,budget_max=6000000)
    assert [x.inventory_id for x in svc.available_inventory(db,org,query)]==[row.id]
    profile=svc.save_employee(db,admin,org,s.EmployeeInput(user_id=employee.id,department_id=dept.id,code='PGE1',skills=['real_estate'],experience_years=3))
    svc.manual_attendance(db,employee,org,s.AttendanceInput(employee_id=profile.id,direction='in'))
    visit=svc.check_in(db,admin,org,s.VisitInput(branch_id=branch.id,customer_name='Integration test',service='real_estate',requirement='Test requirement'))
    assert visit['assignment_id'] is not None
    assert db.get(m.Assignment,visit['assignment_id']).employee_id==profile.id
    assert db.scalar(select(m.Notification).where(m.Notification.user_id==employee.id)) is not None
    start=utc_now()+timedelta(days=1)
    appt=svc.create_appointment(db,admin,org,s.AppointmentInput(branch_id=branch.id,employee_id=profile.id,customer_name='Integration test',starts_at=start,ends_at=start+timedelta(hours=1)))
    assert appt.status=='scheduled'
