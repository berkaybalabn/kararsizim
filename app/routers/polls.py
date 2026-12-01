"""Anket oluşturma uçları."""

from fastapi import APIRouter, Depends, Form, Request, status
from pydantic import ValidationError
from supabase import Client

from app.dependencies import get_current_user, get_db
from app.routers.pages import redirect, render
from app.schemas import CurrentUser, PollCreate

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
