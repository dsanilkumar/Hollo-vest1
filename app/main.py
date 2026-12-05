from pathlib import Path
import os

from fastapi import FastAPI, HTTPException, Request

from fastapi.staticfiles import StaticFiles

from sqlalchemy.exc import SQLAlchemyError

from app.core.config import settings

from app.core.database import check_database

from app.customer.routes import router as customer_router

from app.customer.auth_routes import router as auth_router

from app.customer.website_routes import router as website_router

from app.customer.enquiry_routes import router as enquiry_router

from app.customer.requirement_routes import router as requirement_router

from app.customer.matching_routes import router as matching_router

from app.customer.recommendation_routes import router as recommendation_router

from app.automation.routes import router as automation_router

from app.communications.routes import router as communications_router

from app.communications.incoming_routes import (
    router as incoming_router,
    webhook_router
)


from app.journey.routes import router as journey_router, staff_router


BASE_DIR = Path(__file__).resolve().parent


app = FastAPI(
          telemetry={
        "tracing": False,
        "metrics": False,
        "logs": False,
        "operation_spans": False,
        "auto_configure": False
    },

    title=settings.app_name,

    version=settings.app_version,

    description="Integrated customer intelligence and business operations",
    docs_url=None if (settings.app_env == "production" or os.getenv("RENDER")) else "/docs",
    redoc_url=None if (settings.app_env == "production" or os.getenv("RENDER")) else "/redoc",
    openapi_url=None if (settings.app_env == "production" or os.getenv("RENDER")) else "/openapi.json"

)


# The old customer web/API routes are only mounted for explicit offline regression tests.
from fastapi.responses import RedirectResponse

LEGACY_TEST_ROUTES = (
    settings.app_env == "testing"
    and os.getenv("HOLLO_LEGACY_TEST_ROUTES") == "1"
    and not os.getenv("RENDER")
    and not settings.hosted_database_url.get_secret_value()
)

if LEGACY_TEST_ROUTES:
    app.mount(

        "/customer-static",

        StaticFiles(

            directory=str(

                BASE_DIR / "customer" / "static"

            )

        ),

        name="customer_static"

    )


    app.include_router(customer_router)

    app.include_router(auth_router)

    app.include_router(website_router)

    app.include_router(enquiry_router)

    app.include_router(requirement_router)

    app.include_router(matching_router)

    app.include_router(recommendation_router)

    app.include_router(automation_router)

    app.include_router(communications_router)

    app.include_router(incoming_router)

    app.include_router(webhook_router)
    app.include_router(journey_router)
    app.include_router(staff_router)
else:
    @app.get("/website", include_in_schema=False)
    @app.get("/website/{legacy_path:path}", include_in_schema=False)
    @app.get("/demo-access", include_in_schema=False)
    def retired_customer_page(legacy_path: str = ""):
        return RedirectResponse("/login", status_code=303, headers={"Cache-Control": "no-store"})


@app.get("/")
def home(request: Request):

    if "text/html" in request.headers.get("accept", ""):
        from fastapi.responses import RedirectResponse
        return RedirectResponse("/login", status_code=303)

    return {

        "application": settings.app_name,

        "version": settings.app_version,

        "status": "running"

    }


@app.get("/health")
def health():

    return {

        "status": "healthy"

    }


@app.get("/health/database")
def database_health():

    try:

        if check_database():

            return {

                "status": "healthy",

                "database": "connected"

            }

    except SQLAlchemyError:

        pass

    raise HTTPException(

        status_code=503,

        detail="Database unavailable"

    )

# Operations routes use a separate staff authentication namespace and schema.
from operations_app import main as operations_main
from operations_app.core.error_handlers import register_error_handlers
from fastapi.responses import HTMLResponse
from fastapi.exceptions import RequestValidationError
from app.integration.routes import router as integration_router
from app.integration.staff_workspace import router as staff_workspace_router

app.mount("/static", StaticFiles(directory=str(BASE_DIR.parent / "operations_app" / "static")), name="operations_static")
for staff_module in (operations_main.customer_router, operations_main.operations_router, operations_main.auth_router,
                     operations_main.browser_router, operations_main.management_router,
                     operations_main.company_router, operations_main.user_browser_router,
                     operations_main.security_router, staff_workspace_router, integration_router, operations_main.business_router):
    app.include_router(staff_module)
register_error_handlers(app)
app.add_exception_handler(RequestValidationError, operations_main.safe_validation_error)
@app.get("/ready", tags=["Health"])
def integrated_readiness():
    from sqlalchemy import text
    from app.core.database import engine
    try:
        with engine.connect() as db:
            ready = db.execute(text("SELECT to_regclass('public.enquiries') IS NOT NULL AND to_regclass('operations.inventory') IS NOT NULL")).scalar()
            if ready:
                return {"status":"ready", "database":"connected", "customer_schema":"public", "operations_schema":"operations"}
    except SQLAlchemyError:
        pass
    raise HTTPException(503, "Database setup or schema migration incomplete")

@app.get("/portal", include_in_schema=False)
def portal():
    return RedirectResponse("/login", status_code=303, headers={"Cache-Control": "no-store"})

# No separate demo password or customer login. Preserve existing staff sessions.
# Legacy destructive reset is accessible only in explicit offline regression mode.
if LEGACY_TEST_ROUTES:
    from app.integration.reset import router as workspace_reset_router
    app.include_router(workspace_reset_router)

@app.middleware("http")
async def response_security(request: Request, call_next):
    response = await call_next(request)
    # No shared-cache storage for authenticated HTML and API responses.
    if not request.url.path.startswith(("/static/", "/customer-static/")):
        response.headers["Cache-Control"] = "no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "same-origin"
    return response
