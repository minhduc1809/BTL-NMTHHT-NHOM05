# Cấu Hình Khởi Tạo Tự Động 2 PostgreSQL Database & Healthcheck (`G2-04`)

Thư mục này chứa 2 script DDL khởi tạo tự động (UTF-8, kết thúc dòng LF, múi giờ chuẩn `UTC`) cho hai container cơ sở dữ liệu độc lập trong `docker-compose.yml` (`G2-02`):

1. **`init_academic.sql` → Container `academic-db` (`postgres:16-alpine`):**
   - Khởi tạo bảng `tuition_requests` và `academic_runtime_config` (mặc định `id = 1`, `sync_retry_enabled = FALSE`, `sync_max_retries = 2`, `sync_timeout_sec = 3.0`).
   - Mount đường dẫn chuẩn: `./infra/postgres/init_academic.sql:/docker-entrypoint-initdb.d/01-init-academic.sql:ro`
   - Healthcheck chuẩn (bắt buộc kèm `-h 127.0.0.1` tránh báo ready sớm trên Unix socket khi đang chạy `initdb` — `CHK-09`): `pg_isready -h 127.0.0.1 -U academic_user -d academic_db`

2. **`init_finance.sql` → Container `finance-db` (`postgres:16-alpine`):**
   - Khởi tạo 4 bảng: `tuition_invoices` (**không** đặt `UNIQUE(request_id)` theo `CHK-01`), `processed_requests` (`request_id UUID PRIMARY KEY`), `finance_processing_logs`, và `finance_runtime_config` (mặc định `id = 1`, `artificial_delay_ms = 300`, `simulate_crash_before_ack = FALSE`, `idempotency_enabled = TRUE`, `simulate_transient_db_error = FALSE`).
   - Mount đường dẫn chuẩn: `./infra/postgres/init_finance.sql:/docker-entrypoint-initdb.d/01-init-finance.sql:ro`
   - Healthcheck chuẩn (`CHK-09`): `pg_isready -h 127.0.0.1 -U finance_user -d finance_db`

## Lưu ý Kỹ thuật về Encoding & Thứ tự Khởi chạy
- Truyền biến môi trường `POSTGRES_INITDB_ARGS: "--encoding=UTF-8 --locale=C"` và `TZ: "UTC"` cho cả 2 container PostgreSQL.
- Đặt tiền tố `01-` cho file mount trong `/docker-entrypoint-initdb.d/` để PostgreSQL thực thi theo thứ tự từ điển xác định ngay lần khởi tạo volume đầu tiên.
- Khi cần chạy lại kịch bản khởi tạo từ đầu hoàn toàn, xóa volume bằng `docker compose down -v` rồi chạy `docker compose up -d`.
