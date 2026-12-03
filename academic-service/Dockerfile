# =============================================================================
# Academic Service (G2-05) — FastAPI + httpx + aio-pika + asyncpg
# Build context: repo root (docker-compose.yml dùng `build.context: .`)
# =============================================================================
FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONPATH=/app

WORKDIR /app

# Layer 1: cài dependencies trước để tận dụng Docker cache khi chỉ code thay đổi
COPY requirements.txt .
RUN pip install --no-cache-dir --upgrade pip \
    && pip install --no-cache-dir -r requirements.txt

# Layer 2: copy mã nguồn dùng chung + mã nguồn Academic + static dashboard
COPY shared ./shared
COPY academic-service/app ./app
COPY academic-service/static ./static

EXPOSE 8001

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8001"]
