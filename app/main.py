from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

app = FastAPI(title="Chat Recall")


@app.exception_handler(RequestValidationError)
async def invalid_input(request, exc):
    # Never echo the submitted password.
    errors = [{"field": e["loc"], "message": e["msg"]} for e in exc.errors()]
    return JSONResponse({"detail": errors}, status_code=422)


@app.get("/health")
def health():
    return {"status": "ok"}
