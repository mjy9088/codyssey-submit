from datetime import datetime
from uuid import UUID, uuid4

from pydantic import BaseModel, Field, SecretStr


class Credentials(BaseModel):
    username: str = Field(pattern=r"^[a-zA-Z0-9_]{3,32}$")
    password: SecretStr = Field(min_length=8, max_length=128)


class Question(BaseModel, str_strip_whitespace=True):
    text: str = Field(min_length=1, max_length=4000, pattern=r"^[^\x00]*$")


class Turn(BaseModel):
    question: str
    answer: str


class SavedTurn(Turn):
    created_at: datetime | None


class ChatRequest(BaseModel):
    session_id: UUID
    question: str
    history: tuple[Turn, ...]


NDJSON = "application/x-ndjson"


class Conversation(BaseModel):
    id: UUID = Field(default_factory=uuid4)
    turns: list[SavedTurn] = Field(default_factory=list)
