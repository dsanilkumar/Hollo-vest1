from datetime import timedelta
from uuid import UUID

import pytest

from sqlalchemy import select, func

from app.core.config import settings

from app.automation.models import AutomationJob

from app.automation.queue import (
    utc_now,
    enqueue_enquiry_job,
    claim_next_job,
    recover_expired_jobs,
    finish_job,
    fail_job
)

from app.automation.worker import run_one_job

from app.customer.models import (
    Enquiry,
    Customer,
    Conversation,
    Message
)

from test_enquiries import (
    db,
    client,
    account,
    enquiry_payload,
    create_account,
    submit_enquiry,
    PREFIX
)

@pytest.fixture(autouse=True)
def configure_automation_tests(monkeypatch):

    monkeypatch.setattr(

        settings,

        "ai_provider",

        "local"

    )

    monkeypatch.setattr(

        settings,

        "app_env",

        "testing"

    )

@pytest.fixture
def queued_enquiry(
    client,
    account,
    enquiry_payload
):

    enquiry_payload["requirement_text"] = (

        "I want to buy a 1500 sqft residential plot "

        "in Indiranagar Bengaluru within 1.2 crore."

    )

    response = submit_enquiry(

        client,

        enquiry_payload

    )

    assert response.status_code == 201

    return UUID(
        response.json()["id"]
    )

def get_job(db, enquiry_id):

    return db.scalar(

        select(AutomationJob).where(

            AutomationJob.enquiry_id == enquiry_id

        )

    )

def isolate_queue(db, enquiry_id):

    jobs = db.scalars(

        select(AutomationJob).where(

            AutomationJob.organization_id == settings.organization_id,

            AutomationJob.enquiry_id != enquiry_id,

            AutomationJob.status.in_([

                "pending",

                "retry",

                "running"

            ])

        )

    ).all()

    for job in jobs:

        job.status = "cancelled"

    db.commit()

def test_automation_table_exists(db):

    from sqlalchemy import inspect

    tables = inspect(

        db.connection()

    ).get_table_names()

    assert "automation_jobs" in tables

def test_enquiry_automatically_creates_job(
    db,
    queued_enquiry
):

    job = get_job(

        db,

        queued_enquiry

    )

    assert job is not None

    assert job.status == "pending"

    assert job.job_type == "process_enquiry"

    assert job.attempts == 0

    assert job.max_attempts == 3

def test_duplicate_job_prevention(
    db,
    queued_enquiry
):

    first = get_job(

        db,

        queued_enquiry

    )

    second = enqueue_enquiry_job(

        db,

        settings.organization_id,

        queued_enquiry

    )

    assert first.id == second.id

    total = db.scalar(

        select(func.count())

        .select_from(AutomationJob)

        .where(

            AutomationJob.enquiry_id == queued_enquiry

        )

    )

    assert total == 1

def test_worker_claims_pending_job(
    db,
    queued_enquiry
):

    isolate_queue(

        db,

        queued_enquiry

    )

    job = claim_next_job(

        db,

        settings.organization_id

    )

    assert job is not None

    assert job.enquiry_id == queued_enquiry

    assert job.status == "running"

    assert job.attempts == 1

    assert job.lock_token is not None

    assert job.locked_until is not None

def test_future_job_not_processed(
    db,
    queued_enquiry
):

    isolate_queue(

        db,

        queued_enquiry

    )

    job = get_job(

        db,

        queued_enquiry

    )

    job.scheduled_at = (

        utc_now()

        + timedelta(hours=1)

    )

    db.commit()

    claimed = claim_next_job(

        db,

        settings.organization_id

    )

    assert claimed is None

def test_worker_completes_full_workflow(
    db,
    queued_enquiry
):

    isolate_queue(

        db,

        queued_enquiry

    )

    processed = run_one_job(db)

    assert processed is True

    job = get_job(

        db,

        queued_enquiry

    )

    assert job.status == "completed"

    assert job.completed_at is not None

    enquiry = db.get(

        Enquiry,

        queued_enquiry

    )

    assert (

        enquiry.extracted_requirements["analysis_completed"]

        is True

    )

    message = db.scalar(

        select(Message)

        .join(

            Conversation,

            Message.conversation_id == Conversation.id

        )

        .where(

            Conversation.enquiry_id == queued_enquiry,

            Message.provider == "recommendation_engine"

        )

    )

    assert message is not None

    assert "DEVELOPMENT PREVIEW" in message.content

    assert message.delivery_status == "recorded"

    assert enquiry.status == "new"

def test_failed_job_schedules_retry(
    db,
    queued_enquiry
):

    isolate_queue(

        db,

        queued_enquiry

    )

    job = claim_next_job(

        db,

        settings.organization_id

    )

    job_id = job.id

    lock_token = job.lock_token

    assert fail_job(

        db,

        job_id,

        lock_token,

        "SimulatedError"

    ) is True

    db.refresh(job)

    assert job.status == "retry"

    assert job.attempts == 1

    assert job.scheduled_at > utc_now()

    assert job.lock_token is None

def test_job_fails_after_max_attempts(
    db,
    queued_enquiry
):

    isolate_queue(

        db,

        queued_enquiry

    )

    for number in range(3):

        job = get_job(

            db,

            queued_enquiry

        )

        job.scheduled_at = utc_now()

        db.commit()

        job = claim_next_job(

            db,

            settings.organization_id

        )

        assert job is not None

        fail_job(

            db,

            job.id,

            job.lock_token,

            "SimulatedError"

        )

    job = get_job(

        db,

        queued_enquiry

    )

    assert job.status == "failed"

    assert job.attempts == 3

    assert job.completed_at is not None

def test_expired_job_recovery(
    db,
    queued_enquiry
):

    isolate_queue(

        db,

        queued_enquiry

    )

    job = claim_next_job(

        db,

        settings.organization_id

    )

    old_token = job.lock_token

    job.locked_until = (

        utc_now()

        - timedelta(seconds=10)

    )

    db.commit()

    recovered = recover_expired_jobs(

        db,

        settings.organization_id

    )

    assert recovered == 1

    db.refresh(job)

    assert job.status == "retry"

    assert job.lock_token is None

    reclaimed = claim_next_job(

        db,

        settings.organization_id

    )

    assert reclaimed.attempts == 2

    assert reclaimed.lock_token != old_token

    assert finish_job(

        db,

        reclaimed.id,

        old_token

    ) is False

def test_automation_status_api(
    client,
    queued_enquiry
):

    response = client.get(

        f"{PREFIX}/{queued_enquiry}/automation"

    )

    assert response.status_code == 200

    result = response.json()

    assert result["status"] == "pending"

    assert result["attempts"] == 0

    assert result["max_attempts"] == 3

    assert "lock_token" not in result

def test_automation_customer_isolation(
    client,
    queued_enquiry
):

    create_account(client)

    response = client.get(

        f"{PREFIX}/{queued_enquiry}/automation"

    )

    assert response.status_code == 404

def test_closed_enquiry_job_cancelled(
    db,
    queued_enquiry
):

    isolate_queue(

        db,

        queued_enquiry

    )

    enquiry = db.get(

        Enquiry,

        queued_enquiry

    )

    enquiry.status = "closed"

    db.commit()

    assert run_one_job(db) is True

    job = get_job(

        db,

        queued_enquiry

    )

    assert job.status == "cancelled"