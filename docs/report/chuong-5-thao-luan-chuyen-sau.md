# CHƯƠNG 5 — THẢO LUẬN CHUYÊN SÂU: XỬ LÝ LẶP, OUTBOX VÀ ĐÁNH ĐỔI KIẾN TRÚC

> **Mã công việc:** `G5-04`
> **Người phụ trách:** Phúc | **Hỗ trợ / Review:** Đức
> **Nguồn dữ liệu:** 8 kịch bản thực nghiệm tại [`docs/evidence/`](../evidence/) (`G4-04` → `G4-11`), tổng **549 giao dịch** có `request_id` truy vết 1–1
> **Trạng thái:** bản thảo Chương 5 — việc đánh số hình/bảng tự động và biên tập định dạng được thực hiện ở `G5-07`
> **Đề tài:** *So sánh tích hợp đồng bộ và bất đồng bộ thông qua Middleware — Bài toán truyền yêu cầu tạo khoản học phí từ Academic sang Finance*

---

# CHƯƠNG 5. THẢO LUẬN CHUYÊN SÂU

Chương 4 đã trả lời câu hỏi **"cái gì xảy ra"** bằng số đo: phương án bất đồng bộ phản hồi nhanh hơn `~72×` ở tải thường (P50 `4,31 ms` so với `310,41 ms`), giữ được `10/10` yêu cầu khi Finance sập trong khi Đồng bộ mất trắng `10/10`, nhưng lại tạo ra **hai hóa đơn trùng** cho cùng một `request_id` ở Kịch bản 5 và **từ chối `5/5` yêu cầu** khi chính Broker sập ở Kịch bản 8.

Chương 5 trả lời câu hỏi **"vì sao"** và **"phải làm gì"**: bản chất của ngữ nghĩa *at-least-once* và cái giá phải trả để biến nó thành *exactly-once về nghiệp vụ*; các lựa chọn đặt khóa lũy đẳng và đánh đổi giữa chúng; bài toán *Dual-Write* cùng **Transactional Outbox Pattern**; giới hạn của một Broker đơn node và **Quorum Queues**; cuối cùng là bảng đánh đổi 8 tiêu chí để ra quyết định kiến trúc theo ngữ cảnh.

---

## 5.1. Ngữ nghĩa chuyển thông điệp (Delivery Semantics) và nguồn gốc của việc xử lý lặp

### 5.1.1. Cơ chế không thể tránh của ACK sau khi commit

Trong mô hình AMQP 0-9-1, Broker chỉ biết một điều về consumer: **đã nhận hay chưa nhận ACK**. Broker hoàn toàn không biết consumer đã ghi dữ liệu vào PostgreSQL hay chưa. Vì vậy, mọi thiết kế trung thực đều buộc consumer phải **commit DB trước, ACK sau** — thứ tự ngược lại (ACK trước, commit sau) sẽ biến một lần sập thành mất dữ liệu vĩnh viễn.

Chính thứ tự này tạo ra một khe hở không thể bịt bằng cấu hình:

```text
Consumer nhận message  →  BEGIN  →  INSERT invoice  →  COMMIT  →  [SẬP]  →  chưa kịp ACK
                                                                   ↑
                                          Broker coi như chưa giao được
                                          → giao lại với redelivered = true
```

Đồ án đã mô phỏng đúng khe hở đó bằng cờ `simulate_crash_before_ack`: consumer ghi hóa đơn, `COMMIT`, rồi gọi `os._exit(1)` **trước** `message.ack()`. Kết quả đo ở Kịch bản 5 (`G4-08`) và Kịch bản 6 (`G4-09`) là hai lần nhận tin cho **cùng một** `request_id`:

| Quan sát | Kịch bản 5 (Idempotency **OFF**) | Kịch bản 6 (Idempotency **ON**) |
| :--- | :--- | :--- |
| Số lần consumer nhận tin | **2** (`redelivered=False` rồi `True`) | **2** (`redelivered=False` rồi `True`) |
| `action_result` lần 1 | `CRASH_BEFORE_ACK` | `CRASH_BEFORE_ACK` |
| `action_result` lần 2 | `PROCESSED` | **`DUPLICATE_SKIPPED`** |
| Số hóa đơn trong `tuition_invoices` | **2** (`#1`, `#2` — tổng `19.800.000 đ`) | **1** (`#1` — `9.900.000 đ`) |
| `processing_time_ms` lần 2 | `4,502 ms` | `5,281 ms` |
| `queue_wait_time_ms` lần 2 | `1803,731 ms` | `1762,507 ms` |

> `queue_wait` của lần giao lại (`~1,76–1,80 s`) chính là **chi phí hạ tầng của một lần sập**: Broker phải chờ Docker khởi động lại container rồi mới giao lại được. Con số này chỉ xuất hiện ở kiến trúc bất đồng bộ; ở nhánh Đồng bộ, sự cố tương đương biểu hiện thành `504` sau `3 s` và **không có cơ chế giao lại nào cả**.

### 5.1.2. Bốn mức ngữ nghĩa và giới hạn lý thuyết

| Ngữ nghĩa | Cơ chế đạt được | Rủi ro còn lại | Liên hệ thực nghiệm |
| :--- | :--- | :--- | :--- |
| **At-most-once** | ACK trước khi xử lý (`auto_ack`) | **Mất tin** khi consumer sập | Không dùng trong đồ án — vi phạm yêu cầu kế toán |
| **At-least-once** | Commit DB → ACK (`auto_ack=False`, `prefetch=1`) | **Xử lý lặp** khi ACK thất bại | Kịch bản 5: 2 hóa đơn |
| **Exactly-once tầng vận chuyển** | Giao thức 2PC/XA giữa Broker và DB | Chi phí khóa phân tán, không phải mọi Broker/DB hỗ trợ | Không triển khai (xem 5.1.3) |
| **Exactly-once tầng nghiệp vụ** | At-least-once + **khóa lũy đẳng** trong cùng transaction | Không có (nếu khóa được bảo vệ đúng) | Kịch bản 6: 1 hóa đơn |

**At-least-once là mức thấp nhất còn chấp nhận được cho nghiệp vụ tài chính**, vì nó chỉ sai theo hướng "thừa" — và cái "thừa" đó có thể bị chặn ở tầng nghiệp vụ. Ngược lại, at-most-once sai theo hướng "thiếu", tức sinh viên đã đóng tiền nhưng hệ thống không có hóa đơn, và không có cách nào phát hiện nếu không có đối soát thủ công.

### 5.1.3. Vì sao "Exactly-once ở tầng vận chuyển" là bất khả thi trong thực tế

Để Broker và CSDL cùng cam kết trong một giao dịch nguyên tử, cần giao thức **2PC/XA**: Broker phải giữ khóa tài nguyên cho tới khi CSDL xác nhận. Hệ quả là (i) giảm mạnh thông lượng vì mọi message đều phải qua pha *prepare* và *commit* phân tán; (ii) tăng thời gian giữ khóa, dễ tạo deadlock giữa nhiều consumer; (iii) phụ thuộc vào việc **cả** Broker **và** driver CSDL hỗ trợ XA — điều mà `aio-pika` + `asyncpg` không cung cấp.

Kleppmann gọi đây là *"exactly-once delivery is a lie"* `[2]`: 2PC/XA tốn khóa phân tán và không phải Broker/DB nào cũng hỗ trợ `[6]`. chỉ có thể đạt **exactly-once processing** (xử lý đúng một lần về mặt hiệu ứng), bằng cách kết hợp giao lại tự do với **thao tác lũy đẳng**. Đồ án chọn đúng con đường này.

---

## 5.2. Cơ chế Idempotency: đặt khóa ở đâu là quyết định kiến trúc

### 5.2.1. Phương án đã chọn — khóa trong PostgreSQL, cùng transaction với nghiệp vụ

Bảng `processed_requests` với `request_id` là khóa chính, được chèn **trong cùng transaction** với `tuition_invoices` — hiện thực hoá *idempotent receiver* `[7]` bằng upsert của PostgreSQL `[9]`:

```sql
BEGIN;
INSERT INTO processed_requests (request_id, processed_at)
VALUES ($1, $2)
ON CONFLICT (request_id) DO NOTHING
RETURNING request_id;          -- NULL ⇒ request này đã được xử lý trước đó

-- Nếu RETURNING trả về NULL: không INSERT hóa đơn, ghi log DUPLICATE_SKIPPED rồi ACK.
-- Nếu trả về request_id: INSERT INTO tuition_invoices (...) rồi ghi log PROCESSED.
COMMIT;
```

Ba tính chất quan trọng của phương án này:

1. **Nguyên tử với nghiệp vụ.** Việc "đánh dấu đã xử lý" và việc "tạo hóa đơn" nằm trong **một** ranh giới transaction của PostgreSQL. Không tồn tại trạng thái trung gian "đã đánh dấu nhưng chưa có hóa đơn" (hoặc ngược lại) — đây chính là điểm mà mọi phương án khóa bên ngoài CSDL đều thất bại.
2. **Khóa thắng cuộc đua tự nhiên.** `ON CONFLICT DO NOTHING` dựa trên ràng buộc khóa chính, nên hai consumer chạy song song (khi mở rộng ngang) cũng chỉ một bên nhận được `RETURNING`. Không cần phân tán khóa, không cần TTL.
3. **Chi phí gần như bằng 0.** Đo được ở Kịch bản 5 và 6: lần xử lý thứ hai mất `4,502 ms` (tạo hóa đơn) so với `5,281 ms` (kiểm tra trùng + ghi log). Chênh lệch `0,779 ms` — **nhỏ hơn 1 ms**, tức dưới `0,3 %` so với `artificial_delay_ms = 300 ms` của nghiệp vụ, và nằm trong biên nhiễu đo đạc. Kết luận: **khóa lũy đẳng gần như miễn phí so với lợi ích chống trùng**.

### 5.2.2. Vì sao không đặt `UNIQUE(request_id)` trên chính bảng hóa đơn

Đây là bẫy `CHK-01` mà đồ án cố tình tránh. Ba lý do:

1. **Ràng buộc cứng không bật/tắt được.** Đề bài yêu cầu **thực nghiệm cả hai trạng thái** (Kịch bản 5 tạo 2 hóa đơn trùng, Kịch bản 6 chặn trùng). Một `UNIQUE` ở schema là vĩnh viễn — muốn demo trạng thái "OFF" phải `ALTER TABLE` giữa phiên, không trung thực và không tái lập được.
2. **`UNIQUE` chặn sai ngữ nghĩa nghiệp vụ.** Một `request_id` có thể tương ứng **nhiều hóa đơn hợp lệ** (ví dụ: học phí chia 2 đợt, hoặc một yêu cầu đăng ký tạo hóa đơn học phí + hóa đơn phụ phí). `UNIQUE` sẽ chặn nhầm và biến lỗi nghiệp vụ thành lỗi ràng buộc dữ liệu.
3. **Khóa ở bảng riêng cho phép lưu ngữ cảnh.** `processed_requests` có thể mở rộng thêm `processed_at`, `channel`, `trace_id`… phục vụ truy vết và đối soát, điều mà một index `UNIQUE` không làm được.

### 5.2.3. So sánh bốn phương án đặt khóa

| Tiêu chí | **DB transaction (đã chọn)** | Redis `SET NX` + TTL | `UNIQUE` trên bảng nghiệp vụ | Không khóa |
| :--- | :--- | :--- | :--- | :--- |
| Nguyên tử với `INSERT` hóa đơn | ✅ Cùng một transaction | ❌ Hai hệ thống độc lập | ✅ Cùng DB | — |
| Hiệu năng (chi phí mỗi lần chặn) | `~5,3 ms` (đo được) | `~0,3–1 ms` (ước tính, **chưa đo** trong đồ án) | `~0 ms` nhưng **chặn cả trường hợp hợp lệ** | `0 ms` |
| Bật/tắt được để thực nghiệm | ✅ Cờ `idempotency_enabled` trong DB | ✅ (nhưng phải xóa key) | ❌ Phải `ALTER TABLE` | ✅ (chính là chế độ OFF) |
| Rủi ro mất đồng bộ | Không có | ⚠️ Chết giữa `SET NX` và `INSERT` ⇒ khóa tồn tại nhưng **mất hóa đơn**; TTL hết hạn trước khi commit ⇒ mất khóa | Không | ✅ Rủi ro cao nhất: 2 hóa đơn |
| Chi phí vận hành | Không thêm hạ tầng | **+1 hệ thống** (Redis, HA, backup) | Không | Không |
| Phù hợp làm khóa chống lặp DLQ replay | ✅ Nếu giữ nguyên `request_id` | ⚠️ Cần đồng bộ TTL với thời gian replay | ❌ | ❌ |

**Kết luận:** Redis `SET NX` `[11]` nhanh hơn nhưng **không nguyên tử với nghiệp vụ**, nên chỉ phù hợp làm lớp giảm tải phía trước, không phải lớp bảo đảm cuối cùng. Với quy mô đồ án (`prefetch=1`, hàng trăm giao dịch), PostgreSQL là lựa chọn đúng: chậm hơn `~5 ms` nhưng đúng đắn tuyệt đối.

### 5.2.4. Giới hạn cần nêu trung thực

Khóa lũy đẳng chỉ bảo vệ **trong phạm vi dữ liệu còn tồn tại**. Nếu chạy `POST /monitor/reset` — vốn `TRUNCATE processed_requests` — rồi Broker giao lại một thông điệp cũ, hệ thống sẽ tạo hóa đơn lần nữa. Vì vậy quy trình vận hành bắt buộc là: **reset phải đi kèm purge cả 3 queue** (script thực nghiệm và `/monitor/reset` đều làm đúng thứ tự này). Với dữ liệu thật, `processed_requests` phải có chính sách lưu trữ dài hơn **thời gian sống tối đa của message trong Broker** (kể cả DLQ) — nếu không, khóa sẽ bị dọn trước khi tin được giao lại.

---

## 5.3. Bài toán Dual-Write và Transactional Outbox Pattern

### 5.3.1. Ghi kép — nơi hệ thống mất tính nguyên tử

Luồng Async hiện tại của `academic-service` gồm ba bước trên **hai hệ thống lưu trữ khác nhau**:

| Bước | Thao tác | Hệ thống | Thời điểm đo được |
| :--- | :--- | :--- | :--- |
| **A** | `INSERT INTO tuition_requests (status='PENDING')` | `academic-db` | trước khi publish |
| **B** | `exchange.publish(..., mandatory=True)` + chờ **Publisher Confirm** | `rabbitmq` | Tổng bước A+B khi Broker sống: `~4,3–17,0 ms` tuỳ kịch bản (Kịch bản 1: `4,31–5,95 ms`; Kịch bản 2: `5,2–6,5 ms`; Kịch bản 8: `12,0–17,0 ms`); khi Broker sập: **`1004,96 ms` rồi thất bại** (Kịch bản 8) |
| **C** | `UPDATE tuition_requests SET status='QUEUED'` | `academic-db` | sau khi có confirm |

Vì PostgreSQL và RabbitMQ không chia sẻ một giao dịch 2PC, tồn tại hai cửa sổ hỏng:

- **Hỏng sau A, trước B:** bản ghi `PENDING` nằm kẹt vĩnh viễn, không bao giờ tới hàng đợi. Sinh viên đã "đăng ký" nhưng Finance không có hóa đơn.
- **Hỏng sau B, trước C:** Finance đã tạo hóa đơn nhưng `academic_db` vẫn hiển thị `PENDING` — sai lệch trạng thái giữa hai phân hệ.

Kịch bản 8 (`G4-11`) cho thấy **rủi ro thứ ba, phổ biến hơn cả**: Broker chết làm bước B thất bại **ngay lập tức và toàn bộ** — `5/5` yêu cầu Async nhận `503 PUBLISH_FAILED` sau `1004,96 ms` mỗi yêu cầu, trong khi `academic-service` và `finance-api` vẫn sống bình thường (đối chứng: `2/2` yêu cầu Sync vẫn `200 COMPLETED` ở `325,75 ms`). Nghĩa là khả năng tiếp nhận của phân hệ Đào tạo bị **treo theo Broker**, dù nghiệp vụ không hề phụ thuộc trực tiếp vào Broker.

### 5.3.2. Nguyên lý Outbox: biến hai lần ghi thành một lần ghi

**Transactional Outbox Pattern** `[3]` đảo ngược thứ tự: thay vì "ghi DB rồi gửi Broker", hệ thống **ghi cả hai việc vào cùng một CSDL**: bản ghi nghiệp vụ + một bản ghi sự kiện trong bảng `outbox_events`. Một tiến trình nền (relay) đọc bảng đó và publish lên Broker.

```sql
BEGIN;
  INSERT INTO tuition_requests (..., status) VALUES (..., 'OUTBOX_PENDING');
  INSERT INTO outbox_events (event_id, aggregate_id, event_type, routing_key, payload, status)
  VALUES ($1, $2, 'TUITION_CREATED', 'tuition.created', $3::jsonb, 'NEW');
COMMIT;     -- một giao dịch ACID duy nhất trên academic-db
-- API trả 202 ngay sau COMMIT, kể cả khi RabbitMQ đang chết.
```

```sql
-- Relay (chạy mỗi 500 ms, có thể nhiều replica an toàn nhờ SKIP LOCKED)
SELECT event_id, routing_key, payload
FROM outbox_events
WHERE status = 'NEW' AND available_at <= NOW()
ORDER BY created_at
LIMIT 50
FOR UPDATE SKIP LOCKED;

-- Với từng dòng: publish + Publisher Confirm
--   Confirm ACK  -> UPDATE outbox_events SET status='PUBLISHED' WHERE event_id=$1
--   Lỗi/timeout  -> UPDATE outbox_events SET attempts=attempts+1,
--                        available_at = NOW() + (backoff) WHERE event_id=$1
```

**Vì sao Outbox xóa được cả ba cửa sổ hỏng:**

1. Bước A và bước "ghi sự kiện" là **một** transaction ⇒ không còn trạng thái "đã tạo yêu cầu mà mất sự kiện".
2. API trả `202` **ngay sau COMMIT**, không chờ Broker ⇒ Broker chết **không còn làm treo** phân hệ Đào tạo. Đây là điều Kịch bản 8 chứng minh là cần thiết.
3. Relay publish **at-least-once** (có thể gửi lại nếu sập sau khi publish, trước khi đánh dấu `PUBLISHED`) ⇒ **bắt buộc** phải có Idempotency ở consumer — chính là cơ chế ở mục 5.2. Hai cơ chế này **phải đi thành cặp**, thiếu một là hỏng.

### 5.3.3. Cái giá của Outbox

| Khía cạnh | Hệ quả | Định lượng / ghi chú |
| :--- | :--- | :--- |
| **Độ trễ phát sinh thêm** | API trả `202` trước khi tin vào queue; tin thực sự vào queue sau 1 chu kỳ relay | Với polling `500 ms`: E2E tăng thêm `0–500 ms` (trung bình `250 ms`) — chấp nhận được so với `artificial_delay_ms = 300 ms`, nhưng **phải nêu rõ trong Chương 4 nếu triển khai** |
| **Thêm một bảng và một tiến trình** | Phải giám sát relay, độ trễ backlog, số lần `attempts` | Cần metric `outbox_pending_count`, alert khi > ngưỡng |
| **Dọn dẹp** | Bảng `outbox_events` tăng vô hạn | Chính sách retention (ví dụ xóa `PUBLISHED` quá 7 ngày) hoặc partition theo ngày |
| **Không thay thế được Idempotency** | Relay gửi lặp ⇒ consumer vẫn phải lũy đẳng | Kịch bản 6 chính là bằng chứng cơ chế thứ hai đã sẵn sàng |
| **Thay thế bằng CDC** | Debezium đọc WAL thay vì polling ⇒ giảm độ trễ xuống `~10 ms`, không cần bảng `status` | Tăng độ phức tạp vận hành (Kafka Connect), ngoài phạm vi đồ án |

> **Trung thực học thuật:** Outbox **chưa được triển khai** trong mã nguồn đồ án. Kịch bản 8 chỉ chứng minh **sự cần thiết** của nó; các con số `~0–500 ms` ở trên là **tính toán lý thuyết từ chu kỳ relay giả định**, không phải số đo. Phần 5.3.2 là thiết kế đề xuất, không phải kết quả thực nghiệm — cần phân biệt rõ khi trình bày.

---

## 5.4. Từ một Broker đơn node đến Quorum Queues

### 5.4.1. Điều Kịch bản 3 đã chứng minh — và điều nó chưa chứng minh

Kịch bản 3 (`G4-06`) chứng minh **bền vững qua khởi động lại tiến trình**: 10 thông điệp ở trạng thái `Ready` vẫn còn nguyên `10 → 10` sau `docker restart rabbitmq` (`~20,6 s`), nhờ ba lớp: `hostname: rabbitmq` cố định (Mnesia không sinh node mới), named volume `rabbitmq_data`, và `durable queue` + `delivery_mode=2` `[4]`. Sau khi consumer kết nối lại, toàn bộ được xử lý với `queue_wait = 24,3–26,9 s`.

Nhưng phép đo này **không chứng minh** khả năng chịu lỗi **phần cứng**: chỉ có **một** node và **một** volume. Nếu ổ đĩa chứa `rabbitmq_data` hỏng, hoặc container bị xóa kèm volume (`docker compose down -v`), 10 thông điệp đó mất vĩnh viễn. *Durable* nghĩa là "sống qua restart", không phải "sống qua mất đĩa".

### 5.4.2. Quorum Queue — bền vững thật sự cần đồng thuận

Quorum Queue (RabbitMQ 3.8+, mặc định từ 3.13/4.0) `[8]` thay mô hình mirror cổ điển bằng **Raft consensus**: mỗi queue là một log được replicate trên **đa số** node, và một publish chỉ được coi là thành công khi **đa số** node đã ghi nhận.

| Tiêu chí | Classic queue durable (hiện tại) | **Quorum queue** |
| :--- | :--- | :--- |
| Replicate dữ liệu | ❌ Một node | ✅ Raft, đa số node |
| Mất một node | ❌ Mất toàn bộ queue nếu node đó giữ dữ liệu | ✅ Cụm tiếp tục chạy nếu còn đa số |
| Yêu cầu hạ tầng | 1 node (như đồ án) | **≥ 3 node** (`3` là tối thiểu thực tế) |
| Độ trễ publish | Thấp nhất | Cao hơn (chờ đa số ACK) — nhưng vẫn trong `~ms` ở LAN |
| Publisher Confirm | Báo "đã ghi xuống đĩa cục bộ" | Báo "đã ghi trên đa số node" — **mạnh hơn** |
| Phù hợp | Demo, môi trường học tập | Sản xuất, dữ liệu tài chính |

**Đánh đổi cốt lõi:** Quorum Queue biến tính bền vững từ "phụ thuộc một ổ đĩa" thành "phụ thuộc đồng thuận đa số", đổi lại là yêu cầu ít nhất 3 node và độ trễ publish cao hơn. Với đồ án chạy trên một máy, dựng 3 Broker node là khả thi về kỹ thuật nhưng **vượt phạm vi** (tăng gấp ba tài nguyên, phức tạp cấu hình cluster); vì vậy đồ án chọn classic durable **và nêu rõ giới hạn này** thay vì tuyên bố quá mức.

### 5.4.3. Khuyến nghị cho môi trường sản xuất

1. Dùng **Quorum Queue** (`x-queue-type: quorum`) cho `tuition.queue` và `tuition.retry`, cluster **≥ 3 node** khác rack/zone.
2. Giữ **Publisher Confirms** (đã có, `CHK-10`) — với quorum, confirm mang nghĩa mạnh hơn: đa số node đã nhận.
3. Giữ **Manual ACK + `prefetch` hợp lý** (đồ án dùng `prefetch=1`; sản xuất nên `10–50` cho thông lượng, vẫn nhỏ hơn nhiều so với khối lượng xử lý một lô).
4. DLQ cũng nên là quorum queue; bổ sung chính sách **replay có kiểm soát** (xem 5.5.4).

---

## 5.5. Những vấn đề chưa được giải quyết trong phạm vi đồ án

### 5.5.1. Một consumer, `prefetch = 1` — đúng cho demo, không đủ cho tải thật

Ở Kịch bản 4, 150 request Async được chấp nhận trong `229,34 ms` (P50; trung bình `197,30 ms`) nhưng `queue_wait` lên tới `47,86 s` (max) vì chỉ có **một** consumer xử lý `~301 ms/tin`. Đây là hành vi **đúng theo thiết kế** (đo được *Load Leveling* `[1]`), nhưng cũng là **giới hạn năng lực tiêu thụ**. Giải pháp là mở rộng ngang consumer — và chính đây là lúc khóa lũy đẳng trong PostgreSQL (mục 5.2.1) phát huy tác dụng: nhiều consumer chạy song song vẫn an toàn vì `ON CONFLICT` phân xử ở tầng CSDL, không cần thêm cơ chế phân tán nào.

### 5.5.2. Sai số đồng hồ ảo hóa — bài học về đo lường

Kịch bản 1 và 4 ghi nhận bước nhảy đồng hồ tường `±5,56 s` do WSL2/Hyper-V, khiến `Avg` bị kéo lệch trong khi `client_wall_ms` (đồng hồ đơn điệu) vẫn ổn định `317,2–339,6 ms`. Đồ án xử lý bằng cách dùng **P50/P95** làm thước đo chuẩn và ghi chú minh bạch — đúng tinh thần cảnh báo *Unreliable Clocks* của Kleppmann `[2]`. Đây là ví dụ thực tế cho thấy **số đo phân tán phải được kiểm chứng chéo bằng hai nguồn đồng hồ độc lập**.

### 5.5.3. Chưa có observability thực sự

Hiện tại chẩn đoán dựa trên JSON log + truy vấn CSDL với `request_id`. Thiếu: **distributed tracing** (OpenTelemetry `[10]`) để thấy một `request_id` đi qua Academic → RabbitMQ → Consumer → DB dưới dạng span; thiếu metric time-series (Prometheus) cho `queue_wait` p95, `dlq_depth`, `outbox_lag`; thiếu alert. Đây là hướng mở rộng tự nhiên và cần thiết trước khi chạy thật.

### 5.5.4. DLQ chỉ "chứa" chứ chưa "chữa"

Kịch bản 7 (`G4-10`) chứng minh cách ly đúng: 2 poison message nằm ở `tuition.dlq` (`Ready = 2`) trong khi 5 yêu cầu hợp lệ vẫn được xử lý (`invoice_id 1→5`, `~102 ms` mỗi tin), `tuition.retry = 0` — tức dữ liệu sai **không** bị retry vô ích (`CHK-11`). Nhưng đồ án **chưa có cơ chế replay** sau khi sửa dữ liệu. Thiết kế đề xuất:

1. Endpoint `POST /monitor/dlq/replay` đọc tin với `ackmode=ack_requeue_false` (tiêu thụ thật).
2. **Giữ nguyên `request_id` gốc** khi publish lại ⇒ `processed_requests` sẽ chặn nếu trước đó tin đã được xử lý thành công (chống tạo hóa đơn trùng khi replay).
3. Ghi log `DLQ_REPLAYED` để đối soát; nếu tin vẫn lỗi, phải có giới hạn số lần replay để tránh vòng lặp.

Lưu ý quyền: để đọc/tiêu thụ tin trong `tuition.dlq`, user `tuition_app` cần quyền `read` trên `tuition.dlq` — hiện đã mở thành `^tuition\..*` (phục vụ `/monitor/reset`), nên điều kiện kỹ thuật đã sẵn sàng.

---

## 5.6. Bảng đánh đổi 8 tiêu chí: Đồng bộ (REST) và Bất đồng bộ (RabbitMQ)

Bảng dưới đây là **kết luận định lượng** của Chương 4, diễn giải thành tiêu chí ra quyết định. Mọi con số đều trích từ 8 kịch bản thực nghiệm. Cách phân biệt hai kênh theo mô hình *Request–Response* và *Message-Oriented* bám theo Fielding `[5]` và Hohpe–Woolf `[1]`.

| # | Tiêu chí | Tích hợp **Đồng bộ (REST)** | Tích hợp **Bất đồng bộ (RabbitMQ)** | Số liệu chứng minh |
| :-: | :--- | :--- | :--- | :--- |
| **1** | **Độ trễ phản hồi phía client** | Phụ thuộc trực tiếp thời gian xử lý Finance: **`310,41 ms`** (P50), `314,37 ms` (P95) | Gần như tức thời sau Publisher Confirm: **`4,31 ms`** (P50), `5,95 ms` (P95) — **nhanh hơn `~72×`** | KB1 (`G4-04`) |
| **2** | **Độ trễ đầu-cuối (E2E)** | **`310,41 ms`** — bằng đúng độ trễ phản hồi, không có hàng đợi | **`2949,38 ms`** (P50) ở tải 20 tin do `prefetch=1`; `23118,70 ms` (P50) khi 150 tin dồn | KB1, KB4 |
| **3** | **Tính sẵn sàng khi Finance sập** | **`0/10` thành công** — toàn bộ `504`, mỗi yêu cầu treo `~3,0 s` (tổng `~30,06 s` bị chặn) | **`10/10` được chấp nhận `202`** (`5,5 ms`), nằm chờ trong queue; **`10/10` xử lý xong** khi Finance trở lại | KB2 (`G4-05`) |
| **4** | **Chịu tải đột biến (150 đồng thời)** | P95 `488,63 ms` (không retry), **`1223,38 ms`** (retry ×2 — **`4,90×`** so với Async) | P95 **`249,81 ms`**, `queue_wait` hấp thụ tới `47,86 s` — **làm phẳng tải** | KB4 (`G4-07`) |
| **5** | **Tính nhất quán dữ liệu** | **Nhất quán mạnh tức thời** — Finance trả kết quả trong cùng request | **Nhất quán cuối cùng** + **bắt buộc** Idempotency: thiếu khóa ⇒ `2` hóa đơn trùng (`19.800.000 đ`); có khóa ⇒ `1` hóa đơn | KB5, KB6 |
| **6** | **Độ phức tạp triển khai & vận hành** | Thấp: 2 service + 2 DB, không thêm hạ tầng trung gian | Cao: **+1 Broker** (persistence, healthcheck, cluster), retry queue, DLX/DLQ, khóa lũy đẳng, relay Outbox | KB3, KB8 |
| **7** | **Xử lý lỗi & phục hồi** | Chỉ `timeout` + retry tuyến tính; retry làm **tăng** độ trễ và vẫn thất bại khi downtime dài | **Retry Queue có biên** (`x-death`, tối đa 3) + **DLQ cách ly poison**; Broker chết ⇒ `503` rõ ràng thay vì treo | KB4, KB7, KB8 |
| **8** | **Khả năng mở rộng & điểm lỗi** | Mở rộng bằng cách nhân bản `finance-api` (stateless) — nhưng mỗi lần đọc đều chặn client | Mở rộng bằng cách thêm consumer (**an toàn nhờ khóa DB**); đổi lại Broker là **SPOF** nếu chưa có Outbox: `5/5` Async thất bại `1004,96 ms` khi Broker chết | KB4, KB8 |

### Diễn giải: không có phương án thắng tuyệt đối

- **Đồng bộ thắng ở tiêu chí 2 và 5**: độ trễ đầu-cuối thấp và nhất quán tức thời. Nó phù hợp khi **người dùng cần kết quả ngay** (ví dụ: tra cứu số dư, xác nhận thanh toán tức thời, kiểm tra trùng ngay tại thời điểm nhập liệu).
- **Bất đồng bộ thắng ở tiêu chí 1, 3, 4, 7**: phản hồi nhanh, chịu được sự cố đích, chịu tải đột biến, và cách ly lỗi. Nó phù hợp khi **nghiệp vụ có thể hoàn tất sau** (đăng ký học phần → kế toán ghi hóa đơn sau vài trăm ms là hoàn toàn chấp nhận).
- **Tiêu chí 6 và 8 là cái giá**: Bất đồng bộ mua được sự bền bỉ bằng hạ tầng và độ phức tạp tăng thêm, và tự nó tạo ra SPOF mới nếu không có Outbox.

**Khuyến nghị cho bài toán học phí:** dùng **Bất đồng bộ làm kênh chính** (đăng ký học phần không nên treo theo phân hệ kế toán), kèm **Idempotency bắt buộc** và **Transactional Outbox** để loại SPOF; giữ **Đồng bộ cho các truy vấn cần kết quả tức thời** (tra cứu trạng thái hóa đơn, đối soát tức thời). Đây là kiến trúc **lai (hybrid)** — và chính là điều dữ liệu Chương 4 ủng hộ: mỗi kênh được dùng đúng chỗ mạnh của nó.

---

## 5.7. Kết luận Chương 5

1. **Xử lý lặp không phải lỗi cài đặt, mà là bản chất của at-least-once.** Kịch bản 5 chứng minh điều đó bằng `2` hóa đơn cho cùng `request_id`; Kịch bản 6 chứng minh có thể chặn bằng **một** bảng khóa trong cùng transaction, với chi phí đo được **dưới `1 ms`** (`4,502 ms` so với `5,281 ms`).
2. **Idempotency và DLQ là điều kiện bắt buộc, không phải tính năng phụ.** Một hệ thống MOM cho nghiệp vụ tài chính mà thiếu hai cơ chế này thì **không đủ tư cách** để vận hành, bất kể thông lượng cao đến đâu.
3. **Dual-Write là lỗ hổng kiến trúc, không phải lỗi vận hành.** Kịch bản 8 cho thấy khi Broker chết, `5/5` yêu cầu Async thất bại trong `1004,96 ms` dù hai service còn sống. **Transactional Outbox** là giải pháp chuẩn công nghiệp, nhưng phải đi kèm Idempotency ở consumer thì mới khép kín *exactly-once về nghiệp vụ*.
4. **Bền vững thật sự cần đồng thuận.** Kịch bản 3 chứng minh `10/10` thông điệp sống qua restart một node, nhưng chỉ **Quorum Queue** (Raft, ≥ 3 node) mới bảo vệ được khi mất node/ổ đĩa.
5. **Quyết định kiến trúc phải theo ngữ cảnh, không theo cảm tính.** Bảng 8 tiêu chí cho thấy Bất đồng bộ thắng ở 4 tiêu chí vận hành, Đồng bộ thắng ở 2 tiêu chí nhất quán/độ trễ, còn lại là đánh đổi về chi phí — nên kiến trúc lai là lựa chọn có cơ sở khoa học cho bài toán học phí.

Chương 6 sẽ tổng kết toàn bộ đồ án, đúc kết bài học chọn REST hay RabbitMQ theo ngữ cảnh thực tế, và đề xuất hướng mở rộng (Quorum Queue, OpenTelemetry, CDC-based Outbox) cùng danh mục tài liệu tham khảo chuẩn IEEE.

---

## Tài liệu tham khảo (Chương 5 — dùng chung mã số với Danh mục Toàn báo cáo ở Chương 6)

> Danh mục dưới đây đồng bộ 1–1 với **Danh mục Tài liệu tham khảo Toàn báo cáo** ở Chương 6; `[11]` (Redis) được bổ sung tại đây và đã thêm vào Chương 6 để hai danh mục không lệch mã số.

- `[1]` G. Hohpe and B. Woolf, *Enterprise Integration Patterns: Designing, Building, and Deploying Messaging Solutions*. Boston, MA, USA: Addison-Wesley Professional, 2003.
- `[2]` M. Kleppmann, *Designing Data-Intensive Applications: The Big Ideas Behind Reliable, Scalable, and Maintainable Systems* (Ch. 8: *The Trouble with Distributed Systems*; Ch. 11: *Stream Processing — Exactly-once semantics*). Sebastopol, CA, USA: O'Reilly Media, 2017.
- `[3]` C. Richardson, *Microservices Patterns: With examples in Java* (Ch. 3: *Transactional Outbox*, *Idempotent Consumer*). Shelter Island, NY, USA: Manning Publications, 2018.
- `[4]` RabbitMQ Official Documentation, *Reliability Guide: Publisher Confirms, Consumer Acknowledgements, Dead Letter Exchanges and Persistence*. [Online]. Available: https://www.rabbitmq.com/docs/reliability
- `[5]` R. T. Fielding, *Architectural Styles and the Design of Network-based Software Architectures*, Ph.D. dissertation, Dept. Inf. Comput. Sci., Univ. of California, Irvine, CA, USA, 2000.
- `[6]` P. A. Bernstein and E. Newcomer, *Principles of Transaction Processing*, 2nd ed. Burlington, MA, USA: Morgan Kaufmann, 2009.
- `[7]` P. Helland, "Idempotence Is Not a Medical Condition," *ACM Queue*, vol. 10, no. 4, pp. 30–46, Apr. 2012.
- `[8]` RabbitMQ Official Documentation, *Quorum Queues: Raft-based replication, delivery guarantees and performance characteristics*. [Online]. Available: https://www.rabbitmq.com/docs/quorum-queues
- `[9]` PostgreSQL Global Development Group, *PostgreSQL Documentation: INSERT … ON CONFLICT (Upsert) and Transaction Isolation*. [Online]. Available: https://www.postgresql.org/docs/current/sql-insert.html
- `[10]` Cloud Native Computing Foundation (CNCF), *OpenTelemetry Specification: Context Propagation & Distributed Tracing for Messaging Systems*. [Online]. Available: https://opentelemetry.io/docs/specs/otel/
- `[11]` Redis Ltd., *Redis Documentation: SET with NX/EX options and Distributed Locks*. [Online]. Available: https://redis.io/docs/latest/commands/set/
