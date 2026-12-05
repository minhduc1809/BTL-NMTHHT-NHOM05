# BTL Nhập môn Tích hợp Hệ thống — Nhóm 05 (Chủ đề 06)

> **Đề tài:** So sánh tích hợp đồng bộ (REST API) và bất đồng bộ thông qua Middleware (RabbitMQ)  
> **Bài toán nghiệp vụ:** Truyền yêu cầu tạo khoản học phí từ **Academic Service** sang **Finance Service**

---

## 1. Khởi chạy Nhanh 1 Lệnh (Quickstart cho Giảng viên Chấm bài)

**Yêu cầu môi trường:** Docker Desktop (kèm Docker Compose v2). Không cần cấu hình thủ công `.env` — hệ thống tự nhận toàn bộ giá trị mặc định chuẩn từ [`.env.example`](./.env.example).

```bash
# 1. Dựng image và khởi chạy toàn bộ 6 container ở chế độ nền
docker compose up -d --build

# 2. Kiểm tra sức khỏe 6/6 container (healthy), DB schema & RabbitMQ topology
bash scripts/check_env.sh --timeout 90
```

### Bảng Địa chỉ Truy cập & Tài khoản Mặc định

| Giao diện / Dịch vụ | Địa chỉ URL | Thông tin đăng nhập / Ghi chú |
| :--- | :--- | :--- |
| **Live Demo Dashboard** | `http://localhost:8001` | Giao diện trực quan gửi Sync/Async, bật/tắt Idempotency/Crash/Delay, Reset 1-Click & Xuất CSV |
| **Academic Swagger UI** | `http://localhost:8001/docs` | OpenAPI 3.1 tự động (`/academic/tuition/sync`, `/async`, `/monitor/*`) |
| **Finance Swagger UI** | `http://localhost:8002/docs` | OpenAPI 3.1 tự động (`/api/tuition`, `/api/config`, `/api/logs`, `/api/reset`) |
| **RabbitMQ Management UI** | `http://localhost:15672` | User: **`tuition_app`** — Pass: **`topic06-demo-only-2026-change-me`** |
| **Academic PostgreSQL** | `localhost:5433` | DB: `academic_db` — User: `academic_user` — Pass: `academic_pass` |
| **Finance PostgreSQL** | `localhost:5434` | DB: `finance_db` — User: `finance_user` — Pass: `finance_pass` |

Để dừng và dọn sạch hoàn toàn container + volume dữ liệu sau khi kiểm tra:
```bash
docker compose down -v
```

---

## 2. Kiến trúc Tổng thể 6 Container

![Sơ đồ kiến trúc 6 container](./docs/diagrams/architecture-6-containers.svg)

Hệ thống tách biệt **6 container** trên mạng nội bộ `btl_net` (đặc biệt tách rời `finance-api` và `finance-consumer` nhằm cô lập sự cố khi mô phỏng tiến trình worker crash trước bước gửi `ACK` ở Kịch bản 5 & 6):

1. **`academic-service` (`:8001`):** Cổng tiếp nhận yêu cầu học phí qua REST đồng bộ (`httpx`, timeout `3.0s`, hỗ trợ `sync_retry <= 2`) và RabbitMQ bất đồng bộ (`aio_pika.connect_robust`, `Publisher Confirms`, `mandatory=True`), tích hợp API giám sát `/monitor/*` (`0.4s` graceful fallback) và phục vụ tĩnh Demo Dashboard cùng origin.
2. **`finance-api` (`:8002`):** Xử lý REST đồng bộ (`POST /api/tuition`), quản lý cấu hình thực nghiệm bền vững trong CSDL (`artificial_delay_ms`, `simulate_crash_before_ack`, `idempotency_enabled`, `simulate_transient_db_error`) và truy vấn đối soát.
3. **`finance-consumer` (`restart: always`):** Worker độc lập tiêu thụ `tuition.queue` (`auto_ack=False`, `prefetch_count=1`), phân luồng lỗi tạm thời qua `tuition.retry` (`TTL=3000ms`, đếm `x-death <= 3`) và cách ly *Poison Message* sang `tuition.dlq`.
4. **`rabbitmq` (`:5672` / `:15672`):** Message Broker cố định `hostname: rabbitmq` (`RABBITMQ_NODENAME=rabbit@rabbitmq`) và named volume `rabbitmq_data` bảo toàn dữ liệu Mnesia qua khởi động lại.
5. **`academic-db` (`:5433`):** PostgreSQL 16 (`TIMESTAMPTZ` UTC) lưu `tuition_requests` và `academic_runtime_config`.
6. **`finance-db` (`:5434`):** PostgreSQL 16 (`TIMESTAMPTZ` UTC) lưu `tuition_invoices`, bảng khóa lũy đẳng nguyên tử `processed_requests(request_id PK)`, `finance_processing_logs` và `finance_runtime_config`.

---

## 3. Kiểm thử Tự động & Tái lập 8 Kịch bản Thực nghiệm

```bash
# Chạy trọn bộ kiểm thử tự động pytest (offline contracts + live E2E trên 6 container)
LIVE_E2E=1 pytest tests/ -v

# Tái lập Kịch bản 1 (Baseline 20 Sync/Async) & Kịch bản 4 (Tải đột biến 150 req) + vẽ 5 biểu đồ 300 DPI
python scripts/benchmark/run_benchmark.py --scenario all --baseline-count 20 --spike-count 150 --delay-ms 300
python scripts/benchmark/plot_charts.py

# Tái lập tự động Kịch bản 2 (Downtime), 3 (Restart Broker), 5 (Idempotency OFF), 6 (Idempotency ON), 7 (DLQ)
python scripts/evidence/run_scenario.py --scenario 2
python scripts/evidence/run_scenario.py --scenario 3
python scripts/evidence/run_scenario.py --scenario 5
python scripts/evidence/run_scenario.py --scenario 6
python scripts/evidence/run_scenario.py --scenario 7

# Trích xuất lại đặc tả chuẩn OpenAPI 3.1 YAML cho cả 2 phân hệ
python scripts/export_openapi.py
```

*(Chi tiết lệnh tái lập Kịch bản 8 dừng/bật `rabbitmq` và các câu truy vấn SQL đối soát nhanh xem tại [Phụ lục B](./docs/report/phu-luc-ky-thuat-va-ma-tran-de.md)).*

---

## 4. Hồ sơ Báo cáo Học thuật & Bằng chứng Thực nghiệm

- **Báo cáo học thuật đầy đủ 6 Chương & Phụ lục (`docs/report/`):**
  - [Chương 1 & Chương 2 — Đặt vấn đề và Cơ sở lý thuyết Middleware](./docs/report/chuong-1-2-dat-van-de-va-co-so-ly-thuyet.md)
  - [Chương 3 — Thiết kế kiến trúc 6 container & Cấu hình kỹ thuật](./docs/report/chuong-3-thiet-ke-kien-truc.md)
  - [Chương 4 — Kết quả thực nghiệm & Đánh giá định lượng 8 kịch bản](./docs/report/chuong-4-ket-qua-thuc-nghiem.md)
  - [Chương 5 — Thảo luận chuyên sâu: Xử lý lặp, Outbox Pattern & Trade-offs](./docs/report/chuong-5-thao-luan-chuyen-sau.md)
  - [Chương 6 — Kết luận, Khuyến nghị & Danh mục tài liệu tham khảo IEEE](./docs/report/chuong-6-ket-luan-khuyen-nghi.md)
  - [Phụ lục A & B — Ma trận đối chiếu đề bài & Hướng dẫn tái lập](./docs/report/phu-luc-ky-thuat-va-ma-tran-de.md)
- **Bộ dữ liệu thô CSV, JSONL & 5 Biểu đồ 300 DPI:** [`docs/evidence/`](./docs/evidence/README.md)
- **Đặc tả OpenAPI 3.1:** [`openapi-academic.yaml`](./docs/openapi/openapi-academic.yaml) & [`openapi-finance.yaml`](./docs/openapi/openapi-finance.yaml)
- **Bộ câu hỏi phản biện bảo vệ:** [`docs/demo/QA-phan-bien.md`](./docs/demo/QA-phan-bien.md)

---

## 5. Cấu trúc Thư mục Monorepo & Phân công Nhóm 05

| Thành viên | Vai trò chính | Trọng tâm phụ trách |
| :--- | :--- | :--- |
| **Linh** | System Architect & Academic Service | Kiến trúc 6 container, `docker-compose.yml`, DB Schema, `shared/`, `academic-service` (Sync/Async/Publisher Confirms), OpenAPI, Kịch bản 8, Chương 3, Chương 6 & Phụ lục |
| **Phúc** | Middleware RabbitMQ & Finance Service | Cấu hình RabbitMQ (`definitions.json`, Retry `x-death`, DLX/DLQ), `finance-api` & `finance-consumer`, Manual ACK, Crash-before-ACK, Idempotency, Kịch bản 2–3–5–6–7, Chương 5 & Live Demo |
| **Đức** | Dashboard, QA Testing, Benchmark & Báo cáo | Quy chuẩn Monorepo, API `/monitor/*`, Demo Dashboard tĩnh, Smoke Test `check_env.sh`, `pytest`, Benchmark Kịch bản 1 & 4, 5 biểu đồ `matplotlib`, Chương 1–2, Chương 4 & Slide |

```text
BTL-NMTHHT-NHOM05/
├── academic-service/
│   ├── app/                  # FastAPI Academic (Sync client, RabbitMQ publisher, /monitor/*)
│   ├── static/dashboard/     # Demo Dashboard tĩnh HTML5 + Tailwind CDN + Vanilla JS
│   └── Dockerfile
├── finance-service/
│   ├── app/                  # Codebase dùng chung cho finance-api & finance-consumer
│   └── Dockerfile
├── shared/                   # Hợp đồng Pydantic (schemas.py) & JSON Logging UTC (logger.py)
├── infra/
│   ├── postgres/             # init_academic.sql & init_finance.sql (TIMESTAMPTZ UTC)
│   └── rabbitmq/             # rabbitmq.conf & definitions.json (tuition_app, DLX/DLQ, Retry)
├── scripts/
│   ├── benchmark/            # run_benchmark.py (KB1, KB4) & plot_charts.py (5 biểu đồ 300 DPI)
│   ├── evidence/             # run_scenario.py (tự động hóa KB2, KB3, KB5, KB6, KB7)
│   ├── check_env.sh          # Smoke test kiểm tra 6/6 container healthy & topology
│   └── export_openapi.py     # Trích xuất tự động OpenAPI 3.1 YAML cho 2 service
├── tests/
│   └── integration/          # Bộ kiểm thử tự động pytest (contracts, checklists & live E2E)
├── docs/
│   ├── architecture/         # Đặc tả kiến trúc, API, DB, Metrics, Design Freeze & Checklists
│   ├── diagrams/             # Architecture Diagram & 5 Sequence Diagrams (.mmd + .svg)
│   ├── openapi/              # openapi-academic.yaml & openapi-finance.yaml
│   ├── evidence/             # CSV, JSONL & biểu đồ PNG/SVG của đủ 8 kịch bản thực nghiệm
│   ├── report/               # Bản thảo hoàn chỉnh Chương 1 → Chương 6 & Phụ lục A–B
│   ├── demo/                 # Bộ câu hỏi phản biện QA-phan-bien.md & kịch bản Live Demo
│   └── slides/               # Slide thuyết trình bảo vệ đồ án
├── docker-compose.yml        # Định nghĩa 6 container, healthchecks & named volumes
├── requirements.txt          # Thư viện Python chuẩn hóa dùng chung
├── CONTRIBUTING.md           # Quy ước Git, Branching, Commit & Review Rules
├── KE_HOACH.md               # Kế hoạch 58 đầu việc & 15 Checklist kỹ thuật
└── README.md
```
