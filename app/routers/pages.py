"""HTML sayfa rotaları."""

from datetime import datetime
from urllib.parse import quote, urlencode
from uuid import UUID

from fastapi import APIRouter, Depends, Request, status
from fastapi.responses import HTMLResponse, PlainTextResponse, RedirectResponse, Response
from fastapi.templating import Jinja2Templates

from supabase import Client

from app.assets import static_url
from app.avatars import avatar_url
from app.config import BASE_DIR, get_settings
from app.dependencies import get_current_user, get_db, get_guest_id
from app.schemas import CurrentUser, percentage
from app.security import new_guest_id, safe_next, set_guest_cookie
from app.timefmt import time_ago

router = APIRouter(include_in_schema=False)
templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))
templates.env.globals["static_url"] = static_url
templates.env.filters["time_ago"] = time_ago
templates.env.globals["avatar_url"] = avatar_url
# Yüzde etiketi: yarım yukarı yuvarlanır (voting.js'teki Math.round ile aynı).
templates.env.filters["whole_percent"] = lambda value: int(value + 0.5)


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


def load_feed(
    db: Client,
    user: CurrentUser | None,
    guest_id: str | None,
    before: datetime | None = None,
    before_id: UUID | None = None,
) -> dict:
    """Bir akış sayfası ve varsa sonraki sayfanın adresini döner."""
    page_size = get_settings().feed_page_size
    rows = (
        db.rpc(
            "get_feed",
            {
                # Bir fazlası istenir: sonraki sayfa olup olmadığı ek sorgusuz anlaşılır.
                "p_limit": page_size + 1,
                "p_before_created_at": before.isoformat() if before else None,
                "p_before_id": str(before_id) if before_id else None,
                "p_user_id": user.id if user else None,
                "p_guest_id": None if user else guest_id,
            },
        )
        .execute()
        .data
    )
    polls = rows[:page_size]
    for poll in polls:
        for choice in poll["choices"]:
            choice["percentage"] = percentage(choice["votes"], poll["total_votes"])
    next_url = None
    if len(rows) > page_size:
        last = polls[-1]
        next_url = "/feed?" + urlencode({"before": last["created_at"], "before_id": last["id"]})
    return {"polls": polls, "next_url": next_url}


@router.get("/")
def index(
    request: Request,
    user: CurrentUser | None = Depends(get_current_user),
    guest_id: str | None = Depends(get_guest_id),
    db: Client = Depends(get_db),
):
    response = render(request, "index.html", user, **load_feed(db, user, guest_id))
    if user is None and guest_id is None:
        # İlk ziyarette atanır; böylece ilk oylar aynı misafir kimliğiyle kaydedilir.
        set_guest_cookie(response, new_guest_id())
    return response


@router.get("/feed")
def feed_fragment(
    request: Request,
    before: datetime,
    before_id: UUID,
    user: CurrentUser | None = Depends(get_current_user),
    guest_id: str | None = Depends(get_guest_id),
    db: Client = Depends(get_db),
):
    """"Daha fazla göster" için HTML parçası döner."""
    return render(
        request, "_feed_page.html", user, **load_feed(db, user, guest_id, before, before_id)
    )


@router.get("/polls/{poll_id}/comments")
def comments_fragment(
    request: Request,
    poll_id: UUID,
    user: CurrentUser | None = Depends(get_current_user),
    db: Client = Depends(get_db),
):
    """Kart altındaki yorum bölümü için HTML parçası (en yeni 100 yorum)."""
    def query():
        return (
            db.table("comments")
            .select("id, user_id, body, created_at, users(username, avatar)")
            .eq("poll_id", str(poll_id))
        )

    comments = query().order("created_at", desc=True).limit(100).execute().data
    # Kullanıcının yorumu ilk 100'ün dışında kalsa da form tekrar gösterilmesin.
    commented = bool(user and query().eq("user_id", user.id).limit(1).execute().data)
    return render(
        request, "_comments.html", user,
        poll_id=str(poll_id), comments=comments, commented=commented,
    )


def _site_url(request: Request) -> str:
    # Yayında her zaman https; proxy arkasında şema http görünebilir.
    scheme = "https" if get_settings().is_prod else request.url.scheme
    return f"{scheme}://{request.url.netloc}"


@router.get("/robots.txt")
def robots(request: Request):
    return PlainTextResponse(
        "User-agent: *\nDisallow: /api/\n"
        f"Sitemap: {_site_url(request)}/sitemap.xml\n"
    )


@router.get("/sitemap.xml")
def sitemap(request: Request):
    # Anketlerin ayrı sayfası olmadığı için dizine eklenecek tek içerik sayfası ana akış.
    return Response(
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
        f"<url><loc>{_site_url(request)}/</loc></url></urlset>\n",
        media_type="application/xml",
    )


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
