# THIẾT KẾ KIẾN TRÚC TỔNG THỂ 6 CONTAINER (`G1-04`)

> **Mã công việc:** `G1-04`  
> **Người phụ trách:** Linh | **Hỗ trợ / Review:** Phúc  
> **Checklist kỹ thuật áp dụng:** `CHK-02`, `CHK-03`, `CHK-06`, `CHK-09`  
> **Sơ đồ đi kèm:** [architecture-6-containers.mmd](../diagrams/architecture-6-containers.mmd) | [architecture-6-containers.svg](../diagrams/architecture-6-containers.svg)

---

## 1. Mục tiêu Kiến trúc

Hệ thống mô phỏng bài toán truyền yêu cầu tạo khoản thu học phí từ **Phân hệ Đào tạo (`Academic`)** sang **Phân hệ Tài chính (`Finance`)** qua hai cơ chế tích hợp độc lập:
1. **Tích hợp Đồng bộ (Synchronous — Request–Response):** `academic-service` gọi trực tiếp HTTP REST API tới `finance-api` (`POST /api/tuition`) với ngưỡng chờ `timeout = 3.0s` và tùy chọn bật/tắt `sync_retry` (tối đa 2 lần thử lại).
2. **Tích hợp Bất đồng bộ (Asynchronous — Message-Oriented Middleware):** `academic-service` đóng gói thông điệp bền vững (`delivery_mode = 2`) đẩy vào **RabbitMQ** có bật `Publisher Confirms` và `mandatory = True`; `finance-consumer` kéo thông điệp độc lập với `prefetch_count = 1` và `manual ACK` sau khi commit CSDL.

Toàn bộ hệ thống được đóng gói thành **6 Docker containers** chạy trên cùng một mạng nội bộ `btl_net`, đảm bảo đồng bộ tuyệt đối đồng hồ hệ thống (UTC độ chính xác mili-giây) khi đo đạc thực nghiệm và không vi phạm nguyên tắc **Database-per-Service** (tuyệt đối không chia sẻ CSDL chung giữa Academic và Finance).

---

## 2. Đặc tả Chi tiết 6 Container trong Hệ thống

![Sơ đồ kiến trúc 6 container](../diagrams/architecture-6-containers.svg)

| STT | Tên Service / Container | Image / Công nghệ | Cổng (`Host:Container`) | Named Volume | Trách nhiệm cốt lõi |
| :-: | :--- | :--- | :---: | :--- | :--- |
| 1 | `academic-service` | Python 3.12-slim, FastAPI, `httpx`, `aio-pika`, `asyncpg` | `8001:8001` | — | Phục vụ tĩnh Web Dashboard tại `/`, cung cấp endpoint gửi học phí Sync/Async, quản lý cấu hình `sync_retry`, và gom dữ liệu giám sát `/monitor/*`. |
| 2 | `finance-api` | Python 3.12-slim, FastAPI, `asyncpg` | `8002:8002` | — | Tiếp nhận yêu cầu đồng bộ `POST /api/tuition`, cung cấp API đọc/cập nhật bảng `finance_runtime_config` (`delay_ms`, `crash_mode`, `idempotency_enabled`) và API truy xuất log/reset. |
| 3 | `finance-consumer` | Python 3.12-slim, `aio-pika`, `asyncpg` (`restart: always`) | *(Nội bộ)* | — | Worker độc lập tiêu thụ `tuition.queue` (`auto_ack=False`, `prefetch=1`), phân luồng lỗi sang `tuition.retry` / `tuition.dlq`, mô phỏng Crash-Before-ACK và kiểm tra khóa lũy đẳng `processed_requests`. |
| 4 | `rabbitmq` | `rabbitmq:3.13-management-alpine` | `5672:5672`, `15672:15672` | `rabbitmq_data` | Message Broker AMQP 0-9-1 cố định `hostname: rabbitmq` và `RABBITMQ_NODENAME=rabbit@rabbitmq`, cung cấp Management UI và HTTP API giám sát hàng đợi. |
| 5 | `academic-db` | `postgres:16-alpine` | `5433:5432` | `academic_pg_data` | CSDL độc lập của Academic lưu bảng `tuition_requests` và `academic_runtime_config` (tự khởi tạo qua `infra/postgres/init_academic.sql`). |
| 6 | `finance-db` | `postgres:16-alpine` | `5434:5432` | `finance_pg_data` | CSDL độc lập của Finance lưu `tuition_invoices`, `processed_requests`, `finance_processing_logs`, `finance_runtime_config` (tự khởi tạo qua `infra/postgres/init_finance.sql`). |

---

## 3. Các Quyết định Kiến trúc Trọng yếu (Architectural Decisions)

### 3.1. Tách rời `finance-api` và `finance-consumer` thành 2 Container riêng (`CHK-03`)
- **Vấn đề nếu gộp chung:** Ở Kịch bản 5 & 6 (`G4-08`, `G4-09`), tiến trình Consumer phải thoát đột ngột (`os._exit(1)`) ngay sau khi `COMMIT` hóa đơn vào `finance_db` nhưng trước khi gửi `basic.ack` để buộc RabbitMQ thu hồi kết nối TCP và giao lại thông điệp với cờ `redelivered = true`. Nếu gộp chung `finance-api` và `finance-consumer` trong cùng một tiến trình/container, lệnh `os._exit(1)` sẽ đánh sập luôn cả REST API điều khiển cấu hình và API đối soát dữ liệu.
- **Giải pháp:** Dùng **chung 1 codebase (`finance-service/`) và chung 1 `Dockerfile`**, nhưng khởi chạy thành 2 container độc lập trong `docker-compose.yml`:
  - `finance-api` chạy `uvicorn app.api:app --host 0.0.0.0 --port 8002`.
  - `finance-consumer` chạy `python -m app.consumer` kèm chính sách `restart: always`.
  - Mọi công tắc cấu hình động (`artificial_delay_ms`, `simulate_crash_before_ack`, `idempotency_enabled`) được lưu bền vững trong bảng `finance_runtime_config` của `finance-db` thay vì lưu biến RAM.

### 3.2. Cố định Định danh Node Mnesia cho RabbitMQ (`CHK-02`)
- RabbitMQ lưu trữ dữ liệu bền vững (durable exchanges/queues và persistent messages `delivery_mode=2`) trong cơ sở dữ liệu nội bộ Mnesia theo thư mục gắn với tên node `rabbit@<hostname>`.
- Nếu không cố định hostname trong Docker, mỗi lần recreate container Docker có thể sinh Container ID mới làm thay đổi hostname → RabbitMQ khởi tạo thư mục Mnesia trống mới dù vẫn gắn Volume cũ.
- Kiến trúc bắt buộc khai báo đồng thời trên container `rabbitmq`:
  - `hostname: rabbitmq`
  - `RABBITMQ_NODENAME: rabbit@rabbitmq`
  - Named volume `rabbitmq_data:/var/lib/rabbitmq`

### 3.3. Phục vụ tĩnh Demo Dashboard trực tiếp từ `academic-service` (`CHK-06`)
- Thay vì dựng container Frontend Node/Nginx riêng dễ phát sinh lỗi Cross-Origin Resource Sharing (`CORS`) và tốn tài nguyên build, thư mục `academic-service/static/dashboard/` được gắn trực tiếp tại đường dẫn gốc `/` của `academic-service` (`http://localhost:8001`).
- Trình duyệt chỉ giao tiếp với duy nhất origin `http://localhost:8001` cho cả giao diện, gửi yêu cầu học phí (`/academic/tuition/*`) và polling giám sát (`/monitor/*`).

### 3.4. Quy ước Docker Build Context tại Thư mục gốc Monorepo
- Để cả `academic-service`, `finance-api` và `finance-consumer` đều tái sử dụng trực tiếp gói Python dùng chung `shared/` (`shared/schemas.py` và `shared/logger.py`) mà không phải nhân bản file sang hai nơi, `docker-compose.yml` quy định thống nhất:
  - `build.context: .` (thư mục gốc `BTL-NMTHHT-NHOM05/`)
  - `build.dockerfile: academic-service/Dockerfile` (đối với Academic) và `finance-service/Dockerfile` (đối với Finance).
  - Trong cả 2 `Dockerfile` (`G2-05` do Phúc phụ trách), đặt `WORKDIR /app` và `ENV PYTHONPATH=/app`, sau đó `COPY shared /app/shared` cùng mã nguồn dịch vụ tương ứng vào `/app` để lệnh `from shared.schemas import ...` phân giải trực tiếp.

### 3.5. Khởi động Chống Race Condition & Tự động Kết nối lại (`CHK-09`)
- Các container cơ sở dữ liệu và broker đều khai báo `healthcheck` tường minh (`pg_isready` cho PostgreSQL, `rabbitmq-diagnostics -q ping` cho RabbitMQ).
- Các container ứng dụng khai báo `depends_on` với `condition: service_healthy`, kết hợp `aio_pika.connect_robust` ở tầng code để tự động phục hồi kết nối khi thực nghiệm `docker restart rabbitmq` (`G4-06`) hoặc `docker stop/start rabbitmq` (`G4-11`).
