import json

from fastapi import FastAPI, Header
from fastapi.responses import StreamingResponse

from .models import NDJSON, ChatRequest


app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)


@app.post("/chat")
def complete(data: ChatRequest, accept: str = Header("application/json")):
    parts = ("[모의 응답] ", f"{len(data.history) + 1}번째 질문을 받았습니다.")
    if accept.split(",", 1)[0].strip() == NDJSON:
        def events():
            for part in parts:
                yield json.dumps({"type": "delta", "text": part}, ensure_ascii=False) + "\n"
            yield '{"type":"done"}\n'

        return StreamingResponse(events(), media_type=NDJSON)
    return {"answer": "".join(parts)}
