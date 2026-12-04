from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict

class ConsentResponse(BaseModel):

    whatsapp: bool = False

    phone: bool = False

    email: bool = False

class ConsentUpdate(BaseModel):

    model_config = ConfigDict(
        extra="forbid"
    )

    channel: Literal[
        "whatsapp",
        "phone",
        "email"
    ]

    granted: bool

class DispatchResponse(BaseModel):

    model_config = ConfigDict(
        from_attributes=True
    )

    id: UUID

    enquiry_id: UUID

    channel: str

    purpose: str

    content: str

    provider: str

    status: str

    scheduled_at: datetime

    processed_at: datetime | None

    created_at: datetime

class DispatchHistoryResponse(BaseModel):

    enquiry_id: UUID

    items: list[DispatchResponse]