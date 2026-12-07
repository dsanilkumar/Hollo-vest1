"""Admin-only project tracking and organization-wide workspace metrics."""
from datetime import datetime, timezone
from typing import Literal
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import select, func
from sqlalchemy.orm import Session
from app.core.contracts import ServiceType
from app.core.database import SessionLocal
from app.customer.models import Customer, Enquiry
from app.journey.models import AppointmentRequest
from app.communications.models import CommunicationDispatch
from app.integration.staff_workspace import scope, page, get_contact
from operations_app.auth.models import User
from operations_app.core.database import get_db
from operations_app.operations.business_router import actor_for, response
from operations_app.operations.business_models import Project, ProjectTask, Employee, LeadApproval
from operations_app.operations import business_service as svc
router = APIRouter(tags=['Projects and workspace metrics'])
API = '/api/v1/integration/organizations/{org}'

class ProjectInput(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    title: str = Field(min_length=1, max_length=150)
    customer_id: UUID | None = None
    service: ServiceType
    description: str = Field(default='', max_length=3000)
    due_date: datetime | None = None

    @model_validator(mode='after')
    def timezone_required(self):
        if self.due_date and self.due_date.utcoffset() is None:
            raise ValueError('Due date must include timezone')
        return self

class TaskInput(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    title: str = Field(min_length=1, max_length=150)
    description: str = Field(default='', max_length=3000)
    employee_id: UUID | None = None
    due_date: datetime | None = None
    progress: int = Field(default=0, ge=0, le=100)
    status: Literal['todo', 'in_progress', 'blocked', 'done'] = 'todo'

    @model_validator(mode='after')
    def consistency(self):
        if (self.status == 'done') != (self.progress == 100):
            raise ValueError('Done requires 100% progress; other statuses require less than 100%')
        if self.due_date and self.due_date.utcoffset() is None:
            raise ValueError('Due date must include timezone')
        return self

class ProjectStatus(BaseModel):
    model_config = ConfigDict(extra='forbid')
    status: Literal['planned', 'active', 'on_hold', 'completed']

def project_progress(tasks):
    return round(sum((t.progress for t in tasks)) / len(tasks)) if tasks else 0

def employee_check(db, org, employee_id):
    if employee_id is not None and (not db.scalar(select(Employee.id).where(Employee.id == employee_id, Employee.organization_id == org, Employee.is_active.is_(True)))):
        raise HTTPException(422, 'Choose an active employee in this organization')

@router.get('/dashboard/projects', include_in_schema=False)
def projects_page(request: Request, db: Session=Depends(get_db)):
    return page(request, db, 'projects.html')

@router.get(API + '/workspace-summary')
def summary(org: UUID, actor: User=Depends(actor_for), db: Session=Depends(get_db)):
    scope(org, actor, db)

    def count(session, model, *conditions):
        return session.scalar(select(func.count()).select_from(model).where(*conditions)) or 0
    with SessionLocal() as cdb:
        enquiries = select(Enquiry.status, func.count()).join(Customer, Customer.id == Enquiry.customer_id).where(Customer.organization_id == org).group_by(Enquiry.status)
        pipeline = dict(cdb.execute(enquiries).all())
        data = {'customers': count(cdb, Customer, Customer.organization_id == org), 'pipeline': pipeline, 'appointments_pending': count(cdb, AppointmentRequest, AppointmentRequest.organization_id == org, AppointmentRequest.status == 'requested'), 'followups_pending': count(cdb, CommunicationDispatch, CommunicationDispatch.organization_id == org, CommunicationDispatch.status == 'pending', CommunicationDispatch.purpose.startswith('staff_followup:'))}
    data.update(projects_active=count(db, Project, Project.organization_id == org, Project.status == 'active'), tasks_overdue=count(db, ProjectTask, ProjectTask.organization_id == org, ProjectTask.status != 'done', ProjectTask.due_date < datetime.now(timezone.utc)), leads_pending=count(db, LeadApproval, LeadApproval.organization_id == org, LeadApproval.status == 'pending'))
    return response(data)

@router.get(API + '/projects')
def list_projects(org: UUID, actor: User=Depends(actor_for), db: Session=Depends(get_db)):
    scope(org, actor, db)
    rows = list(db.scalars(select(Project).where(Project.organization_id == org).order_by(Project.created_at.desc()).limit(200)))
    result = []
    for project in rows:
        tasks = list(db.scalars(select(ProjectTask).where(ProjectTask.project_id == project.id, ProjectTask.organization_id == org).order_by(ProjectTask.created_at)))
        result.append({**svc.serialize(project), 'description': project.description, 'progress': project_progress(tasks), 'tasks': [svc.serialize(t) | {'description': t.description} for t in tasks]})
    return response({'records': result})

@router.post(API + '/projects')
def create_project(org: UUID, data: ProjectInput, actor: User=Depends(actor_for), db: Session=Depends(get_db)):
    scope(org, actor, db)
    with SessionLocal() as cdb:
        if data.customer_id:
            get_contact(cdb, org, data.customer_id, True)
        row = Project(organization_id=org, **data.model_dump(), status='planned')
        db.add(row)
        db.flush()
        svc.audit(db, actor, org, 'project_created', row)
        db.commit()
        db.refresh(row)
        return response(svc.serialize(row), 201)

@router.patch(API + '/projects/{project_id}')
def change_status(org: UUID, project_id: UUID, data: ProjectStatus, actor: User=Depends(actor_for), db: Session=Depends(get_db)):
    scope(org, actor, db)
    project = svc.owned(db, Project, actor, org, project_id, True)
    if data.status == 'completed':
        tasks = list(db.scalars(select(ProjectTask).where(ProjectTask.project_id == project_id, ProjectTask.organization_id == org)))
        if not tasks or any((t.status != 'done' for t in tasks)):
            raise HTTPException(409, 'Finish all tasks before completing the project')
    project.status = data.status
    svc.audit(db, actor, org, 'project_status_updated', project)
    db.commit()
    return response(svc.serialize(project))

@router.post(API + '/projects/{project_id}/tasks')
def create_task(org: UUID, project_id: UUID, data: TaskInput, actor: User=Depends(actor_for), db: Session=Depends(get_db)):
    scope(org, actor, db)
    project = svc.owned(db, Project, actor, org, project_id, True)
    if project.status == 'completed':
        raise HTTPException(409, 'Reopen the project before adding tasks')
    employee_check(db, org, data.employee_id)
    row = ProjectTask(organization_id=org, project_id=project_id, **data.model_dump())
    db.add(row)
    db.flush()
    svc.audit(db, actor, org, 'project_task_created', row)
    db.commit()
    db.refresh(row)
    return response(svc.serialize(row), 201)

@router.put(API + '/projects/{project_id}/tasks/{task_id}')
def edit_task(org: UUID, project_id: UUID, task_id: UUID, data: TaskInput, actor: User=Depends(actor_for), db: Session=Depends(get_db)):
    scope(org, actor, db)
    project = svc.owned(db, Project, actor, org, project_id, True)
    if project.status == 'completed':
        raise HTTPException(409, 'Reopen the project before editing tasks')
    row = svc.owned(db, ProjectTask, actor, org, task_id, True)
    if row.project_id != project_id:
        raise HTTPException(404, 'Task not found')
    employee_check(db, org, data.employee_id)
    for key, value in data.model_dump().items():
        setattr(row, key, value)
    svc.audit(db, actor, org, 'project_task_updated', row)
    db.commit()
    return response(svc.serialize(row))
