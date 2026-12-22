import asyncio
import math
import os
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path

import httpx
from dotenv import load_dotenv

from app.models import Turn

ENV_FILE = Path(__file__).resolve().parents[1] / ".env"
DEFAULT_API_URL = "https://copa.codyssey.kr/v1/chat/completions"
DEFAULT_MODEL = "gpt-5.4-mini"
SYSTEM_PROMPT = "You are a helpful assistant. Answer in the language used by the user."


class AIConfigurationError(ValueError):
    """Required configuration is missing or invalid."""


class AIServiceError(Exception):
    """A safe, classified external AI failure."""

    def __init__(
        self,
        code: str,
        message: str,
        status_code: int
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code


class AIResponseError(AIServiceError):
    """The external API did not return a usable chat answer."""

    def __init__(self, message: str) -> None:
        super().__init__(
            "AI_INVALID_RESPONSE",
            message,
            502
        )


def classify_http_error(status_code: int) -> AIServiceError:

    if status_code in (401, 403):
        return AIServiceError(
            "AI_AUTH_ERROR",
            "AI service authentication failed",
            502
        )

    if status_code == 429:
        return AIServiceError(
            "AI_RATE_LIMITED",
            "AI service is temporarily rate limited",
            503
        )

    if status_code == 503:
        return AIServiceError(
            "AI_UNAVAILABLE",
            "AI service is temporarily unavailable",
            503
        )

    if status_code in (408, 504):
        return AIServiceError(
            "AI_TIMEOUT",
            "AI response timed out",
            504
        )

    return AIServiceError(
        "AI_SERVICE_ERROR",
        "AI service request failed",
        502
    )


@dataclass(frozen=True)
class AISettings:
    api_key: str = field(repr=False)
    api_url: str
    model: str
    timeout: float
    context_limit: int
    provider_api_key: str = field(repr=False)


def get_ai_settings() -> AISettings:
    load_dotenv(ENV_FILE, override=False)

    api_key = os.getenv("AI_API_KEY", "").strip()

    if not api_key:
        raise AIConfigurationError("AI_API_KEY is required")

    api_url = (
        os.getenv("AI_API_URL", "").strip()
        or DEFAULT_API_URL
    )
    model = (
        os.getenv("AI_MODEL", "").strip()
        or DEFAULT_MODEL
    )

    try:
        timeout = float(os.getenv("AI_TIMEOUT", "20"))
    except ValueError:
        raise AIConfigurationError(
            "AI_TIMEOUT must be a positive number"
        ) from None

    if not math.isfinite(timeout) or timeout <= 0:
        raise AIConfigurationError(
            "AI_TIMEOUT must be a positive finite number"
        )

    try:
        context_limit = int(
            os.getenv("AI_CONTEXT_LIMIT", "5")
        )
    except ValueError:
        raise AIConfigurationError(
            "AI_CONTEXT_LIMIT must be a positive integer"
        ) from None

    if context_limit <= 0:
        raise AIConfigurationError(
            "AI_CONTEXT_LIMIT must be a positive integer"
        )

    return AISettings(
        api_key=api_key,
        api_url=api_url,
        model=model,
        timeout=timeout,
        context_limit=context_limit,
        provider_api_key=os.getenv(
            "CHAT_PROVIDER_API_KEY", ""
        ).strip(),
    )

def build_messages(
    question: str,
    history: Sequence[Turn],
    *,
    limit: int
) -> list[dict[str, str]]:
    """Build a fresh message list from the latest completed turns."""

    if limit <= 0:
        raise ValueError("Context limit must be positive")

    messages = [
        {
            "role": "system",
            "content": SYSTEM_PROMPT
        }
    ]

    for turn in history[-limit:]:
        messages.append({
            "role": "user",
            "content": turn.question
        })

        messages.append({
            "role": "assistant",
            "content": turn.answer
        })

    messages.append({
        "role": "user",
        "content": question
    })

    return messages

async def generate_answer(
    messages: list[dict[str, str]],
    *,
    settings: AISettings | None = None
) -> str:

    settings = (
        settings
        if settings is not None
        else get_ai_settings()
    )

    headers = {
        "Authorization": f"Bearer {settings.api_key}"
    }

    payload = {
        "model": settings.model,
        "messages": messages,
        "stream": False,
    }


    try:
        async with asyncio.timeout(settings.timeout):

            async with httpx.AsyncClient(
                timeout=settings.timeout
            ) as client:

                response = await client.post(
                    settings.api_url,
                    headers=headers,
                    json=payload,
                )

                response.raise_for_status()

    except (TimeoutError, httpx.TimeoutException):

        raise AIServiceError(
            "AI_TIMEOUT",
            "AI response timed out",
            504
        ) from None

    except httpx.HTTPStatusError as exc:

        raise classify_http_error(
            exc.response.status_code
        ) from None

    except (httpx.HTTPError, httpx.InvalidURL):

        raise AIServiceError(
            "AI_SERVICE_ERROR",
            "AI service request failed",
            502
        ) from None


    try:
        answer = response.json()["choices"][0]["message"]["content"]

    except (ValueError, KeyError, IndexError, TypeError):
        raise AIResponseError(
            "AI API returned an invalid response"
        ) from None

    if (
        not isinstance(answer, str)
        or not answer.strip()
        or "\x00" in answer
    ):
        raise AIResponseError(
            "AI API returned an empty or invalid answer"
        )

    return answer