import argparse
import logging
import time

from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import SessionLocal

from app.automation.handlers import (
    execute_job
)

from app.automation.queue import (
    recover_expired_jobs,
    claim_next_job,
    finish_job,
    fail_job
)

from app.communications.delivery import (
    process_one_dispatch
)


from app.journey.services import process_one_follow_up, process_one_voice_dispatch


logger = logging.getLogger(
    "ivory.automation"
)


def run_one_job(db: Session) -> bool:

    recover_expired_jobs(
        db,
        settings.organization_id
    )

    job = claim_next_job(
        db,
        settings.organization_id
    )

    if job is None:

        return False

    job_id = job.id

    lock_token = job.lock_token

    logger.info(
        "Processing job %s",
        job_id
    )

    try:

        status = execute_job(
            db,
            job
        )

        updated = finish_job(
            db,
            job_id,
            lock_token,
            status=status
        )

        if updated:

            logger.info(
                "Job %s finished: %s",
                job_id,
                status
            )

        else:

            logger.warning(
                "Job %s claim no longer active",
                job_id
            )

    except Exception as error:

        db.rollback()

        fail_job(
            db,
            job_id,
            lock_token,
            type(error).__name__
        )

        logger.warning(
            "Job %s processing failed: %s",
            job_id,
            type(error).__name__
        )

    return True


def run_worker(
    once: bool = False,
    poll_interval: int = 3
):

    logger.info(
        "Hollovest Automation Worker started"
    )

    logger.info(
        "WhatsApp provider: %s",
        settings.whatsapp_provider
    )

    last_assignment_retry = 0.0

    try:

        while True:

            job_processed = False

            dispatch_processed = False
            follow_up_processed = False
            voice_processed = False
            integration_processed = False

            try:

                with SessionLocal() as db:

                    job_processed = run_one_job(db)

            except Exception as error:

                logger.error(
                    "Automation processing error: %s",
                    type(error).__name__
                )

                if once:

                    raise

            # Legacy auto-delivery is deliberately disabled in staff approval mode.
            if not settings.staff_approval_required:
                try:
                    with SessionLocal() as db:
                        follow_up_processed = process_one_follow_up(db)
                    if follow_up_processed:
                        logger.info("Follow-up schedule processed")
                except Exception as error:
                    logger.error("Follow-up processing error: %s", type(error).__name__)
                    if once:
                        raise

                try:
                    with SessionLocal() as db:
                        voice_processed = process_one_voice_dispatch(db)
                    if voice_processed:
                        logger.info("Voice simulation record processed")
                except Exception as error:
                    logger.error("Voice processing error: %s", type(error).__name__)
                    if once:
                        raise

                try:

                    with SessionLocal() as db:

                        dispatch_processed = (
                            process_one_dispatch(db)
                        )

                    if dispatch_processed:

                        logger.info(
                            "WhatsApp simulation record processed"
                        )

                except Exception as error:

                    logger.error(
                        "Communication processing error: %s",
                        type(error).__name__
                    )

                    if once:

                        raise

            if settings.integration_enabled:
                try:
                    from operations_app.core.database import SessionLocal as OperationsSession
                    from app.integration.bridge import sync_lead_reviews, retry_approved_assignments
                    with OperationsSession() as db:
                        count = sync_lead_reviews(db)
                        if once or time.monotonic() - last_assignment_retry >= 30:
                            retried = retry_approved_assignments(db)
                            last_assignment_retry = time.monotonic()
                            if retried:
                                logger.info("Assigned %s previously approved leads", retried)
                    integration_processed = count > 0
                    if count:
                        logger.info("Operations lead handoff: %s records", count)
                except Exception as error:
                    logger.error("Operations integration error: %s", type(error).__name__)
                    if once:
                        raise

            if once:

                break

            if not any((job_processed, dispatch_processed, follow_up_processed, voice_processed, integration_processed)):

                time.sleep(
                    poll_interval
                )

    except KeyboardInterrupt:

        logger.info(
            "Worker stopped by operator"
        )

    finally:

        logger.info(
            "Hollovest Automation Worker stopped"
        )


def main():

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(message)s"
    )

    parser = argparse.ArgumentParser(
        description="Ivory persistent automation worker"
    )

    parser.add_argument(
        "--once",
        action="store_true"
    )

    parser.add_argument(
        "--poll-interval",
        type=int,
        default=3
    )

    args = parser.parse_args()

    if args.poll_interval < 1:

        parser.error(
            "Poll interval must be at least one second"
        )

    run_worker(
        once=args.once,
        poll_interval=args.poll_interval
    )


if __name__ == "__main__":

    main()