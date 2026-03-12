# AI Agent System - Backend (API Gateway)
# Python 3.11+; порт 8000 внутри контейнера
FROM python:3.12-slim

WORKDIR /app

# Зависимости системы для asyncpg
RUN apt-get update && apt-get install -y --no-install-recommends \
    libpq-dev gcc \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .
# Импорт app.* и shared.* из текущего каталога
ENV PYTHONPATH=/app
ENV API_PORT=8000
# Логи сразу в stdout (без буфера), чтобы docker logs показывал их
ENV PYTHONUNBUFFERED=1

EXPOSE 8000

# Ждём готовности БД через entrypoint опционально; здесь просто запуск
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
