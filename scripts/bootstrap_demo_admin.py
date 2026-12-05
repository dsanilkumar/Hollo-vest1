"""Validate the existing staff administrator or initialize one for a fresh host."""
import os
from sqlalchemy import select, or_, and_
from app.core.config import settings
from operations_app.core.database import SessionLocal
from operations_app.auth.models import User
from operations_app.auth.schemas import UserCreate
from operations_app.auth.roles import UserRole
from operations_app.auth.services import create_user


def main():
    if not settings.hosted_database_url.get_secret_value():
        raise SystemExit('Hosted staff initialization requires DATABASE_URL.')
    email = os.getenv('STAFF_ADMIN_EMAIL') or os.getenv('DEMO_ADMIN_EMAIL')
    password = os.getenv('STAFF_ADMIN_PASSWORD') or os.getenv('DEMO_ADMIN_PASSWORD')
    try:
        with SessionLocal() as db:
            existing = db.scalar(select(User.id).where(User.is_active.is_(True), or_(
                User.role == 'super_admin', and_(User.role == 'company_admin', User.organization_id == settings.organization_id))).limit(1))
            if existing:
                print('Existing active administrator preserved.')
                return
            if not email or not password:
                raise SystemExit('No active administrator. Configure STAFF_ADMIN_EMAIL and STAFF_ADMIN_PASSWORD for initial setup only.')
            create_user(db, UserCreate(full_name='Hollovest Administrator', email=email, password=password,
                role=UserRole.COMPANY_ADMIN, organization_id=settings.organization_id))
        print('Initial staff administrator created. Remove bootstrap credentials from host settings.')
    except Exception:
        raise SystemExit('Staff administrator initialization failed. Check account and database configuration without sharing secrets.') from None

if __name__ == '__main__':
    main()
