"""HTML sayfa rotaları."""

from urllib.parse import quote

from fastapi import APIRouter, Depends, Request, status
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates

from app.config import BASE_DIR
from app.dependencies import get_current_user
from app.schemas import CurrentUser
from app.security import safe_next

router = APIRouter(include_in_schema=False)
templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))


def render(
    request: Request,
    name: str,
    current_user: CurrentUser | None = None,
    status_code: int = status.HTTP_200_OK,
    **context,
) -> HTMLResponse:
    return templates.TemplateResponse(
        request, name, {"current_user": current_user, **context}, status_code=status_code
    )


def redirect(url: str) -> RedirectResponse:
    return RedirectResponse(url, status_code=status.HTTP_303_SEE_OTHER)


@router.get("/")
def index(request: Request, user: CurrentUser | None = Depends(get_current_user)):
    return render(request, "index.html", user)


@router.get("/register")
def register_page(request: Request, user: CurrentUser | None = Depends(get_current_user)):
    if user:
        return redirect("/")
    return render(request, "register.html")


@router.get("/login")
def login_page(
    request: Request,
    next: str = "/",
    user: CurrentUser | None = Depends(get_current_user),
):
    if user:
        return redirect(safe_next(next))
    return render(request, "login.html", next_url=safe_next(next))


@router.get("/create")
def create_page(request: Request, user: CurrentUser | None = Depends(get_current_user)):
    if user is None:
        return redirect(f"/login?next={quote('/create')}")
    return render(request, "create_poll.html", user)
