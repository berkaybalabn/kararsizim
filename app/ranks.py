"""Puan ve rank. Puan kuralları veritabanındaki user_points() fonksiyonundadır."""

from supabase import Client

# (alt sınır, ad, css sınıfı), yüksekten düşüğe
RANKS = ((300, "Asli üye", "asli"), (100, "Kalfa üye", "kalfa"), (0, "Acemi üye", "acemi"))


def rank_for(points: int, granted: bool = False) -> dict:
    """`granted`: admin'in elle verdiği asli üyelik (puandan bağımsız)."""
    index = 0 if granted else next(i for i, (low, _, _) in enumerate(RANKS) if points >= low)
    _, name, key = RANKS[index]
    upper = RANKS[index - 1] if index else None
    return {
        "points": points, "name": name, "key": key,
        "next_name": upper[1] if upper else None,
        "remaining": upper[0] - points if upper else 0,
    }


def ranks_for_users(db: Client, user_ids: list[str]) -> dict[str, dict]:
    ids = sorted(set(user_ids))
    if not ids:
        return {}
    points = db.rpc("user_points", {"p_ids": ids}).execute().data or {}
    granted = {
        row["id"]
        for row in db.table("users").select("id").eq("is_columnist", True).limit(1000).execute().data
    }
    return {uid: rank_for(points.get(uid, 0), uid in granted) for uid in ids}
