from fastapi import APIRouter

router = APIRouter(
    prefix="/api/v1/customer",
    tags=["Customer"]
)

@router.get("/status")
def customer_status():
    return {
        "module": "AI Customer and Sales Automation",
        "developer": "A",
        "status": "running"
    }

@router.get("/services")
def customer_services():
    return {
        "services": [
            "Real Estate",
            "Interior Designing",
            "Construction",
            "Renovation",
            "Architecture",
            "Consultation"
        ]
    }

@router.get('/locations')
def listed_locations():
    """Only show locations from current public-facing matching inventory."""
    from app.core.config import settings
    from app.customer.inventory.provider import InventoryUnavailableError
    from app.customer.ai.matching_engine import normalize_city, normalize_locality
    if settings.inventory_mode == 'demo':
        from app.customer.inventory.demo_inventory import DemoInventoryProvider
        provider = DemoInventoryProvider()
    else:
        from app.integration.inventory import CompanyInventoryProvider
        provider = CompanyInventoryProvider()
    cities = {}
    try:
        for item in provider.list_properties(settings.organization_id):
            if item.organization_id != settings.organization_id or not item.is_verified or not item.is_available:
                continue
            city = normalize_city(item.city)
            locality = normalize_locality(item.location)
            if city and locality:
                cities.setdefault(city, set()).add(locality)
    except InventoryUnavailableError:
        return {'locations': [], 'available': False}
    return {'locations': [{'city': city.title(), 'localities': [x.title() for x in sorted(values)]} for city, values in sorted(cities.items())], 'available': True}
