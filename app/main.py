from fastapi import FastAPI

app = FastAPI(title="Chat Recall")


@app.get("/health")
def health():
    return {"status": "ok"}
