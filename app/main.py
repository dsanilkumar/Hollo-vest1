from pathlib import Path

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

    title=settings.app_name,

    version=settings.app_version,

    description="Integrated customer intelligence and business operations",
    docs_url=None if settings.app_env == "production" else "/docs",
    redoc_url=None if settings.app_env == "production" else "/redoc",
    openapi_url=None if settings.app_env == "production" else "/openapi.json"

)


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


@app.get("/")
def home(request: Request):

    if "text/html" in request.headers.get("accept", ""):
        from fastapi.responses import RedirectResponse
        return RedirectResponse("/portal", status_code=303)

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

app.mount("/static", StaticFiles(directory=str(BASE_DIR.parent / "operations_app" / "static")), name="operations_static")
for staff_module in (operations_main.customer_router, operations_main.operations_router, operations_main.auth_router,
                     operations_main.browser_router, operations_main.management_router,
                     operations_main.company_router, operations_main.user_browser_router,
                     operations_main.security_router, integration_router, operations_main.business_router):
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

@app.get("/portal", response_class=HTMLResponse, include_in_schema=False)
def portal():
    return """<!doctype html><html lang='en'><head><meta charset='utf-8'><meta name='viewport' content='width=device-width, initial-scale=1'><title>Hollovest</title><style>body{margin:0;background:#f5f3ec;color:#203b31;font:16px system-ui;min-height:100vh;display:grid;place-items:center}main{max-width:850px;padding:40px}h1{font-size:clamp(2.5rem,6vw,4.5rem);letter-spacing:-.06em;margin:.4em 0}p{line-height:1.7}section{display:flex;gap:20px;flex-wrap:wrap}a{background:#234638;color:white;padding:20px 25px;text-decoration:none;border-radius:8px;flex:1;min-width:220px}a small{display:block;margin-top:8px;color:#d5e2d8}footer{margin-top:40px;color:#66776d}</style></head><body><main><p>HOLLOVEST / CONNECTED OPERATIONS</p><h1>One connected business.</h1><p>Customer intelligence, verified inventory, employee operations and service delivery in one workspace.</p><section><a href='/website/'>Customer portal<small>Enquiries, recommendations and appointments</small></a><a href='/login'>Staff workspace<small>Company, inventory, attendance and lead approvals</small></a></section><footer>Powered by HolloConnect AI</footer></main></body></html>"""

from app.integration.reset import router as workspace_reset_router
app.include_router(workspace_reset_router)


# Hosted demonstrations require an extra browser access gate. Normal local auth remains intact.
import os
import base64
import secrets
from fastapi.responses import PlainTextResponse

@app.middleware("http")
async def hosted_demo_gate(request: Request, call_next):
    password = os.getenv("HOLLO_DEMO_PASSWORD", "")
    if os.getenv("RENDER") and not password:
        return PlainTextResponse("Demo access is not configured", status_code=503)
    if not password or request.url.path in {"/health", "/ready"}:
        return await call_next(request)
    auth = request.headers.get("authorization", "")
    valid = False
    try:
        scheme, token = auth.split(" ", 1)
        username, supplied = base64.b64decode(token, validate=True).decode().split(":", 1)
        valid = scheme.lower() == "basic" and secrets.compare_digest(username.encode(), b"demo") and secrets.compare_digest(supplied.encode(), password.encode())
    except (ValueError, UnicodeError):
        pass
    if not valid:
        return PlainTextResponse("Private demonstration", status_code=401, headers={"WWW-Authenticate": 'Basic realm="Hollovest demo"', "Cache-Control": "no-store"})
    # Do not pass the outer Basic credential to staff endpoints expecting Bearer.
    request.scope["headers"] = [(k,v) for k,v in request.scope["headers"] if k.lower() != b"authorization"]
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-store"
    return response
