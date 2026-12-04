"""Upgrade both migration histories in a NEW Hollovest database."""
from pathlib import Path
import argparse
import os
from alembic import command
from alembic.config import Config
from sqlalchemy import select, text

from app.core.config import settings
from app.core.database import engine
from operations_app.core.config import get_settings as staff_settings
from operations_app.core.database import SessionLocal as StaffSession
from operations_app.operations.models import Organization

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description="Initialize Hollovest database schemas")
    parser.add_argument("--company-name", default="Ivory Construction")
    parser.add_argument("--company-slug", default="ivory-construction")
    parser.add_argument("--hosted-demo", action="store_true", help="Explicitly allow the configured hosted PostgreSQL database")
    args = parser.parse_args()
    target = settings.database_url.database
    if args.hosted_demo and (settings.app_env != "development" or not settings.hosted_database_url.get_secret_value() or not os.getenv("HOLLO_DEMO_PASSWORD")):
        raise SystemExit("Hosted setup requires DATABASE_URL, development mode and a demo access password.")
    if settings.hosted_database_url.get_secret_value() and not args.hosted_demo:
        raise SystemExit("Hosted database requires explicit --hosted-demo; never run tests against it.")
    if not args.hosted_demo and target not in {"holloenterprise", "holloenterprise_test", "holloenterprise_demo"}:
        raise SystemExit("Use holloenterprise, holloenterprise_demo or holloenterprise_test. Existing Ivory databases are not modified.")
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
                print("Shared organization already exists:", company.name, company.id)
    print("Hollovest schemas are ready:", target)


if __name__ == "__main__":
    main()
