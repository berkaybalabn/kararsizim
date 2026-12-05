"""Türkçe göreli zaman biçimlendirme."""

from datetime import datetime, timedelta, timezone

_MONTHS = ("Oca", "Şub", "Mar", "Nis", "May", "Haz", "Tem", "Ağu", "Eyl", "Eki", "Kas", "Ara")
_ISTANBUL = timezone(timedelta(hours=3))  # Türkiye yıl boyu UTC+3


def time_left(value: str, now: datetime | None = None) -> str:
    seconds = (datetime.fromisoformat(value) - (now or datetime.now(timezone.utc))).total_seconds()
    if seconds <= 0:
        return "Süre doldu"
    if seconds < 3600:
        return f"{max(1, int(seconds // 60))} dk kaldı"
    if seconds < 86400:
        return f"{int(seconds // 3600)} sa kaldı"
    return f"{int(seconds // 86400)} gün kaldı"


def time_ago(value: str, now: datetime | None = None) -> str:
    """ISO 8601 zaman damgasını "5 dk önce" gibi bir ifadeye çevirir."""
    moment = datetime.fromisoformat(value)
    seconds = ((now or datetime.now(timezone.utc)) - moment).total_seconds()
    if seconds < 60:
        return "az önce"
    if seconds < 3600:
        return f"{int(seconds // 60)} dk önce"
    if seconds < 86400:
        return f"{int(seconds // 3600)} sa önce"
    if seconds < 30 * 86400:
        return f"{int(seconds // 86400)} gün önce"
    local = moment.astimezone(_ISTANBUL)
    return f"{local.day} {_MONTHS[local.month - 1]} {local.year}"
