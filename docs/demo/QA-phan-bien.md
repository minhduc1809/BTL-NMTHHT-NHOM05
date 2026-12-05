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
  1. **Không vượt qua được sự cố kéo dài (Kịch bản 2):** Với `timeout = 3.0s` và `backoff = 0.15s`, cả 3 lần gọi (`1` gốc + `2` retry) đều diễn ra gói gọn trong vòng `~0.3–9.3 giây`. Khi `Finance` ngừng bảo trì vài chục giây hoặc vài phút, 100% yêu cầu vẫn thất bại hoàn toàn, chỉ làm sinh viên bị treo trình duyệt lâu gấp 3 lần (`CHK-13`).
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

### Câu 8. Vì sao consumer phải dùng Manual ACK (`auto_ack=False`) và `prefetch_count = 1`? Nếu để `auto_ack=True` thì sao?
- **Đáp án trọng tâm:**
  1. **`auto_ack=True` biến hệ thống thành at-most-once:** Broker coi thông điệp là "xong" ngay khi đẩy sang socket của consumer, nên nếu worker sập giữa lúc đang xử lý thì tin **mất vĩnh viễn** — không có `redelivered`, không có log nào để đối soát. Với nghiệp vụ học phí, "mất" nguy hiểm hơn "lặp" vì sinh viên đã đóng tiền mà không có hóa đơn.
  2. **Manual ACK sau `COMMIT` là điều kiện để có At-least-once:** Toàn bộ Kịch bản 5 & 6 (`G4-08`, `G4-09`) chỉ quan sát được 2 lần nhận tin (`redelivered=False` rồi `True`) vì code gọi `message.ack()` **sau** khi transaction PostgreSQL commit xong (`consumer.py`, nhánh `action == "ack"`). Đó cũng là lý do `os._exit(1)` mô phỏng được đúng sự cố "đã ghi DB nhưng chưa ACK".
  3. **`prefetch_count = 1` khoanh vùng thiệt hại:** Mỗi consumer chỉ giữ tối đa 1 tin chưa ACK, nên khi sập chỉ 1 tin bị giao lại; đồng thời giữ được thứ tự xử lý. Cái giá là **thông lượng thấp và E2E cao**: Kịch bản 1, 20 tin dồn vào 1 consumer `~301 ms/tin` cho `queue_wait` P50 `2941,99 ms`; Kịch bản 4 với 150 tin đẩy `queue_wait` max lên `47,86 s`. Đây là đánh đổi **có ý thức** cho phạm vi demo; môi trường sản xuất nên nâng `prefetch` lên `10–50` và nhân bản consumer (xem Câu 14).
  4. **Bảo vệ khi Broker restart giữa lúc đang chờ:** `ack()`/`nack()` được bọc `try/except (AMQPException, RuntimeError, ConnectionError)` — nếu kênh AMQP chết trong lúc worker đang `sleep(artificial_delay_ms)`, hệ thống ghi log `SETTLEMENT_FAILED` và để tin ở trạng thái **unacked** (sẽ được giao lại) thay vì ném traceback rồi mất ngữ cảnh.

### Câu 9. Cơ chế Retry Queue hoạt động thế nào? Vì sao lỗi tạm thời không dùng `nack(requeue=True)`?
- **Đáp án trọng tâm:**
  1. **`requeue=True` tạo vòng quay đói CPU (*busy-loop*):** Tin bị đẩy trở lại **đầu** queue ngay lập tức và được giao lại tức thì cho chính consumer đó, không có thời gian chờ. Với một poison message, vòng lặp này chạy hàng nghìn lần/giây và **che mất** bản chất lỗi (dữ liệu sai thì retry bao nhiêu lần vẫn sai).
  2. **Retry Queue = TTL + Dead Letter ngược chiều:** `tuition.retry` khai báo `x-message-ttl = 3000` và `x-dead-letter-exchange = tuition.exchange` / `x-dead-letter-routing-key = tuition.created`. Tin lỗi tạm thời được **republish** sang `tuition.retry`, nằm đó đúng `3 s`, hết TTL thì RabbitMQ tự dead-letter **quay lại** `tuition.queue`. Nhờ vậy có "khoảng lặng" 3 giây giữa hai lần thử.
  3. **Đếm số lần thử bằng header `x-death`:** Mỗi lần hết TTL ở `tuition.retry`, RabbitMQ ghi/increment một entry `reason = "expired"`, `queue = "tuition.retry"`, `count = n`. Hàm `_retry_count()` cộng tổng `count` của các entry khớp `expired + tuition.retry`; khi đạt `MAX_RETRIES = 3` thì chuyển sang `nack(requeue=False)` để vào DLQ. Cách này **không cần biến đếm ngoài Broker** và vẫn đúng sau khi Broker restart.
  4. **Không bao giờ ACK trước khi republish thành công:** `_publish_to_retry()` publish bản sao với `delivery_mode=2`, `mandatory=True` **trước**, rồi mới ACK bản gốc. Nếu publish retry thất bại (unroutable), code ghi `TRANSIENT_RETRY` + `error_detail` và đẩy **bản gốc** sang DLQ thay vì ACK — để không mất tin trong mọi nhánh.
  5. **Kiểm chứng:** Kịch bản 7 cho thấy `tuition.retry Ready = 0` sau khi xử lý 2 poison message, tức poison đi **thẳng** DLQ đúng thiết kế (`CHK-11`); unit test `test_retry_count_uses_x_death_expiration_entries` và `test_transient_error_retries_until_three_expirations` khẳng định biên 3 lần.

### Câu 10. Điều gì bảo đảm thông điệp không mất khi chính RabbitMQ khởi động lại? Giới hạn của cách làm này?
- **Đáp án trọng tâm:**
  1. **Ba lớp bền vững phải đủ cùng lúc:** (i) `hostname: rabbitmq` + `RABBITMQ_NODENAME=rabbit@rabbitmq` cố định để Mnesia **không sinh node mới** khi container bị recreate; (ii) named volume `rabbitmq_data:/var/lib/rabbitmq` để dữ liệu nằm ngoài vòng đời container; (iii) `durable=true` cho exchange/queue + message `delivery_mode=2` (PERSISTENT). Thiếu bất kỳ lớp nào, tin sẽ mất dù hai lớp kia còn.
  2. **Publisher Confirm là điều kiện trả `202`:** `academic-service` chỉ ghi `QUEUED` sau khi Broker xác nhận đã nhận và ghi bền vững; vì vậy `academic_db` không bao giờ báo "đã gửi" cho một tin chỉ nằm trong buffer.
  3. **Số liệu Kịch bản 3 (`G4-06`):** `tuition.queue Ready = 10` trước restart → **vẫn `10`** sau `docker restart rabbitmq` (Broker gián đoạn `~20,6 s`) → `0` sau khi consumer kết nối lại và xử lý đủ 10/10. `queue_wait` đo được `24,3–26,9 s` chính là khoảng thời gian tin nằm chờ xuyên qua lần restart — nếu Mnesia mất hoặc message không persistent thì **không có** con số này để đo.
  4. **Giới hạn cần nói thật:** Kịch bản 3 chỉ chứng minh bền vững qua **restart tiến trình**, không chứng minh chịu **mất node/ổ đĩa**. Đồ án chạy 1 Broker node + 1 volume: hỏng đĩa hoặc `docker compose down -v` là mất toàn bộ. Muốn bền vững thật phải dùng **Quorum Queue** (`x-queue-type: quorum`, Raft, ≥ 3 node) — khi đó Publisher Confirm mang nghĩa mạnh hơn: "đa số node đã ghi nhận".

### Câu 11. Vì sao đặt khóa lũy đẳng trong PostgreSQL (`processed_requests`) mà không dùng Redis `SET NX`? Đánh đổi là gì?
- **Đáp án trọng tâm:**
  1. **Nguyên tử với nghiệp vụ là tiêu chí quyết định:** `INSERT INTO processed_requests ... ON CONFLICT DO NOTHING` chạy **trong cùng transaction** với `INSERT INTO tuition_invoices`. Không tồn tại trạng thái "đã đánh dấu nhưng chưa có hóa đơn" (hoặc ngược lại). Với Redis, hai hệ thống độc lập tạo ra hai cửa sổ hỏng: chết sau `SET NX` nhưng trước `INSERT` ⇒ **khóa tồn tại, hóa đơn mất**; hoặc TTL hết hạn trước khi commit ⇒ **mất khóa, tạo hóa đơn trùng**.
  2. **Chi phí gần như bằng 0 (đo được):** Lần giao lại ở Kịch bản 5 (tạo hóa đơn) mất `4,502 ms`; ở Kịch bản 6 (kiểm tra trùng + ghi log `DUPLICATE_SKIPPED`) mất `5,281 ms` — chênh `0,779 ms`, **dưới 0,3 %** của `artificial_delay_ms = 300 ms` và nằm trong biên nhiễu đo. Redis nhanh hơn về lý thuyết nhưng không đáng đổi lấy rủi ro mất đồng bộ.
  3. **Khóa DB cho phép bật/tắt để thực nghiệm:** Cờ `idempotency_enabled` trong `finance_runtime_config` đổi được từ Dashboard, nên Kịch bản 5 (OFF → **2 hóa đơn**) và Kịch bản 6 (ON → **1 hóa đơn**, `DUPLICATE_SKIPPED`) chạy trên **cùng** một codebase, không phải `ALTER TABLE`. Một `UNIQUE(request_id)` cứng trên `tuition_invoices` sẽ chặn cả trường hợp nghiệp vụ hợp lệ (một yêu cầu sinh nhiều hóa đơn).
  4. **Redis vẫn có chỗ, nhưng chỉ là lớp phụ:** `SET NX` + TTL phù hợp làm **chặn sớm** giảm tải cho DB, hoặc chống spam theo IP; không nên là lớp bảo đảm cuối cùng cho tính toàn vẹn kế toán.

### Câu 12. Poison Message vào DLQ rồi thì làm gì? Replay có an toàn không?
- **Đáp án trọng tâm:**
  1. **DLQ là nơi cách ly, không phải nơi xử lý:** Kịch bản 7 gửi 7 tin (2 poison: `amount = -500000` và `student_id` rỗng) → `tuition.queue` drain về `0`, `tuition.dlq Ready = 2`, `tuition.retry = 0`; 5 tin hợp lệ vẫn tạo `invoice_id 1 → 5` với `~102 ms/tin`. Poison bị từ chối **trước khi** chạm bảng hóa đơn (`processing_time_ms = 0,0`) nên không chiếm chỗ và không làm tắc luồng chính.
  2. **Trước khi replay phải có đối soát:** mỗi lần từ chối đều ghi `finance_processing_logs` với `action_result = VALIDATION_REJECTED` + `error_detail`, còn payload gốc nằm trong DLQ (`message_id` = `request_id`). Hai nguồn này khớp nhau 1–1 nên biết chính xác tin nào hỏng, hỏng vì gì.
  3. **Thiết kế replay an toàn (đề xuất, chưa triển khai):** đọc tin với `ackmode = ack_requeue_false` (tiêu thụ thật) → **giữ nguyên `request_id` gốc** khi publish lại → nếu tin đã từng được xử lý thành công, `processed_requests` sẽ chặn (`DUPLICATE_SKIPPED`); ghi log `DLQ_REPLAYED`; đặt giới hạn số lần replay để tránh vòng lặp. Về quyền, user `tuition_app` nay có `read: ^tuition\..*` nên đọc được payload DLQ.
  4. **Trung thực về phạm vi:** đồ án **chưa** cài endpoint replay — đây là hướng mở rộng đã nêu ở Chương 5/6, không phải tính năng đã có.

### Câu 13. Nếu RabbitMQ chết đúng lúc `academic-service` đang publish thì hệ thống phát hiện thế nào? Có mất yêu cầu không?
- **Đáp án trọng tâm:**
  1. **Phát hiện trong ~1 giây, không báo thành công giả:** publisher chờ sự kiện `connected` tối đa `1 s`, publish với `mandatory=True` + `publisher_confirms=True` + `on_return_raises=True` và timeout publish `3 s`. Khi Broker tắt, lỗi bị bắt và ánh xạ thành `PUBLISH_FAILED` + HTTP `503` (`error_code = RABBITMQ_UNAVAILABLE`), đồng thời `academic_db` ghi đúng trạng thái — không có chuyện trả `202` cho một tin không tới được queue.
  2. **Số liệu Kịch bản 8 (`G4-11`):** `5/5` yêu cầu Async nhận `503` với `api_response_time_ms ≈ 1004,96 ms`; đối chứng trong cùng thời điểm, `2/2` yêu cầu Sync gọi thẳng `finance-api` vẫn `200 COMPLETED` (`~325,75 ms`) — chứng minh điểm lỗi nằm ở Broker, không ở nghiệp vụ. Sau `docker start rabbitmq`, `connect_robust` tự khôi phục và `3/3` yêu cầu kế tiếp được nhận (`202`).
  3. **Có mất yêu cầu — và đó là lý do cần Outbox:** ở luồng hiện tại, yêu cầu bị **từ chối minh bạch** và client phải gửi lại; nếu chấp nhận rủi ro "mất yêu cầu khi Broker chết", hệ thống vi phạm yêu cầu đề bài. `Transactional Outbox` giải quyết bằng cách ghi sự kiện vào bảng outbox **cùng transaction** với `tuition_requests`, trả `202` ngay cả khi Broker tắt, rồi relay publish sau — kết hợp khóa lũy đẳng ở consumer để đạt exactly-once nghiệp vụ.
  4. **Chi tiết vận hành đáng nêu:** khi Broker chết giữa chừng, `RobustConnection` có thể bị leak nếu không theo dõi; mã nguồn đã xử lý bằng cách bọc `connection_class` để giữ tham chiếu và reset handle theo `generation` (commit `f490434`), tránh rò rỉ kết nối sau nhiều lần restart.

### Câu 14. Chạy nhiều consumer song song có an toàn không? Khi scale thì `prefetch` và các công tắc demo ảnh hưởng ra sao?
- **Đáp án trọng tâm:**
  1. **An toàn về nghiệp vụ nhờ khóa ở tầng PostgreSQL:** nhiều consumer chỉ là nhiều transaction cạnh tranh; `INSERT ... ON CONFLICT DO NOTHING` trên `processed_requests(request_id PK)` bảo đảm **chỉ một** transaction nhận được `RETURNING request_id`, các transaction còn lại nhận `NULL` và đi nhánh `DUPLICATE_SKIPPED`. Không cần khóa phân tán, không cần leader election.
  2. **`prefetch` là núm vặn thông lượng:** với `prefetch = 1` và 1 consumer, Kịch bản 4 cho `queue_wait` P50 `22.911,71 ms` / max `47.858,40 ms` (150 tin × `~301 ms`). Tăng `prefetch` lên `10–50` và chạy 3–5 replica sẽ giảm mạnh `queue_wait`, đổi lại: (i) mất bảo đảm thứ tự xử lý giữa các tin; (ii) blast radius khi một replica sập lớn hơn (nhiều tin unacked được giao lại cùng lúc).
  3. **Có hai thứ phải tắt trước khi scale:** công tắc `simulate_crash_before_ack` là **toàn cục** trong `finance_runtime_config`, nên nếu bật thì mọi replica đều có thể `os._exit(1)` khi nhận tin mới; và script demo `run_scenario.py --scenario 5/6` giả định **đúng một** consumer để đếm số hóa đơn. Khi scale phải tắt cờ này và chạy lại bộ test.
  4. **Kết luận:** kiến trúc sẵn sàng mở rộng ngang mà **không phải sửa code nghiệp vụ**, nhưng phải điều chỉnh `prefetch`, số replica và tắt các công tắc mô phỏng sự cố — đây là nội dung đã nêu ở Chương 5 (mục 5.5.1) và Chương 6 (khuyến nghị 3).

---

## Phần III — Giám sát, Kiểm thử Tự động & Phân tích Benchmark (Đức bổ sung Câu 15 → Câu 20)

*(Dành cho Đức cập nhật chi tiết phần thứ tự Purge-before-Truncate trong Reset 1-Click, chống CSV Formula Injection, cấu trúc bộ test `LIVE_E2E=1` và diễn giải 5 biểu đồ thực nghiệm).*
