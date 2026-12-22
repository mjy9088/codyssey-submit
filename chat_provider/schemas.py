
"""Validation at the AI provider's HTTP boundary."""

from typing import Annotated

from pydantic import StringConstraints, field_validator

from app.models import ChatRequest, Turn


QuestionText = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True,
        min_length=1,
        max_length=4000,
        pattern=r"^[^\x00]*$",
    ),
]


class ProviderTurn(Turn):
    question: QuestionText

    @field_validator("answer")
    @classmethod
    def validate_answer(cls, value: str) -> str:

        if not value.strip() or "\x00" in value:
            raise ValueError(
                "History answer must be non-empty and contain no NUL"
            )

        return value


class ProviderChatRequest(ChatRequest):
    question: QuestionText
    history: tuple[ProviderTurn, ...]
