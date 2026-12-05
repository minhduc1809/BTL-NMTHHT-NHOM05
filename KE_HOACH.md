# KẾ HOẠCH THỰC HIỆN ĐỒ ÁN CHỦ ĐỀ 06 — NHÓM 05

> **Đề tài:** Tích hợp Đồng bộ (REST API) & Bất đồng bộ (RabbitMQ) — Bài toán Academic ↔ Finance  
> **Môn học:** Nhập môn Tích hợp Hệ thống (NMTHHT)  
> **Quy mô nhóm:** 3 thành viên (Linh, Phúc, Đức)  
> **Tổng khối lượng:** 58 đầu việc / 6 giai đoạn / 15 hạng mục Checklist Kỹ thuật & Bẫy Demo

---

## 1. Tổng quan Phân công & Tiến độ

### 1.1. Định nghĩa Vai trò & Phạm vi Trách nhiệm

| Thành viên | Vai trò chính | Phạm vi trách nhiệm & Trọng tâm kỹ thuật |
| :--- | :--- | :--- |
| **Linh** | System Architect & Academic Service | Kiến trúc 6 container, Docker Compose, DB Schema, Academic FastAPI (Sync/Async/Publisher Confirms), OpenAPI, Chương 3, Chương 6 & Phụ lục kỹ thuật |
| **Phúc** | Middleware RabbitMQ & Finance Service | Cấu hình RabbitMQ Persistence (hostname cố định, volume, DLX/DLQ, Retry Queue), tách `finance-api` & `finance-consumer`, Manual ACK, Crash-before-ACK chống lặp vô hạn, bật/tắt Idempotency, Chương 5, Kịch bản Live Demo & Video Backup |
| **Đức** | Dashboard, QA Testing, Benchmark & Báo cáo | Chốt Tech Stack & Monorepo Git, API Monitor (`/monitor/overview` fallback, Reset 1-Click, Export CSV), Dashboard HTML/Tailwind/JS, kiểm thử tự động `pytest`, script benchmark 150 req, bộ 5 biểu đồ `matplotlib`, biên tập Báo cáo học thuật & thiết kế Slide |

### 1.2. Thống kê Khối lượng Công việc theo Người phụ trách

| Người phụ trách | Vai trò chính | Số đầu việc phụ trách | Số việc hỗ trợ / Review | Số việc ưu tiên Cao | Hoàn thành | Tỷ lệ |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: |
| **Linh** | System Architect & Academic Service | 18 | 23 | 12 | 18 | 100,0% |
| **Phúc** | Middleware RabbitMQ & Finance Service | 18 | 17 | 16 | 18 | 100,0% |
| **Đức** | Dashboard, QA Testing, Benchmark & Báo cáo | 18 | 12 | 15 | 18 | 100,0% |
| **Cả nhóm** | Đầu việc chung & Phối hợp nhóm | 4 | 6 | 4 | 4 | 100,0% |
| **Tổng cộng** | **Toàn bộ dự án** | **58** | **58** | **47** | **58** | **100,0%** |

### 1.3. Thống kê Tiến độ theo Giai đoạn Dự án

| Giai đoạn | Tổng đầu việc | Chưa bắt đầu | Đang làm | Đang review | Hoàn thành | % Tiến độ |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **Giai đoạn 1:** Lý thuyết & Thiết kế | 10 | 0 | 0 | 0 | 10 | 100,0% |
| **Giai đoạn 2:** Hạ tầng & Môi trường | 7 | 0 | 0 | 0 | 7 | 100,0% |
| **Giai đoạn 3:** Lập trình tích hợp | 15 | 0 | 0 | 0 | 15 | 100,0% |
| **Giai đoạn 4:** Dashboard & Thực nghiệm | 13 | 0 | 0 | 0 | 13 | 100,0% |
| **Giai đoạn 5:** Báo cáo học thuật | 7 | 0 | 0 | 0 | 7 | 100,0% |
| **Giai đoạn 6:** Slide & Bảo vệ | 6 | 0 | 0 | 0 | 6 | 100,0% |
| **Tổng cộng** | **58** | **0** | **0** | **0** | **58** | **100,0%** |

---

## 2. Kế hoạch Chi tiết theo 6 Giai đoạn (58 Đầu việc)

### Giai đoạn 1: Lý thuyết & Thiết kế (`G1-01` → `G1-10`)

| Trạng thái | Mã CV | Đầu việc cụ thể | Mô tả chi tiết & Yêu cầu kỹ thuật | Phụ trách | Hỗ trợ / Review | Cách tận dụng AI | Đầu ra cần nộp | Ưu tiên |
| :---: | :---: | :--- | :--- | :---: | :---: | :--- | :--- | :---: |
| [x] | `G1-01` | Chốt Tech Stack chuẩn hóa & quy ước Git | Chốt Python FastAPI (`aio-pika`, `httpx`, `asyncpg`), PostgreSQL, RabbitMQ, HTML/Tailwind/Vanilla JS (không dựng bộ build React); thống nhất quy ước branch/commit GitHub | Đức | Cả nhóm | Nhờ AI sinh template `README`, `.gitignore` và quy ước commit | Repo GitHub + file `README` chuẩn | Cao |
| [x] | `G1-02` | Nghiên cứu lý thuyết Middleware & Đồng bộ/Bất đồng bộ | Tổng hợp khái niệm Middleware, Request-Response, Message-Oriented Middleware (MOM), lợi ích tách rời hệ thống (Decoupling) | Đức | Linh | Dùng AI tóm tắt tài liệu chuẩn Enterprise Integration Patterns | Tài liệu nháp phần Cơ sở lý thuyết | Cao |
| [x] | `G1-03` | Phân tích 5 thuộc tính chất lượng hệ thống | Trình bày sâu: Tính sẵn sàng, Xác nhận xử lý (ACK/Confirms), Lưu bền vững, Tính nhất quán (Strong vs Eventual), Xử lý lỗi (Timeout/Retry/DLQ) | Phúc | Đức | Nhờ AI lấy ví dụ thực tế so sánh Strong vs Eventual Consistency | Bản phân tích 5 tiêu chí kèm bảng so sánh | Cao |
| [x] | `G1-04` | Thiết kế kiến trúc tổng thể 6 container | Thiết kế luồng Sync/Async với 6 container: `academic-service` (kiêm phục vụ Dashboard tĩnh tránh CORS), `finance-api`, `finance-consumer`, `rabbitmq`, `academic-db`, `finance-db` | Linh | Phúc | Dùng AI sinh mã Mermaid cho sơ đồ kiến trúc 6 container | Sơ đồ Architecture Diagram (PNG/SVG) | Cao |
| [x] | `G1-05` | Thiết kế hợp đồng API & chuẩn xuất OpenAPI từ FastAPI | Định nghĩa Pydantic schema payload, HTTP status code, timeout cho `POST /api/tuition` & API điều khiển; dùng FastAPI tự sinh OpenAPI 3.0 thay vì viết tay | Linh | Phúc | Dùng AI sinh Pydantic models kèm ví dụ payload chuẩn | File `schemas.py` + tài liệu đặc tả API | Cao |
| [x] | `G1-06` | Thiết kế Message Schema & RabbitMQ Topology đầy đủ | Chốt JSON message (`request_id`, `student_id`, `semester`, `amount`, `sent_at` UTC), Direct Exchange, Main Queue, Retry Queue (TTL/`x-death`), DLX & `tuition.dlq` | Phúc | Linh | Nhờ AI rà soát topology tránh vòng lặp vô hạn giữa Retry và DLQ | Tài liệu `rabbitmq-topology.md` | Cao |
| [x] | `G1-07` | Thiết kế DB Schema hỗ trợ bật/tắt Idempotency linh hoạt | Bỏ `UNIQUE` cứng trên `tuition_invoices`; tách bảng khóa riêng `processed_requests` (`request_id` PK), bảng `finance_processing_logs` (lưu cờ `redelivered`) và bảng `finance_runtime_config` (lưu cờ cấu hình bền vững trong DB) | Linh | Phúc | Dùng AI sinh script SQL DDL PostgreSQL chuẩn có index tối ưu | File `init_academic.sql` & `init_finance.sql` | Cao |
| [x] | `G1-08` | Chuẩn hóa Múi giờ UTC, Correlation ID & 4 chỉ số độ trễ | Quy định dùng `TIMESTAMPTZ` (UTC ISO-8601 độ chính xác ms) chống lệch giờ +7; gắn `request_id` xuyên suốt log; định nghĩa 4 chỉ số: API Response Time, Queue Wait Time, Processing Time, E2E Latency | Linh | Đức | Nhờ AI rà soát công thức tính 4 mốc thời gian không bị âm/lệch | Tài liệu `metrics-and-logging-spec.md` | Cao |
| [x] | `G1-09` | Vẽ 5 Sơ đồ tuần tự (Sequence Diagrams) | Vẽ luồng: (1) Sync bình thường, (2) Sync khi Finance sập/retry, (3) Async khi Finance sập/bật lại, (4) Async crash trước ACK + Idempotency, (5) Poison Message đẩy sang DLQ | Đức | Linh | Dùng AI sinh mã Mermaid Sequence Diagram sắc nét | 5 ảnh Sequence Diagram chuẩn báo cáo | Trung bình |
| [x] | `G1-10` | Rà soát, lập Ma trận bám sát đề bài & Design Freeze | Đối chiếu 100% yêu cầu Chủ đề 06 với bản thiết kế để chốt schema, API, topology trước khi lập trình | Cả nhóm | Cả nhóm | Dùng AI kiểm tra lỗ hổng logic toàn bộ thiết kế Giai đoạn 1 | Biên bản chốt thiết kế + Ma trận yêu cầu | Cao |

---

### Giai đoạn 2: Hạ tầng & Môi trường (`G2-01` → `G2-07`)

| Trạng thái | Mã CV | Đầu việc cụ thể | Mô tả chi tiết & Yêu cầu kỹ thuật | Phụ trách | Hỗ trợ / Review | Cách tận dụng AI | Đầu ra cần nộp | Ưu tiên |
| :---: | :---: | :--- | :--- | :---: | :---: | :--- | :--- | :---: |
| [x] | `G2-01` | Khởi tạo cấu trúc thư mục Monorepo chuẩn Python | Tạo khung dự án gồm `academic-service/` (kèm `static/dashboard`), `finance-service/` (chung codebase cho api & consumer), `scripts/`, `docs/` | Đức | Linh | Nhờ AI gợi ý cấu trúc Monorepo gọn sạch cho FastAPI | Cây thư mục chuẩn trên nhánh `main` | Cao |
| [x] | `G2-02` | Viết `docker-compose.yml` tách 6 container chuẩn thực chiến | Định nghĩa 6 container: `academic-service`, `finance-api`, `finance-consumer` (`restart: always`), `rabbitmq` (cố định `hostname: rabbitmq` & `RABBITMQ_NODENAME=rabbit@rabbitmq`), `academic-db`, `finance-db` | Linh | Phúc | Dùng AI sinh `docker-compose.yml` kèm healthcheck và named volumes | File `docker-compose.yml` chạy ổn định | Cao |
| [x] | `G2-03` | Cấu hình RabbitMQ Persistence, Healthcheck & Management UI | Mở port `5672`/`15672`, gắn volume `rabbitmq_data:/var/lib/rabbitmq`, khai báo `rabbitmq.conf`/`definitions.json` và healthcheck `rabbitmq-diagnostics ping` | Phúc | Linh | Nhờ AI viết cấu hình `definitions.json` và kiểm tra quyền volume | RabbitMQ UI truy cập được + Volume bền vững | Cao |
| [x] | `G2-04` | Cấu hình khởi tạo tự động 2 PostgreSQL DB & Healthcheck | Gắn `init_academic.sql` và `init_finance.sql` (dùng `TIMESTAMPTZ`, khởi tạo sẵn giá trị mặc định cho `finance_runtime_config`), thêm healthcheck `pg_isready` | Linh | Phúc | Dùng AI kiểm tra lỗi encoding UTF-8 và thứ tự chạy init SQL | 2 DB tự khởi tạo sạch sẽ, sẵn sàng kết nối | Trung bình |
| [x] | `G2-05` | Viết Dockerfile Python slim & cấu hình startup chống race condition | Tạo Dockerfile tối ưu cache layer cho Academic & Finance (1 image dùng chung 2 lệnh chạy `finance-api` và `finance-consumer`), cấu hình `depends_on` `condition: service_healthy` | Phúc | Linh | Dùng AI tối ưu Dockerfile nhẹ và tạo file `.env.example` | 2 file `Dockerfile` + `.env.example` | Trung bình |
| [x] | `G2-06` | Xây dựng module JSON Structured Logging dùng chung | Chuẩn hóa log JSON ra stdout gồm `timestamp` UTC, `service_name`, `request_id`, `event` để dễ truy vết chéo container khi debug & demo | Linh | Phúc | Dùng AI viết formatter Python logging xuất JSON gọn nhẹ | Module `logger.py` dùng chung 2 service | Trung bình |
| [x] | `G2-07` | Kiểm thử hạ tầng & khởi động 1 lệnh (Smoke Test) | Chạy `docker compose up -d --build` trên máy cả 3 thành viên, xác nhận 6/6 container healthy và kết nối mạng nội bộ thông suốt | Đức | Linh | Nhờ AI viết script bash kiểm tra healthcheck tự động | Script `check_env.sh` báo xanh 6/6 container | Cao |

---

### Giai đoạn 3: Lập trình tích hợp (`G3-01` → `G3-15`)

| Trạng thái | Mã CV | Đầu việc cụ thể | Mô tả chi tiết & Yêu cầu kỹ thuật | Phụ trách | Hỗ trợ / Review | Cách tận dụng AI | Đầu ra cần nộp | Ưu tiên |
| :---: | :---: | :--- | :--- | :---: | :---: | :--- | :--- | :---: |
| [x] | `G3-01` | Dựng khung Academic Service (FastAPI) & kết nối `academic_db` | Khởi tạo FastAPI, `asyncpg`/SQLAlchemy lưu `tuition_requests` kèm `request_id` (UUID) và `sent_at` UTC, mount static phục vụ Dashboard tại `/` | Linh | Đức | Dùng AI sinh boilerplate FastAPI async và tầng repository DB | Service Academic chạy ổn định ở port `8001` | Cao |
| [x] | `G3-02` | Code nhánh Đồng bộ (REST) kèm Timeout & tùy chọn Sync Retry | Dùng `httpx` gọi `POST http://finance-api:8002/api/tuition` (timeout 3s), bổ sung tùy chọn bật/tắt `sync_retry` (tối đa 2 lần) để so sánh công bằng, lưu `response_received_at` | Linh | Phúc | Nhờ AI viết `httpx.AsyncClient` có bắt riêng lỗi Timeout/ConnectError | Endpoint `POST /academic/tuition/sync` | Cao |
| [x] | `G3-03` | Code xử lý lỗi & ghi nhận trạng thái nhánh Đồng bộ | Phân loại và lưu chi tiết vào `academic_db`: `COMPLETED`, `TIMEOUT`, `CONNECTION_REFUSED`, `HTTP_5XX` kèm `api_response_time_ms` | Linh | Đức | Dùng AI chuẩn hóa bảng mã lỗi và thông điệp dễ hiểu trên UI | Log trạng thái đồng bộ ghi đầy đủ vào DB | Cao |
| [x] | `G3-04` | Code nhánh Bất đồng bộ (Academic Publisher dùng `connect_robust`) | Dùng `aio-pika` `connect_robust` tự kết nối lại khi RabbitMQ restart, khai báo durable Exchange/Queue, gửi message `delivery_mode=2`, `mandatory=True` | Linh | Phúc | Dùng AI sinh RabbitMQ Publisher dùng chung channel pool ổn định | Endpoint `POST /academic/tuition/async` | Cao |
| [x] | `G3-05` | Bật Publisher Confirms & xử lý ngoại lệ khi RabbitMQ gián đoạn | Chờ xác nhận Broker trước khi cập nhật `QUEUED`; nếu RabbitMQ tắt hoặc unroutable thì cập nhật `PUBLISH_FAILED` và trả HTTP 503 rõ ràng | Linh | Phúc | Nhờ AI kiểm tra xử lý `publisher_confirms` trong `aio-pika` | Publisher đảm bảo an toàn gửi tin & bắt lỗi Broker | Cao |
| [x] | `G3-06` | Dựng khung Finance API (FastAPI) & API cấu hình động | Khởi tạo container `finance-api` kết nối `finance_db`, viết endpoint đọc/cập nhật bảng `finance_runtime_config` (`delay_ms`, `crash_mode`, `idempotency_enabled`) | Phúc | Linh | Dùng AI sinh CRUD cấu hình lưu DB giúp giữ cờ khi consumer restart | Service `finance-api` chạy ổn định ở port `8002` | Cao |
| [x] | `G3-07` | Code REST Endpoint `POST /api/tuition` phía Finance API | Tiếp nhận yêu cầu đồng bộ, kiểm tra dữ liệu hợp lệ (`amount > 0`), áp dụng `artificial_delay_ms` từ DB để mô phỏng xử lý, lưu `tuition_invoices` + log | Phúc | Linh | Dùng AI thêm logic đo chính xác `received_at` và `processed_at` UTC | Endpoint `POST /api/tuition` hoạt động chuẩn | Cao |
| [x] | `G3-08` | Code Finance Consumer (`connect_robust`, Manual ACK & `Prefetch=1`) | Worker riêng trên container `finance-consumer` dùng `aio-pika` `connect_robust`, `auto_ack=False`, `prefetch_count=1`; chỉ gọi `message.ack()` sau khi commit DB | Phúc | Linh | Dùng AI kiểm tra luồng `try/except` bảo đảm không rò rỉ Unacked | Worker `finance-consumer` tiêu thụ hàng đợi ổn định | Cao |
| [x] | `G3-09` | Phân luồng lỗi: Retry Queue (lỗi tạm) vs DLX/DLQ (Poison Message) | Dữ liệu sai (`amount <= 0`, lỗi JSON) gọi `nack(requeue=False)` đẩy thẳng vào `tuition.dlq`; lỗi tạm thời (DB bận giả lập) thử lại qua Retry Queue tối đa 3 lần trước khi sang DLQ | Phúc | Linh | Nhờ AI sinh cấu hình `x-dead-letter-exchange` và đếm header `x-death` | Queue `tuition.dlq` và `tuition.retry` hoạt động chuẩn | Cao |
| [x] | `G3-10` | Cài đặt cơ chế Crash-Before-ACK thông minh (chống crash-loop) | Khi cờ `simulate_crash_before_ack=true` trong DB VÀ `message.redelivered == False`: lưu xong hóa đơn vào DB rồi thoát tiến trình `os._exit(1)` trước ACK; lần `redelivered=True` chạy tiếp bình thường | Phúc | Đức | Nhờ AI rà soát điều kiện `redelivered` tránh consumer crash vô tận | Cơ chế mô phỏng lặp thông điệp chạy mượt, không treo | Cao |
| [x] | `G3-11` | Cài đặt cơ chế bật/tắt Idempotency linh hoạt qua `processed_requests` | Trong cùng 1 DB transaction: khi bật Idempotency thì `INSERT processed_requests ON CONFLICT DO NOTHING` (trùng → ghi log `DUPLICATE_SKIPPED` & ACK); khi tắt → bỏ qua bảng khóa để tạo 2 hóa đơn trùng | Phúc | Linh | Dùng AI viết transaction PostgreSQL an toàn chống race condition | Chặn lặp 100% khi bật, tạo 2 dòng trực quan khi tắt | Cao |
| [x] | `G3-12` | Viết API `/monitor/overview` với timeout 0.4s & Graceful Fallback | Ghép log `academic_db` + `finance-api` (timeout 0.4s) + RabbitMQ HTTP API `:15672` (timeout 0.4s); khi Finance sập vẫn trả HTTP 200 kèm `sent_at`, chỉ số Ready/Unacked/DLQ và cờ `finance_online: false` | Đức | Linh | Dùng AI viết `asyncio.gather(..., return_exceptions=True)` chống treo | API `/monitor/overview` không bao giờ lỗi 500 khi demo | Cao |
| [x] | `G3-13` | Viết API Reset môi trường 1-Click (`/monitor/reset`) & Export CSV | Hỗ trợ xóa sạch dữ liệu 2 DB và purge các queue RabbitMQ qua 1 lệnh để chạy lại demo sạch sẽ + endpoint tải file CSV toàn bộ số liệu đo được | Đức | Linh | Dùng AI viết endpoint gọi RabbitMQ purge API và xuất `StreamingResponse` CSV | API `POST /monitor/reset` & `GET /monitor/export.csv` | Trung bình |
| [x] | `G3-14` | Xuất đặc tả OpenAPI tự động & kiểm tra Swagger UI | Trích xuất file `openapi.yaml`/`json` trực tiếp từ FastAPI `/openapi.json` trong 1 dòng lệnh cho cả Academic và Finance | Linh | Phúc | Dùng AI viết script xuất YAML sạch từ `/openapi.json` | File `docs/openapi-academic.yaml` & `openapi-finance.yaml` | Trung bình |
| [x] | `G3-15` | Viết bộ kiểm thử tích hợp tự động (`pytest`) | Viết test tự động kiểm chứng Happy Path Sync/Async, DLQ routing, Idempotency ON/OFF và fallback `/monitor/overview` trước khi chạy benchmark | Đức | Phúc | Dùng AI sinh bộ test `pytest` chạy qua `httpx` và DB | Bộ test `tests/integration/` đạt pass 100% | Trung bình |

---

### Giai đoạn 4: Dashboard & Thực nghiệm (`G4-01` → `G4-13`)

| Trạng thái | Mã CV | Đầu việc cụ thể | Mô tả chi tiết & Yêu cầu kỹ thuật | Phụ trách | Hỗ trợ / Review | Cách tận dụng AI | Đầu ra cần nộp | Ưu tiên |
| :---: | :---: | :--- | :--- | :---: | :---: | :--- | :--- | :---: |
| [x] | `G4-01` | Dựng Demo Dashboard (HTML + Tailwind CDN + Vanilla JS) | Giao diện gọn nhẹ phục vụ trực tiếp trên Academic: Form gửi Sync/Async (đơn/batch 20), nút bắn tin lỗi test DLQ, công tắc Crash/Idempotency/Delay/SyncRetry, nút Reset & Export CSV | Đức | Linh | Dùng AI sinh giao diện Dashboard hiện đại, phản hồi mượt | Web Dashboard chạy trực tiếp tại `http://localhost:8001` | Cao |
| [x] | `G4-02` | Hiển thị bảng log thời gian thực, đèn trạng thái & 4 chỉ số độ trễ | Auto-polling 1s gọi `/monitor/overview`: đèn xanh/đỏ Finance API, số Consumer, bộ đếm Ready/Unacked/DLQ, bảng log live hiển thị API Response Time, Queue Wait, Processing Time, E2E Latency | Đức | Linh | Dùng AI code bảng tự cập nhật và tô màu thẻ trạng thái trực quan | Bảng theo dõi live trên Dashboard | Cao |
| [x] | `G4-03` | Viết script Benchmark tự động (Python `asyncio` / `k6`) | Tự động hóa các bài test tuần tự và song song, tính toán Avg, Min, Max, P50, P95, Success Rate và xuất file CSV công bằng giữa Sync và Async | Đức | Phúc | Dùng AI viết script benchmark `asyncio` xuất bảng thống kê | Bộ script trong thư mục `scripts/benchmark/` | Cao |
| [x] | `G4-04` | Thực nghiệm Kịch bản 1: Hoạt động bình thường (Baseline) | Gửi 20 req Sync & 20 req Async (delay giả lập 300ms); so sánh API Response Time vs E2E Latency và phân rã Queue Wait Time | Đức | Linh | Dùng AI phân tích bảng thống kê p50/p95 từ file CSV | File `test1_normal.csv` + ảnh chụp Dashboard | Cao |
| [x] | `G4-05` | Thực nghiệm Kịch bản 2: Finance gián đoạn & khôi phục | Tắt cả 2 container (`docker stop finance-api finance-consumer`) → gửi 10 Sync (lỗi 10/10) & 10 Async (`QUEUED` 10/10, Dashboard vẫn chạy hiển thị `finance_online: false`, Ready: 10) → bật lại cả 2 → xử lý đủ 10/10 | Phúc | Đức | Dùng AI soạn danh sách lệnh tái lập chuẩn từng bước | File `test2_downtime.csv` + ảnh Dashboard & RabbitMQ UI | Cao |
| [x] | `G4-06` | Thực nghiệm Kịch bản 3: Khởi động lại RabbitMQ (Persistence) | Khi đang có 10 message Ready (Finance đang tắt), chạy `docker restart rabbitmq` → chứng minh nhờ hostname cố định + volume + durable + `delivery_mode=2`, 10 tin nhắn vẫn còn nguyên và consumer tự kết nối lại khi bật | Phúc | Linh | Nhờ AI kiểm tra các điều kiện bền vững Mnesia trong Docker | Ảnh chụp trước & sau khi restart RabbitMQ | Cao |
| [x] | `G4-07` | Thực nghiệm Kịch bản 4: Tải đột biến (150 req) & Sync Retry | Bắn đồng thời 150 req vào Sync (có/không retry) và Async; đo tỷ lệ lỗi/timeout, p95 latency và hiệu ứng đệm tải (Load Leveling) của RabbitMQ | Đức | Phúc | Dùng AI viết script tạo tải đồng thời và tổng hợp chỉ số | File `test4_spike_load.csv` + bảng tỷ lệ thành công | Cao |
| [x] | `G4-08` | Thực nghiệm Kịch bản 5: Giả lập lặp thông điệp (Tắt Idempotency) | Bật Crash-before-ACK + Tắt Idempotency → gửi 1 req → `finance-consumer` crash & tự bật lại (`finance-api` vẫn sống) → RabbitMQ gửi lại với `redelivered=true` → chụp bằng chứng 2 hóa đơn trùng trong `tuition_invoices` | Phúc | Đức | Nhờ AI viết câu SQL truy vấn đối chiếu 2 dòng trùng rõ ràng | Ảnh log `redelivered=true` + 2 hóa đơn trùng trong DB | Cao |
| [x] | `G4-09` | Thực nghiệm Kịch bản 6: Chặn lặp bằng Idempotency (Bật Idempotency) | Bật Crash-before-ACK + Bật Idempotency → gửi 1 req → lần `redelivered=true` bị chặn bởi bảng `processed_requests` → chỉ có đúng 1 hóa đơn, log ghi `DUPLICATE_SKIPPED` & ACK sạch queue | Phúc | Linh | Dùng AI đối chiếu log chứng minh tính lũy đẳng tuyệt đối | Ảnh log `DUPLICATE_SKIPPED` + DB chỉ có 1 hóa đơn | Cao |
| [x] | `G4-10` | Thực nghiệm Kịch bản 7: Kiểm chứng DLX & DLQ với Poison Message | Gửi 2 yêu cầu sai dữ liệu (`amount = -500000`, thiếu `student_id`) xen kẽ 5 yêu cầu hợp lệ → chụp ảnh `tuition.dlq` tăng `Ready = 2` trong khi 5 học phí hợp lệ vẫn xử lý xong không bị tắc nghẽn | Phúc | Đức | Nhờ AI tạo payload mẫu kiểm thử lỗi định dạng & lỗi nghiệp vụ | Ảnh RabbitMQ UI (`tuition.dlq` Ready=2) + log NACK | Cao |
| [x] | `G4-11` | Thực nghiệm Kịch bản 8: Khi chính RabbitMQ gián đoạn (Broker Failure) | Tạm tắt container `rabbitmq` → gửi yêu cầu Async → chứng minh Academic phát hiện lỗi qua Publisher Confirms, ghi `PUBLISH_FAILED` & trả HTTP 503 để thảo luận giải pháp Outbox Pattern | Linh | Phúc | Nhờ AI tổng hợp kịch bản phân tích Single Point of Failure | Ảnh log `PUBLISH_FAILED` + tư liệu cho Chương 5 | Trung bình |
| [x] | `G4-12` | Trực quan hóa dữ liệu & vẽ bộ 5 biểu đồ so sánh | Dùng Python `matplotlib` vẽ 5 biểu đồ độ phân giải cao: (1) Response Time vs E2E, (2) Phân rã Queue Wait vs Processing, (3) Tỷ lệ thành công khi Downtime, (4) Spike Load p95/Success Rate, (5) Có/không Idempotency | Đức | Linh | Dùng AI sinh script Python `matplotlib` xuất PNG 300 DPI đẹp mắt | Bộ 5 biểu đồ PNG sắc nét đưa vào báo cáo & slide | Cao |
| [x] | `G4-13` | Kiểm toán dữ liệu thực nghiệm & đóng băng bộ bằng chứng | Rà soát toàn bộ file CSV, ảnh Dashboard, RabbitMQ UI, log DB của 8 kịch bản bảo đảm số liệu nhất quán 100% trước khi viết báo cáo | Cả nhóm | Cả nhóm | Dùng AI kiểm tra tính nhất quán số liệu chéo giữa các file CSV | Thư mục `docs/evidence/` hoàn chỉnh | Cao |

---

### Giai đoạn 5: Báo cáo học thuật (`G5-01` → `G5-07`)

| Trạng thái | Mã CV | Đầu việc cụ thể | Mô tả chi tiết & Yêu cầu kỹ thuật | Phụ trách | Hỗ trợ / Review | Cách tận dụng AI | Đầu ra cần nộp | Ưu tiên |
| :---: | :---: | :--- | :--- | :---: | :---: | :--- | :--- | :---: |
| [x] | `G5-01` | Viết Chương 1 & 2: Đặt vấn đề và Cơ sở lý thuyết | Trình bày bài toán Academic-Finance, Middleware, Sync/Async, MOM, tính sẵn sàng, xác nhận xử lý, lưu bền vững, tính nhất quán và xử lý lỗi bám sát đề bài | Đức | Linh | Dùng AI rà soát văn phong học thuật, chuẩn hóa thuật ngữ Việt-Anh | Chương 1 & 2 hoàn chỉnh trong báo cáo | Cao |
| [x] | `G5-02` | Viết Chương 3: Thiết kế kiến trúc 6 container & Cấu hình kỹ thuật | Trình bày sơ đồ kiến trúc, 5 Sequence Diagrams, thiết kế tách bảng `processed_requests`, cấu hình RabbitMQ (hostname cố định, durable, `delivery_mode=2`, `manual_ack`, `prefetch=1`, Retry/DLQ) | Linh | Phúc | Dùng AI định dạng trích đoạn cấu hình & bảng schema gọn gàng | Chương 3 hoàn chỉnh kèm sơ đồ & bảng cấu hình | Cao |
| [x] | `G5-03` | Viết Chương 4: Kết quả thực nghiệm & Đánh giá 8 kịch bản | Tổng hợp kết quả 8 kịch bản test, bảng số liệu đo 4 chỉ số thời gian/độ trễ, 5 biểu đồ và ảnh chụp thực tế từ Dashboard & RabbitMQ UI | Đức | Phúc | Nhờ AI hỗ trợ diễn giải sâu ý nghĩa số liệu từ các file CSV | Chương 4 hoàn chỉnh giàu bằng chứng định lượng | Cao |
| [x] | `G5-04` | Viết Chương 5: Thảo luận chuyên sâu (Xử lý lặp, Outbox & Trade-offs) | Phân tích sâu At-least-once delivery, Idempotency, Dual-Write & Transactional Outbox Pattern (từ Kịch bản 8), Quorum Queues, và bảng so sánh đánh đổi 8 tiêu chí Sync vs Async | Phúc | Đức | Dùng AI phản biện lại lập luận để nâng độ sâu học thuật | Chương 5 sắc bén, giải quyết vượt mức yêu cầu đề | Cao |
| [x] | `G5-05` | Viết Chương 6: Kết luận, Khuyến nghị & Tài liệu tham khảo | Tổng kết bài học chọn REST vs RabbitMQ theo ngữ cảnh thực tế, hướng mở rộng (Quorum Queue, OpenTelemetry), trích dẫn chuẩn IEEE/APA | Linh | Đức | Dùng AI chuẩn hóa danh mục tài liệu tham khảo IEEE/APA | Chương 6 + Danh mục tài liệu tham khảo | Trung bình |
| [x] | `G5-06` | Bổ sung Phụ lục kỹ thuật & Ma trận đối chiếu yêu cầu đề | Lập bảng đối chiếu từng yêu cầu của Chủ đề 06 với minh chứng trong code & báo cáo + hướng dẫn tái lập toàn bộ 8 kịch bản thực nghiệm | Linh | Đức | Dùng AI rà soát đối chiếu 1-1 với đề bài giảng viên | Phụ lục A & B hoàn chỉnh cuối báo cáo | Trung bình |
| [x] | `G5-07` | Biên tập, căn chỉnh định dạng & xuất PDF báo cáo hoàn chỉnh | Tạo mục lục tự động, đánh số hình/bảng, kiểm tra chính tả, đảm bảo mọi nhận định đều gắn con số đo thực tế không chung chung | Đức | Cả nhóm | Dùng AI kiểm tra lỗi chính tả và tính nhất quán thuật ngữ | File báo cáo hoàn chỉnh (`.docx` & `.pdf`) | Cao |

---

### Giai đoạn 6: Slide & Bảo vệ (`G6-01` → `G6-06`)

| Trạng thái | Mã CV | Đầu việc cụ thể | Mô tả chi tiết & Yêu cầu kỹ thuật | Phụ trách | Hỗ trợ / Review | Cách tận dụng AI | Đầu ra cần nộp | Ưu tiên |
| :---: | :---: | :--- | :--- | :---: | :---: | :--- | :--- | :---: |
| [x] | `G6-01` | Thiết kế bộ Slide thuyết trình (16-20 slide trực quan) | Tập trung sơ đồ kiến trúc, ảnh RabbitMQ UI, 5 biểu đồ số liệu và bảng đánh đổi; tối giản chữ trên slide | Đức | Linh | Nhờ AI lên dàn ý từng slide và gợi ý bố cục trình bày trực quan | File Slide thuyết trình (PowerPoint/Canva) | Cao |
| [x] | `G6-02` | Soạn kịch bản Live Demo 6 phút kèm Cheat-sheet lệnh Docker | Kịch bản từng bước: Reset sạch → gửi bình thường → tắt 2 container Finance (Dashboard vẫn xanh + Ready tăng) → bật lại → test DLQ → demo lặp & bật Idempotency chặn lặp | Phúc | Linh | Nhờ AI tối ưu thứ tự thao tác tránh khoảng chết lúc chờ | File `demo-script.md` kèm danh sách lệnh copy-paste | Cao |
| [x] | `G6-03` | Quay video Demo dự phòng Full HD (Backup Video) | Quay màn hình toàn bộ quy trình live demo thành công có chú thích mốc sự kiện để xử lý ngay nếu phòng bảo vệ trục trặc máy chiếu/Docker | Phúc | Đức | Nhờ AI viết kịch bản chú thích mốc giây quan trọng trên video | `demo_full.mp4` (4:59, 1080p, 2 slide mở đầu + 11 cảnh, giọng đọc nam + nhạc nền) — nộp tại [Google Drive · Video Demo](https://drive.google.com/drive/folders/1R75f07T4eyv-MnVAMmO7hXM0Plv3I5NM) | Trung bình |
| [x] | `G6-04` | Chuẩn bị bộ 20 câu hỏi phản biện chuyên sâu & đáp án | Bao phủ: Outbox Pattern, At-least-once, Idempotency DB lock vs Redis, fsync/Quorum Queue, Sync Retry vs Async Queue, tách `finance-api`/`consumer`, DLQ replay | Cả nhóm | Cả nhóm | Dùng AI đóng vai giảng viên khó tính đặt câu hỏi xoáy | Tài liệu `QA-phan-bien.md` cả 3 thành viên đều nắm | Cao |
| [x] | `G6-05` | Đóng gói mã nguồn sạch & hoàn thiện `README` chạy 1 lệnh | Dọn file rác, kiểm tra `docker compose up -d` chạy sạch trên máy mới tinh, ghi rõ URL Dashboard, RabbitMQ UI và các lệnh demo trong `README.md` | Linh | Phúc | Dùng AI kiểm tra lại `README.md` từ góc nhìn người chấm bài | Gói mã nguồn sạch (GitHub + file ZIP nộp bài) | Cao |
| [x] | `G6-06` | Tổng duyệt thuyết trình, Demo bấm giờ & Hỏi đáp chéo | Tập nói đủ 3 người, căn thời gian chuẩn quy định, hỏi vặn chéo để ai cũng giải thích trôi chảy cấu hình RabbitMQ và xử lý lặp | Cả nhóm | Cả nhóm | Dùng AI chấm điểm góp ý kịch bản nói và phân bổ thời lượng | Sẵn sàng 100% cho buổi bảo vệ đồ án | Cao |

---

## 3. Checklist Kỹ thuật & Bẫy Demo (`CHK-01` → `CHK-15`)

> **Bắt buộc kiểm chứng toàn bộ 15 hạng mục sau trước khi đóng băng thực nghiệm & bảo vệ đồ án.**

| Trạng thái | Mã chuẩn | Hạng mục | Vấn đề / Bẫy kỹ thuật nếu bỏ sót | Giải pháp áp dụng chuẩn | Liên kết Mã CV | Người kiểm chứng |
| :---: | :---: | :--- | :--- | :--- | :--- | :---: |
| [x] | `CHK-01` | DB & Idempotency (Góp ý #1) | Đặt `UNIQUE(request_id)` cứng lên `tuition_invoices` khiến PostgreSQL chặn luôn ở Kịch bản 5, không tạo được 2 hóa đơn trùng để demo | Bỏ `UNIQUE` cứng trên `tuition_invoices`; tách bảng khóa `processed_requests` (PK) và `finance_processing_logs` (lưu cờ `redelivered`) để bật/tắt Idempotency linh hoạt | `G1-07`, `G3-11`, `G4-08`, `G4-09` | Phúc |
| [x] | `CHK-02` | RabbitMQ Docker (Góp ý #2) | Chỉ gắn Volume mà quên cố định hostname làm Mnesia tạo tên node mới khi recreate container → mất sạch hàng đợi | Bắt buộc cố định `hostname: rabbitmq` và biến `RABBITMQ_NODENAME=rabbit@rabbitmq` kèm named volume trong `docker-compose.yml` | `G2-02`, `G2-03`, `G4-06` | Phúc |
| [x] | `CHK-03` | Tách Container (Góp ý #3) | Gộp REST API và Consumer chung 1 container làm bước crash trước ACK đánh sập luôn cả REST API điều khiển | Tách 2 container `finance-api` và `finance-consumer` (`restart: always`) dùng chung 1 codebase/Dockerfile; lưu cờ cấu hình vào bảng `finance_runtime_config` trong DB | `G2-02`, `G3-06`, `G3-08`, `G3-10` | Linh |
| [x] | `CHK-04` | Dashboard Fallback (Góp ý #4) | API `/monitor/overview` gọi sang Finance không có timeout ngắn & fallback khiến Dashboard treo hoặc lỗi 500 đúng lúc tắt Finance | Đặt timeout ngắn `0.4s` và dùng `asyncio.gather(..., return_exceptions=True)`; khi Finance tắt vẫn trả HTTP 200 kèm log `sent_at`, chỉ số Ready và `finance_online: false` | `G3-12`, `G4-02`, `G4-05` | Đức |
| [x] | `CHK-05` | Kiểm thử DLQ (Góp ý #5) | Dựng DLX/DLQ ở GĐ3 nhưng thiếu kịch bản test cụ thể ở GĐ4 để lấy bằng chứng chụp ảnh báo cáo | Bổ sung Kịch bản 7 (`G4-10`): gửi 2 tin sai dữ liệu (`amount=-500000`) xen 5 tin đúng, chụp ảnh `tuition.dlq` tăng `Ready=2` mà hàng đợi chính không tắc | `G3-09`, `G4-10` | Phúc |
| [x] | `CHK-06` | Chốt Tech Stack (Góp ý #6) | Để ngỏ FastAPI/Node và React/Vanilla JS dễ tốn thời gian viết tay OpenAPI và dựng bộ build frontend | Chốt Python FastAPI (tự sinh `openapi.json`/`yaml`) + HTML/Tailwind CDN/Vanilla JS phục vụ tĩnh từ Academic (không lỗi CORS) | `G1-01`, `G1-05`, `G3-14`, `G4-01` | Đức |
| [x] | `CHK-07` | Chống Crash-Loop (Bổ sung #1) | Lưu cờ `simulate_crash_before_ack=true` trong DB nhưng không kiểm tra `redelivered` khiến Consumer crash vô hạn mỗi lần bật lại | Chỉ cho phép `os._exit(1)` trước ACK khi `simulate_crash_before_ack=true` VÀ `message.redelivered == False`; lần `redelivered=True` chạy tiếp bình thường | `G3-10`, `G4-08`, `G4-09` | Phúc |
| [x] | `CHK-08` | Múi giờ & Độ trễ (Bổ sung #2) | Lệch múi giờ (+7 vs UTC) hoặc mất mili-giây làm hiệu `processed_at - sent_at` bị âm hoặc sai số lớn | Chuẩn hóa toàn bộ DB dùng `TIMESTAMPTZ` (UTC ISO-8601 ms); phân rã rõ 4 chỉ số: API Response Time, Queue Wait Time, Processing Time, E2E Latency | `G1-08`, `G2-04`, `G4-02`, `G4-04` | Linh |
| [x] | `CHK-09` | Auto-Reconnect (Bổ sung #3) | Container ứng dụng khởi động trước khi RabbitMQ/DB sẵn sàng hoặc mất kết nối vĩnh viễn sau khi restart RabbitMQ | Thêm healthcheck + `depends_on` `condition: service_healthy` trong Docker Compose; dùng `aio_pika.connect_robust` cho cả Publisher và Consumer | `G2-02`, `G2-05`, `G3-04`, `G3-08` | Phúc |
| [x] | `CHK-10` | Broker Failure (Bổ sung #4) | Chưa xử lý & thực nghiệm tình huống chính RabbitMQ bị tắt hoặc tin nhắn sai Routing Key (unroutable) | Bật `mandatory=True` + Publisher Confirms, bắt lỗi Broker trả HTTP 503/`PUBLISH_FAILED` và thêm Kịch bản 8 làm cơ sở phân tích Transactional Outbox Pattern | `G3-04`, `G3-05`, `G4-11`, `G5-04` | Linh |
| [x] | `CHK-11` | Retry vs Poison (Bổ sung #5) | Gộp chung mọi lỗi ném thẳng vào DLQ chưa thể hiện sự khác biệt giữa lỗi tạm thời (mạng/DB bận) và lỗi dữ liệu hỏng | Phân tách luồng: lỗi dữ liệu sai đẩy thẳng DLQ (`nack requeue=False`); lỗi tạm thời thử lại qua Retry Queue tối đa 3 lần (đếm `x-death`) rồi mới sang DLQ | `G1-06`, `G3-09`, `G4-10` | Phúc |
| [x] | `CHK-12` | Reset 1-Click & CSV (Bổ sung #6) | Dữ liệu cũ từ bài test trước làm rối màn hình Dashboard khi giảng viên yêu cầu chạy lại kịch bản lúc bảo vệ | Xây dựng API & nút Reset 1-Click (`/monitor/reset`) xóa sạch 2 DB + purge queue RabbitMQ, kèm nút Export CSV xuất thẳng số liệu | `G3-13`, `G4-01`, `G6-02` | Đức |
| [x] | `CHK-13` | Sync Retry công bằng (Bổ sung #7) | Giảng viên hỏi vặn *"Sao bên REST không thử Retry vài lần trước khi báo lỗi?"* | Thêm tùy chọn bật/tắt `sync_retry` (2 lần) ở Academic để thực nghiệm chứng minh Sync Retry vẫn thất bại khi downtime dài và làm tăng nghẽn luồng | `G3-02`, `G4-07`, `G5-04` | Đức |
| [x] | `CHK-14` | Correlation ID Log (Bổ sung #8) | Khó truy vết 1 yêu cầu học phí xuyên qua 3 container (Academic, Finance API, Consumer) khi gỡ lỗi hoặc chiếu terminal | Chuẩn hóa JSON Structured Logging gắn `request_id` đồng nhất trên mọi dòng log ở tất cả các container | `G1-08`, `G2-06` | Linh |
| [x] | `CHK-15` | Ma trận đề & Pytest (Bổ sung #9) | Dễ bỏ sót ý nhỏ trong yêu cầu Chủ đề 06 hoặc sửa code phút chót làm hỏng tính năng cũ trước giờ bảo vệ | Xây dựng bộ kiểm thử tự động `pytest` (`G3-15`) và Ma trận đối chiếu 1-1 với đề bài trong Phụ lục báo cáo (`G5-06`) | `G1-10`, `G3-15`, `G5-06` | Đức |
