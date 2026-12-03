"""Güvenlik başlıkları ve kaynak (Origin) kontrolü."""

from urllib.parse import urlsplit

from fastapi import Request
from fastapi.responses import JSONResponse

_SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}
_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",  # tıklama tuzağına (clickjacking) karşı
    "Referrer-Policy": "strict-origin-when-cross-origin",
}


async def harden(request: Request, call_next):
    # Başka bir siteden gelen form/istekleri reddet (CSRF; SameSite=Lax'e ek katman).
    # Origin başlığı olmayan istekler (tarayıcı dışı istemciler) etkilenmez.
    origin = request.headers.get("origin")
    if (
        request.method not in _SAFE_METHODS
        and origin is not None
        and urlsplit(origin).netloc != request.headers.get("host")
    ):
        response = JSONResponse({"detail": "İstek reddedildi."}, status_code=403)
    else:
        response = await call_next(request)
    response.headers.update(_HEADERS)
    return response
