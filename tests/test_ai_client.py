"""Exercise the OpenAI-compatible HTTP contract without network access."""

import json
import os
import unittest
from unittest.mock import patch

import httpx

from chat_provider import ai_client


ENVIRONMENT = {
    "AI_API_URL": "https://alternate.invalid/custom/v1/chat/completions",
    "AI_API_KEY": "test-upstream-key",
    "AI_MODEL": "test-external-model",
    "AI_TIMEOUT": "20",
    "AI_CONTEXT_LIMIT": "5",
    "CHAT_PROVIDER_API_KEY": "test-provider-key",
}
MESSAGES = [
    {"role": "user", "content": "My name is Mina."},
    {"role": "assistant", "content": "Nice to meet you."},
    {"role": "user", "content": "What is my name?"},
]


class AIClientTests(unittest.IsolatedAsyncioTestCase):
    async def generate_with_transport(self, handler):
        client_class = httpx.AsyncClient
        transport = httpx.MockTransport(handler)

        def make_client(**kwargs):
            return client_class(transport=transport, **kwargs)

        with (
            patch.dict(os.environ, ENVIRONMENT),
            patch.object(ai_client.httpx, "AsyncClient", side_effect=make_client),
        ):
            return await ai_client.generate_answer(MESSAGES)

    async def test_configured_chat_completion_request_and_answer(self):
        def upstream(request):
            self.assertEqual(request.method, "POST")
            self.assertEqual(str(request.url), ENVIRONMENT["AI_API_URL"])
            self.assertEqual(
                request.headers["Authorization"], f"Bearer {ENVIRONMENT['AI_API_KEY']}"
            )
            self.assertEqual(request.headers["Content-Type"], "application/json")
            self.assertEqual(json.loads(request.content), {
                "model": ENVIRONMENT["AI_MODEL"],
                "messages": MESSAGES,
                "stream": False,
            })
            return httpx.Response(
                200, json={"choices": [{"message": {"content": "Your name is Mina."}}]}
            )

        self.assertEqual(await self.generate_with_transport(upstream), "Your name is Mina.")

    async def test_upstream_http_errors_are_classified(self):
        for upstream_status, status, code in (
            (401, 502, "AI_AUTH_ERROR"),
            (403, 502, "AI_AUTH_ERROR"),
            (429, 503, "AI_RATE_LIMITED"),
        ):
            def upstream(request):
                return httpx.Response(upstream_status)

            with self.subTest(upstream_status=upstream_status):
                with self.assertRaises(ai_client.AIServiceError) as error:
                    await self.generate_with_transport(upstream)
                self.assertEqual((error.exception.status_code, error.exception.code), (status, code))

    async def test_upstream_read_timeout_is_classified(self):
        def upstream(request):
            raise httpx.ReadTimeout("Simulated read timeout", request=request)

        with self.assertRaises(ai_client.AIServiceError) as error:
            await self.generate_with_transport(upstream)
        self.assertEqual((error.exception.status_code, error.exception.code), (504, "AI_TIMEOUT"))

    async def test_upstream_missing_answer_is_classified(self):
        def upstream(request):
            return httpx.Response(200, json={"choices": []})

        with self.assertRaises(ai_client.AIResponseError) as error:
            await self.generate_with_transport(upstream)
        self.assertEqual((error.exception.status_code, error.exception.code), (502, "AI_INVALID_RESPONSE"))
