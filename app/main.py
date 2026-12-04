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

# Secure hosted demo access with persistent browser sessions.

import os
import time
import hmac
import hashlib
import secrets

from fastapi.responses import (
    HTMLResponse,
    RedirectResponse,
    JSONResponse,
    PlainTextResponse
)

DEMO_COOKIE = "hollovest_demo_session"
DEMO_SESSION_SECONDS = 86400


def create_demo_session(password):
    expires = int(time.time()) + DEMO_SESSION_SECONDS

    payload = f"{expires}.{secrets.token_hex(16)}"

    signature = hmac.new(
        password.encode("utf-8"),
        f"hollovest-demo-v1:{payload}".encode("utf-8"),
        hashlib.sha256
    ).hexdigest()

    return f"{payload}.{signature}"


def validate_demo_session(token, password):
    if not token or len(token) > 256:
        return False

    try:
        expires, nonce, signature = token.split(".")

        if int(expires) <= int(time.time()):
            return False

        payload = f"{expires}.{nonce}"

        expected = hmac.new(
            password.encode("utf-8"),
            f"hollovest-demo-v1:{payload}".encode("utf-8"),
            hashlib.sha256
        ).hexdigest()

        return hmac.compare_digest(
            signature.encode("utf-8"),
            expected.encode("utf-8")
        )

    except (ValueError, TypeError):
        return False


def demo_login_page(error=False):

    error_message = (
        '<p class="error">Incorrect username or password.</p>'
        if error else ""
    )

    return HTMLResponse(
        f"""
        <!DOCTYPE html>
        <html lang="en">
        <head>
            <meta charset="UTF-8">
            <meta name="viewport"
                  content="width=device-width, initial-scale=1">

            <title>Hollovest | Demo Access</title>

            <style>
                * {{
                    box-sizing: border-box;
                }}

                body {{
                    margin: 0;
                    min-height: 100vh;
                    display: grid;
                    place-items: center;
                    background: #f5f3ec;
                    font-family: Arial, sans-serif;
                    color: #17352e;
                    padding: 20px;
                }}

                .login-card {{
                    width: 100%;
                    max-width: 430px;
                    padding: 38px;
                    background: white;
                    border-radius: 20px;
                    box-shadow: 0 20px 60px
                        rgba(0, 0, 0, 0.08);
                }}

                .brand {{
                    font-size: 30px;
                    font-weight: 800;
                    margin-bottom: 8px;
                }}

                .subtitle {{
                    color: #708078;
                    font-size: 12px;
                    letter-spacing: 2px;
                    margin-bottom: 35px;
                }}

                h1 {{
                    font-size: 26px;
                }}

                p {{
                    color: #66776d;
                    line-height: 1.6;
                }}

                label {{
                    display: block;
                    font-size: 14px;
                    font-weight: 600;
                    margin: 18px 0 8px;
                }}

                input {{
                    width: 100%;
                    padding: 14px;
                    border: 1px solid #d6dfd9;
                    border-radius: 9px;
                    font-size: 15px;
                }}

                button {{
                    width: 100%;
                    padding: 15px;
                    margin-top: 24px;
                    border: 0;
                    border-radius: 9px;
                    background: #17352e;
                    color: white;
                    font-size: 15px;
                    font-weight: 600;
                    cursor: pointer;
                }}

                .error {{
                    background: #fff0f0;
                    color: #b42318;
                    padding: 12px;
                    border-radius: 8px;
                }}

                footer {{
                    text-align: center;
                    color: #75847c;
                    font-size: 12px;
                    margin-top: 30px;
                }}
            </style>
        </head>

        <body>
            <main class="login-card">

                <div class="brand">Hollovest</div>

                <div class="subtitle">
                    INTELLIGENT BUSINESS OPERATIONS
                </div>

                <h1>Welcome to Hollovest.</h1>

                <p>
                    Enter your demonstration credentials to
                    access the connected business workspace.
                </p>

                {error_message}

                <form method="post" action="/demo-access">

                    <label for="username">Username</label>

                    <input
                        id="username"
                        name="username"
                        type="text"
                        autocomplete="username"
                        required
                    >

                    <label for="password">Password</label>

                    <input
                        id="password"
                        name="password"
                        type="password"
                        autocomplete="current-password"
                        required
                    >

                    <button type="submit">
                        Enter workspace
                    </button>

                </form>

                <footer>
                    Powered by HolloConnect AI
                </footer>

            </main>
        </body>
        </html>
        """,
        status_code=401 if error else 200,
        headers={
            "Cache-Control": "no-store",
            "X-Frame-Options": "DENY",
            "Referrer-Policy": "same-origin"
        }
    )


@app.middleware("http")
async def hosted_demo_gate(request: Request, call_next):

    password = os.getenv("HOLLO_DEMO_PASSWORD", "")

    if os.getenv("RENDER") and len(password) < 20:
        return PlainTextResponse(
            "Demo access is not configured",
            status_code=503
        )

    if not password:
        return await call_next(request)

    path = request.url.path

    if path in {"/health", "/ready"}:
        return await call_next(request)

    if path == "/demo-access":

        if request.method == "GET":
            return demo_login_page()

        if request.method != "POST":
            return PlainTextResponse(
                "Method not allowed",
                status_code=405
            )

        allowed_origins = {
            value.strip().rstrip("/").lower()
            for value in (
                os.getenv("HOLLO_PUBLIC_ORIGIN", ""),
                os.getenv("RENDER_EXTERNAL_URL", "")
            )
            if value.strip()
        }

        if not allowed_origins and not os.getenv("RENDER"):
            allowed_origins.add(
                str(request.base_url).rstrip("/").lower()
            )

        request_origin = (
            request.headers.get("origin") or ""
        ).strip().rstrip("/").lower()

        if request_origin not in allowed_origins:
            return PlainTextResponse(
                "Invalid request origin",
                status_code=403
            )

        form = await request.form()

        username = str(form.get("username", ""))
        supplied = str(form.get("password", ""))

        valid = (
            secrets.compare_digest(
                username.encode("utf-8"),
                b"demo"
            )
            and secrets.compare_digest(
                supplied.encode("utf-8"),
                password.encode("utf-8")
            )
        )

        if not valid:
            return demo_login_page(error=True)

        response = RedirectResponse(
            url="/portal",
            status_code=303
        )

        response.set_cookie(
            key=DEMO_COOKIE,
            value=create_demo_session(password),
            max_age=DEMO_SESSION_SECONDS,
            httponly=True,
            secure=True,
            samesite="lax",
            path="/"
        )

        response.headers["Cache-Control"] = "no-store"

        return response

    token = request.cookies.get(DEMO_COOKIE, "")

    if not validate_demo_session(token, password):

        if (
            request.method == "GET"
            and "text/html" in request.headers.get("accept", "")
        ):
            return RedirectResponse(
                url="/demo-access",
                status_code=303,
                headers={"Cache-Control": "no-store"}
            )

        return JSONResponse(
            {"detail": "Demo session required"},
            status_code=401,
            headers={"Cache-Control": "no-store"}
        )

    response = await call_next(request)

    response.headers["Cache-Control"] = "no-store"

    return response

# Generate browser-facing URLs using the trusted public domain.

@app.middleware("http")
async def public_host_middleware(request: Request, call_next):

    public_origin = os.getenv(
        "HOLLO_PUBLIC_ORIGIN", ""
    ).strip().rstrip("/")

    forwarded_host = request.headers.get(
        "x-forwarded-host", ""
    ).strip().lower()

    if public_origin:
        from urllib.parse import urlsplit

        public_url = urlsplit(public_origin)

        if (
            public_url.scheme == "https"
            and forwarded_host == public_url.netloc.lower()
        ):
            request.scope["headers"] = [
                (key, value)
                for key, value in request.scope["headers"]
                if key.lower() != b"host"
            ] + [
                (b"host", public_url.netloc.encode("ascii"))
            ]

            request.scope["scheme"] = "https"
            request.scope["server"] = (
                public_url.hostname,
                443
            )

    return await call_next(request)