from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4

from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.automation.models import AutomationJob


PROCESS_ENQUIRY = "process_enquiry"

LOCK_SECONDS = 300


def utc_now():

    return datetime.now(timezone.utc)


def enqueue_enquiry_job(
    db: Session,
    organization_id: UUID,
    enquiry_id: UUID,
    scheduled_at: datetime | None = None
) -> AutomationJob:

    statement = insert(AutomationJob).values(

        id=uuid4(),

        organization_id=organization_id,

        enquiry_id=enquiry_id,

        job_type=PROCESS_ENQUIRY,

        status="pending",

        attempts=0,

        max_attempts=3,

        scheduled_at=scheduled_at or utc_now()

    ).on_conflict_do_nothing(

        constraint="uq_automation_enquiry_job"

    )

    db.execute(statement)

    db.flush()

    return db.scalar(

        select(AutomationJob).where(

            AutomationJob.enquiry_id == enquiry_id,

            AutomationJob.organization_id == organization_id,

            AutomationJob.job_type == PROCESS_ENQUIRY

        )

    )


def recover_expired_jobs(
    db: Session,
    organization_id: UUID
) -> int:

    now = utc_now()

    jobs = db.scalars(

        select(AutomationJob)

        .where(

            AutomationJob.organization_id == organization_id,

            AutomationJob.status == "running",

            AutomationJob.locked_until <= now

        )

        .with_for_update(
            skip_locked=True
        )

    ).all()

    for job in jobs:

        job.lock_token = None

        job.locked_until = None

        job.last_error = "Worker processing lease expired"

        if job.attempts >= job.max_attempts:

            job.status = "failed"

            job.completed_at = now

        else:

            job.status = "retry"

            job.scheduled_at = now

    db.commit()

    return len(jobs)


def claim_next_job(
    db: Session,
    organization_id: UUID
) -> AutomationJob | None:

    now = utc_now()

    job = db.scalar(

        select(AutomationJob)

        .where(

            AutomationJob.organization_id == organization_id,

            AutomationJob.status.in_([
                "pending",
                "retry"
            ]),

            AutomationJob.scheduled_at <= now,

            AutomationJob.attempts < AutomationJob.max_attempts

        )

        .order_by(

            AutomationJob.scheduled_at.asc(),

            AutomationJob.created_at.asc(),

            AutomationJob.id.asc()

        )

        .limit(1)

        .with_for_update(
            skip_locked=True
        )

    )

    if job is None:

        db.commit()

        return None

    job.status = "running"

    job.attempts += 1

    job.started_at = now

    job.lock_token = uuid4()

    job.locked_until = now + timedelta(
        seconds=LOCK_SECONDS
    )

    db.commit()

    return job


def finish_job(
    db: Session,
    job_id: UUID,
    lock_token: UUID,
    status: str = "completed"
) -> bool:

    if status not in {
        "completed",
        "cancelled"
    }:

        raise ValueError(
            "Invalid final job status"
        )

    result = db.execute(

        update(AutomationJob)

        .where(

            AutomationJob.id == job_id,

            AutomationJob.status == "running",

            AutomationJob.lock_token == lock_token

        )

        .values(

            status=status,

            completed_at=utc_now(),

            locked_until=None,

            lock_token=None,

            last_error=None

        )

    )

    db.commit()

    return result.rowcount == 1


def fail_job(
    db: Session,
    job_id: UUID,
    lock_token: UUID,
    error_name: str
) -> bool:

    db.rollback()

    job = db.scalar(

        select(AutomationJob)

        .where(

            AutomationJob.id == job_id,

            AutomationJob.status == "running",

            AutomationJob.lock_token == lock_token

        )

        .with_for_update()

        .execution_options(
            populate_existing=True
        )

    )

    if job is None:

        db.rollback()

        return False

    job.last_error = error_name[:200]

    job.lock_token = None

    job.locked_until = None

    if job.attempts >= job.max_attempts:

        job.status = "failed"

        job.completed_at = utc_now()

    else:

        job.status = "retry"

        delay = 30 * (2 ** (job.attempts - 1))

        job.scheduled_at = utc_now() + timedelta(
            seconds=min(delay, 3600)
        )

    db.commit()

    return True