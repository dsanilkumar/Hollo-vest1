import hashlib
import math

from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from operations_app.auth.models import User
from operations_app.auth.models import UserSession

from operations_app.auth.rate_limit_models import LoginRateLimit

from operations_app.auth.services import AuthenticationError
from operations_app.auth.services import LoginResult
from operations_app.auth.services import normalize_email
from operations_app.auth.services import authenticate_user

from operations_app.auth.management import add_audit_log

from operations_app.core.security import utc_now
from operations_app.core.security import generate_session_token
from operations_app.core.security import hash_session_token
from operations_app.core.security import session_expiration


ACCOUNT_FAILURE_LIMIT = 5

IP_FAILURE_LIMIT = 30

WINDOW_MINUTES = 15

BLOCK_MINUTES = 15


class LoginRateLimitError(Exception):

    def __init__(self, retry_after: int):

        self.retry_after = retry_after

        super().__init__(
            "Too many login attempts"
        )


def build_rate_key(
    category: str,
    value: str
) -> str:

    digest = hashlib.sha256(
        value.encode("utf-8")
    ).hexdigest()

    return f"{category}:{digest}"


def get_locked_rate_record(
    db: Session,
    key: str,
    now
):

    statement = (
        insert(LoginRateLimit)
        .values(
            key=key,
            failed_attempts=0,
            window_started_at=now,
            blocked_until=None,
            updated_at=now
        )
        .on_conflict_do_nothing(
            index_elements=["key"]
        )
    )

    db.execute(statement)

    statement = (
        select(LoginRateLimit)
        .where(
            LoginRateLimit.key == key
        )
        .with_for_update()
        .execution_options(
            populate_existing=True
        )
    )

    return db.scalars(statement).one()


def refresh_rate_window(
    record: LoginRateLimit,
    now
):

    if record.blocked_until is not None:

        if record.blocked_until > now:

            return

        record.failed_attempts = 0

        record.blocked_until = None

        record.window_started_at = now

    elif (
        now - record.window_started_at
        >= timedelta(minutes=WINDOW_MINUTES)
    ):

        record.failed_attempts = 0

        record.window_started_at = now

    record.updated_at = now


def remaining_block_seconds(
    record: LoginRateLimit,
    now
) -> int:

    if record.blocked_until is None:

        return 0

    return max(
        0,
        math.ceil(
            (
                record.blocked_until - now
            ).total_seconds()
        )
    )


def register_failure(
    record: LoginRateLimit,
    limit: int,
    now
):

    record.failed_attempts += 1

    record.updated_at = now

    if record.failed_attempts >= limit:

        record.blocked_until = (
            now + timedelta(
                minutes=BLOCK_MINUTES
            )
        )


def reset_account_attempts(
    record: LoginRateLimit,
    now
):

    record.failed_attempts = 0

    record.blocked_until = None

    record.window_started_at = now

    record.updated_at = now


def protected_login(
    db: Session,
    email: str,
    password: str,
    ip_address: str
) -> LoginResult:

    now = utc_now()

    normalized_email = normalize_email(
        email
    )

    account_key = build_rate_key(
        "account",
        normalized_email
    )

    ip_key = build_rate_key(
        "ip",
        ip_address or "unknown"
    )

    records = {}

    for key in sorted(
        [account_key, ip_key]
    ):

        records[key] = get_locked_rate_record(
            db,
            key,
            now
        )

    account_record = records[account_key]

    ip_record = records[ip_key]

    now = utc_now()

    refresh_rate_window(
        account_record,
        now
    )

    refresh_rate_window(
        ip_record,
        now
    )

    retry_after = max(
        remaining_block_seconds(
            account_record,
            now
        ),
        remaining_block_seconds(
            ip_record,
            now
        )
    )

    if retry_after > 0:

        db.commit()

        raise LoginRateLimitError(
            retry_after
        )

    statement = (
        select(User)
        .where(
            User.email == normalized_email
        )
        .with_for_update()
        .execution_options(
            populate_existing=True
        )
    )

    candidate = db.scalar(statement)

    try:

        user = authenticate_user(
            db,
            normalized_email,
            password
        )

    except AuthenticationError:

        now = utc_now()

        register_failure(
            account_record,
            ACCOUNT_FAILURE_LIMIT,
            now
        )

        register_failure(
            ip_record,
            IP_FAILURE_LIMIT,
            now
        )

        retry_after = max(
            remaining_block_seconds(
                account_record,
                now
            ),
            remaining_block_seconds(
                ip_record,
                now
            )
        )

        add_audit_log(
            db,
            action="login_failed",
            target=candidate,
            outcome="failed",
            details={
                "reason": "invalid_credentials",
                "restricted": retry_after > 0
            }
        )

        db.commit()

        if retry_after > 0:

            raise LoginRateLimitError(
                retry_after
            )

        raise AuthenticationError(
            "Invalid email or password"
        )

    now = utc_now()

    reset_account_attempts(
        account_record,
        now
    )

    raw_token = generate_session_token()

    expires_at = session_expiration()

    session = UserSession(
        user_id=user.id,
        token_hash=hash_session_token(
            raw_token
        ),
        created_at=now,
        expires_at=expires_at
    )

    user.last_login_at = now

    db.add(session)

    add_audit_log(
        db,
        action="login_success",
        actor=user,
        target=user,
        outcome="success"
    )

    db.commit()

    return LoginResult(
        user=user,
        access_token=raw_token,
        expires_at=expires_at
    )