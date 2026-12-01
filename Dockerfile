# syntax=docker/dockerfile:1
FROM python:3.13-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

# Системные зависимости
RUN apt-get update && apt-get install -y --no-install-recommends \
        build-essential curl ca-certificates \
    && rm -rf /var/lib/apt/lists/*

# Python-зависимости (слой кэшируется)
COPY requirements.txt ./
RUN pip install -r requirements.txt

# Код
COPY greta/ ./greta/
COPY docs/ ./docs/ 2>/dev/null || true
COPY .env.example ./.env.example

# Непривилегированный пользователь
RUN useradd -m -u 1000 greta && chown -R greta:greta /app
USER greta

EXPOSE 8050

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8050/_dash-layout', timeout=3)" || exit 1

CMD ["python", "-m", "greta.dashboard"]
