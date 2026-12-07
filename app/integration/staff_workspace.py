"""Staff-only customer intake, requests and approval-led communication.

The existing customer schema is retained. Every operation is guarded by the
operations account, role and shared organization; customer login is unnecessary.
"""
from datetime import datetime, timezone
from uuid import UUID, uuid4
import httpx
from fastapi import APIRouter, Depends, File, HTTPException, Query, Request, UploadFile
from fastapi.responses import RedirectResponse
from sqlalchemy import MetaData, func, or_, select, insert as table_insert, update, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session
from app.core.config import settings
from app.core.database import SessionLocal
from app.customer.models import Customer, Enquiry, Conversation, Message, Consent
from app.customer.services.recommendation_service import get_recommendation_history
from app.customer.services.matching_service import find_customer_matches
from app.automation.queue import enqueue_enquiry_job
from app.communications.consent_service import has_communication_consent, record_communication_preference
from app.communications.models import CommunicationDispatch, IncomingCommunication
from app.journey.models import AppointmentRequest, LeadReview, FollowUpPlan
from app.journey.services import stop_plan
from app.integration import bridge, staff_followup as followup
from app.integration.demo import demo_contact, fictional_contact
from app.customer.ai.recommendation_engine import generate_recommendation
from app.customer.services.recommendation_service import create_customer_recommendation
from app.integration.staff_inputs import ContactInput, ProfileInput, IntakeInput, RequestInput, PermissionInput, AppointmentInput, DraftInput, ApprovalInput, ReplyInput, DemoInterestInput, CSV_COLUMNS, MAX_CSV_BYTES, parse_contacts_csv
from operations_app.auth.browser import get_browser_user, templates, no_cache
from operations_app.auth.models import User
from operations_app.auth.audit_models import SecurityAuditLog
from operations_app.core.database import get_db
from operations_app.operations.business_router import actor_for, organizations, response
from operations_app.operations import business_service as svc
router = APIRouter(tags=['Staff customer workspace'])
API = '/api/v1/integration/organizations/{org}'
CHANNELS = ('whatsapp', 'email', 'phone')
TERMINAL = {'closed', 'converted'}
AUDIT = SecurityAuditLog.__table__.to_metadata(MetaData(), schema='operations')

def scope(org, actor, db):
    bridge.scoped_org(org)
    svc.check_role(actor, svc.ADMIN)
    svc.organization(db, actor, org)

def audit(db, actor, org, action, details):
    db.execute(table_insert(AUDIT).values(id=uuid4(), organization_id=org, actor_user_id=actor.id, action=action, outcome='success', details=details))

def page(request, db, name, **context):
    actor = get_browser_user(request, db)
    if not actor:
        return no_cache(RedirectResponse('/login', status_code=303))
    svc.check_role(actor, svc.ADMIN)
    return no_cache(templates.TemplateResponse(request=request, name=name, context={'user': actor, 'role_name': actor.role.replace('_', ' ').title(), 'organizations': [o for o in organizations(db, actor) if o.id == settings.organization_id], 'integration_enabled': bridge.active_integration(), **context}))

@router.get('/dashboard/customers', include_in_schema=False)
def contacts_page(request: Request, db: Session=Depends(get_db)):
    return page(request, db, 'customer_directory.html')

@router.get('/dashboard/ai-follow-up', include_in_schema=False)
def followup_page(request: Request, db: Session=Depends(get_db)):
    return page(request, db, 'ai_followup.html', email_enabled=followup.email_configured())

def get_contact(db, org, customer_id, lock=False):
    stmt = select(Customer).where(Customer.organization_id == org, Customer.id == customer_id)
    if lock:
        stmt = stmt.with_for_update().execution_options(populate_existing=True)
    customer = db.scalar(stmt)
    if not customer:
        raise HTTPException(404, 'Customer not found')
    return customer

def get_request(db, org, enquiry_id, lock=False):
    row = db.execute(select(Enquiry, Customer).join(Customer, Customer.id == Enquiry.customer_id).where(Customer.organization_id == org, Enquiry.id == enquiry_id)).first()
    if not row:
        raise HTTPException(404, 'Customer request not found')
    enquiry, customer = row
    if lock:
        customer = get_contact(db, org, customer.id, True)
        enquiry = db.scalar(select(Enquiry).where(Enquiry.id == enquiry_id, Enquiry.customer_id == customer.id).with_for_update().execution_options(populate_existing=True))
        if not enquiry:
            raise HTTPException(404, 'Customer request not found')
    return (enquiry, customer)

def ensure_active(enquiry, customer):
    if not customer.is_active or enquiry.status in TERMINAL:
        raise HTTPException(409, 'Customer or request is no longer active')

def contact_data(db, customer):
    return {'id': customer.id, 'full_name': customer.full_name, 'phone': customer.phone, 'email': customer.email, 'preferred_language': customer.preferred_language, 'source': customer.source, 'is_active': customer.is_active, 'city': customer.city, 'address': customer.address, 'notes': customer.notes, 'demo_contact': fictional_contact(customer), 'permissions': {ch: has_communication_consent(db, customer.id, ch) for ch in CHANNELS}, 'request_counts': dict(db.execute(select(Enquiry.status, func.count()).where(Enquiry.customer_id == customer.id).group_by(Enquiry.status)).all())}

def request_data(enquiry, customer):
    return {'id': enquiry.id, 'reference': str(enquiry.id)[:8].upper(), 'customer_id': customer.id, 'customer_name': customer.full_name, 'service_type': enquiry.service_type, 'requirement_text': enquiry.requirement_text, 'status': enquiry.status, 'city': enquiry.city, 'location': enquiry.location, 'budget_min': enquiry.budget_min, 'budget_max': enquiry.budget_max, 'area_sqft': enquiry.area_sqft, 'created_at': enquiry.created_at, 'analysis_completed': bool((enquiry.extracted_requirements or {}).get('analysis_completed')), 'demo_interest_available': demo_contact(customer) and customer.is_active and (enquiry.status not in TERMINAL)}

def upsert_contact(db, org, data, source):
    existing = db.scalar(select(Customer).where(Customer.organization_id == org, Customer.phone == data.phone).with_for_update())
    if existing:
        return (existing, False)
    new_id = uuid4()
    created = db.execute(insert(Customer).values(id=new_id, organization_id=org, full_name=data.full_name, phone=data.phone, email=str(data.email).lower() if data.email else None, preferred_language=data.preferred_language, city=getattr(data, 'city', None), address=getattr(data, 'address', None), notes=getattr(data, 'notes', None), source=source, is_active=True).on_conflict_do_nothing(constraint='uq_customer_organization_phone').returning(Customer.id)).scalar_one_or_none()
    customer = db.scalar(select(Customer).where(Customer.organization_id == org, Customer.phone == data.phone).with_for_update())
    return (customer, created is not None)

def add_request(db, customer, service, requirement):
    if not customer.is_active:
        raise HTTPException(409, 'Inactive customers cannot receive new requests')
    existing = db.scalar(select(Enquiry).where(Enquiry.customer_id == customer.id, Enquiry.service_type == service.value, Enquiry.requirement_text == requirement, Enquiry.status.not_in(TERMINAL)).limit(1))
    if existing:
        return (existing, False)
    enquiry = Enquiry(customer_id=customer.id, service_type=service.value, requirement_text=requirement, status='new', extracted_requirements={})
    db.add(enquiry)
    db.flush()
    conversation = Conversation(customer_id=customer.id, enquiry_id=enquiry.id, channel='website', status='active')
    db.add(conversation)
    db.flush()
    db.add(Message(conversation_id=conversation.id, direction='incoming', sender_type='customer', content=requirement, provider='staff_intake', delivery_status='recorded'))
    enqueue_enquiry_job(db, customer.organization_id, enquiry.id)
    return (enquiry, True)

@router.get(API + '/customers')
def customers(org: UUID, q: str=Query('', max_length=150), offset: int=Query(0, ge=0), limit: int=Query(50, ge=1, le=100), actor: User=Depends(actor_for), db: Session=Depends(get_db)):
    scope(org, actor, db)
    with SessionLocal() as cdb:
        stmt = select(Customer).where(Customer.organization_id == org)
        if q.strip():
            pattern = '%' + q.strip().replace('\\', '\\\\').replace('%', '\\%').replace('_', '\\_') + '%'
            stmt = stmt.where(or_(Customer.full_name.ilike(pattern, escape='\\'), Customer.email.ilike(pattern, escape='\\'), Customer.phone.ilike(pattern, escape='\\')))
        total = cdb.scalar(select(func.count()).select_from(stmt.subquery()))
        records = [contact_data(cdb, c) for c in cdb.scalars(stmt.order_by(Customer.full_name, Customer.id).offset(offset).limit(limit))]
        return response({'records': records, 'total': total})

@router.post(API + '/customers')
def create_contact(org: UUID, data: IntakeInput, actor: User=Depends(actor_for), db: Session=Depends(get_db)):
    scope(org, actor, db)
    with SessionLocal() as cdb:
        customer, created = upsert_contact(cdb, org, data, 'company_manual')
        audit(cdb, actor, org, 'staff_contact_added', {'customer_id': str(customer.id), 'created': created})
        if created:
            grant_intake_permissions(cdb, actor, org, customer, data)
        enquiry = None
        if data.service_type:
            enquiry, _ = add_request(cdb, customer, data.service_type, data.requirement_text)
        result = contact_data(cdb, customer)
        cdb.commit()
        return response({'record': result, 'created': created, 'request_id': enquiry.id if enquiry else None}, 201 if created else 200)

def grant_intake_permissions(db, actor, org, customer, data):
    for channel in data.permitted_channels:
        record = record_communication_preference(db, customer.id, channel, True, source='staff_verified_intake')
        record.evidence = data.permission_evidence
        audit(db, actor, org, 'staff_permission_recorded', {'customer_id': str(customer.id), 'channel': channel, 'granted': True})

@router.put(API + '/customers/{customer_id}')
def edit_contact(org: UUID, customer_id: UUID, data: ProfileInput, actor: User=Depends(actor_for), db: Session=Depends(get_db)):
    scope(org, actor, db)
    from sqlalchemy.exc import IntegrityError
    with SessionLocal() as cdb:
        customer = get_contact(cdb, org, customer_id, True)
        if customer.user_id and (customer.phone != data.phone or customer.email != data.email):
            raise HTTPException(409, 'Linked account contact details cannot be changed here')
        email = str(data.email).lower() if data.email else None
        changed = []
        if customer.phone != data.phone:
            changed += ['phone', 'whatsapp']
        if customer.email != email:
            changed += ['email']
        if changed and cdb.scalar(select(CommunicationDispatch.id).where(CommunicationDispatch.customer_id == customer_id, CommunicationDispatch.status == 'processing').limit(1)):
            raise HTTPException(409, 'A communication is processing; retry later')
        for channel in changed:
            record_communication_preference(cdb, customer_id, channel, False, source='staff_contact_changed')
        for key in ('full_name', 'phone', 'preferred_language', 'city', 'address', 'notes'):
            setattr(customer, key, getattr(data, key))
        customer.email = email
        try:
            cdb.flush()
            audit(cdb, actor, org, 'staff_contact_edited', {'customer_id': str(customer_id), 'permissions_revoked': changed})
            result = contact_data(cdb, customer)
            cdb.commit()
        except IntegrityError:
            cdb.rollback()
            raise HTTPException(409, 'This phone number belongs to another customer') from None
        return response(result)

@router.delete(API + '/customers/{customer_id}')
def delete_contact(org: UUID, customer_id: UUID, actor: User=Depends(actor_for), db: Session=Depends(get_db)):
    scope(org, actor, db)
    from sqlalchemy.exc import IntegrityError, OperationalError
    from app.journey.models import VoiceSession
    from operations_app.operations.business_models import Project, Visit, LeadApproval
    with SessionLocal() as cdb:
        try:
            if cdb.get_bind().dialect.name == 'postgresql':
                cdb.execute(text("SET LOCAL lock_timeout = '5s'"))
                cdb.execute(text("SET LOCAL statement_timeout = '12s'"))
            customer = get_contact(cdb, org, customer_id, True)
            if customer.user_id:
                raise HTTPException(409, 'Customer has a linked login account; cannot delete')
            for model in (Enquiry, Conversation, Consent, CommunicationDispatch, IncomingCommunication, AppointmentRequest, LeadReview, FollowUpPlan, VoiceSession):
                if cdb.scalar(select(model.id).where(model.customer_id == customer_id).limit(1)):
                    raise HTTPException(409, 'Customer has linked requests, permissions or communication history; retain the record')
            for model in (Project, Visit, LeadApproval):
                table = model.__table__.to_metadata(MetaData(), schema='operations')
                if cdb.scalar(select(table.c.id).where(table.c.organization_id == org, table.c.customer_id == customer_id).limit(1)):
                    raise HTTPException(409, 'Customer has linked business records; cannot delete')
            cdb.delete(customer)
            cdb.flush()
            audit(cdb, actor, org, 'staff_contact_deleted', {'customer_id': str(customer_id)})
            cdb.commit()
        except IntegrityError:
            cdb.rollback()
            raise HTTPException(409, 'Customer has linked records; cannot delete') from None
        except OperationalError:
            cdb.rollback()
            raise HTTPException(503, 'Customer is busy. Refresh and retry after current processing completes.') from None
        return response({'deleted': True})

@router.get(API + '/customers/template.csv')
def csv_template(org: UUID, actor: User=Depends(actor_for), db: Session=Depends(get_db)):
    from fastapi.responses import PlainTextResponse
    scope(org, actor, db)
    return PlainTextResponse(','.join(CSV_COLUMNS) + '\n', media_type='text/csv', headers={'Content-Disposition': 'attachment; filename="hollovest-customers.csv"', 'Cache-Control': 'no-store'})

@router.post(API + '/customers/import')
def import_contacts(org: UUID, file: UploadFile=File(...), actor: User=Depends(actor_for), db: Session=Depends(get_db)):
    scope(org, actor, db)
    try:
        rows = parse_contacts_csv(file.file.read(MAX_CSV_BYTES + 1))
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from None
    finally:
        file.file.close()
    counts = {'customers_added': 0, 'existing_customers': 0, 'requests_added': 0, 'duplicate_requests': 0}
    with SessionLocal() as cdb:
        for data, service, requirement in sorted(rows, key=lambda row: row[0].phone):
            customer, created = upsert_contact(cdb, org, data, 'company_csv')
            counts['customers_added' if created else 'existing_customers'] += 1
            if created:
                grant_intake_permissions(cdb, actor, org, customer, data)
            if service:
                _, new_request = add_request(cdb, customer, service, requirement)
                counts['requests_added' if new_request else 'duplicate_requests'] += 1
        audit(cdb, actor, org, 'staff_csv_import', counts)
        cdb.commit()
    return response(counts, 201)

@router.post(API + '/customers/{customer_id}/permission')
def permission(org: UUID, customer_id: UUID, data: PermissionInput, actor: User=Depends(actor_for), db: Session=Depends(get_db)):
    scope(org, actor, db)
    with SessionLocal() as cdb:
        customer = get_contact(cdb, org, customer_id, True)
        if data.granted and (not customer.is_active or (data.channel == 'email' and (not customer.email))):
            raise HTTPException(409, 'Customer or destination is unavailable')
        record = record_communication_preference(cdb, customer_id, data.channel, data.granted, source='staff_verified_permission')
        record.evidence = data.evidence
        cdb.flush()
        audit(cdb, actor, org, 'staff_permission_recorded', {'customer_id': str(customer_id), 'channel': data.channel, 'granted': data.granted})
        cdb.commit()
        return response(contact_data(cdb, customer))

@router.get(API + '/requests')
def requests(org: UUID, q: str=Query('', max_length=150), offset: int=Query(0, ge=0), limit: int=Query(50, ge=1, le=100), status: str=Query('', max_length=30), service: str=Query('', max_length=30), customer_id: UUID | None=Query(None), actor: User=Depends(actor_for), db: Session=Depends(get_db)):
    scope(org, actor, db)
    with SessionLocal() as cdb:
        stmt = select(Enquiry, Customer).join(Customer, Customer.id == Enquiry.customer_id).where(Customer.organization_id == org)
        if customer_id:
            stmt = stmt.where(Customer.id == customer_id)
        from app.core.contracts import EnquiryStatus, ServiceType
        if status:
            if status not in {x.value for x in EnquiryStatus}:
                raise HTTPException(422, 'Invalid request status')
            stmt = stmt.where(Enquiry.status == status)
        if service:
            if service not in {x.value for x in ServiceType}:
                raise HTTPException(422, 'Invalid service')
            stmt = stmt.where(Enquiry.service_type == service)
        if q.strip():
            pattern = '%' + q.strip().replace('\\', '\\\\').replace('%', '\\%').replace('_', '\\_') + '%'
            stmt = stmt.where(or_(Customer.full_name.ilike(pattern, escape='\\'), Enquiry.requirement_text.ilike(pattern, escape='\\'), Customer.phone.ilike(pattern, escape='\\')))
        total = cdb.scalar(select(func.count()).select_from(stmt.subquery()))
        return response({'records': [request_data(e, c) for e, c in cdb.execute(stmt.order_by(Enquiry.created_at.desc(), Enquiry.id).offset(offset).limit(limit))], 'total': total})

@router.post(API + '/requests')
def create_request(org: UUID, data: RequestInput, actor: User=Depends(actor_for), db: Session=Depends(get_db)):
    scope(org, actor, db)
    with SessionLocal() as cdb:
        customer = get_contact(cdb, org, data.customer_id, True)
        enquiry, created = add_request(cdb, customer, data.service_type, data.requirement_text)
        audit(cdb, actor, org, 'staff_request_added', {'enquiry_id': str(enquiry.id), 'created': created})
        cdb.commit()
        return response({'record': request_data(enquiry, customer), 'created': created}, 201 if created else 200)

@router.get(API + '/requests/{enquiry_id}')
def request_detail(org: UUID, enquiry_id: UUID, actor: User=Depends(actor_for), db: Session=Depends(get_db)):
    scope(org, actor, db)
    with SessionLocal() as cdb:
        enquiry, customer = get_request(cdb, org, enquiry_id)
        history = get_recommendation_history(cdb, customer, enquiry_id)
        matches = None
        if (enquiry.extracted_requirements or {}).get('analysis_completed'):
            matches = find_customer_matches(cdb, customer, enquiry_id, limit=5).model_dump(mode='json')
        history_data = history.model_dump(mode='json')
        for item in history_data['items']:
            item['message'] = item['message'].replace('Ivory' + ' Construction', 'Hollovest')
        analysis = (enquiry.extracted_requirements or {}).get('analysis')
        if analysis:
            from app.customer.ai.requirement_engine import identify_missing_information
            from app.customer.schemas.requirement import ExtractedRequirement
            missing, questions = identify_missing_information(ExtractedRequirement.model_validate(analysis['requirements']))
            analysis = {**analysis, 'missing_fields': missing, 'follow_up_questions': questions}
        current_recommendation = None
        if analysis and matches:
            from app.customer.schemas.matching import MatchingResponse
            current_recommendation = generate_recommendation(customer.full_name, ExtractedRequirement.model_validate(analysis['requirements']), MatchingResponse.model_validate(matches)).message.replace('Ivory' + ' Construction', 'Hollovest')
        return response({'record': request_data(enquiry, customer), 'contact': contact_data(cdb, customer), 'analysis': analysis, 'current_recommendation': current_recommendation, 'recommendations': history_data, 'matches': matches})

@router.post(API + '/requests/{enquiry_id}/refresh-analysis')
def refresh_analysis(org: UUID, enquiry_id: UUID, actor: User=Depends(actor_for), db: Session=Depends(get_db)):
    scope(org, actor, db)
    from app.customer.ai.requirement_engine import analyze_requirement
    from app.automation.models import AutomationJob
    with SessionLocal() as cdb:
        enquiry, customer = get_request(cdb, org, enquiry_id)
        ensure_active(enquiry, customer)
        original = enquiry.requirement_text
        service = enquiry.service_type
        result = analyze_requirement(original, service)
        enquiry, customer = get_request(cdb, org, enquiry_id, True)
        ensure_active(enquiry, customer)
        if enquiry.requirement_text != original or enquiry.service_type != service:
            raise HTTPException(409, 'Requirement changed; reload before analyzing')
        if cdb.scalar(select(AutomationJob.id).where(AutomationJob.enquiry_id == enquiry.id, AutomationJob.status == 'running').limit(1)):
            raise HTTPException(409, 'Analysis is already processing. Retry shortly.')
        req = result.requirements
        for field in ('city', 'location', 'budget_min', 'budget_max', 'area_sqft', 'timeline_days'):
            setattr(enquiry, field, getattr(req, field))
        enquiry.extracted_requirements = {**(enquiry.extracted_requirements or {}), 'analysis_completed': True, 'analysis': {'provider': result.provider, 'fallback_used': result.fallback_used, 'requirements': req.model_dump(mode='json'), 'missing_fields': result.missing_fields, 'follow_up_questions': result.follow_up_questions}}
        cdb.flush()
        matching = find_customer_matches(cdb, customer, enquiry.id)
        if enquiry.status in {'new', 'analyzing', 'matched', 'follow_up'}:
            enquiry.status = 'matched' if matching.status == 'matched' else 'follow_up'
        audit(cdb, actor, org, 'staff_analysis_refreshed', {'enquiry_id': str(enquiry.id), 'provider': result.provider})
        cdb.commit()
        return response({'status': enquiry.status, 'matches': matching.total_matches, 'provider': result.provider})

@router.post(API + '/requests/{enquiry_id}/demo-interest')
def record_demo_interest(org: UUID, enquiry_id: UUID, data: DemoInterestInput, actor: User=Depends(actor_for), db: Session=Depends(get_db)):
    scope(org, actor, db)
    with SessionLocal() as cdb:
        enquiry, customer = get_request(cdb, org, enquiry_id, True)
        ensure_active(enquiry, customer)
        if not demo_contact(customer):
            raise HTTPException(403, 'Demo interest is available only for designated fictional contacts in local development')
        if not (enquiry.extracted_requirements or {}).get('analysis_completed'):
            raise HTTPException(409, 'Complete AI analysis before recording demo interest')
        if not bridge.select_branch(db, org, enquiry.city):
            raise HTTPException(409, 'No unique active branch matches the analyzed city')
        review = cdb.scalar(select(LeadReview).where(LeadReview.organization_id == org, LeadReview.enquiry_id == enquiry.id).with_for_update())
        if review:
            if not review.is_simulated or review.source != 'staff_demo_interest':
                raise HTTPException(409, 'A different lead review already exists')
            if review.status not in {'pending', 'approved'}:
                raise HTTPException(409, 'This demo lead has already been resolved')
        else:
            review = LeadReview(organization_id=org, customer_id=customer.id, enquiry_id=enquiry.id, signal='interested', source='staff_demo_interest', is_simulated=True, status='pending')
            cdb.add(review)
            cdb.flush()
            enquiry.status = 'approval_pending'
            audit(cdb, actor, org, 'staff_demo_interest', {'enquiry_id': str(enquiry.id), 'simulation': True})
        review_id = review.id
        cdb.commit()
    from sqlalchemy.exc import IntegrityError
    try:
        bridge.sync_lead_reviews(db)
    except IntegrityError:
        db.rollback()
    from operations_app.operations.business_models import LeadApproval
    linked = db.scalar(select(LeadApproval).where(LeadApproval.organization_id == org, LeadApproval.customer_review_id == review_id))
    return response({'simulated': True, 'status': linked.status if linked else 'queued', 'lead_id': linked.id if linked else None, 'message': 'Demo interest recorded. Open Lead Approvals; no customer was contacted.'})

@router.post(API + '/appointment-requests')
def add_appointment(org: UUID, data: AppointmentInput, actor: User=Depends(actor_for), db: Session=Depends(get_db)):
    scope(org, actor, db)
    with SessionLocal() as cdb:
        enquiry, customer = get_request(cdb, org, data.enquiry_id, True)
        ensure_active(enquiry, customer)
        existing = cdb.scalar(select(AppointmentRequest).where(AppointmentRequest.organization_id == org, AppointmentRequest.enquiry_id == enquiry.id, AppointmentRequest.preferred_at == data.preferred_at, AppointmentRequest.mode == data.mode, AppointmentRequest.status.in_(['requested', 'confirmed'])))
        if existing:
            raise HTTPException(409, 'An appointment already exists at this time for this request')
        row = AppointmentRequest(organization_id=org, customer_id=customer.id, enquiry_id=enquiry.id, request_id=uuid4(), mode=data.mode, preferred_at=data.preferred_at, location=data.location, note=data.note, status='requested')
        cdb.add(row)
        cdb.flush()
        audit(cdb, actor, org, 'staff_appointment_requested', {'request_id': str(row.id), 'enquiry_id': str(enquiry.id)})
        cdb.commit()
        return response({'id': row.id, 'status': row.status}, 201)

def dispatch_data(row, customer=None):
    return {'id': row.id, 'enquiry_id': row.enquiry_id, 'customer_id': row.customer_id, 'customer_name': customer.full_name if customer else None, 'channel': row.channel, 'recipient': row.recipient, 'content': row.content, 'status': row.status, 'demo_interest_available': bool(customer and demo_contact(customer)), 'fictional_contact': bool(customer and fictional_contact(customer)), 'provider': row.provider, 'created_at': row.created_at, 'processed_at': row.processed_at, 'last_error': row.last_error}

@router.get(API + '/ai-follow-up')
def followups(org: UUID, offset: int=Query(0, ge=0), limit: int=Query(50, ge=1, le=100), status: str=Query('', max_length=20), actor: User=Depends(actor_for), db: Session=Depends(get_db)):
    scope(org, actor, db)
    with SessionLocal() as cdb:
        stmt = select(CommunicationDispatch, Customer).join(Customer, Customer.id == CommunicationDispatch.customer_id).where(CommunicationDispatch.organization_id == org, Customer.organization_id == org, CommunicationDispatch.purpose.startswith(followup.PREFIX))
        if status:
            if status not in {'pending', 'submitted', 'simulated', 'unknown', 'cancelled', 'failed', 'sent', 'delivered', 'read', 'processing'}:
                raise HTTPException(422, 'Invalid follow-up status')
            stmt = stmt.where(CommunicationDispatch.status == status)
        total = cdb.scalar(select(func.count()).select_from(stmt.subquery()))
        rows = cdb.execute(stmt.order_by(CommunicationDispatch.created_at.desc()).offset(offset).limit(limit)).all()
        results = []
        for row, customer in rows:
            data = dispatch_data(row, customer)
            reply = cdb.scalar(select(IncomingCommunication).where(IncomingCommunication.organization_id == org, IncomingCommunication.provider == 'staff_verified', IncomingCommunication.external_message_id == str(row.id)))
            data['reply'] = {'outcome': reply.classification, 'note': reply.content, 'received_at': reply.received_at} if reply else None
            results.append(data)
        return response({'records': results, 'total': total, 'email_enabled': followup.email_configured()})

@router.post(API + '/ai-follow-up/draft')
def create_draft(org: UUID, data: DraftInput, actor: User=Depends(actor_for), db: Session=Depends(get_db)):
    scope(org, actor, db)
    with SessionLocal() as cdb:
        enquiry, customer = get_request(cdb, org, data.enquiry_id)
        ensure_active(enquiry, customer)
        requirements = ((enquiry.extracted_requirements or {}).get('analysis') or {}).get('requirements') or {}
        context = {key: requirements.get(key) for key in ('intent', 'property_type', 'location', 'bedrooms')}
        context.update(budget_max=enquiry.budget_max, area_sqft=enquiry.area_sqft, timeline_days=enquiry.timeline_days)
        content, provider = followup.generate_draft(enquiry.service_type, enquiry.city, data.channel, context=context)
        enquiry, customer = get_request(cdb, org, data.enquiry_id, True)
        ensure_active(enquiry, customer)
        recipient = customer.email if data.channel == 'email' else customer.phone
        if not recipient:
            raise HTTPException(409, 'Contact destination unavailable')
        existing = cdb.scalar(select(CommunicationDispatch).where(CommunicationDispatch.organization_id == org, CommunicationDispatch.enquiry_id == enquiry.id, CommunicationDispatch.channel == data.channel, CommunicationDispatch.purpose.startswith(followup.PREFIX), CommunicationDispatch.status == 'pending').limit(1))
        if existing:
            return response(dispatch_data(existing, customer))
        row = CommunicationDispatch(organization_id=org, customer_id=customer.id, enquiry_id=enquiry.id, channel=data.channel, purpose=followup.PREFIX + str(uuid4()), recipient=recipient, content=content, provider='staff_draft_' + provider, status='pending')
        cdb.add(row)
        cdb.flush()
        audit(cdb, actor, org, 'staff_followup_drafted', {'dispatch_id': str(row.id), 'generator': provider})
        cdb.commit()
        return response(dispatch_data(row, customer), 201)

def locked_dispatch(db, org, dispatch_id):
    row = db.scalar(select(CommunicationDispatch).where(CommunicationDispatch.id == dispatch_id, CommunicationDispatch.organization_id == org, CommunicationDispatch.purpose.startswith(followup.PREFIX)))
    if not row:
        raise HTTPException(404, 'Follow-up not found')
    enquiry, customer = get_request(db, org, row.enquiry_id, True)
    row = db.scalar(select(CommunicationDispatch).where(CommunicationDispatch.id == dispatch_id, CommunicationDispatch.organization_id == org, CommunicationDispatch.customer_id == customer.id).with_for_update().execution_options(populate_existing=True))
    if not row:
        raise HTTPException(404, 'Follow-up not found')
    return (row, enquiry, customer)

@router.post(API + '/ai-follow-up/{dispatch_id}/approve')
def approve_draft(org: UUID, dispatch_id: UUID, data: ApprovalInput, actor: User=Depends(actor_for), db: Session=Depends(get_db)):
    scope(org, actor, db)
    with SessionLocal() as cdb:
        row, enquiry, customer = locked_dispatch(cdb, org, dispatch_id)
        ensure_active(enquiry, customer)
        if row.status != 'pending':
            raise HTTPException(409, 'This draft has already been processed or cancelled')
        if fictional_contact(customer) and data.mode != 'simulation':
            raise HTTPException(403, 'Fictional test customers can only use simulation; no real communication is allowed')
        if not (data.mode == 'simulation' and demo_contact(customer)) and (not has_communication_consent(cdb, customer.id, row.channel)):
            raise HTTPException(403, 'Record verified communication permission in Customers before approving')
        recipient = customer.email if row.channel == 'email' else customer.phone
        if not recipient or recipient != row.recipient:
            raise HTTPException(409, 'Contact destination changed; cancel and create a new draft')
        link = None
        if data.mode == 'manual':
            try:
                link = followup.manual_link(row.channel, recipient, data.content)
            except ValueError as exc:
                raise HTTPException(422, str(exc)) from None
        if data.mode == 'email_api' and (row.channel != 'email' or not followup.email_configured()):
            raise HTTPException(409, 'Email API is not configured for this channel')
        row.content = data.content
        row.provider = {'manual': 'staff_manual', 'simulation': 'staff_simulation', 'email_api': 'resend'}[data.mode]
        row.status = {'manual': 'unknown', 'simulation': 'simulated', 'email_api': 'processing'}[data.mode]
        row.processed_at = datetime.now(timezone.utc)
        audit(cdb, actor, org, 'staff_followup_approved', {'dispatch_id': str(row.id), 'mode': data.mode, 'channel': row.channel})
        cdb.commit()
        if data.mode == 'email_api':
            try:
                external_id = followup.submit_email(row.id, recipient, data.content)
                row.external_message_id = external_id
                row.status = 'submitted'
            except (httpx.HTTPError, ValueError, KeyError, TypeError):
                row.status = 'unknown'
                row.last_error = 'Provider acceptance not confirmed; check provider dashboard before retrying.'
            audit(cdb, actor, org, 'staff_followup_provider_result', {'dispatch_id': str(row.id), 'status': row.status})
            cdb.commit()
        result = dispatch_data(row, customer)
        result['manual_url'] = link
        return response(result)

@router.post(API + '/ai-follow-up/{dispatch_id}/cancel')
def cancel_draft(org: UUID, dispatch_id: UUID, actor: User=Depends(actor_for), db: Session=Depends(get_db)):
    scope(org, actor, db)
    with SessionLocal() as cdb:
        row, _, customer = locked_dispatch(cdb, org, dispatch_id)
        if row.status != 'pending':
            raise HTTPException(409, 'Only pending drafts can be cancelled')
        row.status = 'cancelled'
        row.processed_at = datetime.now(timezone.utc)
        audit(cdb, actor, org, 'staff_followup_cancelled', {'dispatch_id': str(row.id)})
        cdb.commit()
        return response(dispatch_data(row, customer))

@router.post(API + '/ai-follow-up/{dispatch_id}/record-reply')
def record_reply(org: UUID, dispatch_id: UUID, data: ReplyInput, actor: User=Depends(actor_for), db: Session=Depends(get_db)):
    scope(org, actor, db)
    with SessionLocal() as cdb:
        row, enquiry, customer = locked_dispatch(cdb, org, dispatch_id)
        if fictional_contact(customer):
            raise HTTPException(409, 'Use the labeled demo interest action for fictional customers')
        if row.status not in {'submitted', 'sent', 'delivered', 'read', 'unknown'} or row.provider not in {'resend', 'staff_manual'}:
            raise HTTPException(409, 'Record a genuine reply only after real contact; simulated messages cannot qualify leads')
        if data.outcome != 'no_response':
            previous = cdb.scalar(select(IncomingCommunication.id).where(IncomingCommunication.organization_id == org, IncomingCommunication.provider == 'staff_verified', IncomingCommunication.external_message_id == str(row.id)))
            if previous:
                raise HTTPException(409, 'A genuine response is already recorded for this follow-up')
            cdb.add(IncomingCommunication(organization_id=org, customer_id=customer.id, enquiry_id=enquiry.id, channel=row.channel, provider='staff_verified', external_message_id=str(row.id), content=data.note, classification=data.outcome, requires_review=False, is_simulated=False))
        if data.outcome in {'interested', 'contact_request'}:
            ensure_active(enquiry, customer)
            review = cdb.scalar(select(LeadReview).where(LeadReview.organization_id == org, LeadReview.enquiry_id == enquiry.id).with_for_update())
            if not review:
                cdb.add(LeadReview(organization_id=org, customer_id=customer.id, enquiry_id=enquiry.id, signal=data.outcome, source='staff_verified_' + row.channel, is_simulated=False, status='pending'))
            elif review.status == 'pending':
                review.signal = data.outcome
                review.source = 'staff_verified_' + row.channel
                review.is_simulated = False
            if enquiry.status in {'new', 'analyzing', 'matched', 'follow_up', 'qualified'}:
                enquiry.status = 'approval_pending'
            stop_plan(cdb, cdb.scalar(select(FollowUpPlan).where(FollowUpPlan.enquiry_id == enquiry.id)), 'staff_verified_reply', 'escalated')
        elif data.outcome in {'not_interested', 'opt_out'}:
            if data.outcome == 'opt_out':
                for channel in CHANNELS:
                    record = record_communication_preference(cdb, customer.id, channel, False, source='staff_verified_opt_out')
                    record.evidence = data.note
                for plan in cdb.scalars(select(FollowUpPlan).where(FollowUpPlan.customer_id == customer.id)):
                    stop_plan(cdb, plan, 'customer_opt_out')
                cdb.execute(update(LeadReview).where(LeadReview.customer_id == customer.id, LeadReview.status == 'pending').values(status='withdrawn'))
            else:
                enquiry.status = 'closed'
                stop_plan(cdb, cdb.scalar(select(FollowUpPlan).where(FollowUpPlan.enquiry_id == enquiry.id)), 'not_interested')
                cdb.execute(update(LeadReview).where(LeadReview.enquiry_id == enquiry.id, LeadReview.status == 'pending').values(status='withdrawn'))
            cdb.execute(update(CommunicationDispatch).where(CommunicationDispatch.enquiry_id == enquiry.id, CommunicationDispatch.status == 'pending').values(status='cancelled', last_error=data.outcome, processed_at=func.now()))
        audit(cdb, actor, org, 'staff_followup_reply_recorded', {'dispatch_id': str(row.id), 'outcome': data.outcome, 'note': data.note})
        cdb.commit()
        return response({'outcome': data.outcome, 'message': 'Reply recorded. Interest is queued for Lead Approvals after analysis and branch routing.' if data.outcome in {'interested', 'contact_request'} else 'Reply recorded.'})
