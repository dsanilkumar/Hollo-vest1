from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field


class RecommendationResponse(BaseModel):

    enquiry_id: UUID

    message_id: UUID

    source: Literal["demo", "company"]

    is_demo: bool

    status: Literal[
        "matched",
        "no_matches",
        "insufficient_information",
        "unsupported_service",
        "unavailable"
    ]

    message: str

    recommended_property_ids: list[UUID] = Field(
        default_factory=list
    )

    follow_up_questions: list[str] = Field(
        default_factory=list
    )

    generation_method: Literal[
        "grounded_template"
    ] = "grounded_template"

    created_at: datetime


class RecommendationHistoryItem(BaseModel):

    message_id: UUID

    message: str

    created_at: datetime


class RecommendationHistoryResponse(BaseModel):

    enquiry_id: UUID

    items: list[RecommendationHistoryItem]