from datetime import timedelta
from uuid import UUID, uuid4

import pytest
from sqlalchemy import select, func

from app.core.config import settings
from app.core.security import create_session, SESSION_COOKIE, hash_password
from app.shared.models import User
from app.customer.models import Customer, Enquiry
from app.communications.models import CommunicationDispatch
from app.communications.delivery import process_one_dispatch
from app.journey.models import FollowUpPlan, FollowUpStep, VoiceSession, VoiceTurn, LeadReview, AppointmentRequest
from app.journey.policy import utc_now
from app.journey.services import process_one_follow_up, process_one_voice_dispatch
from app.automation.worker import run_one_job
from test_enquiries import db, client, account, enquiry_payload, create_account, submit_enquiry, HEADERS, PREFIX
from test_automation import isolate_queue
from test_incoming_messages import submit_response
from test_communications import PREFERENCES_URL


@pytest.fixture(autouse=True)
def settings_for_journey(monkeypatch):
    for name, value in {'app_env':'testing', 'ai_provider':'local', 'whatsapp_provider':'simulation',
        'whatsapp_auto_prepare':True, 'voice_provider':'simulation', 'voice_ai_provider':'local', 'follow_up_enabled':True}.items():
        monkeypatch.setattr(settings, name, value)


@pytest.fixture
def enrolled(client, db, account, enquiry_payload):
    enquiry_payload['communication_preferences']['phone'] = True
    response = submit_enquiry(client, enquiry_payload)
    assert response.status_code == 201
    enquiry_id = UUID(response.json()['id'])
    isolate_queue(db, enquiry_id)
    assert run_one_job(db)
    plan = db.scalar(select(FollowUpPlan).where(FollowUpPlan.enquiry_id == enquiry_id))
    assert plan is not None
    return enquiry_id, plan


def url(enquiry, suffix):
    return f'{PREFIX}/{enquiry}/{suffix}'


def get_journey(client, enquiry):
    r = client.get(url(enquiry, 'journey'))
    assert r.status_code == 200
    return r.json()


def post_voice(client, enquiry, request_id=None):
    return client.post(url(enquiry, 'voice/sessions'), json={'request_id': str(request_id or uuid4())}, headers=HEADERS)


def post_turn(client, enquiry, session, content, request_id=None):
    return client.post(url(enquiry, f'voice/sessions/{session}/turns'),
        json={'request_id':str(request_id or uuid4()), 'content':content}, headers=HEADERS)


def staff_login(client, db, role='manager', org=None):
    user = User(organization_id=org or settings.organization_id, full_name='Test Staff',
        email=f'staff-{uuid4().hex}@example.com', password_hash=hash_password('IvoryTestPassword123!'), role=role)
    db.add(user)
    db.flush()
    token = create_session(db, user)
    db.commit()
    client.cookies.clear()
    client.cookies.set(SESSION_COOKIE, token)
    return user


def appointment_payload(**kwargs):
    return {'request_id': str(uuid4()), 'mode':'branch_visit', 'preferred_at': (utc_now()+timedelta(days=7)).isoformat(),
        'location':'Bengaluru', 'note':'Consultation request', **kwargs}


def test_new_tables_exist(db):
    from sqlalchemy import inspect
    assert {'follow_up_plans','follow_up_steps','voice_sessions','voice_turns','lead_reviews','appointment_requests'}.issubset(inspect(db.connection()).get_table_names())


def test_enrollment_three_days(client, enrolled):
    eid, plan = enrolled
    result = get_journey(client, eid)['follow_up']
    assert result['status'] == 'active'
    assert result['channels'] == ['whatsapp','phone']
    assert [s['day'] for s in result['steps']] == [1,2,3]
    assert all(s['status']=='scheduled' for s in result['steps'])


def test_enrollment_idempotent(client, enrolled):
    eid, plan = enrolled
    result = client.post(url(eid, 'follow-up/start'), headers=HEADERS)
    assert result.status_code == 200 and result.json()['id'] == str(plan.id)


def test_worker_runs_three_days_without_duplicate_dispatches(db, enrolled):
    eid, plan = enrolled
    start = plan.next_due_at
    assert not process_one_follow_up(db, now=start-timedelta(seconds=1), plan_id=plan.id)
    for i in range(3):
        clock = start+timedelta(days=i)
        assert process_one_follow_up(db, now=clock, plan_id=plan.id)
        assert not process_one_follow_up(db, now=clock, plan_id=plan.id)
    records = db.scalars(select(CommunicationDispatch).where(CommunicationDispatch.enquiry_id==eid,
        CommunicationDispatch.purpose.like('follow_up_day_%'))).all()
    assert len(records)==6
    assert len({(r.channel,r.purpose) for r in records})==6
    assert plan.status=='waiting'
    assert process_one_follow_up(db, now=start+timedelta(days=3), plan_id=plan.id)
    assert plan.status=='completed'


def test_overdue_follow_up_skipped(db, enrolled):
    eid, plan = enrolled
    assert process_one_follow_up(db, now=plan.next_due_at+timedelta(hours=9), plan_id=plan.id)
    step = db.scalar(select(FollowUpStep).where(FollowUpStep.plan_id==plan.id, FollowUpStep.day==1))
    assert step.status=='skipped'


def test_follow_up_dispatches_simulate_both_channels(db, enrolled):
    eid, plan = enrolled
    clock = plan.next_due_at
    assert process_one_follow_up(db, now=clock, plan_id=plan.id)
    rows = db.scalars(select(CommunicationDispatch).where(CommunicationDispatch.enquiry_id==eid,
        CommunicationDispatch.purpose=='follow_up_day_1')).all()
    for row in rows:
        if row.channel=='whatsapp':
            assert process_one_dispatch(db, now=clock, dispatch_id=row.id)
        else:
            assert process_one_voice_dispatch(db, now=clock, dispatch_id=row.id)
        db.refresh(row)
        assert row.status=='simulated' and row.external_message_id is None
    voice = db.scalar(select(VoiceSession).where(VoiceSession.enquiry_id==eid))
    assert voice is not None and voice.is_simulated and voice.status=='active'


def test_withdraw_channel_does_not_reenable_automatically(client, db, enrolled):
    eid, plan = enrolled
    for granted in (False, True):
        r=client.put(PREFERENCES_URL,json={'channel':'whatsapp','granted':granted},headers=HEADERS)
        assert r.status_code==200
    db.refresh(plan)
    assert plan.channels==['phone']
    assert process_one_follow_up(db, now=plan.next_due_at, plan_id=plan.id)
    rows=db.scalars(select(CommunicationDispatch).where(CommunicationDispatch.enquiry_id==eid,
        CommunicationDispatch.purpose=='follow_up_day_1')).all()
    assert [r.channel for r in rows]==['phone']


def test_stop_response_cancels_follow_up(client, db, enrolled):
    eid, plan = enrolled
    clock=plan.next_due_at
    assert process_one_follow_up(db,now=clock,plan_id=plan.id)
    response=submit_response(client,eid,'STOP')
    assert response.status_code==200
    db.refresh(plan)
    assert plan.status=='stopped'
    rows=db.scalars(select(CommunicationDispatch).where(CommunicationDispatch.enquiry_id==eid,
        CommunicationDispatch.purpose=='follow_up_day_1')).all()
    assert all(r.status=='cancelled' for r in rows)


def test_positive_response_escalates_once(client, db, enrolled):
    eid, plan = enrolled
    assert submit_response(client,eid,'Yes, I am interested').status_code==200
    assert submit_response(client,eid,'Please call me').status_code==200
    db.refresh(plan)
    assert plan.status=='escalated'
    result=get_journey(client,eid)
    assert result['lead_review']['status']=='pending'
    assert result['lead_review']['is_simulated']
    assert db.scalar(select(func.count()).select_from(LeadReview).where(LeadReview.enquiry_id==eid))==1


def test_negative_response_withdraws_review(client, enrolled):
    eid, plan=enrolled
    submit_response(client,eid,'Yes, I am interested')
    submit_response(client,eid,'Not interested')
    result=get_journey(client,eid)
    assert result['follow_up']['status']=='stopped'
    assert result['lead_review']['status']=='withdrawn'


def test_voice_session_conversation_and_duplicate(client, db, enrolled):
    eid, plan=enrolled
    key=uuid4()
    first=post_voice(client,eid,key)
    second=post_voice(client,eid,key)
    assert first.status_code==second.status_code==200
    sid=first.json()['id']
    assert sid==second.json()['id']
    turn_id=uuid4()
    response=post_turn(client,eid,sid,'What is the price?',turn_id)
    assert response.status_code==200 and response.json()['status']=='active'
    assert post_turn(client,eid,sid,'What is the price?',turn_id).status_code==200
    assert post_turn(client,eid,sid,'Changed response',turn_id).status_code==409
    assert len(response.json()['turns'])==1
    final=post_turn(client,eid,sid,'Please call me')
    assert final.status_code==200 and final.json()['status']=='completed'
    assert get_journey(client,eid)['lead_review']['status']=='pending'


def test_voice_opt_out_revokes_phone_and_stops_plan(client, enrolled):
    eid, plan=enrolled
    sid=post_voice(client,eid).json()['id']
    response=post_turn(client,eid,sid,'Please stop calling me')
    assert response.status_code==200 and response.json()['outcome']=='opt_out'
    assert client.get(PREFERENCES_URL).json()['phone'] is False
    assert get_journey(client,eid)['follow_up']['status']=='stopped'
    assert post_voice(client,eid).status_code==403


def test_voice_blocked_without_consent(client, enrolled):
    eid, plan=enrolled
    client.put(PREFERENCES_URL,json={'channel':'phone','granted':False},headers=HEADERS)
    assert post_voice(client,eid).status_code==403


def test_voice_and_follow_up_disabled_in_production(client, db, enrolled, monkeypatch):
    eid, plan=enrolled
    monkeypatch.setattr(settings,'app_env','production')
    assert post_voice(client,eid).status_code==503
    assert not process_one_follow_up(db, now=plan.next_due_at, plan_id=plan.id)
    assert not process_one_voice_dispatch(db)


def test_appointment_request_and_cancel(client, enrolled):
    eid, plan=enrolled
    payload=appointment_payload()
    response=client.post(url(eid,'appointments'),json=payload,headers=HEADERS)
    assert response.status_code==201
    aid=response.json()['id']
    repeat=client.post(url(eid,'appointments'),json=payload,headers=HEADERS)
    assert repeat.status_code==201 and repeat.json()['id']==aid
    assert client.post(url(eid,f'appointments/{aid}/cancel'),headers=HEADERS).json()['status']=='cancelled'


@pytest.mark.parametrize('preferred_at', ['2020-01-01T10:00:00+05:30','2030-01-01T10:00:00'])
def test_invalid_appointment_time(client, enrolled, preferred_at):
    eid, plan=enrolled
    response=client.post(url(eid,'appointments'),json=appointment_payload(preferred_at=preferred_at),headers=HEADERS)
    assert response.status_code==422


def test_branch_request_requires_location(client,enrolled):
    eid, plan=enrolled
    assert client.post(url(eid,'appointments'),json=appointment_payload(location=''),headers=HEADERS).status_code==422


def test_customer_cannot_access_staff_queue(client,enrolled):
    assert client.get('/api/v1/staff/review-queue').status_code==403


def test_staff_review_and_appointment_decisions(client,db,enrolled):
    eid,plan=enrolled
    submit_response(client,eid,'Interested')
    rid=get_journey(client,eid)['lead_review']['id']
    appointment=client.post(url(eid,'appointments'),json=appointment_payload(),headers=HEADERS).json()
    staff=staff_login(client,db)
    queue=client.get('/api/v1/staff/review-queue')
    assert queue.status_code==200 and any(r['id']==rid for r in queue.json()['leads'])
    response=client.post(f'/api/v1/staff/leads/{rid}/decision',json={'decision':'approved','note':'Reviewed simulation'},headers=HEADERS)
    assert response.status_code==200 and response.json()['status']=='approved'
    assert db.get(LeadReview,UUID(rid)).decision_by==staff.id
    assert client.post(f'/api/v1/staff/leads/{rid}/decision',json={'decision':'rejected'},headers=HEADERS).status_code==409
    response=client.post(f"/api/v1/staff/appointments/{appointment['id']}/decision",json={'decision':'confirmed'},headers=HEADERS)
    assert response.status_code==200 and response.json()['status']=='confirmed'


def test_other_customer_cannot_access_journey(client,enrolled):
    eid, plan=enrolled
    voice=post_voice(client,eid).json()
    create_account(client)
    assert client.get(url(eid,'journey')).status_code==404
    assert client.get(url(eid,f"voice/sessions/{voice['id']}")).status_code==404
    assert client.post(url(eid,'appointments'),json=appointment_payload(),headers=HEADERS).status_code==404


def test_staff_page_shell_contains_no_customer_data(client):
    response=client.get('/website/staff')
    assert response.status_code==200 and 'staffContent' in response.text and 'no-store' in response.headers['Cache-Control']
