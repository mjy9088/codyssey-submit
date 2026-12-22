import math
import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

ENV_FILE = Path(__file__).resolve().parents[1] / ".env"
DEFAULT_API_URL = "https://copa.codyssey.kr/v1/chat/completions"
DEFAULT_MODEL = "gpt-5.4-mini"


class AIConfigurationError(ValueError):
    """Required configuration is missing or invalid."""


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