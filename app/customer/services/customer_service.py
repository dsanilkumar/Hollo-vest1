from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.customer.models import Customer
from app.shared.models import User


def get_customer_for_user(
    db: Session,
    user: User
) -> Customer:

    statement = select(Customer).where(
        Customer.user_id == user.id,
        Customer.organization_id == user.organization_id,
        Customer.is_active.is_(True)
    )

    customer = db.scalar(statement)

    if customer is None:
        raise HTTPException(
            status_code=404,
            detail="Customer profile not found"
        )

    return customer