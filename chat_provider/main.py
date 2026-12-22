"""HTTP entry point for the independent AI chat provider."""

from fastapi import FastAPI

app = FastAPI(title="Chat Recall Chat Provider")


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}