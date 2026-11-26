from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from app.config import BASE_DIR

app = FastAPI(title="Kararsızım")

app.mount("/static", StaticFiles(directory=str(BASE_DIR / "static")), name="static")


@app.get("/api/health", tags=["system"])
def health() -> dict[str, str]:
    return {"status": "ok"}
