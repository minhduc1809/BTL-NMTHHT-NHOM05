# ĐẶC TẢ CHUẨN HÓA MÚI GIỜ UTC, CORRELATION ID & 4 CHỈ SỐ ĐỘ TRỄ (`G1-08`)

> **Mã công việc:** `G1-08`  
> **Người phụ trách:** Linh | **Hỗ trợ / Review:** Đức  
> **Checklist kỹ thuật áp dụng:** `CHK-08`, `CHK-14`  
> **Module thực thi dùng chung:** [shared/logger.py](../../shared/logger.py)

---

## 1. Quy chuẩn Múi giờ & Độ chính xác Thời gian (`CHK-08`)

Một trong các bẫy kỹ thuật phổ biến nhất khi đo độ trễ liên dịch vụ là lệch múi giờ cục bộ (`Asia/Ho_Chi_Minh` `+07:00` so với `UTC` `+00:00`) hoặc làm tròn mất phần nghìn giây (mili-giây), dẫn tới hiệu số `processed_at - sent_at` bị âm hoặc bằng `0` sai lệch thực tế.

Toàn bộ 6 container trong hệ thống bắt buộc tuân thủ 4 quy tắc bất biến:
1. **Lưu trữ trong PostgreSQL:** Mọi cột thời gian ở cả `academic_db` và `finance_db` đều dùng kiểu **`TIMESTAMPTZ`** (`TIMESTAMP WITH TIME ZONE`) và khởi tạo phiên làm việc với `SET TIME ZONE 'UTC';`.
2. **Sinh mốc thời gian trong Python:** Bắt buộc gọi hàm chuẩn `utc_now()` (`datetime.now(timezone.utc)`), tuyệt đối cấm dùng `datetime.now()` không gắn `tzinfo` hoặc `datetime.utcnow()` đã lỗi thời.
3. **Định dạng truyền tải JSON / CSV / Log:** Xuất chuỗi ISO-8601 chuẩn UTC có độ chính xác tới mili-giây kèm hậu tố `Z`:
   ```text
   YYYY-MM-DDTHH:MM:SS.mmmZ   (Ví dụ: 2026-12-03T08:30:45.125Z)
   ```
4. **Hàm tính khoảng thời gian an toàn (`calc_duration_ms`):**
   $$\Delta t_{\text{ms}} = \text{round}\big(\max(0.0,\ (t_{\text{end}} - t_{\text{start}}) \times 1000),\ 3\big)$$
   Việc chặn dưới tại `0.0` bảo vệ báo cáo/biểu đồ khỏi nhiễu vi giây ở tầng ảo hóa Docker Desktop trên Windows/WSL2.

---

## 2. Định nghĩa & Công thức 4 Chỉ số Độ trễ Chuẩn

Hệ thống ghi nhận 5 mốc thời gian gốc cho mỗi giao dịch `request_id`:
- $t_{\text{sent}}$ (`sent_at`): Thời điểm `academic-service` bắt đầu phát yêu cầu đi.
- $t_{\text{resp}}$ (`response_received_at`): Thời điểm `academic-service` nhận phản hồi HTTP cuối cùng từ `finance-api` *(chỉ có ở nhánh `SYNC`)*.
- $t_{\text{confirm}}$ (`broker_confirmed_at`): Thời điểm `academic-service` nhận tín hiệu `Publisher Confirm (ACK)` từ RabbitMQ *(chỉ có ở nhánh `ASYNC`)*.
- $t_{\text{recv}}$ (`received_at`): Thời điểm `finance-api` (Sync) hoặc `finance-consumer` (Async) bắt đầu tiếp nhận yêu cầu để xử lý.
- $t_{\text{proc}}$ (`processed_at`): Thời điểm Finance hoàn tất nghiệp vụ (bao gồm `artificial_delay_ms`) và `COMMIT` xong giao dịch vào `finance_db`.

Từ 5 mốc trên, **4 chỉ số độ trễ** hiển thị trên Dashboard (`G4-02`) và phân tích trong Chương 4 (`G5-03`) được định nghĩa thống nhất như sau:

| STT | Tên chỉ số | Tên trường trong Code / CSV | Công thức nhánh **Đồng bộ (`SYNC`)** | Công thức nhánh **Bất đồng bộ (`ASYNC`)** | Ý nghĩa Vật lý & Nghiệp vụ |
| :-: | :--- | :--- | :--- | :--- | :--- |
| 1 | **API Response Time** | `api_response_time_ms` | $(t_{\text{resp}} - t_{\text{sent}}) \times 1000$ | $(t_{\text{confirm}} - t_{\text{sent}}) \times 1000$ | Thời gian người dùng / luồng gọi phía `Academic` phải chờ trước khi được giải phóng. Ở nhánh `ASYNC`, chỉ tốn vài ms để Broker xác nhận lưu hàng đợi. |
| 2 | **Queue Wait Time** | `queue_wait_time_ms` | `0.0` *(không qua hàng đợi MOM)* | $(t_{\text{recv}} - t_{\text{sent}}) \times 1000$ | Thời gian thông điệp nằm đợi trong `tuition.queue` (tăng cao khi Finance tạm dừng ở Kịch bản 2 hoặc khi đệm tải 150 req ở Kịch bản 4). |
| 3 | **Processing Time** | `processing_time_ms` | $(t_{\text{proc}} - t_{\text{recv}}) \times 1000$ | $(t_{\text{proc}} - t_{\text{recv}}) \times 1000$ | Thời gian thực thi nội tại ở tầng `Finance` (gồm độ trễ mô phỏng `artificial_delay_ms` + thời gian ghi CSDL). |
| 4 | **End-to-End Latency** | `e2e_latency_ms` | $(t_{\text{resp}} - t_{\text{sent}}) \times 1000$ *(số đo chuẩn tại Academic)* | $(t_{\text{proc}} - t_{\text{sent}}) \times 1000$ | Tổng thời gian đầu-cuối từ lúc yêu cầu phát sinh tại `Academic` cho đến khi hoàn tất vòng giao dịch. *(Ghi chú: trường `FinanceSyncResponse.e2e_latency_ms` đo tại Finance tới lúc commit DB $(t_{\text{proc}} - t_{\text{sent}})$, còn cột `e2e_latency_ms` trên Dashboard/CSV ở nhánh `SYNC` dùng giá trị toàn trình đo tại Academic để bao gồm cả chiều HTTP trả về và các lần `sync_retry` nếu có).* |

---

## 3. Quy chuẩn Correlation ID (`request_id`) Xuyên suốt Hệ thống (`CHK-14`)

Mỗi yêu cầu tạo khoản học phí được gán một mã định danh **`request_id` (UUID v4)** duy nhất ngay tại thời điểm tiếp nhận ở `academic-service` và truyền nguyên vẹn qua mọi ranh giới:

1. **Tầng HTTP (`Academic` → `Finance API`):** Truyền đồng thời trong trường `"request_id"` của JSON body và HTTP Header `X-Request-ID`.
2. **Tầng AMQP (`Academic` → `RabbitMQ` → `Finance Consumer`):** Truyền đồng thời trong trường `"request_id"` của JSON body và thuộc tính AMQP `message_id` + `correlation_id`.
3. **Tầng CSDL (`academic_db` & `finance_db`):** Làm khóa chính của `tuition_requests`, khóa chính của `processed_requests` (chống lặp lũy đẳng) và khóa đối chiếu của `tuition_invoices` + `finance_processing_logs`.
4. **Tầng Bất đồng bộ Python (`asyncio` Concurrency Safety):** Quản lý bằng `contextvars.ContextVar("request_id", default="-")` trong `shared/logger.py`, đảm bảo khi bắn đồng thời 150 request ở Kịch bản 4 không bao giờ xảy ra hiện tượng trộn lẫn `request_id` giữa các coroutine.

---

## 4. Định dạng Chuẩn JSON Structured Logging (`shared/logger.py`)

Mọi container Python (`academic-service`, `finance-api`, `finance-consumer`) ghi nhật ký ra `stdout` dưới dạng **1 dòng JSON hoàn chỉnh trên mỗi sự kiện** (NDJSON) để dễ lọc trực tiếp bằng `docker compose logs`:

```json
{
  "timestamp": "2026-12-03T08:30:45.129Z",
  "level": "INFO",
  "service_name": "academic-service",
  "request_id": "2c5f9b48-4f41-4a0d-9d4c-3f02b9f01a11",
  "event": "TUITION_ASYNC_QUEUED",
  "message": "Published tuition message with broker confirm",
  "mode": "ASYNC",
  "status": "QUEUED",
  "duration_ms": 4.125
}
```

### Danh mục Tên Sự kiện (`event`) Chuẩn hóa
- **Phía `academic-service`:** `TUITION_SYNC_SENT`, `TUITION_SYNC_RETRYING`, `TUITION_SYNC_COMPLETED`, `TUITION_SYNC_FAILED`, `TUITION_ASYNC_QUEUED`, `PUBLISH_FAILED`, `RUNTIME_CONFIG_UPDATED`, `ACADEMIC_STATE_RESET`.
- **Phía `finance-api` & `finance-consumer`:** `TUITION_RECEIVED`, `TUITION_PROCESSED`, `DUPLICATE_SKIPPED`, `VALIDATION_REJECTED`, `TRANSIENT_ERROR_RETRY`, `CRASH_BEFORE_ACK_TRIGGERED`.
