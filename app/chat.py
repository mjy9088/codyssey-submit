from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException

from .auth import current_user
from .models import Conversation, Question, Turn
from .provider import reply

router = APIRouter(prefix="/api/chats", tags=["chats"])
# Temporary per-user storage until B provides a repository.
history: dict[str, dict[UUID, Conversation]] = {}


async def owned(chat_id: UUID, user: str = Depends(current_user)) -> Conversation:
    chat = history.get(user, {}).get(chat_id)
    if chat is None:
        raise HTTPException(404, "대화를 찾을 수 없습니다.")
    return chat


@router.post("", status_code=201)
async def create(user: str = Depends(current_user)) -> Conversation:
    chat = Conversation()
    history.setdefault(user, {})[chat.id] = chat
    return chat


@router.get("/{chat_id}")
async def detail(chat: Conversation = Depends(owned)) -> Conversation:
    return chat


@router.post("/{chat_id}/turns", status_code=201)
async def ask(data: Question, chat: Conversation = Depends(owned)) -> Turn:
    answer = await reply(tuple(chat.turns), data.text)
    turn = Turn(question=data.text, answer=answer)
    chat.turns.append(turn)
    return turn
