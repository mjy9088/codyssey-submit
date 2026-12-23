FROM python:3.12-slim
COPY --from=ghcr.io/astral-sh/uv:0.14.0 /uv /usr/local/bin/uv
WORKDIR /srv
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev --no-cache
COPY app ./app
COPY chat_provider ./chat_provider
COPY images ./images
RUN install -d -m 0700 -o 10001 -g 10001 /run/chat-recall /run/chat-recall-tunnel
ENV PATH="/srv/.venv/bin:$PATH" COOKIE_SECURE=1 PORT=8000 PYTHONDONTWRITEBYTECODE=1
USER 10001
EXPOSE 8000
HEALTHCHECK CMD python -c "import os, urllib.request; urllib.request.urlopen('http://127.0.0.1:'+os.environ['PORT']+'/health', timeout=3)"
CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port $PORT --workers 1 --no-access-log"]
