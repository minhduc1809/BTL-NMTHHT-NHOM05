# BTL Nhập môn Tích hợp Hệ thống — Nhóm 05 (Chủ đề 06)

> **Đề tài:** So sánh tích hợp đồng bộ và bất đồng bộ thông qua Middleware  
> **Bài toán nghiệp vụ:** Truyền yêu cầu tạo khoản học phí từ **Academic Service** sang **Finance Service**

---

## 1. Đề bài chính thức (Chủ đề 06)

- **Mục tiêu và kiến thức cần trình bày:** Middleware; tích hợp đồng bộ/bất đồng bộ; Request–Response, Message-Oriented Middleware; tính sẵn sàng, xác nhận xử lý, lưu thông điệp bền vững, tính nhất quán và cơ chế xử lý lỗi.
- **Bài toán và yêu cầu thực hiện:** Xây dựng hai cách truyền yêu cầu tạo khoản học phí từ Academic sang Finance:
  1. Gọi **REST API trực tiếp** và nhận phản hồi (Tích hợp đồng bộ — Synchronous);
  2. Gửi thông điệp qua **RabbitMQ** để **Finance Consumer** xử lý (Tích hợp bất đồng bộ — Asynchronous).
  Thử nghiệm trong hai trạng thái: Finance hoạt động bình thường và Finance tạm ngừng rồi khởi động lại. Cấu hình queue/message persistence và acknowledgement phù hợp với phạm vi demo.
- **Sản phẩm và kết quả cần đạt:**
  - Lưu thời điểm **gửi**, **tiếp nhận** và **xử lý**, trạng thái phản hồi hoặc thông điệp;
  - Minh họa yêu cầu **tồn tại khi Finance gián đoạn** trong phương án bất đồng bộ đã cấu hình;
  - Thảo luận và thực nghiệm trường hợp **thông điệp được xử lý lặp** (At-least-once delivery & Idempotency).

---

## 2. Tech Stack chuẩn hóa (`G1-01` / `CHK-06`)

| Thành phần | Công nghệ lựa chọn | Lý do kỹ thuật |
| :--- | :--- | :--- |
| **Backend Services** | Python 3.11+, FastAPI, Uvicorn | Hiệu năng async tốt, tự sinh đặc tả OpenAPI 3.0 (`/openapi.json`) không cần viết tay |
| **HTTP Client (Sync)** | `httpx` (`AsyncClient`) | Hỗ trợ timeout rõ ràng, bắt tách biệt `Timeout` / `ConnectError`, dễ thêm tùy chọn `sync_retry` |
| **AMQP Client (Async)** | `aio-pika` (`connect_robust`) | Tự động kết nối lại sau khi RabbitMQ restart, hỗ trợ Publisher Confirms & Manual ACK |
| **Database Driver** | `asyncpg` / SQLAlchemy Async | Kết nối bất đồng bộ hiệu năng cao tới PostgreSQL, hỗ trợ `TIMESTAMPTZ` UTC |
| **Database** | PostgreSQL (2 DB độc lập) | Tách biệt `academic-db` và `finance-db` đúng kiến trúc dịch vụ độc lập |
| **Message Broker** | RabbitMQ (`3-management`) | Hỗ trợ Direct Exchange, Durable Queue, Persistent Message, Manual ACK, Retry TTL & DLX/DLQ, có Management UI |
| **Demo Dashboard** | HTML5 + Tailwind CDN + Vanilla JS | Phục vụ tĩnh trực tiếp từ `academic-service` (port `8001`), không cần bước build React/Node, tránh CORS |
| **Containerization** | Docker & Docker Compose (6 container) | Đóng gói đồng nhất, chạy 1 lệnh, mô phỏng tắt/bật từng thành phần chính xác |
| **Testing & Benchmark** | `pytest`, Python `asyncio`, `matplotlib` | Kiểm thử tích hợp tự động, đo p50/p95/Success Rate và vẽ 5 biểu đồ độ phân giải cao |

---

## 3. Kiến trúc 6 Container (Tổng quan)

Hệ thống được thiết kế tách biệt 6 container để mô phỏng trung thực mọi kịch bản lỗi (đặc biệt tách `finance-api` và `finance-consumer` nhằm tránh làm sập REST API điều khiển khi mô phỏng crash trước ACK):

1. `academic-service` (port `8001`): REST Client (Sync), RabbitMQ Publisher (Async), Monitor API (`/monitor/*`) và phục vụ tĩnh Demo Dashboard (`/`).
2. `finance-api` (port `8002`): Tiếp nhận `POST /api/tuition` (Sync) và API cấu hình động (`delay_ms`, `crash_mode`, `idempotency_enabled`).
3. `finance-consumer`: Worker độc lập tiêu thụ queue RabbitMQ (`manual_ack`, `prefetch=1`, Retry/DLQ, Idempotency).
4. `rabbitmq` (port `5672` / UI `15672`): Message Broker cố định `hostname: rabbitmq` và named volume lưu bền vững Mnesia.
5. `academic-db`: PostgreSQL lưu `tuition_requests` và trạng thái/độ trễ phía gửi.
6. `finance-db`: PostgreSQL lưu `tuition_invoices`, `processed_requests` (khóa lũy đẳng), `finance_processing_logs` và `finance_runtime_config`.

---

## 4. Phân công Thành viên (Nhóm 05)

| Thành viên | Vai trò chính | Trọng tâm kỹ thuật |
| :--- | :--- | :--- |
| **Linh** | System Architect & Academic Service | Kiến trúc 6 container, Docker Compose, DB Schema, Academic FastAPI (Sync/Async/Publisher Confirms), OpenAPI, Chương 3, 6 & Phụ lục |
| **Phúc** | Middleware RabbitMQ & Finance Service | RabbitMQ Persistence/DLX/DLQ/Retry, `finance-api` & `finance-consumer`, Manual ACK, Crash-before-ACK chống crash-loop, Idempotency, Chương 5, Live Demo |
| **Đức** | Dashboard, QA Testing, Benchmark & Báo cáo | Tech Stack & Git rules, Monorepo, Monitor API (`/monitor/overview`, Reset, Export CSV), Dashboard, `pytest`, Benchmark 150 req, 5 biểu đồ, Báo cáo & Slide |

---

## 5. Cấu trúc thư mục Monorepo (`G2-01`)

```text
BTL-NMTHHT-NHOM05/
├── academic-service/
│   ├── app/                  # FastAPI Academic Service (Linh: Sync/Async; Đức: /monitor/*)
│   └── static/dashboard/     # Demo Dashboard HTML/Tailwind CDN/Vanilla JS (Đức)
├── finance-service/
│   └── app/                  # Codebase dùng chung cho finance-api & finance-consumer (Phúc)
├── shared/                   # Module dùng chung (logger.py JSON Structured Logging - Linh)
├── infra/
│   ├── postgres/             # init_academic.sql & init_finance.sql (Linh)
│   └── rabbitmq/             # rabbitmq.conf & definitions.json (Phúc)
├── scripts/
│   └── benchmark/            # Script benchmark asyncio, vẽ 5 biểu đồ & check_env.sh (Đức)
├── tests/
│   └── integration/          # Bộ kiểm thử tích hợp tự động pytest (Đức)
├── docs/
│   ├── theory/               # Cơ sở lý thuyết (Đức: G1-02; Phúc: G1-03)
│   ├── architecture/         # Đặc tả API, RabbitMQ topology, metrics & logging (Linh/Phúc)
│   ├── diagrams/             # Architecture Diagram (Linh) & 5 Sequence Diagrams (Đức)
│   ├── openapi/              # File openapi-academic.yaml & openapi-finance.yaml (Linh)
│   ├── evidence/             # CSV, ảnh chụp & 5 biểu đồ 8 kịch bản thực nghiệm (Cả nhóm)
│   ├── report/               # Báo cáo học thuật .docx & .pdf (Cả nhóm)
│   ├── slides/               # Bộ slide thuyết trình (Đức)
│   └── demo/                 # Kịch bản Live Demo, Video backup, QA phản biện (Phúc/Cả nhóm)
├── .github/                  # PR template & quy chuẩn review
├── CONTRIBUTING.md           # Quy ước Git, Branching, Commit & Review Rules
├── KE_HOACH.md               # Kế hoạch 58 đầu việc & 15 Checklist kỹ thuật
└── README.md
```

---

## 6. Tài liệu quản trị dự án

- **Kế hoạch tổng thể & 15 Checklist kỹ thuật:** [KE_HOACH.md](./KE_HOACH.md)
- **Quy ước Git, Branching, Commit & Review Rules:** [CONTRIBUTING.md](./CONTRIBUTING.md)

> *Hướng dẫn khởi chạy 1 lệnh (`docker compose up -d --build`) và các URL thực nghiệm sẽ được cập nhật chi tiết sau khi hoàn tất Giai đoạn 2 (Hạ tầng & Môi trường).*
