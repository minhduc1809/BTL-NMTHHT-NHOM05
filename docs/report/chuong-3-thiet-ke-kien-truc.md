# CHƯƠNG 3 — BÁO CÁO HỌC THUẬT CHỦ ĐỀ 06

> **Mã công việc:** `G5-02`  
> **Người phụ trách:** Linh | **Hỗ trợ / Review:** Phúc  
> **Nguồn thiết kế & mã nguồn:** [`01-system-architecture.md`](../architecture/01-system-architecture.md) (`G1-04`), [`02-api-contract.md`](../architecture/02-api-contract.md) (`G1-05`), [`04-rabbitmq-topology.md`](../architecture/04-rabbitmq-topology.md) (`G1-06`), [`03-database-schema.md`](../architecture/03-database-schema.md) (`G1-07`), [`metrics-and-logging-spec.md`](../architecture/metrics-and-logging-spec.md) (`G1-08`), [`02-sequence-diagrams.md`](../diagrams/02-sequence-diagrams.md) (`G1-09`), [`docker-compose.yml`](../../docker-compose.yml) (`G2-02`)  
> **Đề tài:** *So sánh tích hợp đồng bộ và bất đồng bộ thông qua Middleware — Bài toán truyền yêu cầu tạo khoản học phí từ Academic sang Finance*

---

# CHƯƠNG 3. THIẾT KẾ KIẾN TRÚC 6 CONTAINER VÀ CẤU HÌNH KỸ THUẬT

Từ cơ sở lý thuyết ở Chương 2, Chương 3 trình bày chi tiết bản thiết kế kỹ thuật của hệ thống nguyên mẫu đối chứng **Academic ↔ Finance**. Toàn bộ kiến trúc được xây dựng nhằm đảm bảo sự **công bằng về nghiệp vụ** giữa hai kênh tích hợp (cùng bộ dữ liệu đầu vào, cùng độ trễ xử lý giả lập, cùng lược đồ lưu trữ hóa đơn), đồng thời cho phép **bật/tắt linh hoạt từng biến số kỹ thuật** (*Sync Retry*, *Artificial Delay*, *Crash-before-ACK*, *Transient DB Error*, *Idempotency*) ngay trong lúc hệ thống đang vận hành mà không cần biên dịch lại mã nguồn.

---

## 3.1. Kiến trúc tổng thể hệ thống 6 Container

Hệ thống tuân thủ mô hình *Microservices* với cơ sở dữ liệu tách biệt theo từng phân hệ (*Database-per-Service*) `[3]`, đóng gói trên **6 container Docker** giao tiếp qua mạng cầu nối nội bộ `btl_net`:

![Sơ đồ kiến trúc tổng thể 6 container](../diagrams/architecture-6-containers.svg)

*Hình 3.1: Kiến trúc tổng thể 6 container đối chứng tích hợp Đồng bộ (REST API) và Bất đồng bộ (RabbitMQ).*

### Bảng 3.1. Phân bổ trách nhiệm và cấu hình mạng của 6 Container

| Container | Image / Công nghệ | Cổng Host → Container | Vai trò kỹ thuật cốt lõi | Cấu hình độ tin cậy (`docker-compose.yml`) |
| :--- | :--- | :---: | :--- | :--- |
| `academic-service` | Python 3.12-slim / FastAPI, `httpx`, `aio-pika`, `asyncpg` | `8001 → 8001` | Cổng tiếp nhận yêu cầu học phí (`SYNC` & `ASYNC`), API giám sát `/monitor/*` và phục vụ tĩnh Demo Dashboard tại `/` | `depends_on: academic-db (healthy)`; lazy-reconnect RabbitMQ (`N3`) |
| `finance-api` | Python 3.12-slim / FastAPI, `asyncpg` | `8002 → 8002` | Xử lý REST đồng bộ (`POST /api/tuition`), quản lý cấu hình động (`GET/PATCH /api/config`) và truy vấn nhật ký/hóa đơn | `depends_on: finance-db (healthy)`, healthcheck `/health` |
| `finance-consumer` | Cùng image `finance-service` (`python -m app.consumer`) | *(Nội bộ)* | Worker độc lập tiêu thụ `tuition.queue` (`auto_ack=False`, `prefetch_count=1`), phân luồng Retry/DLQ và kiểm tra lũy đẳng | `restart: always`, `depends_on: finance-db, rabbitmq`, healthcheck `/proc` |
| `rabbitmq` | `rabbitmq:3.13-management-alpine` | `5672`, UI `15672` | Message Broker lưu trữ bền vững Mnesia, tự nạp topology từ `definitions.json` | `hostname: rabbitmq`, `RABBITMQ_NODENAME=rabbit@rabbitmq`, volume `rabbitmq_data` |
| `academic-db` | `postgres:16-alpine` | `5433 → 5432` | CSDL độc lập của Đào tạo (`tuition_requests`, `academic_runtime_config`) | Volume `academic_pg_data`, `init_academic.sql`, `pg_isready`, `TZ=UTC` |
| `finance-db` | `postgres:16-alpine` | `5434 → 5432` | CSDL độc lập của Tài chính (`tuition_invoices`, `processed_requests`, `finance_processing_logs`, `finance_runtime_config`) | Volume `finance_pg_data`, `init_finance.sql`, `pg_isready`, `TZ=UTC` |

### Ba quyết định kiến trúc trọng tâm

1. **Tách rời `finance-api` và `finance-consumer` trên cùng một codebase (`CHK-03`):** Trong Kịch bản 5 và 6, tiến trình xử lý thông điệp phải cố ý sập bằng `os._exit(1)` ngay sau khi `COMMIT` CSDL nhưng trước khi gửi `basic.ack`. Nếu gộp chung Consumer chạy ngầm trong cùng tiến trình `uvicorn` của `finance-api`, lệnh `os._exit(1)` sẽ đánh sập luôn cả REST API điều khiển. Việc tách thành 2 container độc lập dùng chung `finance-service/Dockerfile` và chia sẻ cờ cấu hình qua bảng `finance_runtime_config` trong `finance_db` giúp `finance-api` luôn sống khỏe 100% trong khi `finance-consumer` tự động khởi động lại qua chính sách `restart: always`.
2. **Không khóa cứng `academic-service` vào trạng thái khởi động của `rabbitmq`:** `academic-service` chỉ đặt `depends_on` cứng đối với `academic-db` và khởi tạo kết nối RabbitMQ theo cơ chế *lazy-reconnect*, đảm bảo phân hệ Đào tạo và nhánh REST đồng bộ vẫn khởi động và phục vụ bình thường ngay cả khi Broker đang bảo trì (Kịch bản 8).
3. **Phục vụ tĩnh Demo Dashboard cùng nguồn gốc (*Same-Origin*, `CHK-06`):** Giao diện HTML5/Tailwind/Vanilla JS được gắn trực tiếp tại `/` trên `academic-service` (`:8001`), và mọi thao tác đọc/ghi cấu hình Finance đều đi qua proxy nội bộ `/monitor/finance-config`, triệt tiêu hoàn toàn lỗi *CORS* trên trình duyệt.

---

## 3.2. Thiết kế hợp đồng giao tiếp (API Contract & Message Schema)

Toàn bộ hợp đồng dữ liệu giữa `academic-service` và `finance-service` được định nghĩa tập trung bằng Pydantic v2 tại [`shared/schemas.py`](../../shared/schemas.py) và trích xuất tự động ra đặc tả chuẩn OpenAPI 3.1 ([`openapi-academic.yaml`](../openapi/openapi-academic.yaml), [`openapi-finance.yaml`](../openapi/openapi-finance.yaml)) qua công cụ [`scripts/export_openapi.py`](../../scripts/export_openapi.py) `[12]`.

### 3.2.1. Các Endpoint REST cốt lõi

| Phân hệ | Phương thức & Đường dẫn | Vai trò nghiệp vụ | Mã HTTP trả về chuẩn hóa |
| :--- | :--- | :--- | :--- |
| **Academic (`:8001`)** | `POST /academic/tuition/sync` | Tạo khoản học phí theo luồng **Đồng bộ** (`timeout = 3.0s`, hỗ trợ `sync_retry` tối đa `2` lần cho lỗi mạng/timeout/`5xx`, không retry lỗi `4xx`) | `200` (`COMPLETED`), `400` (`HTTP_4XX`), `502` (`HTTP_5XX`), `503` (`CONNECTION_REFUSED`), `504` (`TIMEOUT`) |
| **Academic (`:8001`)** | `POST /academic/tuition/async` | Tạo khoản học phí theo luồng **Bất đồng bộ** qua RabbitMQ (chờ *Publisher Confirm* trong `3.0s`, bật `mandatory=True`) | `202` (`QUEUED`), `503` (`PUBLISH_FAILED` khi Broker tắt hoặc tin unroutable) |
| **Academic (`:8001`)** | `GET /monitor/overview` | Hợp nhất dữ liệu `academic_db` + `finance-api` + RabbitMQ Management API với ngưỡng chờ `0.4s` và cơ chế *Graceful Fallback* | Luôn trả `200 OK` kèm cờ `finance_online`, `rabbitmq_online` và 4 chỉ số độ trễ |
| **Academic (`:8001`)** | `POST /monitor/reset` & `GET /monitor/export.csv` | Xóa sạch 3 hàng đợi RabbitMQ trước (chờ `0.2s`) rồi `TRUNCATE ... RESTART IDENTITY` cả 2 CSDL (có lớp bảo vệ `X-Monitor-Token` hoặc chỉ nhận `Host`/`Origin` cục bộ); xuất CSV UTF-8 có khử *CSV Formula Injection* | `200 OK` (`MonitorResetResponse` / `text/csv`), `401` (thiếu/sai `X-Monitor-Token`), `403` (`Host`/`Origin` lạ ngoài localhost) |
| **Finance (`:8002`)** | `POST /api/tuition` | Tiếp nhận yêu cầu học phí đồng bộ, kiểm tra nghiệp vụ, áp dụng `artificial_delay_ms`, kiểm tra lũy đẳng và ghi hóa đơn | `201` (`CREATED`), `200` (`DUPLICATE_SKIPPED`), `400` (`VALIDATION_REJECTED`), `503` (`TRANSIENT_RETRY`) |
| **Finance (`:8002`)** | `GET / PATCH /api/config` & `POST /api/reset` | Đọc/cập nhật bảng `finance_runtime_config` (`artificial_delay_ms`, `simulate_crash_before_ack`, `idempotency_enabled`, `simulate_transient_db_error`) và làm sạch CSDL | `200 OK` |

### 3.2.2. Cấu trúc Payload Thông điệp chuẩn hóa (`TuitionMessagePayload`)

Mỗi giao dịch được `academic-service` cấp một mã định danh toàn cục `request_id` (`UUID v4`) ngay khi tiếp nhận và truyền đồng nhất trên cả kênh HTTP (body JSON + header `X-Request-ID`) lẫn kênh AMQP (`message_id`, `correlation_id`, `content_type="application/json"`, `delivery_mode=2`):

```json
{
  "request_id": "1a2135d5-7746-417a-bd03-0c44395000a5",
  "student_id": "B22DCCN101",
  "student_name": "Nguyen Van A",
  "semester": "2026-1",
  "credits": 18,
  "amount": "8500000.00",
  "sent_at": "2026-12-04T04:29:04.255Z"
}
```

---

## 3.3. Thiết kế RabbitMQ Topology, Lưu bền vững và Phân luồng lỗi

Cấu hình RabbitMQ được khởi tạo tự động ngay khi Broker khởi chạy thông qua [`infra/rabbitmq/rabbitmq.conf`](../../infra/rabbitmq/rabbitmq.conf) và [`infra/rabbitmq/definitions.json`](../../infra/rabbitmq/definitions.json) với tài khoản dịch vụ phân quyền tối thiểu `tuition_app` (`configure: ^tuition\..*`, `write: ^tuition\.exchange$`, `read: ^tuition\..*`).

### 3.3.1. Topology 2 Exchange – 3 Queue chống vòng lặp vô hạn

| Thành phần AMQP | Loại | Thuộc tính bền vững & Tham số kỹ thuật | Định tuyến (`Source → Routing Key → Destination`) |
| :--- | :---: | :--- | :--- |
| `tuition.exchange` | `direct` | `durable=true`, `auto_delete=false` | Điểm vào chính của `academic-service` và điểm quay vòng sau TTL |
| `tuition.dlx` | `direct` | `durable=true`, `auto_delete=false` | Dead Letter Exchange chuyên trách cách ly thông điệp chết |
| `tuition.queue` | `classic` | `durable=true`, `x-dead-letter-exchange="tuition.dlx"`, `x-dead-letter-routing-key="tuition.dead"` | Nhận từ `tuition.exchange` qua khóa **`tuition.created`** |
| `tuition.retry` | `classic` | `durable=true`, `x-message-ttl=3000`, `x-dead-letter-exchange="tuition.exchange"`, `x-dead-letter-routing-key="tuition.created"` | Nhận từ `tuition.exchange` qua khóa **`tuition.retry`**; tự đẩy về `tuition.queue` sau `3000 ms` |
| `tuition.dlq` | `classic` | `durable=true` | Nhận từ `tuition.dlx` qua khóa **`tuition.dead`** |

### 3.3.2. Năm chốt chặn kỹ thuật đảm bảo không mất và không kẹt tin

1. **Bảo toàn Mnesia qua khởi động lại (`CHK-02`):** RabbitMQ lưu cơ sở dữ liệu Mnesia theo tên node (`rabbit@<hostname>`). Nếu không cố định `hostname: rabbitmq` và `RABBITMQ_NODENAME: rabbit@rabbitmq` trong `docker-compose.yml`, việc tạo lại container sẽ sinh hostname ngẫu nhiên khiến Broker tạo thư mục Mnesia rỗng mới dù đã gắn named volume `rabbitmq_data` `[4]`.
2. **Xác nhận chiều gửi (*Publisher Confirms* & `mandatory=True`, `CHK-10`):** Trong [`rabbitmq_publisher.py`](../../academic-service/app/rabbitmq_publisher.py), channel được mở với `publisher_confirms=True` và `on_return_raises=True`. `academic-service` chỉ cập nhật `QUEUED` sau khi nhận khung `Basic.Ack` từ Broker; nếu Broker tắt hoặc khóa định tuyến không khớp queue nào (`Basic.Return`), hệ thống lập tức ghi `PUBLISH_FAILED` và trả HTTP `503`.
3. **Điều tiết và xác nhận chiều nhận (*Manual ACK* & `prefetch_count=1`, `CHK-09`):** Trong [`consumer.py`](../../finance-service/app/consumer.py), `finance-consumer` đặt `channel.set_qos(prefetch_count=1)` để xử lý tuần tự từng thông điệp và chỉ gọi `await message.ack()` **sau khi** giao dịch PostgreSQL đã `COMMIT` thành công.
4. **Phân tách lỗi độc hại (*Poison Message*) và lỗi tạm thời (*Transient Error*, `CHK-05`, `CHK-11`):**
   - Với thông điệp hỏng định dạng JSON hoặc vi phạm ràng buộc nghiệp vụ (`amount <= 0`, `credits <= 0`, `student_id` rỗng): gọi ngay `await message.nack(requeue=False)` để RabbitMQ chuyển thẳng qua `tuition.dlx` vào `tuition.dlq` (0 lần retry vô ích).
   - Với lỗi tạm thời (`simulate_transient_db_error` hoặc sự cố kết nối CSDL): worker đọc tổng `count` trong mảng header `x-death` (`reason="expired"`, `queue="tuition.retry"`). Nếu `< 3`, worker publish bản tin sang `tuition.retry` (có xác nhận *Publisher Confirm*) rồi mới `ack` bản tin gốc; khi `x-death count >= 3`, worker gọi `nack(requeue=False)` đưa sang `tuition.dlq`, chấm dứt vòng lặp có biên `[1]`, `[4]`.
5. **Tự động khôi phục kết nối và xử lý an toàn khi đóng kênh (`CHK-09`):** Cả chiều gửi (`academic-service`) lẫn chiều nhận (`finance-consumer`) đều kết nối qua `aio_pika.connect_robust` để tự động nối lại sau khi `rabbitmq` khởi động lại, đồng thời bọc ngoại lệ `(AMQPException, RuntimeError, ConnectionError)` quanh thao tác `ack()`/`nack()` nhằm giữ nguyên thông điệp chưa xác nhận để giao lại mà không làm sập tiến trình `[4]`.

---

## 3.4. Thiết kế Cơ sở dữ liệu độc lập và Khóa lũy đẳng linh hoạt

### 3.4.1. Lược đồ 2 Cơ sở dữ liệu (`academic_db` & `finance_db`)

Hai tập tin khởi tạo [`init_academic.sql`](../../infra/postgres/init_academic.sql) và [`init_finance.sql`](../../infra/postgres/init_finance.sql) ép `SET TIME ZONE 'UTC'` và sử dụng hoàn toàn kiểu `TIMESTAMPTZ` cho mọi cột thời gian:

| CSDL | Tên bảng | Khóa chính & Cột trọng yếu | Mục đích thiết kế |
| :--- | :--- | :--- | :--- |
| **`academic_db`** | `tuition_requests` | `request_id UUID PK`, `mode`, `status`, `retry_count`, `sent_at`, `response_received_at`, `broker_confirmed_at`, `api_response_time_ms` | Theo dõi vòng đời yêu cầu phía gửi (`PENDING`, `COMPLETED`, `QUEUED`, `TIMEOUT`, `CONNECTION_REFUSED`, `HTTP_4XX`, `HTTP_5XX`, `PUBLISH_FAILED`) |
| **`academic_db`** | `academic_runtime_config` | `id SMALLINT PK (=1)`, `sync_retry_enabled`, `sync_max_retries`, `sync_timeout_sec` | Lưu bền vững cấu hình `sync_retry` phía Đào tạo |
| **`finance_db`** | `tuition_invoices` | `invoice_id BIGSERIAL PK`, `request_id UUID` *(chỉ đánh Index, **không** `UNIQUE`)*, `student_id`, `amount`, `source_mode`, `sent_at`, `received_at`, `processed_at` | Lưu hóa đơn học phí thực tế phát sinh |
| **`finance_db`** | `processed_requests` | **`request_id UUID PRIMARY KEY`**, `processed_at TIMESTAMPTZ` | **Bảng khóa lũy đẳng nguyên tử (*Idempotency Key Store*)** |
| **`finance_db`** | `finance_processing_logs` | `log_id BIGSERIAL PK`, `request_id`, `channel`, `redelivered`, `retry_attempt`, `idempotency_enabled`, `action_result`, `queue_wait_time_ms`, `processing_time_ms`, `e2e_latency_ms` | Nhật ký kiểm toán mọi lần xử lý, từ chối, retry hoặc bỏ qua bản tin trùng |
| **`finance_db`** | `finance_runtime_config` | `id SMALLINT PK (=1)`, `artificial_delay_ms`, `simulate_crash_before_ack`, `idempotency_enabled`, `simulate_transient_db_error` | Lưu cờ điều khiển thực nghiệm bền vững xuyên qua các lần `finance-consumer` khởi động lại |

### 3.4.2. Giải thích quyết định tách bảng `processed_requests` (`CHK-01`)

Nếu đặt ràng buộc `UNIQUE(request_id)` cứng trực tiếp trên bảng `tuition_invoices`, PostgreSQL sẽ luôn ném lỗi `UniqueViolationError` ngay cả khi người vận hành muốn **tắt Idempotency** để minh họa trực quan hậu quả tạo 2 hóa đơn trùng ở Kịch bản 5 (`G4-08`). Do đó, nhóm tách khóa duy nhất sang bảng riêng `processed_requests` và thực thi trong cùng một giao dịch ACID tại [`processing.py`](../../finance-service/app/processing.py) `[6]`, `[9]`:

```sql
-- Khi idempotency_enabled = TRUE (trong cùng 1 BEGIN ... COMMIT với INSERT tuition_invoices):
INSERT INTO processed_requests (request_id, processed_at)
VALUES ($1, $2)
ON CONFLICT (request_id) DO NOTHING
RETURNING request_id;
```

- **Khi `idempotency_enabled = TRUE` (Kịch bản 6):** Nếu `RETURNING` trả về `NULL` (khóa `request_id` đã tồn tại), giao dịch bỏ qua bước chèn `tuition_invoices`, ghi một dòng kiểm toán `action_result = 'DUPLICATE_SKIPPED'` vào `finance_processing_logs`, `COMMIT` và gửi `basic.ack` làm sạch hàng đợi.
- **Khi `idempotency_enabled = FALSE` (Kịch bản 5):** Hệ thống bỏ qua bảng `processed_requests`, cho phép bản tin giao lại (`redelivered = true`) chèn dòng hóa đơn thứ hai vào `tuition_invoices` để chứng minh thực nghiệm tính chất *At-least-once delivery*.

---

## 3.5. Phân tích 5 Sơ đồ tuần tự (Sequence Diagrams)

Năm sơ đồ tuần tự dưới đây mô hình hóa chính xác trình tự tương tác liên tiến trình của hệ thống qua các kịch bản hoạt động bình thường và sự cố (`G1-09`):

### 3.5.1. Luồng 1 — Tích hợp Đồng bộ (REST) hoạt động bình thường

![Sơ đồ 1: Sync hoạt động bình thường](../diagrams/seq-01-sync-normal.svg)

*Hình 3.2: Sơ đồ tuần tự luồng Đồng bộ (REST) khi Finance hoạt động bình thường.*

`academic-service` lưu trạng thái `PENDING`, gửi `POST /api/tuition` kèm `X-Request-ID` và giữ kết nối chờ trọn thời gian `artificial_delay_ms` cùng bước `COMMIT` tại `finance_db` rồi mới nhận `201 Created` để cập nhật `COMPLETED` và trả `200 OK` về Client.

### 3.5.2. Luồng 2 — Tích hợp Đồng bộ khi Finance gián đoạn và cơ chế `sync_retry`

![Sơ đồ 2: Sync khi Finance sập và retry](../diagrams/seq-02-sync-finance-down-retry.svg)

*Hình 3.3: Sơ đồ tuần tự luồng Đồng bộ khi Finance sập hoặc quá thời gian chờ kèm `sync_retry`.*

Khi `finance-api` ngừng hoạt động hoặc quá tải vượt ngưỡng `3.0s`, ngay cả khi bật `sync_retry` tối đa 2 lần (`backoff = 0.15s`), cả 3 nỗ lực gọi HTTP đều thất bại trong cùng cửa sổ sự cố ngắn, kéo dài thời gian treo kết nối của người dùng và kết thúc bằng mã lỗi `503 CONNECTION_REFUSED` hoặc `504 TIMEOUT` (`CHK-13`).

### 3.5.3. Luồng 3 — Tích hợp Bất đồng bộ khi Finance tạm ngừng và khôi phục

![Sơ đồ 3: Async khi Finance sập và bật lại](../diagrams/seq-03-async-finance-down-recover.svg)

*Hình 3.4: Sơ đồ tuần tự luồng Bất đồng bộ bảo toàn thông điệp khi Finance tạm ngừng và tự động xử lý khi khôi phục.*

`academic-service` chỉ cần nhận *Publisher Confirm* từ `rabbitmq` để cập nhật `QUEUED` và giải phóng người dùng với `202 Accepted` sau vài mili-giây. Thông điệp nằm bền vững trên đĩa trong `tuition.queue` suốt thời gian `Finance` tắt và được `finance-consumer` tự động kéo về xử lý ngay khi khởi động lại.

### 3.5.4. Luồng 4 — Crash trước bước ACK và đối chứng Idempotency (ON / OFF)

![Sơ đồ 4: Async crash trước ACK và Idempotency](../diagrams/seq-04-async-crash-before-ack-idempotency.svg)

*Hình 3.5: Sơ đồ tuần tự hiện tượng giao lại thông điệp khi Consumer crash trước ACK và cơ chế chặn lặp bằng `processed_requests`.*

Ở lần giao đầu tiên (`redelivered = False`), `finance-consumer` đã `COMMIT` hóa đơn xong nhưng thoát đột ngột bằng `os._exit(1)` trước khi gửi `basic.ack`. RabbitMQ thu hồi thông điệp chưa xác nhận và giao lại với `redelivered = True` cho tiến trình consumer mới: nếu tắt Idempotency sẽ sinh hóa đơn thứ hai; nếu bật Idempotency, bảng khóa `processed_requests` chặn trùng ngay trong CSDL và ghi `DUPLICATE_SKIPPED` (`CHK-07`).

### 3.5.5. Luồng 5 — Phân luồng Poison Message sang DLQ và Lỗi tạm thời qua Retry Queue

![Sơ đồ 5: Poison Message DLQ và Retry Queue](../diagrams/seq-05-poison-message-retry-dlq.svg)

*Hình 3.6: Sơ đồ tuần tự cách ly Poison Message sang `tuition.dlq` và thử lại có biên qua `tuition.retry` (`x-death <= 3`).*

Thông điệp sai dữ liệu (`amount <= 0`, `credits <= 0`, thiếu `student_id` hoặc JSON hỏng) bị từ chối tức thời bằng `nack(requeue=False)` sang `tuition.dlq` để không gây nghẽn đầu hàng; trong khi lỗi tạm thời được đưa qua `tuition.retry` (`TTL = 3000ms`), đếm chính xác qua header `x-death` tối đa 3 chu kỳ trước khi chuyển sang `tuition.dlq`.

---

## 3.6. Chuẩn hóa đo lường độ trễ UTC, Nhật ký JSON và Giám sát Fallback

1. **Năm mốc thời gian UTC & Bốn chỉ số độ trễ (`CHK-08`):** Mọi container đặt `TZ=UTC` và phiên PostgreSQL chạy `SET TIME ZONE 'UTC'`. Hệ thống ghi nhận 5 mốc ISO-8601 mili-giây (`sent_at`, `response_received_at`, `broker_confirmed_at`, `received_at`, `processed_at`) và áp dụng hàm bảo vệ biên `calc_duration_ms(start, end) = round(max(0.0, (end - start) * 1000), 3)` để chống sai số đồng hồ phân tán `[2]` và tách bạch *API Response Time*, *Queue Wait Time*, *Processing Time* cùng *End-to-End Latency*.
2. **Nhật ký cấu trúc NDJSON gắn Correlation ID (`CHK-14`):** Module dùng chung [`shared/logger.py`](../../shared/logger.py) gắn `JsonLogFormatter` cho cả logger ứng dụng lẫn `root` / `uvicorn` / `aio_pika`, kết hợp `contextvars.ContextVar("request_id")` an toàn đồng thời trên `asyncio` để mọi dòng log in ra `stdout` của cả 3 container Python đều mang đúng `request_id`.
3. **Giám sát chống treo `0.4s` (`CHK-04`):** Endpoint `GET /monitor/overview` tại [`monitor.py`](../../academic-service/app/routers/monitor.py) truy vấn song song `finance-api` và RabbitMQ Management API bằng `asyncio.gather(..., return_exceptions=True)` với `timeout = 0.4s`. Khi `Finance` bị tắt trong thực nghiệm, API không bao giờ trả lỗi `500` hay làm đơ giao diện mà trả ngay `200 OK` kèm `finance_online: false`, danh sách yêu cầu từ `academic_db` và số lượng tin `Ready` đang tích tụ trong `tuition.queue`.

---

## Tài liệu tham khảo (Chương 3 — Chuẩn IEEE)

- `[1]` G. Hohpe and B. Woolf, *Enterprise Integration Patterns: Designing, Building, and Deploying Messaging Solutions*. Boston, MA, USA: Addison-Wesley Professional, 2003.
- `[2]` M. Kleppmann, *Designing Data-Intensive Applications: The Big Ideas Behind Reliable, Scalable, and Maintainable Systems*. Sebastopol, CA, USA: O'Reilly Media, 2017.
- `[3]` C. Richardson, *Microservices Patterns: With examples in Java*. Shelter Island, NY, USA: Manning Publications, 2018.
- `[4]` RabbitMQ Official Documentation, *AMQP 0-9-1 Model Explained & Reliability Guide (Publisher Confirms, Consumer Acknowledgements, Persistence & Dead Letter Exchanges)*. [Online]. Available: https://www.rabbitmq.com/docs/reliability
- `[6]` P. A. Bernstein and E. Newcomer, *Principles of Transaction Processing*, 2nd ed. Burlington, MA, USA: Morgan Kaufmann, 2009.
- `[9]` PostgreSQL Global Development Group, *PostgreSQL 16 Documentation: Concurrency Control (MVCC), Date/Time Types & INSERT ON CONFLICT*. [Online]. Available: https://www.postgresql.org/docs/16/
- `[12]` S. Ramírez, *FastAPI Documentation: Async SQL Databases, Lifespan Events & OpenAPI Generation*. [Online]. Available: https://fastapi.tiangolo.com/
