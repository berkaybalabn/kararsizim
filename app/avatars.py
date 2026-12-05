"""Avatar değerinin ("preset:N" / "photo:dosya.jpg") adrese çevrilmesi."""

from app.assets import static_url
from app.config import get_settings

BUCKET = "avatarlar"
PRESET_COUNT = 16


def avatar_url(value: str | None) -> str | None:
    kind, _, name = (value or "").partition(":")
    if kind == "preset" and name.isdigit() and 1 <= int(name) <= PRESET_COUNT:
        return static_url(f"avatars/{name}.svg")
    if kind == "photo" and name:
        return f"{get_settings().supabase_url}/storage/v1/object/public/{BUCKET}/{name}"
    return None
