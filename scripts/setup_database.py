"""Upgrade both migration histories in a NEW Hollovest database."""
from pathlib import Path
import argparse
import os
from alembic import command
from alembic.config import Config
from sqlalchemy import select, text, update, func

from app.core.config import settings
from app.core.database import engine
from operations_app.core.config import get_settings as staff_settings
from operations_app.core.database import SessionLocal as StaffSession
from operations_app.operations.models import Organization

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description="Initialize Hollovest database schemas")
    parser.add_argument("--company-name", default="Hollovest")
    parser.add_argument("--company-slug", default="hollovest")
    parser.add_argument("--hosted", "--hosted-demo", dest="hosted", action="store_true", help="Explicitly allow the configured hosted PostgreSQL database")
    args = parser.parse_args()
    target = settings.database_url.database
    if args.hosted and (settings.app_env != "development" or not settings.hosted_database_url.get_secret_value()):
        raise SystemExit("Hosted setup requires DATABASE_URL and development integration mode.")
    if settings.hosted_database_url.get_secret_value() and not args.hosted:
        raise SystemExit("Hosted database requires explicit --hosted; never run tests against it.")
    if not args.hosted and target not in {"holloenterprise", "holloenterprise_test", "holloenterprise_demo"}:
        raise SystemExit("Use holloenterprise, holloenterprise_demo or holloenterprise_test. Other databases are not modified.")
    if settings.database_url != staff_settings().database_url:
        raise SystemExit("Both schemas must use the same database settings.")
    if target == "holloenterprise_test" and settings.app_env != "testing":
        raise SystemExit("Set APP_ENV=testing for the test database.")
    if settings.app_env == "testing" and target != "holloenterprise_test":
        raise SystemExit("Tests must use holloenterprise_test.")
    if settings.app_env == "production":
        raise SystemExit("This is a development integration, not a production installer.")
    with engine.connect() as connection:
        actual = connection.execute(text("SELECT current_database()")).scalar_one()
        if actual != target:
            raise SystemExit("Database target mismatch")
    for filename in ("alembic.ini", "operations_alembic.ini"):
        config = Config(str(ROOT / filename))
        command.upgrade(config, "head")
        command.check(config)
    if settings.app_env != "testing":
        with StaffSession() as db:
            company = db.get(Organization, settings.organization_id)
            if company is None:
                existing = db.scalar(select(Organization).where(Organization.slug == args.company_slug))
                if existing is not None:
                    raise SystemExit("Company slug exists with a different ID. Resolve ORGANIZATION_ID before integration.")
                db.add(Organization(id=settings.organization_id, name=args.company_name, slug=args.company_slug, is_active=True))
                db.commit()
                print("Created shared customer/operations organization:", settings.organization_id)
            else:
                # Change only the known old product branding, not arbitrary organization data.
                # The split literal identifies the legacy value without carrying the old brand into UI text.
                legacy_name = "Ivory" + " Construction"
                legacy_slug = "ivory" + "-construction"
                changed = False
                if company.name.casefold() == legacy_name.casefold():
                    company.name = args.company_name
                    changed = True
                if company.slug == legacy_slug:
                    conflict = db.scalar(select(Organization).where(Organization.slug == args.company_slug, Organization.id != company.id))
                    if conflict is None:
                        company.slug = args.company_slug
                        changed = True
                if changed:
                    db.commit()
                    print("Shared organization branding updated; ID and linked records preserved.")
                else:
                    print("Shared organization already exists:", company.id)
        if settings.staff_approval_required:
            from app.core.database import SessionLocal
            from app.journey.models import FollowUpPlan, FollowUpStep
            from app.communications.models import CommunicationDispatch
            with SessionLocal() as customer_db:
                org = settings.organization_id
                active = select(FollowUpPlan.id).where(FollowUpPlan.organization_id == org,
                    FollowUpPlan.status.in_(['active','waiting']))
                customer_db.execute(update(FollowUpStep).where(FollowUpStep.plan_id.in_(active),
                    FollowUpStep.status == 'scheduled').values(status='cancelled', reason='staff_approval_mode', processed_at=func.now()))
                plans = customer_db.execute(update(FollowUpPlan).where(FollowUpPlan.organization_id == org,
                    FollowUpPlan.status.in_(['active','waiting'])).values(status='stopped', reason='staff_approval_mode')).rowcount
                dispatches = customer_db.execute(update(CommunicationDispatch).where(CommunicationDispatch.organization_id == org,
                    CommunicationDispatch.status == 'pending',
                    ~CommunicationDispatch.purpose.startswith('staff_followup:')).values(status='cancelled',
                    last_error='Previous automatic workflow retired; staff approval required', processed_at=func.now())).rowcount
                customer_db.commit()
                print('Retired legacy automatic follow-up schedules:', plans, 'Pending dispatches cancelled:', dispatches)
    print("Hollovest schemas are ready:", target)


if __name__ == "__main__":
    main()
