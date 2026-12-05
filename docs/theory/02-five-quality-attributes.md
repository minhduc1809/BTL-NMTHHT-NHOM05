# PHÂN TÍCH 5 THUỘC TÍNH CHẤT LƯỢNG HỆ THỐNG (`G1-03`)

> **Mã công việc:** `G1-03`  
> **Người phụ trách:** Phúc | **Hỗ trợ / Review:** Đức  
> **Checklist kỹ thuật áp dụng:** `CHK-01`, `CHK-04`, `CHK-05`, `CHK-07`, `CHK-08`, `CHK-09`, `CHK-10`, `CHK-11`, `CHK-13`  
> **Phạm vi tài liệu:** Phân tích chuyên sâu **5 thuộc tính chất lượng hệ thống** theo đúng yêu cầu Chủ đề 06 — *Tính sẵn sàng (Availability), Xác nhận xử lý (ACK/Confirms), Lưu thông điệp bền vững (Durability), Tính nhất quán (Strong vs Eventual), Cơ chế xử lý lỗi (Timeout/Retry/DLQ)* — gắn trực tiếp với bài toán **Academic ↔ Finance**. Tài liệu này là phần tiếp nối của [G1-02 — Middleware & Đồng bộ/Bất đồng bộ](01-middleware-sync-async.md) và được ghép nối vào **Chương 2** của Báo cáo học thuật (`G5-01`).

---

## 1. Tính Sẵn sàng (Availability)

### 1.1. Định nghĩa
**Tính sẵn sàng** là khả năng hệ thống luôn sẵn sàng tiếp nhận và phục vụ yêu cầu của người dùng trong một khoảng thời gian, bất chấp sự cố cục bộ ở một vài thành phần. Trong hệ thống phân tán, "toàn hệ thống sẵn sàng" không đồng nghĩa với "mọi thành phần đều sống" — mà là **các chức năng cốt lõi với người dùng vẫn hoạt động** ngay cả khi một dịch vụ phụ thuộc bị gián đoạn.

### 1.2. Áp dụng vào bài toán Academic ↔ Finance

| Tình huống | Hành vi của nhánh **Đồng bộ (REST)** | Hành vi của nhánh **Bất đồng bộ (RabbitMQ)** |
| :--- | :--- | :--- |
| `Finance` tạm ngừng (bảo trì / sập) | `Academic` nhận ngay `CONNECTION_REFUSED` / `TIMEOUT` → **người dùng không tạo được học phí** (`G4-05`). | `Academic` vẫn trả `202 QUEUED`, thông điệp nằm bền vững trong `tuition.queue` (Ready tăng) → xử lý tự động khi `Finance` bật lại. |
| `RabbitMQ` khởi động lại | *(không liên quan trực tiếp)* | Nhờ `connect_robust` + durable + `delivery_mode=2`, 10 tin nhắn vẫn còn nguyên và Consumer tự kết nối lại (`G4-06`). |
| Dashboard trong lúc `Finance` sập | *(không có Dashboard chung)* | `/monitor/overview` vẫn trả `HTTP 200` với cờ `finance_online: false` — không bao giờ lỗi `500` (`CHK-04`). |

- **Cơ chế kỹ thuật đảm bảo:** tách `finance-api`/`finance-consumer` (`CHK-03`), healthcheck + `depends_on: service_healthy` (`CHK-09`), timeout ngắn `0.4s` + `asyncio.gather(..., return_exceptions=True)` cho Dashboard (`CHK-04`).
- **Kết luận:** nhánh bất đồng bộ mang lại **tính sẵn sàng cao hơn** cho trải nghiệm người dùng cuối vì `Academic` không bị chặn bởi trạng thái của `Finance`.

---

## 2. Xác nhận Xử lý (Acknowledgement & Publisher Confirms)

### 2.1. Định nghĩa
**Xác nhận xử lý** là cơ chế để bên gửi biết chắc chắn thông điệp đã được **Broker lưu nhận** (Publisher Confirm) và đã được **Consumer xử lý xong** (Consumer ACK). Đây là nền tảng của *Reliable Delivery* — phân biệt rõ các trạng thái "đã gửi", "đã xếp hàng đợi" và "đã xử lý xong".

### 2.2. Hai tầng xác nhận trong đồ án

| Tầng | Cơ chế | Trạng thái ghi nhận | Checklist |
| :--- | :--- | :--- | :--- |
| **Producer → Broker** | `Publisher Confirms` (Broker gửi `basic.ack` khi đã ghi bền vững thông điệp xuống đĩa). | `QUEUED` (thành công) / `PUBLISH_FAILED` (Broker tắt hoặc unroutable). | `CHK-10` |
| **Broker → Consumer** | `Manual ACK` (`auto_ack=False`): Consumer chỉ gọi `message.ack()` **sau khi `COMMIT` DB**. | `PROCESSED` (đã xử lý) / `DUPLICATE_SKIPPED` / `VALIDATION_REJECTED` / `CRASH_BEFORE_ACK`. | `CHK-07` |

### 2.3. Tại sao phải Manual ACK thay vì Auto ACK
- Với `auto_ack=True`, RabbitMQ xóa thông điệp khỏi queue ngay khi giao tới Consumer, **trước khi** nghiệp vụ hoàn tất. Nếu Consumer crash giữa chừng, thông điệp bị mất vĩnh viễn → không thể minh họa At-least-once delivery.
- Với `manual_ack` + `prefetch=1`, nếu Consumer crash trước ACK, thông điệp được RabbitMQ **giao lại** với cờ `redelivered=true` — là bản chất của *At-least-once delivery* và là điều kiện tiên quyết cho Kịch bản 5 & 6 (`G4-08`/`G4-09`).

---

## 3. Lưu Thông điệp Bền vững (Durability & Persistence)

### 3.1. Định nghĩa
**Lưu bền vững** là khả năng thông điệp **không bị mất** khi tiến trình, container hoặc chính Broker khởi động lại. Trong RabbitMQ, độ bền vững được đảm bảo bởi **3 lớp** phối hợp chặt chẽ.

### 3.2. Ba lớp bền vững trong đồ án

| Lớp | Cấu hình chuẩn | Hậu quả nếu bỏ sót |
| :--- | :--- | :--- |
| **1. Bền vững định nghĩa (Durable Exchange/Queue)** | `durable = true` cho cả exchange và queue. | Exchange/Queue biến mất khi Broker khởi động lại → thông điệp mất theo. |
| **2. Bền vững thông điệp (Persistent Message)** | `delivery_mode = 2`. | Thông điệp chỉ nằm trong RAM, mất khi Broker restart dù queue durable. |
| **3. Bền vững dữ liệu Mnesia (Volume + hostname cố định)** | named volume `rabbitmq_data:/var/lib/rabbitmq` + `hostname: rabbitmq` + `RABBITMQ_NODENAME=rabbit@rabbitmq` (`CHK-02`). | Recreate container sinh node Mnesia mới → mất sạch hàng đợi dù vẫn gắn volume cũ. |

### 3.3. Ý nghĩa thực nghiệm
Kịch bản 3 (`G4-06`) chứng minh trực tiếp: khi đang có 10 message `Ready` (Finance đang tắt), `docker restart rabbitmq` → 10 tin nhắn **vẫn còn nguyên** nhờ đủ 3 lớp trên, và Consumer tự kết nối lại để tiêu thụ.

---

## 4. Tính Nhất quán (Strong vs Eventual Consistency)

### 4.1. Định nghĩa
**Tính nhất quán** mô tả mức độ "mọi quan sát viên nhìn thấy cùng một trạng thái dữ liệu tại cùng một thời điểm":
- **Nhất quán mạnh (Strong Consistency):** sau khi thao tác ghi hoàn tất và trả về cho người gọi, mọi lần đọc tiếp theo đều thấy kết quả mới ngay lập tức.
- **Nhất quán cuối cùng (Eventual Consistency):** sau khi ghi, các bản sao/trạng thái có thể tạm lệch nhau trong một khoảng thời gian, nhưng sẽ **hội tụ về cùng một trạng thái** khi hệ thống ngừng nhận ghi mới.

### 4.2. Đối chiếu hai nhánh tích hợp

| Khía cạnh | Đồng bộ (REST) | Bất đồng bộ (RabbitMQ) |
| :--- | :--- | :--- |
| **Mô hình nhất quán** | Nhất quán mạnh **tại thời điểm trả HTTP** — ngay khi nhận `201 CREATED`, hóa đơn đã tồn tại trong `finance_db`. | Nhất quán cuối cùng — giữa `202 QUEUED` và `COMPLETED` tồn tại khoảng trễ (Queue Wait + Processing). |
| **Hành vi đọc ngay sau ghi** | Đọc `tuition_invoices` thấy ngay 1 hóa đơn. | Có thể chưa thấy hóa đơn cho tới khi Consumer xử lý xong. |
| **Nguy cơ lệch trạng thái** | Thấp — không có trạng thái trung gian giữa hai DB. | Cao hơn — cần cơ chế Idempotency để đối phó *At-least-once delivery* (thông điệp giao lại tạo bản ghi trùng). |

### 4.3. Vai trò của Idempotency trong việc "nâng cấp" nhất quán cuối cùng (`CHK-01`)
Bất đồng bộ dựa trên *At-least-once delivery* chỉ đảm bảo thông điệp **được giao ít nhất một lần** (có thể nhiều lần khi Consumer crash trước ACK). Để trạng thái cuối cùng hội tụ đúng (đúng 1 hóa đơn cho 1 yêu cầu), cần **Idempotent Receiver**:
- Bật `idempotency_enabled=true` → bảng khóa `processed_requests` chặn bản ghi trùng, log `DUPLICATE_SKIPPED` → hiệu quả *Exactly-once*.
- Tắt `idempotency_enabled=false` → tạo 2 hóa đơn trùng → minh họa hậu quả tài chính của việc thiếu khóa lũy đẳng (Kịch bản 5 — `G4-08`).

---

## 5. Cơ chế Xử lý Lỗi (Timeout / Retry / DLQ / Idempotency)

### 5.1. Định nghĩa
**Xử lý lỗi** trong tích hợp phân tán là tập hợp chiến lược phát hiện sớm, giới hạn thời gian chờ, thử lại có kiểm soát và cách ly lỗi không thể phục hồi, nhằm ngăn lỗi cục bộ lan truyền thành lỗi dây chuyền.

### 5.2. Bảng chiến lược lỗi trong đồ án

| Chiến lược | Cơ chế kỹ thuật | Checklist |
| :--- | :--- | :--- |
| **Timeout ngắn & rõ ràng** | `httpx` với `timeout=3.0s`; phân biệt `Timeout` / `ConnectError` / `HTTP_5XX` ở nhánh Sync. | `CHK-13` |
| **Sync Retry có kiểm soát** | Tùy chọn `sync_retry` tối đa 2 lần, dùng để chứng minh retry vẫn thất bại khi downtime dài và làm tăng nghẽn. | `CHK-13` |
| **Retry Queue cho lỗi tạm thời** | Lỗi DB bận → `tuition.retry` (TTL 3s), tối đa 3 lần, đếm qua header `x-death` (`reason=expired`). | `CHK-11` |
| **DLX/DLQ cho Poison Message** | `amount <= 0`, `credits <= 0`, thiếu `student_id`, JSON hỏng → `nack(requeue=False)` → `tuition.dlq`, không làm tắc queue chính. | `CHK-05` |
| **Chống Crash-Loop** | `os._exit(1)` trước ACK **chỉ khi** `redelivered == False`. | `CHK-07` |
| **Idempotency** | Bảng `processed_requests` (`request_id` PK) chặn xử lý trùng. | `CHK-01` |
| **Broker Failure** | `mandatory=True` + Publisher Confirms → `PUBLISH_FAILED` + `HTTP 503`. | `CHK-10` |

---

## 6. Bảng So sánh Tổng hợp 5 Thuộc tính (Sync vs Async)

| Thuộc tính chất lượng | Đồng bộ (REST — Request–Response) | Bất đồng bộ (RabbitMQ — MOM) |
| :--- | :--- | :--- |
| **Tính sẵn sàng** | Thấp khi `Finance` sập — người dùng thất bại ngay. | Cao — `Academic` vẫn nhận đăng ký, thông điệp đệm trong queue. |
| **Xác nhận xử lý** | Ngầm định qua mã HTTP trả về (200/400/5xx). | Hai tầng tường minh: Publisher Confirms + Manual ACK. |
| **Lưu bền vững** | Không cần lưu (không có trung gian), nhưng thất bại là thất bại vĩnh viễn. | Đủ 3 lớp: durable + `delivery_mode=2` + volume/hostname cố định. |
| **Tính nhất quán** | Nhất quán mạnh tức thời. | Nhất quán cuối cùng + Idempotency để hội tụ đúng. |
| **Xử lý lỗi** | Timeout + Sync Retry (hữu hạn, dễ Retry Storm). | Retry Queue, DLQ, Idempotency, chống crash-loop, Outbox. |

---

## 7. Tài liệu tham khảo

1. G. Hohpe and B. Woolf, *Enterprise Integration Patterns: Designing, Building, and Deploying Messaging Solutions*. Addison-Wesley Professional, 2003.
2. M. Kleppmann, *Designing Data-Intensive Applications*. O'Reilly Media, 2017.
3. C. Richardson, *Microservices Patterns: With examples in Java*. Manning Publications, 2018.
4. RabbitMQ Official Documentation, *Reliability Guide: Confirms, Acknowledgements & Persistence*. https://www.rabbitmq.com/docs
5. P. A. Bernstein and E. Newcomer, *Principles of Transaction Processing*. Morgan Kaufmann, 2009.
