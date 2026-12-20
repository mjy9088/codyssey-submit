from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from .auth import router as auth_router

from .chat import router as chat_router

app = FastAPI(title="Chat Recall")
app.include_router(auth_router)
app.include_router(chat_router)


@app.exception_handler(RequestValidationError)
async def invalid_input(request, exc):
    # Never echo the submitted password.
    errors = [{"field": e["loc"], "message": e["msg"]} for e in exc.errors()]
    return JSONResponse({"detail": errors}, status_code=422)


@app.get("/health")
def health():
    return {"status": "ok"}
