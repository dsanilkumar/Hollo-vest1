from decimal import Decimal
from uuid import UUID, uuid5, NAMESPACE_URL

from app.core.config import settings

from app.customer.inventory.provider import (
    InventoryUnavailableError
)

from app.customer.schemas.matching import (
    InventoryItem
)

DEMO_PROPERTIES = [

    {
        "title": "Demo Indiranagar Residential Plot A",
        "transaction_type": "purchase",
        "property_type": "residential plot",
        "city": "Bengaluru",
        "location": "Indiranagar",
        "price": "11000000",
        "price_basis": "total",
        "area_sqft": "1500"
    },

    {
        "title": "Demo Indiranagar Residential Plot B",
        "transaction_type": "purchase",
        "property_type": "residential plot",
        "city": "Bengaluru",
        "location": "Indiranagar",
        "price": "11500000",
        "price_basis": "total",
        "area_sqft": "1600"
    },

    {
        "title": "Demo Whitefield Residential Plot",
        "transaction_type": "purchase",
        "property_type": "residential plot",
        "city": "Bengaluru",
        "location": "Whitefield",
        "price": "9500000",
        "price_basis": "total",
        "area_sqft": "1500"
    },

    {
        "title": "Demo Premium Indiranagar Plot",
        "transaction_type": "purchase",
        "property_type": "residential plot",
        "city": "Bengaluru",
        "location": "Indiranagar",
        "price": "15000000",
        "price_basis": "total",
        "area_sqft": "1800"
    },

    {
        "title": "Demo Hyderabad Residential Plot",
        "transaction_type": "purchase",
        "property_type": "residential plot",
        "city": "Hyderabad",
        "location": "Gachibowli",
        "price": "8000000",
        "price_basis": "total",
        "area_sqft": "1500"
    },

    {
        "title": "Demo Whitefield Apartment",
        "transaction_type": "purchase",
        "property_type": "apartment",
        "city": "Bengaluru",
        "location": "Whitefield",
        "price": "9500000",
        "price_basis": "total",
        "area_sqft": "1650",
        "bedrooms": 3
    },

    {
        "title": "Demo Gachibowli Villa",
        "transaction_type": "purchase",
        "property_type": "villa",
        "city": "Hyderabad",
        "location": "Gachibowli",
        "price": "18000000",
        "price_basis": "total",
        "area_sqft": "2800",
        "bedrooms": 4
    },

    {
        "title": "Demo Kurnool Residential Plot",
        "transaction_type": "purchase",
        "property_type": "residential plot",
        "city": "Kurnool",
        "location": "City outskirts",
        "price": "3500000",
        "price_basis": "total",
        "area_sqft": "2400"
    },

    {
        "title": "Demo Hyderabad Rental Apartment",
        "transaction_type": "rent",
        "property_type": "apartment",
        "city": "Hyderabad",
        "location": "Kondapur",
        "price": "25000",
        "price_basis": "monthly",
        "area_sqft": "1200",
        "bedrooms": 2
    },

    {
        "title": "Demo Unavailable Residential Plot",
        "transaction_type": "purchase",
        "property_type": "residential plot",
        "city": "Bengaluru",
        "location": "Indiranagar",
        "price": "7000000",
        "price_basis": "total",
        "area_sqft": "1500",
        "is_available": False
    },

    {
        "title": "Demo Unverified Residential Plot",
        "transaction_type": "purchase",
        "property_type": "residential plot",
        "city": "Bengaluru",
        "location": "Indiranagar",
        "price": "6000000",
        "price_basis": "total",
        "area_sqft": "1500",
        "is_verified": False
    }

]

class DemoInventoryProvider:

    source = "demo"

    def list_properties(
        self,
        organization_id: UUID
    ) -> list[InventoryItem]:

        if settings.app_env not in {
            "development",
            "testing"
        }:

            raise InventoryUnavailableError(
                "Company inventory has not been connected"
            )

        if organization_id != settings.organization_id:

            return []

        items = []

        for number, record in enumerate(
            DEMO_PROPERTIES,
            start=1
        ):

            data = {

                "id": uuid5(
                    NAMESPACE_URL,
                    f"ivory-demo-property-{organization_id}-{number}"
                ),

                "organization_id": organization_id,

                "is_available": True,

                "is_verified": True,

                "description": (
                    "Synthetic development record. "
                    "Not an actual property listing."
                ),

                **record
            }

            items.append(
                InventoryItem.model_validate(data)
            )

        return items