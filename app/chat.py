import json
import logging
from contextlib import aclosing
from uuid import UUID

from datetime import date, datetime, time, timedelta
from typing import Literal
from zoneinfo import ZoneInfo

import psycopg
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from starlette.concurrency import run_in_threadpool

from .auth import current_user
from .db import connect
from .models import NDJSON, ChatRequest, Conversation, Question, SavedTurn, Turn
from .provider import ProviderError, reply, stream_reply

router = APIRouter(prefix="/api/chats", tags=["chats"])
logger = logging.getLogger("uvicorn.error.chat")
PROVIDER_FAILURE = "채팅 서비스에서 답변을 받지 못했습니다."
SAVE_FAILURE = "질문과 답변을 저장하지 못했습니다."
active_sessions: set[tuple[str, UUID]] = set()


def owned(chat_id: UUID, user: str = Depends(current_user)) -> Conversation:
    with connect() as db:
        rows = db.execute("""
            SELECT t.question, t.answer, t.created_at FROM chats c
            LEFT JOIN turns t ON t.chat_id = c.id
            WHERE c.id = %s AND c.owner = %s ORDER BY t.id
        """, (chat_id, user)).fetchall()
    if not rows:
        raise HTTPException(404, "대화를 찾을 수 없습니다.")
    turns = [
        SavedTurn(question=question, answer=answer, created_at=created_at)
        for question, answer, created_at in rows if question is not None
    ]
    return Conversation(id=chat_id, turns=turns)


async def active_chat(chat_id: UUID, user: str = Depends(current_user)):
    session = (user, chat_id)
    if session in active_sessions:
        raise HTTPException(409, "이 대화의 응답이 이미 진행 중입니다.")
    active_sessions.add(session)
    try:
        chat = await run_in_threadpool(owned, chat_id, user)
        logger.info("chat_request_received chat_id=%s", chat_id)
        yield chat
    finally:
        active_sessions.remove(session)


@router.post("", status_code=201)
def create(user: str = Depends(current_user)) -> Conversation:
    chat = Conversation()
    with connect() as db:
        db.execute("INSERT INTO chats (id, owner) VALUES (%s, %s)", (chat.id, user))
    return chat


@router.get("/{chat_id}")
async def detail(chat: Conversation = Depends(owned)) -> Conversation:
    return chat


def save_turn(chat_id: UUID, user: str, turn: Turn) -> SavedTurn:
    try:
        with connect() as db:
            row = db.execute("""
                INSERT INTO turns (chat_id, question, answer)
                SELECT id, %s, %s FROM chats WHERE id = %s AND owner = %s
                RETURNING id, created_at
            """, (turn.question, turn.answer, chat_id, user)).fetchone()
        if row is None:
            logger.warning("turn_save_failure chat_id=%s reason=chat_not_found", chat_id)
            raise HTTPException(404, "대화를 찾을 수 없습니다.")
    except psycopg.Error as exc:
        logger.error("turn_save_failure chat_id=%s error_type=%s sqlstate=%s",
                     chat_id, type(exc).__name__, exc.sqlstate)
        raise HTTPException(500, SAVE_FAILURE) from None

    turn_id, created_at = row
    logger.info("turn_save_success chat_id=%s turn_id=%s", chat_id, turn_id)
    return SavedTurn(question=turn.question, answer=turn.answer, created_at=created_at)


@router.post("/{chat_id}/turns", status_code=201)
async def ask(data: Question, chat: Conversation = Depends(active_chat, scope="request"),
              user: str = Depends(current_user)) -> SavedTurn:
    try:
        answer = await reply(ChatRequest(session_id=chat.id, question=data.text, history=tuple(chat.turns)))
    except ProviderError:
        logger.warning("chat_provider_failure chat_id=%s", chat.id)
        raise HTTPException(502, PROVIDER_FAILURE) from None
    turn = Turn(question=data.text, answer=answer)
    return await run_in_threadpool(save_turn, chat.id, user, turn)


def stream_event(kind: str, **data) -> str:
    return json.dumps({"type": kind, **data}, ensure_ascii=False) + "\n"


@router.post("/{chat_id}/turns/stream", response_class=StreamingResponse,
             responses={200: {"content": {NDJSON: {"schema": {"type": "string"}}}}})
async def ask_stream(data: Question, chat: Conversation = Depends(active_chat, scope="request"),
                     user: str = Depends(current_user)) -> StreamingResponse:
    async def events():
        parts = []
        request = ChatRequest(session_id=chat.id, question=data.text, history=tuple(chat.turns))
        try:
            async with aclosing(stream_reply(request)) as chunks:
                async for text in chunks:
                    parts.append(text)
                    yield stream_event("delta", text=text)
            answer = "".join(parts)
            if not answer.strip():
                raise ProviderError("Empty chat stream answer")
        except ProviderError:
            logger.warning("chat_provider_failure chat_id=%s", chat.id)
            yield stream_event("error", detail=PROVIDER_FAILURE)
            return
        turn = Turn(question=data.text, answer=answer)
        try:
            await run_in_threadpool(save_turn, chat.id, user, turn)
        except HTTPException as exc:
            yield stream_event("error", detail=exc.detail)
            return
        yield stream_event("done")

    return StreamingResponse(
        events(), media_type=NDJSON, headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"},
    )


def escape_like(value: str) -> str:
    """ILIKE 패턴에서 %, _, \\ 를 일반 문자로 취급하도록 이스케이프"""
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")

SEOUL = ZoneInfo("Asia/Seoul")


def date_clause(alias: str, start_date: date | None, end_date: date | None):
    clauses = []
    params = []

    if start_date is not None:
        start = datetime.combine(start_date, time.min, tzinfo=SEOUL)
        clauses.append(
            f"({alias}.created_at >= %s OR "
            f"({alias}.created_at IS NULL AND c.created_at >= %s))"
        )
        params.extend((start, start))

    if end_date is not None:
        next_day = end_date + timedelta(days=1)
        end = datetime.combine(next_day, time.min, tzinfo=SEOUL)
        clauses.append(
            f"({alias}.created_at < %s OR "
            f"({alias}.created_at IS NULL AND c.created_at < %s))"
        )
        params.extend((end, end))

    if not clauses:
        return "", []

    return " AND " + " AND ".join(clauses), params


@router.get("")
def summaries(
    q: str = Query("", max_length=100, pattern=r"^[^\x00]*$"),
    scope: Literal["all", "title", "content"] = "all",
    mode: Literal["and", "or"] = "and",
    start_date: date | None = None,
    end_date: date | None = None,
    user: str = Depends(current_user),
):
    if start_date is not None and end_date is not None and start_date > end_date:
        raise HTTPException(422, "시작일은 종료일보다 늦을 수 없습니다.")

    terms = q.split()
    conditions = ["c.owner = %s"]
    params = [user]

    if terms:
        term_conditions = []

        for term in terms:
            pattern = f"%{escape_like(term)}%"
            branches = []

            if scope in ("title", "all"):
                title_dates, title_date_params = date_clause(
                    "t", start_date, end_date
                )
                branches.append(f"""
                    EXISTS (
                        SELECT 1
                        FROM turns t
                        WHERE t.chat_id = c.id
                          AND t.id = (
                              SELECT first_turn.id
                              FROM turns first_turn
                              WHERE first_turn.chat_id = c.id
                              ORDER BY first_turn.id
                              LIMIT 1
                          )
                          AND LEFT(t.question, 48) ILIKE %s ESCAPE '\\'
                          {title_dates}
                    )
                """)
                params.append(pattern)
                params.extend(title_date_params)

            if scope in ("content", "all"):
                content_dates, content_date_params = date_clause(
                    "t", start_date, end_date
                )
                branches.append(f"""
                    EXISTS (
                        SELECT 1
                        FROM turns t
                        WHERE t.chat_id = c.id
                          AND (
                              t.answer ILIKE %s ESCAPE '\\'
                              OR (
                                  t.id <> (
                                      SELECT first_turn.id
                                      FROM turns first_turn
                                      WHERE first_turn.chat_id = c.id
                                      ORDER BY first_turn.id
                                      LIMIT 1
                                  )
                                  AND t.question ILIKE %s ESCAPE '\\'
                              )
                          )
                          {content_dates}
                    )
                """)
                params.extend((pattern, pattern))
                params.extend(content_date_params)

            term_conditions.append("(" + " OR ".join(branches) + ")")

        joiner = " AND " if mode == "and" else " OR "
        conditions.append("(" + joiner.join(term_conditions) + ")")

    elif start_date is not None or end_date is not None:
        if scope == "title":
            date_match = """
                EXISTS (
                    SELECT 1
                    FROM turns t
                    WHERE t.chat_id = c.id
                      AND t.id = (
                          SELECT first_turn.id
                          FROM turns first_turn
                          WHERE first_turn.chat_id = c.id
                          ORDER BY first_turn.id
                          LIMIT 1
                      )
            """
        else:
            date_match = """
                EXISTS (
                    SELECT 1
                    FROM turns t
                    WHERE t.chat_id = c.id
            """

        date_sql, date_params = date_clause("t", start_date, end_date)
        conditions.append(date_match + date_sql + ")")
        params.extend(date_params)

    with connect() as db:
        rows = db.execute(f"""
            SELECT c.id,
                   (
                       SELECT t.question
                       FROM turns t
                       WHERE t.chat_id = c.id
                       ORDER BY t.id
                       LIMIT 1
                   ) AS first_question
            FROM chats c
            WHERE {" AND ".join(conditions)}
            ORDER BY c.created_at DESC, c.id
        """, params).fetchall()

    return [
        {
            "id": chat_id,
            "title": first_question[:48] if first_question else "새 대화",
        }
        for chat_id, first_question in rows
    ]

@router.get("")
def summaries(q: str = Query("", max_length=100, pattern=r"^[^\x00]*$"),
              user: str = Depends(current_user)):
    keyword = q.strip()
    with connect() as db:
        if not keyword:
            # 1) 검색어가 없을 때: 본인 대화 목록 + 첫 번째 질문(제목)만 조회
            rows = db.execute("""
                SELECT c.id,
                       (SELECT t.question
                        FROM turns t
                        WHERE t.chat_id = c.id
                        ORDER BY t.id
                        LIMIT 1) AS first_question
                FROM chats c
                WHERE c.owner = %s
                ORDER BY c.created_at DESC, c.id
            """, (user,)).fetchall()
        else:
            # 2) 검색어가 있을 때: pg_trgm GIN 인덱스를 타는 ILIKE 검색 + 본인 대화 격리
            pattern = f"%{escape_like(keyword)}%"
            rows = db.execute("""
                SELECT c.id,
                       (SELECT t.question
                        FROM turns t
                        WHERE t.chat_id = c.id
                        ORDER BY t.id
                        LIMIT 1) AS first_question
                FROM chats c
                WHERE c.owner = %s
                  AND EXISTS (
                      SELECT 1
                      FROM turns t
                      WHERE t.chat_id = c.id
                        AND (
                            t.question ILIKE %s ESCAPE '\\'
                            OR t.answer ILIKE %s ESCAPE '\\'
                        )
                  )
                ORDER BY c.created_at DESC, c.id
            """, (user, pattern, pattern)).fetchall()

    return [
        {"id": chat_id, "title": first_question[:48] if first_question else "새 대화"}
        for chat_id, first_question in rows
    ]
