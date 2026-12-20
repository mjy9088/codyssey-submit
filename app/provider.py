from .models import Turn


async def reply(history: tuple[Turn, ...], question: str) -> str:
    """C replaces this stub with the chat provider."""
    return f"[모의 응답] {len(history) + 1}번째 질문을 받았습니다."
