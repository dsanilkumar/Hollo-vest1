from datetime import datetime
from uuid import UUID

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Response
)

from pydantic import BaseModel

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db

from app.core.dependencies import (
    require_roles
)

from app.shared.models import (
    User,
    UserRole
)

from app.customer.services.customer_service import (
    get_customer_for_user
)

from app.customer.services.enquiry_service import (
    get_enquiry
)

from app.automation.models import AutomationJob

from app.automation.queue import PROCESS_ENQUIRY

class AutomationStatusResponse(BaseModel):

    enquiry_id: UUID

    job_id: UUID | None = None

    status: str

    attempts: int = 0

    max_attempts: int = 0

    scheduled_at: datetime | None = None

    completed_at: datetime | None = None

router = APIRouter(

    prefix="/api/v1/customer/enquiries",

    tags=["Customer Automation"]

)

@router.get(

    "/{enquiry_id}/automation",

    response_model=AutomationStatusResponse

)
def automation_status(

    enquiry_id: UUID,

    response: Response,

    user: User = Depends(

        require_roles(UserRole.CUSTOMER)

    ),

    db: Session = Depends(get_db)

):

    customer = get_customer_for_user(

        db,

        user

    )

    enquiry = get_enquiry(

        db,

        customer,

        enquiry_id

    )

    if enquiry is None:

        raise HTTPException(

            status_code=404,

            detail="Enquiry not found"

        )

    job = db.scalar(

        select(AutomationJob).where(

            AutomationJob.enquiry_id == enquiry_id,

            AutomationJob.organization_id == customer.organization_id,

            AutomationJob.job_type == PROCESS_ENQUIRY

        )

    )

    response.headers["Cache-Control"] = "no-store"

    if job is None:

        return AutomationStatusResponse(

            enquiry_id=enquiry_id,

            status="not_scheduled"

        )

    return AutomationStatusResponse(

        enquiry_id=enquiry_id,

        job_id=job.id,

        status=job.status,

        attempts=job.attempts,

        max_attempts=job.max_attempts,

        scheduled_at=job.scheduled_at,

        completed_at=job.completed_at

    )