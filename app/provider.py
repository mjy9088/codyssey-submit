import json
import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import httpx

from .local_provider import app as local_provider
from .models import NDJSON, ChatRequest

JSON = "application/json"


class ProviderError(Exception):
    pass


@asynccontextmanager
async def request_chat(data: ChatRequest, *, prefer_streaming: bool):
    url = os.getenv("CHAT_PROVIDER_URL")
    preferred, fallback = (NDJSON, JSON) if prefer_streaming else (JSON, NDJSON)
    headers = {"Accept": f"{preferred}, {fallback};q=0.9"}
    transport = None
    if url:
        key = os.getenv("CHAT_PROVIDER_API_KEY")
        if key:
            headers["Authorization"] = f"Bearer {key}"
    else:
        url = "http://local-provider/chat"
        transport = httpx.ASGITransport(app=local_provider)

    try:
        async with httpx.AsyncClient(transport=transport, timeout=30) as client:
            async with client.stream("POST", url, json=data.model_dump(mode="json"), headers=headers) as response:
                response.raise_for_status()
                content_type = response.headers.get("Content-Type", "").split(";", 1)[0].strip().lower()
                if content_type not in (NDJSON, JSON):
                    raise ProviderError("Unexpected chat response content type")
                yield response, content_type
    except (httpx.HTTPError, httpx.InvalidURL, ValueError) as exc:
        raise ProviderError("Chat service request failed") from exc


def valid_text(text):
    return isinstance(text, str) and "\x00" not in text


async def reply(data: ChatRequest) -> str:
    answer = "".join([text async for text in stream_reply(data, prefer_streaming=False)])
    if not answer.strip():
        raise ProviderError("Empty chat answer")
    return answer


async def stream_reply(data: ChatRequest, *, prefer_streaming: bool = True) -> AsyncIterator[str]:
    async with request_chat(data, prefer_streaming=prefer_streaming) as (response, content_type):
        if content_type == JSON:
            await response.aread()
            payload = response.json()
            answer = payload.get("answer") if isinstance(payload, dict) else None
            if not valid_text(answer) or not answer.strip():
                raise ProviderError("Invalid chat answer")
            yield answer
            return
        async for line in response.aiter_lines():
            if not line:
                continue
            event = json.loads(line)
            if isinstance(event, dict):
                if event.get("type") == "done":
                    return
                if event.get("type") == "delta" and valid_text(event.get("text")):
                    yield event["text"]
                    continue
            raise ProviderError("Invalid chat stream event")
        raise ProviderError("Chat service closed the stream before completing")
