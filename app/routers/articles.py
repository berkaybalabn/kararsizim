"""Köşe yazıları: herkes okur, yalnızca asli üyeler yazar."""

import logging
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile, status
from pydantic import ValidationError
from supabase import Client

from app import notify
from app.config import get_settings
from app.dependencies import get_current_user, get_db
from app.images import MAX_UPLOAD_BYTES, ImageError, to_jpeg
from app.routers.pages import redirect, render
from app.schemas import ArticleCreate, CurrentUser

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/yazilar", include_in_schema=False)

BUCKET = "yazi-gorselleri"
_COLUMNS = "id, author_id, title, body, image_path, created_at, users(username, avatar)"


def _is_columnist(db: Client, user: CurrentUser | None) -> bool:
    """Yetki her istekte veritabanından okunur; kaldırılınca hemen geçerli olur."""
    if user is None:
        return False
    rows = db.table("users").select("is_columnist").eq("id", user.id).limit(1).execute().data
    return bool(rows and rows[0].get("is_columnist"))


def _require_columnist(db: Client, user: CurrentUser | None) -> None:
    if not _is_columnist(db, user):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Yalnızca asli üyeler yazı yazabilir.")


def _with_image_url(article: dict) -> dict:
    path = article.get("image_path")
    base = get_settings().supabase_url
    article["image_url"] = f"{base}/storage/v1/object/public/{BUCKET}/{path}" if path else None
    return article


def _find(db: Client, article_id: UUID) -> dict:
    rows = db.table("articles").select(_COLUMNS).eq("id", str(article_id)).limit(1).execute().data
    if not rows:
        raise HTTPException(status.HTTP_404_NOT_FOUND)
    return _with_image_url(rows[0])


@router.get("")
def article_list(
    request: Request,
    user: CurrentUser | None = Depends(get_current_user),
    db: Client = Depends(get_db),
):
    rows = db.table("articles").select(_COLUMNS).order("created_at", desc=True).limit(50).execute().data
    return render(
        request, "articles.html", user,
        articles=[_with_image_url(row) for row in rows], can_write=_is_columnist(db, user),
    )


@router.get("/yeni")
def new_article_page(
    request: Request,
    user: CurrentUser | None = Depends(get_current_user),
    db: Client = Depends(get_db),
):
    if user is None:
        return redirect("/login?next=/yazilar/yeni")
    if not _is_columnist(db, user):
        return render(
            request, "error.html", user, status_code=status.HTTP_403_FORBIDDEN,
            title="Yetki gerekli", message="Köşe yazısını yalnızca asli üyeler yazabilir.",
        )
    return render(request, "new_article.html", user)


@router.post("")
def create_article(
    request: Request,
    title: str = Form(""),
    body: str = Form(""),
    image: UploadFile | None = File(None),
    user: CurrentUser | None = Depends(get_current_user),
    db: Client = Depends(get_db),
):
    if user is None:
        return redirect("/login?next=/yazilar/yeni")
    _require_columnist(db, user)

    def failed(errors: list[str]):
        return render(
            request, "new_article.html", user, status_code=status.HTTP_400_BAD_REQUEST,
            errors=errors, title=title, body=body,
        )

    try:
        data = ArticleCreate(title=title, body=body)
        raw = image.file.read(MAX_UPLOAD_BYTES + 1) if image else b""
        picture = to_jpeg(raw) if raw else None
    except ValidationError as error:
        return failed([item["msg"] for item in error.errors()])
    except ImageError as error:
        return failed([str(error)])

    path = None
    if picture:
        path = f"{uuid4().hex}.jpg"
        db.storage.from_(BUCKET).upload(path, picture, {"content-type": "image/jpeg"})
    row = {"author_id": user.id, "title": data.title, "body": data.body, "image_path": path}
    try:
        created = db.table("articles").insert(row).execute().data[0]
    except Exception:
        if path:  # Kayıt oluşmadıysa yüklenen görsel sahipsiz kalmasın.
            db.storage.from_(BUCKET).remove([path])
        raise
    notify.article_published(db, created["id"], data.title, user.id, user.username)
    return redirect(f"/yazilar/{created['id']}")


@router.get("/{article_id}")
def article_page(
    request: Request,
    article_id: UUID,
    user: CurrentUser | None = Depends(get_current_user),
    db: Client = Depends(get_db),
):
    return render(request, "article.html", user, article=_find(db, article_id))


@router.post("/{article_id}/sil")
def delete_article(
    article_id: UUID,
    user: CurrentUser | None = Depends(get_current_user),
    db: Client = Depends(get_db),
):
    if user is None:
        return redirect("/login")
    article = _find(db, article_id)
    if article["author_id"] != user.id and not user.is_admin:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Yalnızca kendi yazını silebilirsin.")
    db.table("articles").delete().eq("id", str(article_id)).execute()
    if article["image_path"]:
        try:
            db.storage.from_(BUCKET).remove([article["image_path"]])
        except Exception:
            logger.exception("Yazı görseli silinemedi")
    return redirect("/yazilar")
