from pathlib import Path

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from app.core.config import settings
from fastapi.templating import Jinja2Templates


BASE_DIR = Path(__file__).resolve().parent

templates = Jinja2Templates(
    directory=str(BASE_DIR / "templates")
)

router = APIRouter(
    prefix="/website",
    tags=["Customer Website"],
    include_in_schema=False
)


@router.get("/", response_class=HTMLResponse)
def website_home(request: Request):
    return templates.TemplateResponse(
        request=request,
        name="index.html",
        context={
            "page_title": "Spaces for life"
        }
    )


@router.get("/login", response_class=HTMLResponse)
def login_page(request: Request):
    return templates.TemplateResponse(
        request=request,
        name="login.html",
        context={
            "page_title": "Sign in"
        }
    )


@router.get("/register", response_class=HTMLResponse)
def register_page(request: Request):
    return templates.TemplateResponse(
        request=request,
        name="register.html",
        context={
            "page_title": "Create account"
        }
    )


@router.get("/dashboard", response_class=HTMLResponse)
def dashboard_page(request: Request):
    response = templates.TemplateResponse(
        request=request,
        name="dashboard.html",
        context={
            "page_title": "My workspace"
        }
    )

    response.headers["Cache-Control"] = "no-store"

    return response

@router.get("/staff", response_class=HTMLResponse)
def staff_page(request: Request):
    if settings.integration_enabled:
        return RedirectResponse("/dashboard/approvals", status_code=303)
    response = templates.TemplateResponse(request=request, name="staff.html", context={"page_title": "Staff review workspace"})
    response.headers["Cache-Control"] = "no-store"
    return response
