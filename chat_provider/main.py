"""HTTP entry point for the independent AI chat provider."""

import logging

from hmac import compare_digest
from time import perf_counter
from uuid import uuid4

from fastapi import Depends, FastAPI, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from .schemas import ProviderChatRequest

from .ai_client import (
    AIConfigurationError,
    AIServiceError,
    AISettings,
    build_messages,
    generate_answer,
    get_ai_settings,
)

app = FastAPI(title="Chat Recall Chat Provider")
bearer = HTTPBearer(auto_error=False)
logger = logging.getLogger("uvicorn.error.chat_provider")

@app.exception_handler(RequestValidationError)
async def invalid_input(request, exc):

    errors = [
        {
            "field": e["loc"],
            "message": e["msg"]
        }
        for e in exc.errors()
    ]

    return JSONResponse(
        {"detail": errors},
        status_code=422
    )

@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


def authorized_settings(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
) -> AISettings:
    try:
        settings = get_ai_settings()
    except AIConfigurationError:
        raise HTTPException(
            503,
            detail={
                "code": "AI_NOT_CONFIGURED",
                "message": "AI service is not configured"
            },
        ) from None

    if not settings.provider_api_key:
        raise HTTPException(
            503,
            detail={
                "code": "PROVIDER_NOT_CONFIGURED",
                "message": "Chat provider authentication is not configured"
            },
        ) 

    if credentials is None or not compare_digest(
        credentials.credentials.encode("utf-8"),
        settings.provider_api_key.encode("utf-8"),
    ):
        raise HTTPException(
            401,
            "Invalid chat provider credentials",
            headers={"WWW-Authenticate": "Bearer"},
        )

    return settings




@app.post("/chat")
async def chat(
    data: ProviderChatRequest,
    settings: AISettings = Depends(authorized_settings),
) -> dict[str, str]:

    request_id = uuid4().hex

    logger.info(
        "request_received request_id=%s session_id=%s",
        request_id,
        data.session_id,
    )

    messages = build_messages(
        data.question,
        data.history,
        limit=settings.context_limit,
    )

    started = perf_counter()

    logger.info(
        "ai_call_start request_id=%s model=%s context_count=%d",
        request_id,
        settings.model,
        min(len(data.history), settings.context_limit),
    )

    try:
        answer = await generate_answer(
            messages,
            settings=settings,
        )

    except AIServiceError as exc:

        logger.warning(
            "ai_call_failure request_id=%s code=%s status_code=%d latency_ms=%d",
            request_id,
            exc.code,
            exc.status_code,
            round((perf_counter() - started) * 1000),
        )

        raise HTTPException(
            status_code=exc.status_code,
            detail={
                "code": exc.code,
                "message": exc.message,
            },
        ) from None

    except Exception as exc:

        logger.error(
            "ai_call_failure request_id=%s code=INTERNAL_ERROR exception_type=%s latency_ms=%d",
            request_id,
            type(exc).__name__,
            round((perf_counter() - started) * 1000),
        )

        raise HTTPException(
            status_code=500,
            detail={
                "code": "INTERNAL_ERROR",
                "message": "Internal server error",
            },
        ) from None

    logger.info(
        "ai_call_success request_id=%s latency_ms=%d",
        request_id,
        round((perf_counter() - started) * 1000),
    )

    return {"answer": answer}
