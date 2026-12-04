import argparse
from getpass import getpass

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from pydantic import ValidationError

from app.core.config import settings
from app.core.database import SessionLocal
from app.core.security import hash_password
from app.customer.schemas.auth import LoginRequest
from app.shared.models import User, UserRole


def main():
    parser = argparse.ArgumentParser(description='Create a local Developer A staff account. No existing account is changed.')
    parser.add_argument('--name', required=True)
    parser.add_argument('--email', required=True)
    parser.add_argument('--role', choices=['manager', 'admin'], default='manager')
    args = parser.parse_args()
    if settings.app_env not in {'development', 'testing'}:
        parser.error('This local bootstrap command is disabled outside development/testing')
    name = args.name.strip()
    if not 2 <= len(name) <= 150:
        parser.error('Name must have 2–150 characters')
    password = getpass('Password (12–128 characters): ')
    if password != getpass('Confirm password: '):
        parser.error('Passwords do not match')
    if not 12 <= len(password) <= 128:
        parser.error('Password must have 12–128 characters')
    try:
        email = LoginRequest(email=args.email, password=password).email
    except ValidationError:
        parser.error('Invalid email or password')
    with SessionLocal() as db:
        if db.scalar(select(User).where(User.organization_id == settings.organization_id, User.email == email)):
            parser.error('An account with this email already exists; no changes were made')
        db.add(User(organization_id=settings.organization_id, full_name=name, email=email,
                    role=UserRole(args.role).value, password_hash=hash_password(password)))
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            parser.error('Account creation conflict; no changes were made')
    print('Staff account created. Sign in at /website/login to open the staff workspace.')


if __name__ == '__main__':
    main()
