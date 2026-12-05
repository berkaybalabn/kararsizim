"""Anket oluşturma, silme ve oylama uçları."""

from uuid import UUID

from fastapi import APIRouter, Depends, Form, HTTPException, Request, Response, status
from postgrest.exceptions import APIError
from pydantic import ValidationError
from supabase import Client

from app import notify, ratelimit
from app.dependencies import get_current_user, get_db, get_or_create_guest_id, require_user
from app.routers.pages import redirect, render
from app.schemas import CommentCreate, CurrentUser, PollCreate, VoteRequest, VoteResponse

router = APIRouter(tags=["polls"])


@router.post("/polls/create")
def create_poll(
    request: Request,
    question: str = Form(""),
    choices: list[str] = Form([]),
    user: CurrentUser | None = Depends(get_current_user),
    db: Client = Depends(get_db),
):
    if user is None:
        return redirect("/login?next=/create")

    if not ratelimit.allowed(db, "poll", user.id):
        return render(
            request, "create_poll.html", user, status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            errors=[ratelimit.TOO_MANY], question=question, choices=choices,
        )

    try:
        data = PollCreate(question=question, choices=choices)
    except ValidationError as error:
        return render(
            request,
            "create_poll.html",
            user,
            status_code=status.HTTP_400_BAD_REQUEST,
            errors=[item["msg"] for item in error.errors()],
            question=question,
            choices=choices,
        )

    db.rpc(
        "create_poll",
        {"p_author_id": user.id, "p_question": data.question, "p_choices": data.choices},
    ).execute()
    return redirect("/")


# cast_vote() fonksiyonunun / veritabanı kısıtlarının hata kodları
_VOTE_ERRORS = {
    "P0002": (status.HTTP_404_NOT_FOUND, "Anket bulunamadı."),
    "22023": (status.HTTP_400_BAD_REQUEST, "Seçenek bu ankete ait değil."),
    "23505": (status.HTTP_409_CONFLICT, "Bu ankete zaten oy verdiniz."),
    # Oturum geçerli görünse de hesap artık yoksa (user_id yabancı anahtarı)
    "23503": (status.HTTP_401_UNAUTHORIZED, "Oturumun geçersiz. Lütfen yeniden giriş yap."),
}


@router.post("/api/polls/{poll_id}/vote", response_model=VoteResponse)
def vote(
    poll_id: UUID,
    payload: VoteRequest,
    request: Request,
    response: Response,
    user: CurrentUser | None = Depends(get_current_user),
    db: Client = Depends(get_db),
):
    # Tarayıcı kimliği üye oylarında da saklanır (çıkış sonrası tekrar oyu engeller).
    guest_id = get_or_create_guest_id(request, response)
    try:
        results = (
            db.rpc(
                "cast_vote",
                {
                    "p_poll_id": str(poll_id),
                    "p_choice_id": str(payload.choice_id),
                    "p_user_id": user.id if user else None,
                    "p_guest_id": guest_id,
                },
            )
            .execute()
            .data
        )
    except APIError as error:
        if error.code not in _VOTE_ERRORS:
            raise
        status_code, detail = _VOTE_ERRORS[error.code]
        raise HTTPException(status_code=status_code, detail=detail) from None
    notify.votes_reached(db, str(poll_id), results["total_votes"])
    return VoteResponse.from_results(results, str(payload.choice_id))


@router.post("/api/polls/{poll_id}/comments", status_code=status.HTTP_201_CREATED)
def add_comment(
    poll_id: UUID,
    payload: dict,
    user: CurrentUser = Depends(require_user),
    db: Client = Depends(get_db),
):
    """Yalnızca üyeler; anket başına tek yorum (UNIQUE kısıtı)."""
    ratelimit.enforce(db, "comment", user.id)
    try:
        data = CommentCreate.model_validate(payload)
    except ValidationError as error:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, error.errors()[0]["msg"]) from None
    if not db.table("polls").select("author_id").eq("id", str(poll_id)).limit(1).execute().data:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Anket bulunamadı.")
    try:
        db.table("comments").insert(
            {"poll_id": str(poll_id), "user_id": user.id, "body": data.body}
        ).execute()
    except APIError as error:
        if error.code == "23505":
            raise HTTPException(status.HTTP_409_CONFLICT, "Bu ankete zaten yorum yaptın.") from None
        if error.code == "23503":  # anket az önce silinmiş ya da hesap artık yok
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Yorum kaydedilemedi.") from None
        raise
    notify.poll_commented(db, str(poll_id), user.id, user.username)
    return {"status": "success"}


@router.delete("/api/polls/{poll_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_poll(
    poll_id: UUID,
    user: CurrentUser = Depends(require_user),
    db: Client = Depends(get_db),
):
    """Anketin sahibi veya admin silebilir; seçenekler ve oylar cascade ile silinir."""
    rows = db.table("polls").select("author_id").eq("id", str(poll_id)).limit(1).execute().data
    if not rows:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Anket bulunamadı.")
    if rows[0]["author_id"] != user.id and not user.is_admin:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Yalnızca kendi anketini silebilirsin.")
    db.table("polls").delete().eq("id", str(poll_id)).execute()


@router.delete("/api/comments/{comment_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_comment(
    comment_id: UUID,
    user: CurrentUser = Depends(require_user),
    db: Client = Depends(get_db),
):
    """Yorumun sahibi veya admin silebilir."""
    rows = db.table("comments").select("user_id").eq("id", str(comment_id)).limit(1).execute().data
    if not rows:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Yorum bulunamadı.")
    if rows[0]["user_id"] != user.id and not user.is_admin:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Yalnızca kendi yorumunu silebilirsin.")
    db.table("comments").delete().eq("id", str(comment_id)).execute()
