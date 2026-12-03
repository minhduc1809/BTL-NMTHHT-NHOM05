# =============================================================================
# Finance Service (G2-05) — dùng CHUNG 1 image cho finance-api & finance-consumer
# Build context: repo root (docker-compose.yml dùng `build.context: .`)
#   - finance-api      : uvicorn app.api:app --host 0.0.0.0 --port 8002
#   - finance-consumer : python -m app.consumer
# =============================================================================
FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONPATH=/app

WORKDIR /app

# Layer 1: cài dependencies trước để tận dụng Docker cache
COPY requirements.txt .
RUN pip install --no-cache-dir --upgrade pip \
    && pip install --no-cache-dir -r requirements.txt

# Layer 2: copy mã nguồn dùng chung + mã nguồn Finance
COPY shared ./shared
COPY finance-service/app ./app

EXPOSE 8002

# Mặc định chạy REST API; docker-compose override `command: python -m app.consumer`
# cho worker finance-consumer (CHK-03: tách tiến trình tránh crash trước ACK làm sập API)
CMD ["uvicorn", "app.api:app", "--host", "0.0.0.0", "--port", "8002"]
