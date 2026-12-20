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
