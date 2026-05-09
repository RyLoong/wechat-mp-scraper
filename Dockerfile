FROM node:22-alpine AS frontend-builder

WORKDIR /frontend

COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci

COPY frontend ./
RUN npm run build

FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app/src

RUN pip install --no-cache-dir uv

WORKDIR /app

COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project

COPY src ./src
COPY --from=frontend-builder /frontend/dist ./frontend/dist
COPY README.md ./

RUN uv sync --frozen --no-dev

CMD ["/app/.venv/bin/uvicorn", "wechat_mp_scraper.api.app:app", "--host", "0.0.0.0", "--port", "8000"]
