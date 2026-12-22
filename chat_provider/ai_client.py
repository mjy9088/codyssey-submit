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

class AIResponseError(ValueError):
    """The external API did not return a usable chat answer."""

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

    async with httpx.AsyncClient(
        timeout=settings.timeout
    ) as client:

        response = await client.post(
            settings.api_url,
            headers=headers,
            json=payload,
        )

        response.raise_for_status()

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