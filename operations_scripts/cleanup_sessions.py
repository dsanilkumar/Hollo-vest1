import argparse
import sys

from datetime import timedelta

from sqlalchemy import delete
from sqlalchemy import func
from sqlalchemy import or_
from sqlalchemy import select

from sqlalchemy.exc import SQLAlchemyError

from operations_app.core.config import get_settings
from operations_app.core.database import SessionLocal
from operations_app.core.security import utc_now

from operations_app.operations import models

from operations_app.auth.models import UserSession

from operations_app.auth.rate_limit_models import LoginRateLimit


SESSION_RETENTION_DAYS = 30

RATE_LIMIT_RETENTION_DAYS = 7


def cleanup_old_records(
    db,
    apply_changes: bool = False
):

    now = utc_now()

    session_cutoff = now - timedelta(
        days=SESSION_RETENTION_DAYS
    )

    rate_cutoff = now - timedelta(
        days=RATE_LIMIT_RETENTION_DAYS
    )

    session_condition = or_(
        UserSession.expires_at < session_cutoff,
        UserSession.revoked_at < session_cutoff
    )

    rate_conditions = (
        LoginRateLimit.updated_at < rate_cutoff,
        or_(
            LoginRateLimit.blocked_until.is_(None),
            LoginRateLimit.blocked_until <= now
        )
    )

    if not apply_changes:

        session_count = db.scalar(
            select(func.count())
            .select_from(UserSession)
            .where(session_condition)
        )

        rate_count = db.scalar(
            select(func.count())
            .select_from(LoginRateLimit)
            .where(*rate_conditions)
        )

        return {
            "sessions": session_count,
            "rate_limits": rate_count
        }

    session_result = db.execute(
        delete(UserSession)
        .where(session_condition)
    )

    rate_result = db.execute(
        delete(LoginRateLimit)
        .where(*rate_conditions)
    )

    db.commit()

    return {
        "sessions": session_result.rowcount,
        "rate_limits": rate_result.rowcount
    }


def main():

    parser = argparse.ArgumentParser(
        description="Hollovest Security Maintenance"
    )

    parser.add_argument(
        "--apply",
        action="store_true"
    )

    args = parser.parse_args()

    settings = get_settings()

    print("=" * 50)
    print("HOLLOVEST AI")
    print("Security Maintenance")
    print("=" * 50)
    print(f"Environment: {settings.app_env}")
    print(f"Database: {settings.db_name}")

    try:

        with SessionLocal() as db:

            result = cleanup_old_records(
                db,
                apply_changes=args.apply
            )

            if args.apply:

                print("Cleanup completed")

            else:

                print("Dry run - no records deleted")

            print(
                f"Old sessions: {result['sessions']}"
            )

            print(
                f"Old rate-limit records: "
                f"{result['rate_limits']}"
            )

        return 0

    except SQLAlchemyError:

        print(
            "Database maintenance failed",
            file=sys.stderr
        )

        return 1


if __name__ == "__main__":

    sys.exit(main())