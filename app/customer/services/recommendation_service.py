from uuid import UUID

from fastapi import HTTPException

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.customer.models import (
    Customer,
    Enquiry,
    Conversation,
    Message
)

from app.customer.schemas.requirement import (
    ExtractedRequirement
)

from app.customer.schemas.recommendation import (
    RecommendationResponse,
    RecommendationHistoryResponse,
    RecommendationHistoryItem
)

from app.customer.services.matching_service import (
    find_customer_matches
)

from app.customer.services.enquiry_service import (
    get_enquiry
)

from app.customer.ai.recommendation_engine import (
    generate_recommendation
)


RECOMMENDATION_PROVIDER = "recommendation_engine"


def create_customer_recommendation(
    db: Session,
    customer: Customer,
    enquiry_id: UUID
) -> RecommendationResponse:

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

    analysis = (
        enquiry.extracted_requirements or {}
    ).get("analysis")

    if not analysis:

        raise HTTPException(
            status_code=409,
            detail="Analyze your requirement first"
        )

    requirements = (
        ExtractedRequirement.model_validate(
            analysis["requirements"]
        )
    )

    matching = find_customer_matches(

        db=db,

        customer=customer,

        enquiry_id=enquiry_id,

        limit=3

    )

    generated = generate_recommendation(

        customer_name=customer.full_name,

        requirements=requirements,

        matching=matching

    )

    try:

        locked_enquiry = db.scalar(

            select(Enquiry)

            .where(

                Enquiry.id == enquiry_id,

                Enquiry.customer_id == customer.id

            )

            .with_for_update()

            .execution_options(
                populate_existing=True
            )

        )

        if locked_enquiry is None:

            raise HTTPException(
                status_code=404,
                detail="Enquiry not found"
            )

        current_analysis = (
            locked_enquiry.extracted_requirements or {}
        ).get("analysis")

        if current_analysis != analysis:

            raise HTTPException(
                status_code=409,
                detail="Requirement analysis changed. Please try again."
            )

        conversation = db.scalar(

            select(Conversation)

            .where(

                Conversation.customer_id == customer.id,

                Conversation.enquiry_id == enquiry_id,

                Conversation.channel == "website"

            )

            .order_by(
                Conversation.started_at.asc(),
                Conversation.id.asc()
            )

            .limit(1)

        )

        if conversation is None:

            raise HTTPException(
                status_code=409,
                detail="Enquiry conversation not found"
            )

        existing_message = db.scalar(

            select(Message)

            .where(

                Message.conversation_id == conversation.id,

                Message.direction == "outgoing",

                Message.provider == RECOMMENDATION_PROVIDER,

                Message.content == generated.message

            )

            .order_by(
                Message.created_at.desc(),
                Message.id.desc()
            )

            .limit(1)

        )

        if existing_message is not None:

            message = existing_message

        else:

            message = Message(

                conversation_id=conversation.id,

                direction="outgoing",

                sender_type="assistant",

                content=generated.message,

                provider=RECOMMENDATION_PROVIDER,

                delivery_status="recorded"

            )

            db.add(message)

            db.flush()

        response = RecommendationResponse(

            enquiry_id=enquiry_id,

            message_id=message.id,

            source=matching.source,

            is_demo=matching.is_demo,

            status=matching.status,

            message=generated.message,

            recommended_property_ids=generated.property_ids,

            follow_up_questions=generated.follow_up_questions,

            created_at=message.created_at

        )

        db.commit()

        return response

    except Exception:

        db.rollback()

        raise


def get_recommendation_history(
    db: Session,
    customer: Customer,
    enquiry_id: UUID
) -> RecommendationHistoryResponse:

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

    messages = db.scalars(

        select(Message)

        .join(

            Conversation,

            Message.conversation_id == Conversation.id

        )

        .where(

            Conversation.enquiry_id == enquiry_id,

            Conversation.customer_id == customer.id,

            Conversation.channel == "website",

            Message.direction == "outgoing",

            Message.provider == RECOMMENDATION_PROVIDER

        )

        .order_by(

            Message.created_at.desc(),

            Message.id.desc()

        )

        .limit(50)

    ).all()

    return RecommendationHistoryResponse(

        enquiry_id=enquiry_id,

        items=[

            RecommendationHistoryItem(

                message_id=message.id,

                message=message.content,

                created_at=message.created_at

            )

            for message in messages

        ]

    )