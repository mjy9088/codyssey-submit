from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from starlette.concurrency import run_in_threadpool

from .auth import current_user
from .db import connect
from .models import Conversation, Question, Turn
from .provider import reply

router = APIRouter(prefix="/api/chats", tags=["chats"])


def owned(chat_id: UUID, user: str = Depends(current_user)) -> Conversation:
    with connect() as db:
        rows = db.execute("""
            SELECT t.question, t.answer FROM chats c
            LEFT JOIN turns t ON t.chat_id = c.id
            WHERE c.id = %s AND c.owner = %s ORDER BY t.id
        """, (chat_id, user)).fetchall()
    if not rows:
        raise HTTPException(404, "대화를 찾을 수 없습니다.")
    turns = [Turn(question=q, answer=a) for q, a in rows if q is not None]
    return Conversation(id=chat_id, turns=turns)


@router.post("", status_code=201)
def create(user: str = Depends(current_user)) -> Conversation:
    chat = Conversation()
    with connect() as db:
        db.execute("INSERT INTO chats (id, owner) VALUES (%s, %s)", (chat.id, user))
    return chat


@router.get("/{chat_id}")
async def detail(chat: Conversation = Depends(owned)) -> Conversation:
    return chat


def save_turn(chat_id: UUID, user: str, turn: Turn):
    with connect() as db:
        result = db.execute("""
            INSERT INTO turns (chat_id, question, answer)
            SELECT id, %s, %s FROM chats WHERE id = %s AND owner = %s
        """, (turn.question, turn.answer, chat_id, user))
        if not result.rowcount:
            raise HTTPException(404, "대화를 찾을 수 없습니다.")


@router.post("/{chat_id}/turns", status_code=201)
async def ask(data: Question, chat: Conversation = Depends(owned),
              user: str = Depends(current_user)) -> Turn:
    answer = await reply(tuple(chat.turns), data.text)
    turn = Turn(question=data.text, answer=answer)
    await run_in_threadpool(save_turn, chat.id, user, turn)
    return turn


@router.get("")
def summaries(q: str = Query("", max_length=100, pattern=r"^[^\x00]*$"),
              user: str = Depends(current_user)):
    keyword = q.strip().casefold()
    titles = {}
    matches = set()
    with connect() as db:
        rows = db.execute("""
            SELECT c.id, t.question, t.answer FROM chats c
            LEFT JOIN turns t ON t.chat_id = c.id
            WHERE c.owner = %s ORDER BY c.created_at DESC, c.id, t.id
        """, (user,))
        for chat_id, question, answer in rows:
            titles.setdefault(chat_id, question[:48] if question else "새 대화")
            if question and (keyword in question.casefold() or keyword in answer.casefold()):
                matches.add(chat_id)
    return [{"id": key, "title": title} for key, title in titles.items()
            if not keyword or key in matches]
