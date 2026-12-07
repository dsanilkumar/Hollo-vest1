"""Read only verified, current inventory from the operations schema."""
from datetime import timedelta
from decimal import Decimal
from uuid import UUID

from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from app.core.config import settings
from app.customer.ai.matching_engine import normalize, normalize_city, normalize_locality, verified_inventory_property_type
from app.customer.inventory.provider import InventoryUnavailableError
from app.customer.schemas.matching import InventoryItem, MatchResult, MatchingResponse
from operations_app.core.database import SessionLocal
from operations_app.core.security import utc_now
from operations_app.operations.models import Organization
from operations_app.operations.business_models import Inventory

SERVICE_TYPES = {"real_estate", "interiors", "construction", "renovation", "architecture", "consultation"}


def to_customer_item(row):
    """No inference of rental/purchase terms or missing area/price."""
    if row.service not in SERVICE_TYPES or not row.city or not row.locality:
        return None
    if not row.area_sqft or row.area_sqft <= 0 or not row.price_inr or row.price_inr <= 0:
        return None
    if row.service == "real_estate":
        if row.transaction_type not in {"purchase", "rent"} or not row.property_type:
            return None
        transaction = row.transaction_type
    else:
        transaction = "service"
    property_type = row.property_type or "Service package"
    if row.service == "real_estate":
        property_type = verified_inventory_property_type(property_type, row.title)
    expected_basis = "monthly" if transaction == "rent" else "total"
    if row.price_basis != expected_basis:
        return None
    try:
        return InventoryItem(id=row.id, organization_id=row.organization_id, title=row.title,
            service_type=row.service, transaction_type=transaction,
            property_type=property_type, city=row.city, location=row.locality,
            price=row.price_inr, price_basis=expected_basis,
            area_sqft=row.area_sqft, bedrooms=row.bedrooms, is_available=True, is_verified=True,
            description=row.description or "")
    except ValidationError:
        return None


class CompanyInventoryProvider:
    source = "company"

    def list_properties(self, organization_id: UUID):
        if not settings.integration_enabled or organization_id != settings.organization_id:
            raise InventoryUnavailableError("Company integration unavailable")
        try:
            with SessionLocal() as db:
                query = select(Inventory).join(Organization, Organization.id == Inventory.organization_id).where(
                    Inventory.organization_id == organization_id, Organization.is_active.is_(True),
                    Inventory.is_active.is_(True), Inventory.availability == "available",
                    Inventory.verified_at >= utc_now() - timedelta(days=30))
                result = []
                for row in db.scalars(query.order_by(Inventory.id)).yield_per(500):
                    item = to_customer_item(row)
                    if item is not None:
                        result.append(item)
                return result
        except SQLAlchemyError as exc:
            raise InventoryUnavailableError("Company inventory unavailable") from exc


def match_service_packages(enquiry_id, org, req, provider, limit):
    missing = [field for field in ("city", "budget_max") if getattr(req, field) is None]
    common = dict(enquiry_id=enquiry_id, source="company", is_demo=False)
    if missing:
        return MatchingResponse(**common, status="insufficient_information", total_candidates=0,
            total_matches=0, missing_fields=missing, message="Provide city and maximum budget to compare service packages.")
    try:
        items = provider.list_properties(org)
    except InventoryUnavailableError:
        return MatchingResponse(**common, status="unavailable", total_candidates=0, total_matches=0,
            message="Company inventory is unavailable.")
    matches = []
    candidates = [i for i in items if i.organization_id == org and i.is_verified and i.is_available
        and i.service_type == req.service_type and i.transaction_type == "service" and i.price_basis == "total"]
    for item in candidates:
        if normalize_city(item.city) != normalize_city(req.city) or item.price > req.budget_max:
            continue
        if req.budget_min is not None and item.price < req.budget_min:
            continue
        if req.area_sqft is not None and item.area_sqft < req.area_sqft:
            continue

        reasons = ["Matches the requested service and city", "Listed package price is within the budget"]
        considerations = ["Confirm scope, inclusions, final quote, timeline and availability with the company."]
        score = 80
        if req.location:
            if normalize_locality(item.location) == normalize_locality(req.location):
                score += 10
                reasons.append("Matches preferred locality")
            else:
                considerations.append("Package is listed outside the preferred locality.")
        else:
            score += 10
        if req.area_sqft is not None:
            reasons.append("Listed coverage meets the requested area")
        score += 10
        matches.append(MatchResult(property=item, score=score, reasons=reasons, considerations=considerations))
    matches.sort(key=lambda x: (-x.score, x.property.price, str(x.property.id)))
    return MatchingResponse(**common, status="matched" if matches else "no_matches", total_candidates=len(candidates),
        total_matches=len(matches), matches=matches[:limit], message="Potential verified service packages; confirm scope and final quote." if matches else "No verified service package meets the mandatory criteria.")
