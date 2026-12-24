
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Query
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.concurrency import run_in_threadpool

from .auth import router as auth_router
from .chat import router as chat_router
from .db import connect, initialize


BASE_DIR = Path(__file__).resolve().parent.parent


@asynccontextmanager
async def lifespan(app):
    await run_in_threadpool(initialize)
    yield


app = FastAPI(title="Chat Recall", lifespan=lifespan)

app.mount(
    "/static",
    StaticFiles(directory=Path(__file__).parent / "static"),
    name="static",
)

# 정적 파일 제공: 프로젝트의 images 폴더
app.mount(
    "/images",
    StaticFiles(directory=BASE_DIR / "images"),
    name="images",
)

# API 라우터 등록
app.include_router(auth_router)
app.include_router(chat_router)


@app.get("/api/username-availability", include_in_schema=False)
def username_availability(
    username: str = Query(..., min_length=3, max_length=32, pattern=r"^[a-zA-Z0-9_]+$")
):
    with connect() as db:
        exists = db.execute(
            "SELECT EXISTS (SELECT 1 FROM accounts WHERE username = %s)",
            (username,),
        ).fetchone()[0]
    return {"available": not exists}


@app.exception_handler(RequestValidationError)
async def invalid_input(request, exc):
    # Never echo the submitted password.
    errors = [
        {"field": e["loc"], "message": e["msg"]}
        for e in exc.errors()
    ]
    return JSONResponse({"detail": errors}, status_code=422)


@app.get("/health")
def health():
    with connect() as db:
        db.execute("SELECT 1")
    return {"status": "ok"}


@app.get("/", include_in_schema=False)
def index():
    return FileResponse(
        Path(__file__).with_name("index.html")
    )
