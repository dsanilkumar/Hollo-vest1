import logging

from pathlib import Path

from fastapi import FastAPI
from fastapi import HTTPException
from fastapi import Request

from fastapi.exceptions import RequestValidationError

from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from operations_app.core.config import get_settings
from operations_app.core.database import engine

from operations_app.core.navigation import register_navigation

from operations_app.core.error_handlers import (
    register_error_handlers
)

from operations_app.customer.router import router as customer_router

from operations_app.operations.router import router as operations_router

from operations_app.auth.router import router as auth_router

from operations_app.auth.browser import router as browser_router
from operations_app.auth.browser import templates

from operations_app.auth.management_router import (
    router as management_router
)

from operations_app.operations.company_router import (
    router as company_router
)

from operations_app.auth.user_browser_router import (
    router as user_browser_router
)

from operations_app.auth.security_router import (
    router as security_router
)


from operations_app.operations.business_router import router as business_router

BASE_DIR = Path(__file__).resolve().parent

settings = get_settings()

logger = logging.getLogger(__name__)


app = FastAPI(
               telemetry={
    "tracing": False,
    "metrics": False,
    "logs": False,
    "operation_spans": False,
    "auto_configure": False
},

    title=settings.app_name,
    description=(
        "AI Customer and Business Operations Platform"
    ),
    version="0.1.0",
    docs_url=(
        None
        if settings.app_env == "production"
        else "/docs"
    ),
    redoc_url=(
        None
        if settings.app_env == "production"
        else "/redoc"
    ),
    openapi_url=(
        None
        if settings.app_env == "production"
        else "/openapi.json"
    )
)


register_navigation(templates)

register_error_handlers(app)


@app.exception_handler(RequestValidationError)
async def safe_validation_error(
    request: Request,
    error: RequestValidationError
):

    allowed_fields = {
        "body",
        "query",
        "path",
        "header",
        "email",
        "password",
        "current_password",
        "new_password",
        "full_name",
        "role",
        "organization_id",
        "branch_id",
        "department_id",
        "user_id",
        "session_id",
        "limit",
        "offset",
        "name",
        "code",
        "city",
        "address",
        "service_type",
        "is_active",
        "action",
        "outcome",
        "days"
    }

    errors = []

    for item in error.errors():

        location = item.get("loc", ())

        safe_location = [
            value
            for value in location
            if isinstance(value, int)
            or (
                isinstance(value, str)
                and value in allowed_fields
            )
        ]

        errors.append({
            "loc": safe_location,
            "type": item.get(
                "type",
                "validation_error"
            ),
            "msg": "Invalid or missing input"
        })

    return JSONResponse(
        status_code=422,
        content={
            "detail": errors
        },
        headers={
            "Cache-Control": "no-store"
        }
    )


app.mount(
    "/static",
    StaticFiles(
        directory=str(BASE_DIR / "static")
    ),
    name="static"
)


app.include_router(customer_router)

app.include_router(operations_router)

app.include_router(auth_router)

app.include_router(browser_router)

app.include_router(management_router)

app.include_router(company_router)

app.include_router(user_browser_router)

app.include_router(security_router)
app.include_router(business_router)


@app.get("/")
def home():

    return {
        "application": settings.app_name,
        "version": "0.1.0",
        "status": "running"
    }


@app.get("/health")
def health():

    return {
        "status": "healthy"
    }


@app.get("/ready")
def readiness():

    try:

        with engine.connect() as connection:

            connection.execute(
                text("SELECT 1")
            )

        return {
            "status": "ready",
            "database": "connected"
        }

    except SQLAlchemyError:

        logger.error(
            "Database readiness check failed"
        )

        raise HTTPException(
            status_code=503,
            detail="Database is unavailable"
        )