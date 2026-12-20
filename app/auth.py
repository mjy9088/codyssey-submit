import os
from secrets import token_urlsafe
from time import monotonic

from fastapi import APIRouter, Cookie, Depends, HTTPException, Response
from pwdlib import PasswordHash
from starlette.concurrency import run_in_threadpool

from .db import connect
from .models import Credentials

router = APIRouter(prefix="/api", tags=["accounts"])
passwords = PasswordHash.recommended()


@router.post("/register", status_code=201)
def register(data: Credentials):
    digest = passwords.hash(data.password.get_secret_value())
    with connect() as db:
        result = db.execute(
            "INSERT INTO accounts (username, password_hash) VALUES (%s, %s) ON CONFLICT DO NOTHING",
            (data.username, digest),
        )
        if not result.rowcount:
            raise HTTPException(409, "이미 사용 중인 아이디입니다.")
    return {"username": data.username}


def authenticate(data: Credentials):
    with connect() as db:
        row = db.execute("SELECT password_hash FROM accounts WHERE username = %s",
                         (data.username,)).fetchone()
    valid = passwords.verify(data.password.get_secret_value(), row[0] if row else dummy)
    return valid and row is not None


TTL = 3600
sessions: dict[str, tuple[str, float]] = {}
dummy = passwords.hash(token_urlsafe())


async def current_user(sid: str = Cookie("")) -> str:
    entry = sessions.get(sid)
    if not entry or entry[1] <= monotonic():
        sessions.pop(sid, None)
        raise HTTPException(401, "로그인이 필요합니다.")
    return entry[0]


@router.post("/login")
async def login(data: Credentials, response: Response, sid: str = Cookie("")):
    if not await run_in_threadpool(authenticate, data):
        raise HTTPException(401, "아이디 또는 비밀번호를 확인하세요.")
    now = monotonic()
    for key, (_, expiry) in list(sessions.items()):
        if expiry <= now or key == sid:
            del sessions[key]
    token = token_urlsafe(32)
    sessions[token] = (data.username, now + TTL)
    response.set_cookie("sid", token, max_age=TTL, httponly=True, samesite="strict",
                        secure=os.getenv("COOKIE_SECURE") == "1")
    return {"username": data.username}


@router.get("/me")
async def me(user: str = Depends(current_user)):
    return {"username": user}


@router.post("/logout", status_code=204)
async def logout(response: Response, sid: str = Cookie("")):
    sessions.pop(sid, None)
    response.delete_cookie("sid")
