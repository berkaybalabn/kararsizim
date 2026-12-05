import logging

import httpx
from fastapi import FastAPI, Request
from fastapi.exception_handlers import http_exception_handler
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from postgrest.exceptions import APIError
from starlette.exceptions import HTTPException

from app.config import BASE_DIR
from app.database import DatabaseNotConfigured
from app.hardening import harden
from app.routers import account, articles, auth, chat, notifications, pages, polls, presence
from app.security import SecurityNotConfigured

logger = logging.getLogger(__name__)

app = FastAPI(title="Kararsizin")
app.middleware("http")(harden)

app.mount("/static", StaticFiles(directory=str(BASE_DIR / "static")), name="static")
app.include_router(pages.router)
app.include_router(auth.router)
app.include_router(polls.router)
app.include_router(articles.router)
app.include_router(account.router)
app.include_router(chat.router)
app.include_router(notifications.router)
app.include_router(presence.router)


@app.exception_handler(DatabaseNotConfigured)
@app.exception_handler(SecurityNotConfigured)
@app.exception_handler(APIError)
@app.exception_handler(httpx.HTTPError)
def service_unavailable(request: Request, error: Exception):
    # Ayrıntı yalnızca sunucu günlüğüne yazılır; istemciye gönderilmez.
    logger.error("Servis hatası: %s", error, exc_info=error)
    message = "Şu anda bağlantı kuramıyoruz. Lütfen biraz sonra tekrar dene."
    if request.url.path.startswith("/api/"):
        return JSONResponse({"detail": message}, status_code=503)
    return pages.render(request, "error.html", status_code=503, message=message)


@app.exception_handler(HTTPException)
async def friendly_http_error(request: Request, error: HTTPException):
    # Sayfa adreslerinde ham JSON yerine Türkçe hata sayfası göster.
    if error.status_code == 404 and not request.url.path.startswith(("/api/", "/static/")):
        return pages.render(request, "error.html", status_code=404, title="Sayfa bulunamadı", message="Aradığın sayfa bulunamadı.")
    return await http_exception_handler(request, error)


@app.get("/api/health", tags=["system"])
def health() -> dict[str, str]:
    return {"status": "ok"}
