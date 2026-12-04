from datetime import datetime

from sqlalchemy import DateTime
from sqlalchemy import Integer
from sqlalchemy import String
from sqlalchemy import CheckConstraint

from sqlalchemy.orm import Mapped
from sqlalchemy.orm import mapped_column

from operations_app.core.database import Base


class LoginRateLimit(Base):

    __tablename__ = "login_rate_limits"

    __table_args__ = (
        CheckConstraint(
            "failed_attempts >= 0",
            name="ck_login_attempts_nonnegative"
        ),
    )

    key: Mapped[str] = mapped_column(
        String(80),
        primary_key=True
    )

    failed_attempts: Mapped[int] = mapped_column(
        Integer,
        default=0,
        nullable=False
    )

    window_started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False
    )

    blocked_until: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        index=True
    )