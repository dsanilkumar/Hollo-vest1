import logging

from pathlib import Path

from fastapi import Request

from fastapi.exception_handlers import (
    http_exception_handler
)

from fastapi.responses import JSONResponse

from fastapi.templating import Jinja2Templates

from starlette.exceptions import (
    HTTPException as StarletteHTTPException
)


BASE_DIR = Path(__file__).resolve().parents[1]

templates = Jinja2Templates(
    directory=str(BASE_DIR / "templates")
)

logger = logging.getLogger(__name__)


ERROR_PAGES = {
    403: {
        "title": "Access denied",
        "description": (
            "Your account does not have permission "
            "to access this section."
        ),
        "symbol": "⊘"
    },
    404: {
        "title": "Page not found",
        "description": (
            "The requested page could not be found "
            "or is not currently available."
        ),
        "symbol": "?"
    },
    500: {
        "title": "Something went wrong",
        "description": (
            "The application encountered an unexpected "
            "error. Please try again or contact your "
            "administrator."
        ),
        "symbol": "!"
    }
}


def is_browser_page(request: Request):

    path = request.url.path

    if path.startswith(
        ("/api/", "/static/")
    ):

        return False

    if path in {
        "/health",
        "/ready",
        "/docs",
        "/redoc",
        "/openapi.json"
    }:

        return False

    if (
        path == "/dashboard"
        or path.startswith("/dashboard/")
        or path == "/login"
    ):

        return True

    accept = request.headers.get(
        "accept",
        ""
    )

    return (
        request.method in {"GET", "HEAD"}
        and "text/html" in accept
    )


def render_error_page(
    request: Request,
    status_code: int
):

    information = ERROR_PAGES.get(
        status_code,
        {
            "title": "Request unsuccessful",
            "description": (
                "The requested operation "
                "could not be completed."
            ),
            "symbol": "!"
        }
    )

    return templates.TemplateResponse(
        request=request,
        name="error.html",
        context={
            "status_code": status_code,
            "title": information["title"],
            "description": information["description"],
            "symbol": information["symbol"]
        },
        status_code=status_code,
        headers={
            "Cache-Control": "no-store"
        }
    )


async def browser_http_exception(
    request: Request,
    error: StarletteHTTPException
):

    if (
        is_browser_page(request)
        and error.status_code in ERROR_PAGES
    ):

        response = render_error_page(
            request,
            error.status_code
        )

        for key, value in (
            error.headers or {}
        ).items():

            if key.lower() not in {
                "content-type",
                "content-length",
                "cache-control"
            }:

                response.headers[key] = value

        return response

    response = await http_exception_handler(
        request,
        error
    )

    response.headers["Cache-Control"] = (
        "no-store"
    )

    return response


async def unexpected_error(
    request: Request,
    error: Exception
):

    logger.error(
        "Unhandled application exception: %s",
        type(error).__name__
    )

    if is_browser_page(request):

        return render_error_page(
            request,
            500
        )

    return JSONResponse(
        status_code=500,
        content={
            "detail": "Internal server error"
        },
        headers={
            "Cache-Control": "no-store"
        }
    )


def register_error_handlers(app):

    app.add_exception_handler(
        StarletteHTTPException,
        browser_http_exception
    )

    app.add_exception_handler(
        Exception,
        unexpected_error
    )