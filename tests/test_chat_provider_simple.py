"""Core AI provider tests. No live API key or database required."""

import unittest
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from fastapi.testclient import TestClient

from app.models import Turn
from chat_provider import main
from chat_provider.ai_client import AISettings, SYSTEM_PROMPT, build_messages

SETTINGS = AISettings(
    api_key="test-ai-key",
    api_url="https://test.invalid/v1/chat/completions",
    model="test-model",
    timeout=20,
    context_limit=5,
    provider_api_key="test-provider-key",
)
HEADERS = {"Authorization": "Bearer test-provider-key"}

class ChatProviderTests(unittest.TestCase):

    def test_first_question(self):
        messages = build_messages("Hello", (), limit=5)
        self.assertEqual(messages, [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": "Hello"},
        ])

    def test_latest_five_turns(self):
        history = [Turn(question=f"q{i}", answer=f"a{i}") for i in range(6)]
        messages = build_messages("next", history, limit=5)
        self.assertEqual(
            [m["content"] for m in messages[1:]],
            ["q1", "a1", "q2", "a2", "q3", "a3",
             "q4", "a4", "q5", "a5", "next"],
        )

    def test_chat_response(self):
        history = [{"question": "My name is Taedong", "answer": "Nice to meet you"}]
        with (
            TestClient(main.app) as client,
            patch.object(main, "get_ai_settings", return_value=SETTINGS),
            patch.object(main, "generate_answer", new_callable=AsyncMock) as ai,
        ):
            ai.return_value = "Your name is Taedong"
            response = client.post("/chat", headers=HEADERS, json={
                "session_id": str(uuid4()),
                "question": "What is my name?",
                "history": history,
            })

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"answer": "Your name is Taedong"})
        ai.assert_awaited_once_with(
            build_messages("What is my name?", [Turn(**history[0])], limit=5),
            settings=SETTINGS,
        )


if __name__ == "__main__":
    unittest.main()