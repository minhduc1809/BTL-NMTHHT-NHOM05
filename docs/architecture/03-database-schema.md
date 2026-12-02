# THIẾT KẾ CƠ SỞ DỮ LIỆU ĐỘC LẬP & KHÓA LŨY ĐẲNG LINH HOẠT (`G1-07`)

> **Mã công việc:** `G1-07` & `G2-04`  
> **Người phụ trách:** Linh | **Hỗ trợ / Review:** Phúc  
> **Checklist kỹ thuật áp dụng:** `CHK-01`, `CHK-03`, `CHK-08`  
> **Script DDL khởi tạo tự động:** [init_academic.sql](../../infra/postgres/init_academic.sql) | [init_finance.sql](../../infra/postgres/init_finance.sql)

---

## 1. Nguyên tắc Cô lập CSDL (Database-per-Service)

Hệ thống triển khai **2 container PostgreSQL 16 hoàn toàn tách biệt**:
- **`academic-db` (port `5433 -> 5432`):** Chỉ do `academic-service` kết nối để lưu vết yêu cầu phát sinh và thời gian phản hồi từ góc nhìn bên gửi.
- **`finance-db` (port `5434 -> 5432`):** Chỉ do `finance-api` và `finance-consumer` kết nối để lưu hóa đơn học phí thực tế, bảng khóa lũy đẳng, nhật ký xử lý và cờ cấu hình động.

Tuyệt đối không có bất kỳ truy vấn SQL chéo nào từ `academic-service` sang `finance-db` hoặc ngược lại; việc đối soát hiển thị trên Dashboard hoàn toàn đi qua tầng API (`/monitor/overview` gọi HTTP `GET /api/logs`).

---

## 2. Thiết kế `academic_db` (`infra/postgres/init_academic.sql`)

### 2.1. Bảng `tuition_requests`
Lưu trạng thái và độ trễ phản hồi phía người gọi cho cả 2 nhánh `SYNC` và `ASYNC`:

| Cột | Kiểu dữ liệu | Ràng buộc | Ý nghĩa |
| :--- | :--- | :--- | :--- |
| `request_id` | `UUID` | `PRIMARY KEY` | Mã định danh giao dịch xuyên suốt (Correlation ID). |
| `student_id`, `student_name`, `semester`, `credits`, `amount` | `VARCHAR` / `INT` / `NUMERIC(14,2)` | `NOT NULL` | Dữ liệu nghiệp vụ khoản học phí. |
| `mode` | `VARCHAR(10)` | `CHECK IN ('SYNC','ASYNC')` | Phương thức tích hợp sử dụng. |
| `status` | `VARCHAR(32)` | `CHECK IN (...)` | `PENDING`, `COMPLETED`, `QUEUED`, `TIMEOUT`, `CONNECTION_REFUSED`, `HTTP_4XX`, `HTTP_5XX`, `PUBLISH_FAILED`. |
| `sync_retry_enabled`, `retry_count` | `BOOLEAN` / `INT` | `NOT NULL` | Ghi vết thực nghiệm Sync Retry (`CHK-13`). |
| `sent_at`, `response_received_at`, `broker_confirmed_at` | `TIMESTAMPTZ` | UTC ms | Các mốc thời gian gốc phía Academic (`CHK-08`). |
| `api_response_time_ms` | `DOUBLE PRECISION` | `>= 0` | Thời gian phản hồi trả về cho người gọi (ms). |

### 2.2. Bảng `academic_runtime_config`
Lưu duy nhất 1 dòng (`id = 1 CHECK (id = 1)`) chứa cấu hình động của `academic-service` (`sync_retry_enabled = FALSE`, `sync_max_retries = 2`, `sync_timeout_sec = 3.0`), khởi tạo sẵn qua `INSERT ... ON CONFLICT (id) DO NOTHING`.

---

## 3. Thiết kế `finance_db` & Giải pháp Bật/Tắt Idempotency (`CHK-01`)

### 3.1. Tại sao KHÔNG đặt `UNIQUE(request_id)` trên `tuition_invoices`? (`CHK-01`)
Nếu đặt ràng buộc `UNIQUE(request_id)` cứng ngay trên bảng `tuition_invoices`, PostgreSQL sẽ tự động ném lỗi `UniqueViolation` ở mọi trường hợp — khiến **Kịch bản 5 (`G4-08` — Tắt Idempotency + Crash trước ACK)** không thể tạo ra 2 bản ghi hóa đơn trùng nhau để chứng minh hậu quả tài chính của *At-least-once delivery*.

Do đó, thiết kế tách riêng chức năng lưu trữ hóa đơn và chức năng khóa lũy đẳng thành **2 bảng độc lập** dùng trong cùng một giao dịch ACID:

1. **`tuition_invoices`:** Lưu các hóa đơn học phí được tạo (`invoice_id BIGSERIAL PK`, `request_id UUID NOT NULL` chỉ đánh **non-unique index** `idx_tuition_invoices_request_id`, kèm `CHECK (amount > 0)` và `CHECK (credits > 0)`).
2. **`processed_requests`:** Bảng khóa lũy đẳng chuyên dụng với `request_id UUID PRIMARY KEY`.

### 3.2. Luồng Giao dịch ACID cho Phúc cài đặt ở `G3-11`

```sql
-- Khi idempotency_enabled = TRUE (Kịch bản 6 — Chặn lặp 100%, chống Race Condition):
BEGIN;
INSERT INTO processed_requests (request_id, processed_at)
VALUES ($1, $2)
ON CONFLICT (request_id) DO NOTHING
RETURNING request_id;
-- Nếu RETURNING rỗng -> Đã xử lý trước đó -> Ghi finance_processing_logs ('DUPLICATE_SKIPPED') -> COMMIT -> message.ack()
-- Nếu RETURNING có giá trị -> Chưa từng xử lý -> INSERT INTO tuition_invoices (...) + INSERT log ('PROCESSED') -> COMMIT -> message.ack()

-- Khi idempotency_enabled = FALSE (Kịch bản 5 — Cho phép tạo lặp để minh họa lỗi):
BEGIN;
-- Bỏ qua bảng processed_requests, chèn thẳng vào tuition_invoices!
INSERT INTO tuition_invoices (...) VALUES (...);
INSERT INTO finance_processing_logs (..., action_result) VALUES (..., 'PROCESSED');
COMMIT;
```

### 3.3. Bảng `finance_processing_logs` & `finance_runtime_config`
- **`finance_processing_logs`:** Lưu vết **mọi lần tiếp nhận** (kể cả lần gửi lại `redelivered = TRUE`, lần chặn trùng `DUPLICATE_SKIPPED`, lần từ chối `VALIDATION_REJECTED` đẩy sang DLQ, hay lần `CRASH_BEFORE_ACK`), kèm đủ `queue_wait_time_ms`, `processing_time_ms` và `e2e_latency_ms`.
- **`finance_runtime_config` (`CHK-03`):** Lưu bền vững công tắc `artificial_delay_ms = 300`, `simulate_crash_before_ack = FALSE`, `idempotency_enabled = TRUE`, `simulate_transient_db_error = FALSE` trong CSDL để khi `finance-consumer` crash và tự khởi động lại vẫn đọc đúng trạng thái cấu hình hiện hành.
