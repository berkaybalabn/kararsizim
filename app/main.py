import logging

import httpx
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from postgrest.exceptions import APIError

from app.config import BASE_DIR
from app.database import DatabaseNotConfigured
from app.routers import auth, pages, polls
from app.security import SecurityNotConfigured

logger = logging.getLogger(__name__)

app = FastAPI(title="Kararsızım")

app.mount("/static", StaticFiles(directory=str(BASE_DIR / "static")), name="static")
app.include_router(pages.router)
app.include_router(auth.router)
app.include_router(polls.router)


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


@app.get("/api/health", tags=["system"])
def health() -> dict[str, str]:
    return {"status": "ok"}
