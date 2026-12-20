import os
from secrets import token_urlsafe
from time import monotonic

from fastapi import APIRouter, Cookie, Depends, HTTPException, Response
from pwdlib import PasswordHash
from starlette.concurrency import run_in_threadpool

from .models import Credentials

router = APIRouter(prefix="/api", tags=["accounts"])
passwords = PasswordHash.recommended()
accounts: dict[str, str] = {}


@router.post("/register", status_code=201)
async def register(data: Credentials):
    digest = await run_in_threadpool(passwords.hash, data.password.get_secret_value())
    if data.username in accounts:
        raise HTTPException(409, "이미 사용 중인 아이디입니다.")
    accounts[data.username] = digest
    return {"username": data.username}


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
    digest = accounts.get(data.username, dummy)
    valid = await run_in_threadpool(passwords.verify, data.password.get_secret_value(), digest)
    if not valid or data.username not in accounts:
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
