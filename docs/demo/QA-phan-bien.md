# BỘ CÂU HỎI PHẢN BIỆN CHUYÊN SÂU & ĐÁP ÁN BẢO VỆ ĐỒ ÁN (`G6-04`)

> **Mã công việc:** `G6-04` *(Đầu việc phối hợp chung cả nhóm)*  
> **Cấu trúc phân mảng:**  
> - **Phần I (Câu 1 → Câu 7):** Kiến trúc 6 Container, Academic Service, Sync Retry, Publisher Confirms, Dual-Write/Outbox & Đo lường UTC *(Phụ trách biên soạn: **Linh**)*  
> - **Phần II (Câu 8 → Câu 14):** RabbitMQ Persistence, Manual ACK, Retry `x-death`/DLQ, Crash-before-ACK & Khóa lũy đẳng `processed_requests` *(Phụ trách bổ sung: **Phúc**)*  
> - **Phần III (Câu 15 → Câu 20):** Giám sát Fallback `0.4s`, Reset 1-Click, Phương pháp Benchmark 150 req & Phân tích sai số đồng hồ ảo hóa *(Phụ trách bổ sung: **Đức**)*

---

## Phần I — Kiến trúc Hệ thống, Academic Service & Độ tin cậy Chiều gửi (Linh)

### Câu 1. Tại sao nhóm phải tách 6 container (đặc biệt tách `finance-api` và `finance-consumer`) thay vì chỉ dùng 4 container và cho Consumer chạy nền trong FastAPI `lifespan`?
- **Đáp án trọng tâm:**
  1. **Cô lập lỗi khi mô phỏng Crash-before-ACK (`CHK-03`, Kịch bản 5 & 6):** Để mô phỏng trung thực sự cố tiến trình chết đột ngột ngay sau khi `COMMIT` CSDL nhưng trước khi gửi `basic.ack`, worker buộc phải gọi `os._exit(1)` (đóng ngay TCP socket để RabbitMQ phát hiện mất kết nối và bật cờ `redelivered=true`). Nếu gộp chung trong 1 container với `finance-api`, lệnh `os._exit(1)` sẽ đánh sập luôn cả REST API điều khiển (`GET /api/logs`, `PATCH /api/config`) đúng lúc đang trình chiếu.
  2. **Mở rộng độc lập (*Independent Scaling*):** Thực tế sản xuất cho phép nhân bản riêng số lượng `finance-consumer` khi hàng đợi dồn ứ (Kịch bản 4) mà không cần nhân bản tầng HTTP API. Cả hai container vẫn dùng chung một `finance-service/Dockerfile` duy nhất nên không làm tăng chi phí bảo trì mã nguồn.

### Câu 2. Tại sao bên REST Đồng bộ dù đã bật `sync_retry` tối đa 2 lần vẫn không thể thay thế hàng đợi RabbitMQ?
- **Đáp án trọng tâm:**
  1. **Không vượt qua được sự cố kéo dài (Kịch bản 2):** Với `timeout = 3.0s` và `backoff = 0.2s`, cả 3 lần gọi (`1` gốc + `2` retry) đều diễn ra gói gọn trong vòng `~0.4–9.4 giây`. Khi `Finance` ngừng bảo trì vài chục giây hoặc vài phút, 100% yêu cầu vẫn thất bại hoàn toàn, chỉ làm sinh viên bị treo trình duyệt lâu gấp 3 lần (`CHK-13`).
  2. **Nguy cơ bão thử lại (*Retry Storm*, Kịch bản 4):** Dưới đỉnh tải 150 request đồng thời, bật `sync_retry ×2` đẩy độ trễ P95 vọt từ `488,63 ms` lên **`1223,38 ms`** (gấp `4,90 lần` so với Async `249,81 ms`). Khi dịch vụ đích bắt đầu quá tải, retry đồng bộ nhân lưu lượng truy cập lên gấp 3 lần và đánh sập dây chuyền hệ thống, trong khi RabbitMQ hấp thụ đỉnh tải vào đĩa và xả đều theo nhịp `prefetch_count = 1`.

### Câu 3. Nếu `academic-service` chỉ gọi `exchange.publish()` bình thường mà không bật `Publisher Confirms` và `mandatory=True` thì chuyện gì xảy ra?
- **Đáp án trọng tâm:**
  1. **Mất tin âm thầm (*Silent Data Loss*):** Trong AMQP 0-9-1, lệnh `basic.publish` mặc định là gửi một chiều không xác nhận (*fire-and-forget*). Nếu gói tin đang nằm trên bộ đệm socket mà `rabbitmq` sập (Kịch bản 8), `academic-service` vẫn tưởng đã gửi thành công và trả `202 QUEUED`, làm mất vĩnh viễn khoản thu học phí.
  2. **Rơi vào hố đen khi sai khóa định tuyến (`mandatory=True`):** Nếu Exchange `tuition.exchange` tồn tại nhưng chưa gắn queue hoặc gửi nhầm `routing_key`, mặc định RabbitMQ âm thầm hủy bỏ thông điệp và vẫn trả `Basic.Ack`! Nhờ bật kết hợp `publisher_confirms=True`, `on_return_raises=True` và `mandatory=True` (`CHK-10`), mọi tin không định tuyến được đều bị trả lại qua khung `Basic.Return`, ép `academic-service` ghi nhận `PUBLISH_FAILED` và báo lỗi HTTP `503` minh bạch.

### Câu 4. Điều gì xảy ra nếu `academic-service` vừa lưu `PENDING` vào `academic_db` xong thì mất điện trước khi publish lên RabbitMQ (hoặc publish xong nhưng sập trước khi `UPDATE QUEUED`)? Giải quyết triệt để thế nào?
- **Đáp án trọng tâm:**
  - Đây chính là bài toán **Ghi kép (*Dual-Write Problem*)** giữa 2 hệ thống phân tán không chung giao dịch ACID (`academic_db` và `rabbitmq`), được nhóm chỉ rõ từ thực nghiệm **Kịch bản 8 (`G4-11`)**.
  - **Giải pháp chuẩn công nghiệp:** Áp dụng **Transactional Outbox Pattern**: trong cùng 1 transaction PostgreSQL trên `academic_db`, hệ thống `INSERT` vào `tuition_requests` và `INSERT` sự kiện vào bảng `outbox_events` rồi `COMMIT` ngay (nhờ vậy API vẫn trả `202` kể cả khi RabbitMQ đang tắt!). Sau đó, một tiến trình *Outbox Relay* (hoặc *Debezium CDC* đọc WAL) quét `outbox_events` đẩy lên RabbitMQ với *Publisher Confirms*. Nếu Relay gửi lặp do sập trước khi đánh dấu `PUBLISHED`, bảng khóa `processed_requests` phía `Finance` sẽ tự động chặn trùng (`DUPLICATE_SKIPPED`), khép kín đảm bảo **Exactly-Once mặt nghiệp vụ**.

### Câu 5. Tại sao nhóm không đặt ràng buộc `UNIQUE(request_id)` trực tiếp trên bảng `tuition_invoices` cho đơn giản mà phải tách sang bảng `processed_requests`?
- **Đáp án trọng tâm:**
  1. **Phục vụ mục tiêu đối chứng khoa học (`CHK-01`):** Yêu cầu đề bài đòi hỏi minh họa và thực nghiệm trường hợp *thông điệp được xử lý lặp*. Nếu khóa cứng `UNIQUE(request_id)` ngay trên `tuition_invoices`, ở Kịch bản 5 khi tắt công tắc Idempotency, PostgreSQL vẫn chặn cứng không cho tạo hóa đơn thứ hai. Tách khóa sang `processed_requests(request_id PRIMARY KEY)` cho phép bật/tắt kiểm tra lũy đẳng động bằng cờ `idempotency_enabled` ngay trên giao diện mà vẫn đảm bảo nguyên tử tuyệt đối khi chạy chung 1 transaction `BEGIN ... COMMIT`.
  2. **Kiến trúc thực tế:** Bảng `processed_requests` đóng vai trò *Idempotency Key Store* độc lập với bảng nghiệp vụ (cho phép dọn dẹp theo TTL hoặc áp dụng chung cho nhiều loại sự kiện tài chính khác nhau ngoài hóa đơn học phí).

### Câu 6. Làm sao nhóm đảm bảo phép trừ thời gian giữa 2 container (`received_at - sent_at`) chính xác tới mili-giây và không bị âm do lệch múi giờ?
- **Đáp án trọng tâm:**
  1. **Đồng bộ tầng múi giờ (`CHK-08`):** Toàn bộ 6 container đặt `TZ=UTC`, mọi phiên kết nối `asyncpg` thực thi `SET TIME ZONE 'UTC'`, toàn bộ cột thời gian dùng `TIMESTAMPTZ` và xuất chuỗi chuẩn ISO-8601 có phần nghìn giây (`YYYY-MM-DDTHH:MM:SS.mmmZ`), triệt tiêu 100% lỗi lệch `+07:00`.
  2. **Xử lý thực tế sai số đồng hồ ảo hóa:** Tất cả 6 container chia sẻ chung nhân Linux của máy chủ Docker; tuy nhiên trên WSL2/Hyper-V đôi khi xuất hiện bước nhảy hiệu chỉnh đồng hồ nền (*wall-clock step*). Do đó hàm `calc_duration_ms` chặn biên dưới `max(0.0, delta_ms)` (kiểm toán 549 dòng CSV có `0` giá trị âm) và nhóm dùng **trung vị P50 / phân vị P95** thay cho trung bình cộng đơn thuần để loại bỏ nhiễu ngoại lai.

### Câu 7. Tại sao ở Kịch bản 2 khi tắt sạch cả `finance-api` và `finance-consumer` mà trang Demo Dashboard vẫn chạy mượt, không bị treo hay báo lỗi 500?
- **Đáp án trọng tâm:**
  1. Dashboard được phục vụ tĩnh trực tiếp từ `academic-service` (`:8001`), hoàn toàn không gọi trực tiếp sang cổng `:8002` của Finance từ trình duyệt (`CHK-06`).
  2. Tại backend `GET /monitor/overview` (`CHK-04`), lệnh lấy dữ liệu từ `finance-api` và RabbitMQ HTTP API được bọc trong `asyncio.gather(..., return_exceptions=True)` với ngưỡng **timeout cứng `0.4 giây`**. Khi Finance tắt, sau đúng `0.4s` API tự động chuyển sang chế độ *Graceful Fallback*: vẫn trả `HTTP 200 OK` kèm `finance_online: false`, giữ nguyên danh sách yêu cầu từ `academic_db` và hiển thị trực tiếp con số `tuition.queue Ready = 10` đang tăng lên trên RabbitMQ.

---

## Phần II — RabbitMQ Persistence, Retry/DLQ & Consumer Idempotency (Phúc bổ sung Câu 8 → Câu 14)

*(Dành cho Phúc cập nhật chi tiết phần cơ chế Mnesia node identity, `x-death` header, `prefetch_count`, Quorum Queues và so sánh DB lock vs Redis lock).*

---

## Phần III — Giám sát, Kiểm thử Tự động & Phân tích Benchmark (Đức bổ sung Câu 15 → Câu 20)

*(Dành cho Đức cập nhật chi tiết phần thứ tự Purge-before-Truncate trong Reset 1-Click, chống CSV Formula Injection, cấu trúc bộ test `LIVE_E2E=1` và diễn giải 5 biểu đồ thực nghiệm).*
