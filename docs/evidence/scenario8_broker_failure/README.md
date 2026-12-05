# Kịch bản 8 (`G4-11`): Khi Chính RabbitMQ Gián đoạn (Broker Failure) & Bài toán Outbox

> **Mã công việc:** `G4-11` | **Phụ trách:** Linh | **Review:** Phúc | **Checklist kiểm chứng:** `CHK-10`, `CHK-08`, `CHK-14`

---

## 1. Mục tiêu Thực nghiệm

Trong các Kịch bản 2–3, RabbitMQ đóng vai trò lớp đệm cứu cánh khi `Finance` gặp sự cố. Tuy nhiên, một đánh giá kiến trúc khách quan bắt buộc phải đặt câu hỏi ngược lại: **Điều gì xảy ra khi chính Message Broker (`rabbitmq`) bị sập, trong khi `academic-service` và `finance-api` vẫn đang hoạt động?**

Kịch bản 8 kiểm chứng 3 yêu cầu kỹ thuật cốt lõi:
1. **Không mất dấu lỗi âm thầm (`CHK-10`):** Nhờ bật **Publisher Confirms** (`publisher_confirms=True`) và kiểm tra kết nối trước khi gửi, `academic-service` phát hiện ngay Broker ngừng hoạt động trong `~1.0s` (`<= 3.5s`), cập nhật trạng thái `PUBLISH_FAILED` (`error_code = RABBITMQ_UNAVAILABLE`) vào `academic_db` và trả **HTTP `503 Service Unavailable`** thay vì báo thành công giả tạo.
2. **Đối chứng Single Point of Failure (SPOF):** Trong đúng khoảng thời gian `rabbitmq` bị dừng (`docker stop rabbitmq`), nhánh **Đồng bộ (`POST /academic/tuition/sync`)** gọi trực tiếp `finance-api:8002` vẫn hoàn tất `200 COMPLETED` bình thường.
3. **Tự phục hồi kết nối (`aio_pika.connect_robust`):** Ngay khi bật lại `docker start rabbitmq`, `academic-service` tự khôi phục phiên AMQP và xử lý thành công các yêu cầu Async kế tiếp mà không cần khởi động lại container `academic-service`.

---

## 2. Quy trình Tái lập & Bộ Bằng chứng Thực tế

- **Số liệu thô 13 giao dịch:** [`test8_broker_failure.csv`](./test8_broker_failure.csv)
- **Nhật ký NDJSON trích xuất từ `academic-service`:** [`academic_broker_failure_logs.jsonl`](./academic_broker_failure_logs.jsonl)
- **Ảnh minh chứng nhật ký `PUBLISH_FAILED` & đối chứng 4 pha:**

![Minh chứng Kịch bản 8 Broker Failure](./scenario8_publish_failed_log.svg)

### Tổng hợp Kết quả Đo đạc Thực tế (Độ trễ giả lập Finance = `300 ms`)

| Pha thực nghiệm | Trạng thái `rabbitmq` | Kênh gửi | Số lượng | Mã HTTP trả về | Trạng thái tại `academic_db` | Kết quả tại `finance_db` | `api_response_time_ms` trung bình | `e2e_latency_ms` trung bình |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **Pha 1:** Trước sự cố | `healthy` | `ASYNC` | 3 | `202 Accepted` | `QUEUED` (3/3) | `PROCESSED` (3/3) | `13.999 ms` | `606.998 ms` *(nối đuôi `prefetch=1`)* |
| **Pha 2:** Dừng Broker (`docker stop rabbitmq`) | `exited` | `ASYNC` | 5 | `503 Service Unavailable` | `PUBLISH_FAILED` (5/5) | *Không sang tới Finance* (0/5) | `1004.962 ms` | — |
| **Pha 3:** Đối chứng khi Broker đang tắt | `exited` | `SYNC` | 2 | `200 OK` | `COMPLETED` (2/2) | `PROCESSED` (2/2) | `325.752 ms` | `325.752 ms` |
| **Pha 4:** Khôi phục (`docker start rabbitmq`) | `healthy` | `ASYNC` | 3 | `202 Accepted` | `QUEUED` (3/3) | `PROCESSED` (3/3) | `14.295 ms` | `602.162 ms` |

- **Kiểm toán `CHK-08` (UTC & Độ trễ không âm):** 13/13 dòng có `sent_at` chuẩn UTC ISO-8601 (`.mmmZ`); mọi giá trị `api_response_time_ms`, `queue_wait_time_ms`, `processing_time_ms`, `e2e_latency_ms` đều `>= 0`.
- **Kiểm toán `CHK-14` (Correlation ID):** 13/13 `request_id` trong `test8_broker_failure.csv` khớp 1–1 với trường `"request_id"` trong [`academic_broker_failure_logs.jsonl`](./academic_broker_failure_logs.jsonl).

---

## 3. Tư liệu Chuyển giao cho Chương 5 (`G5-04`): Bài toán Dual-Write & Giải pháp Transactional Outbox Pattern

### 3.1. Hai hạn chế kiến trúc bộc lộ qua Kịch bản 8

1. **RabbitMQ trở thành điểm lỗi đơn (SPOF) của kênh Async trực tiếp:** Khi `rabbitmq` ngừng hoạt động ở Pha 2, toàn bộ 5 yêu cầu `POST /academic/tuition/async` bị từ chối với HTTP `503` (`PUBLISH_FAILED`), buộc phía client/sinh viên phải gửi lại thủ công dù `academic-db` của phân hệ Đào tạo vẫn đang hoạt động tốt.
2. **Bài toán Ghi kép (*Dual-Write Problem*):** Trong luồng Async hiện tại của `academic-service`:
   - Bước A: `INSERT INTO tuition_requests (..., status='PENDING')` trên `academic-db`.
   - Bước B: `await exchange.publish(...)` lên `rabbitmq` và chờ *Publisher Confirm*.
   - Bước C: `UPDATE tuition_requests SET status='QUEUED'` trên `academic-db`.
   
   Vì PostgreSQL (`academic-db`) và RabbitMQ là hai hệ thống lưu trữ phân tán độc lập không dùng giao thức 2PC/XA:
   - Nếu tiến trình `academic-service` bị mất điện *ngay sau Bước A nhưng trước Bước B*: bản ghi nằm kẹt vĩnh viễn ở trạng thái `PENDING` mà không bao giờ được đẩy lên hàng đợi.
   - Nếu tiến trình sập *ngay sau khi RabbitMQ đã nhận tin ở Bước B nhưng trước khi kịp `UPDATE` ở Bước C*: Finance vẫn tạo hóa đơn bình thường, nhưng `academic_db` lại hiển thị sai lệch là `PENDING`.

### 3.2. Giải pháp Chuẩn Công nghiệp: Transactional Outbox Pattern

Để triệt tiêu hoàn toàn cả *Dual-Write* lẫn sự phụ thuộc tức thời vào trạng thái sống của RabbitMQ lúc nhận request, hệ thống sản xuất (*Production*) áp dụng **Transactional Outbox Pattern**:

1. **Ghi nguyên tử trong 1 Local ACID Transaction duy nhất trên `academic-db`:**
   Khi sinh viên đăng ký học phần / phát sinh học phí, `academic-service` **không gọi trực tiếp RabbitMQ trong luồng HTTP** mà thực hiện chung một transaction PostgreSQL:
   ```sql
   BEGIN;
   INSERT INTO tuition_requests (...) VALUES (..., 'OUTBOX_PENDING');
   INSERT INTO outbox_events (event_id, aggregate_id, routing_key, payload, status, created_at)
   VALUES ($1, $2, 'tuition.created', $3::jsonb, 'NEW', NOW());
   COMMIT;
   ```
   Ngay sau `COMMIT`, API trả `202 Accepted` trong vài mili-giây **kể cả khi RabbitMQ đang sập hoàn toàn**!
2. **Tiến trình Outbox Relay (Polling Publisher hoặc Debezium CDC):**
   Một worker nền đọc các bản ghi `status = 'NEW'` trong `outbox_events` (`SELECT ... FOR UPDATE SKIP LOCKED`), publish lên RabbitMQ với `Publisher Confirms`:
   - Khi nhận Confirm ACK từ RabbitMQ → cập nhật `outbox_events.status = 'PUBLISHED'` và `tuition_requests.status = 'QUEUED'`.
   - Nếu RabbitMQ đang tắt → giữ nguyên `status = 'NEW'` để tự động thử lại ở chu kỳ sau.
3. **Kết hợp bắt buộc với Idempotency phía Consumer (`G3-11`):**
   Nếu Outbox Relay sập đúng sau khi publish lên RabbitMQ nhưng trước khi kịp đánh dấu `PUBLISHED` trong `academic-db`, lần quét sau Relay sẽ gửi lại cùng `request_id` đó (*At-least-once*). Nhờ bảng khóa `processed_requests(request_id PRIMARY KEY)` đã cài đặt ở `finance-service`, bản tin gửi lặp sẽ bị chặn an toàn (`DUPLICATE_SKIPPED`), khép kín chuỗi đảm bảo **Exactly-Once Processing mặt nghiệp vụ** từ đầu tới cuối!
