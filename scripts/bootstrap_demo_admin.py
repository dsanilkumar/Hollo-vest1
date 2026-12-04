"""Optional fresh-hosted-demo administrator; never changes an existing account."""
import os
from sqlalchemy import select
from app.core.config import settings
from operations_app.core.database import SessionLocal
from operations_app.auth.models import User
from operations_app.auth.schemas import UserCreate
from operations_app.auth.roles import UserRole
from operations_app.auth.services import create_user


def main():
    email, password = os.getenv('DEMO_ADMIN_EMAIL'), os.getenv('DEMO_ADMIN_PASSWORD')
    if not email and not password:
        return
    if not email or not password or not os.getenv('HOLLO_DEMO_PASSWORD') or not settings.hosted_database_url.get_secret_value():
        raise SystemExit('Both demo administrator variables and hosted demo access configuration are required.')
    try:
        with SessionLocal() as db:
            existing = db.scalar(select(User.id).where(User.organization_id == settings.organization_id, User.role == 'company_admin').limit(1))
            if existing:
                print('An existing company administrator is preserved; bootstrap skipped.')
                return
            create_user(db, UserCreate(full_name='Hollovest Administrator', email=email, password=password,
                role=UserRole.COMPANY_ADMIN, organization_id=settings.organization_id))
        print('Initial demo administrator created. Remove the bootstrap password from Render settings.')
    except Exception:
        raise SystemExit('Demo administrator initialization failed. Verify the email and password without sharing credentials.') from None

if __name__ == '__main__':
    main()
