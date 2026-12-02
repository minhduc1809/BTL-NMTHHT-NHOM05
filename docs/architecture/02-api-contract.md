# ĐẶC TẢ HỢP ĐỒNG API & CHUẨN XUẤT OPENAPI TỰ ĐỘNG (`G1-05`)

> **Mã công việc:** `G1-05`  
> **Người phụ trách:** Linh | **Hỗ trợ / Review:** Phúc  
> **Checklist kỹ thuật áp dụng:** `CHK-04`, `CHK-06`, `CHK-08`, `CHK-10`, `CHK-12`, `CHK-13`  
> **Mã nguồn hợp đồng dùng chung:** [shared/schemas.py](../../shared/schemas.py)

---

## 1. Nguyên tắc Thiết kế Hợp đồng (Single Source of Truth)

1. **Một module Pydantic v2 dùng chung duy nhất (`shared/schemas.py`):** Cả `academic-service` (Linh/Đức) và `finance-service` (Phúc) đều import trực tiếp các lớp Pydantic từ `shared/schemas.py`, triệt tiêu hoàn toàn nguy cơ lệch tên trường hoặc kiểu dữ liệu giữa hai phân hệ.
2. **Tự sinh đặc tả OpenAPI 3.x từ FastAPI (`CHK-06`):** Tuyệt đối không viết tay file YAML dễ sai sót; toàn bộ schema, mã HTTP và ví dụ mẫu (`examples`) được khai báo trong FastAPI `response_model` / `responses` và xuất tự động qua `/openapi.json` sang `docs/openapi/openapi-academic.yaml` & `docs/openapi/openapi-finance.yaml` ở bước `G3-14`.
3. **Chuẩn hóa UTC ISO-8601 có mili-giây (`CHK-08`):** Kiểu dữ liệu `UtcDatetime` trong `shared/schemas.py` tự động quy đổi mọi mốc thời gian về múi giờ UTC và xuất chuỗi JSON chuẩn `YYYY-MM-DDTHH:MM:SS.mmmZ` (ví dụ `2026-12-03T08:30:45.125Z`).
4. **Cho phép truyền tải dữ liệu thử nghiệm lỗi (Poison Message — `CHK-05` / `G4-10`):** `TuitionCreateRequest` tại `academic-service` giữ kiểm tra kiểu dữ liệu cú pháp nhưng **không chặn cứng điều kiện nghiệp vụ của Finance (`amount <= 0` hoặc `student_id` rỗng)** để cho phép đẩy thông điệp lỗi qua RabbitMQ tới `finance-consumer`, kiểm chứng cơ chế `nack(requeue=False)` → `tuition.dlq` (và trả HTTP `400` ở nhánh đồng bộ).

---

## 2. Cấu trúc Payload Chuẩn Liên Dịch Vụ (`TuitionMessagePayload`)

Payload JSON này được sử dụng **đồng nhất** cho cả thân gói tin HTTP `POST /api/tuition` (nhánh Đồng bộ) và thân thông điệp AMQP gửi lên Exchange `tuition.exchange` (nhánh Bất đồng bộ):

```json
{
  "request_id": "2c5f9b48-4f41-4a0d-9d4c-3f02b9f01a11",
  "student_id": "B22DCCN001",
  "student_name": "Nguyen Van An",
  "semester": "2026-1",
  "credits": 18,
  "amount": "9900000.00",
  "sent_at": "2026-12-03T08:30:45.125Z"
}
```

- **Header HTTP đi kèm (nhánh Sync):** `X-Request-ID: <request_id>`
- **Thuộc tính AMQP đi kèm (nhánh Async):** `delivery_mode = 2` (Persistent), `content_type = "application/json"`, `message_id = "<request_id>"`, `correlation_id = "<request_id>"`, `mandatory = True`.

---

## 3. Hợp đồng API trên `academic-service` (Port `8001` — Linh & Đức)

### 3.1. Nhóm API Nghiệp vụ Học phí & Cấu hình (Linh — `app/routers/tuition.py`)

| Method & Path | Mục đích | Request Body | HTTP Status & Trạng thái ghi `academic_db` |
| :--- | :--- | :--- | :--- |
| `GET /health` | Kiểm tra sức khỏe container & kết nối `academic_db` | — | `200 OK` (`HealthResponse`) |
| `POST /academic/tuition/sync` | Gửi yêu cầu tạo học phí **đồng bộ** sang `http://finance-api:8002/api/tuition` (`timeout = 3.0s`, hỗ trợ `sync_retry` tối đa 2 lần cho lỗi mạng/timeout/5xx) | `TuitionCreateRequest` | **Mọi mã HTTP bên dưới đều trả body JSON chuẩn `AcademicTuitionResponse`** (qua `JSONResponse` để Dashboard luôn đọc được `request_id`, `status`, `api_response_time_ms`):<br/>• `200 OK`: `COMPLETED`<br/>• `400 Bad Request`: `HTTP_4XX` (**không retry**)<br/>• `502 Bad Gateway`: `HTTP_5XX`<br/>• `503 Service Unavailable`: `CONNECTION_REFUSED`<br/>• `504 Gateway Timeout`: `TIMEOUT` |
| `POST /academic/tuition/async` | Gửi yêu cầu tạo học phí **bất đồng bộ** lên RabbitMQ (`connect_robust`, `Publisher Confirms`, `mandatory=True`) | `TuitionCreateRequest` | **Trả body JSON chuẩn `AcademicTuitionResponse`:**<br/>• `202 Accepted`: `QUEUED` (RabbitMQ đã xác nhận lưu bền vững)<br/>• `503 Service Unavailable`: `PUBLISH_FAILED` (RabbitMQ tắt hoặc tin nhắn unroutable — `CHK-10`) |
| `GET /academic/requests` | Truy xuất danh sách các yêu cầu đã gửi từ `academic_db` (`?limit=100`) | — | `200 OK` (`list[AcademicTuitionResponse]`) |
| `GET /academic/config` | Đọc cấu hình runtime của Academic (`sync_retry_enabled`, `sync_max_retries`, `sync_timeout_sec`) | — | `200 OK` (`AcademicRuntimeConfig`) |
| `PATCH /academic/config` | Bật/tắt `sync_retry` hoặc chỉnh timeout từ Dashboard (`CHK-13`) | `AcademicRuntimeConfigPatch` | `200 OK` (`AcademicRuntimeConfig`) |
| `POST /academic/internal/reset` | Xóa sạch bảng `tuition_requests` và khôi phục `academic_runtime_config` mặc định | — | `200 OK` (`ResetSummaryResponse`) |

### 3.2. Nhóm API Giám sát, Reset 1-Click & Xuất CSV (Đức — `app/routers/monitor.py`)

| Method & Path | Mục đích | Yêu cầu Kỹ thuật Bắt buộc |
| :--- | :--- | :--- |
| `GET /monitor/overview` | Hợp nhất dữ liệu live cho Dashboard (auto-polling 1s) | Gọi song song `academic_db` + `finance-api` (`timeout = 0.4s`) + RabbitMQ HTTP API `:15672` (`timeout = 0.4s`) qua `asyncio.gather(..., return_exceptions=True)`. Khi Finance sập vẫn **bắt buộc trả `200 OK`** kèm `finance_online: false`, danh sách `sent_at` và bộ đếm `Ready/Unacked/DLQ` (`CHK-04`). |
| `POST /monitor/reset` | Reset sạch môi trường 1-Click trước mỗi kịch bản demo (`CHK-12`) | Xóa dữ liệu `academic_db`, gọi `POST /api/reset` bên Finance (nếu online) và gọi RabbitMQ HTTP API purge `tuition.queue`, `tuition.retry`, `tuition.dlq`. |
| `GET /monitor/export.csv` | Xuất toàn bộ bảng đối chiếu thời gian & 4 chỉ số độ trễ ra CSV (`CHK-12`) | `200 OK` (`text/csv`, `StreamingResponse`). |

---

## 4. Hợp đồng API trên `finance-api` (Port `8002` — Phúc)

| Method & Path | Mục đích | Request / Response Contract | HTTP Status |
| :--- | :--- | :--- | :--- |
| `GET /health` | Healthcheck cho Docker & trạng thái đèn Online trên Dashboard | `HealthResponse` | `200 OK` |
| `POST /api/tuition` | Tiếp nhận yêu cầu tạo khoản học phí đồng bộ từ Academic | Body: `TuitionMessagePayload` → Trả về: `FinanceSyncResponse` | • `201 Created` (hoặc `200 OK` nếu trùng khi bật Idempotency)<br/>• `400 Bad Request` khi `amount <= 0` hoặc thiếu `student_id`<br/>• `503 Service Unavailable` khi bật giả lập lỗi DB tạm thời |
| `GET /api/config` | Đọc cấu hình từ bảng `finance_runtime_config` | `FinanceRuntimeConfig` (`artificial_delay_ms`, `simulate_crash_before_ack`, `idempotency_enabled`, `simulate_transient_db_error`) | `200 OK` |
| `PATCH /api/config` | Cập nhật nóng công tắc Delay / Crash-before-ACK / Idempotency lưu vào `finance_db` | Body: `FinanceRuntimeConfigPatch` → Trả về: `FinanceRuntimeConfig` | `200 OK` |
| `GET /api/logs` | Trả dữ liệu tổng hợp cho `/monitor/overview` đối chiếu theo `request_id` | `FinanceLogsOverviewResponse` (`{"logs": list[FinanceLogEntry], "invoice_count": int}`) | `200 OK` |
| `GET /api/invoices` | Truy vấn danh sách hóa đơn thực tế trong `tuition_invoices` (đối chứng 2 dòng trùng ở Kịch bản 5 vs 1 dòng ở Kịch bản 6) | Danh sách hóa đơn theo `request_id` / gần nhất | `200 OK` |
| `POST /api/reset` | Làm sạch `tuition_invoices`, `processed_requests`, `finance_processing_logs` và đặt lại cấu hình mặc định | `ResetSummaryResponse` | `200 OK` |
