# THIẾT KẾ MESSAGE SCHEMA & RABBITMQ TOPOLOGY (`G1-06`)

> **Mã công việc:** `G1-06`  
> **Người phụ trách:** Phúc | **Hỗ trợ / Review:** Linh  
> **Checklist kỹ thuật áp dụng:** `CHK-02`, `CHK-05`, `CHK-07`, `CHK-09`, `CHK-10`, `CHK-11`  
> **Mã nguồn hợp đồng dùng chung:** [shared/schemas.py](../../shared/schemas.py)  
> **Phạm vi tài liệu:** Đóng băng **Message Schema** (JSON contract liên dịch vụ) và **RabbitMQ Topology** (Exchange / Queue / Binding / Routing Key) cho nhánh bất đồng bộ `Academic → Finance`, là nền tảng cho `G2-03` (cấu hình broker), `G3-04`/`G3-05` (Publisher), `G3-08`/`G3-09` (Consumer & phân luồng lỗi).

---

## 1. Nguyên tắc Thiết kế (Design Principles)

1. **Single Source of Truth về Message Schema:** Cấu trúc thông điệp được định nghĩa duy nhất trong lớp Pydantic v2 `TuitionMessagePayload` (`shared/schemas.py`) và dùng **đồng nhất** cho cả nhánh HTTP `POST /api/tuition` (Sync) lẫn thân thông điệp AMQP (Async) — tránh lệch tên trường giữa hai phân hệ.
2. **Guaranteed Delivery (`CHK-02` / `CHK-09`):** Exchange và Queue đều khai báo `durable = true`; thông điệp đẩy lên với `delivery_mode = 2` (Persistent) và được `Publisher Confirm` xác nhận đã ghi bền vững xuống đĩa trước khi `Academic` trả `QUEUED`.
3. **Dead Letter Channel tách bạch với Retry (`CHK-05` / `CHK-11`):** Hàng đợi lỗi vĩnh viễn (`tuition.dlq`) và hàng đợi thử lại tạm thời (`tuition.retry`) là **hai luồng hoàn toàn tách rời** — lỗi dữ liệu hỏng đi thẳng DLQ, lỗi tạm thời được thử lại tối đa 3 lần trước khi sang DLQ.
4. **Chống Crash-Loop (`CHK-07`):** Cơ chế Crash-Before-ACK phải gắn điều kiện `message.redelivered == False` để Consumer không crash vô hạn khi RabbitMQ giao lại thông điệp.
5. **Tự phục hồi kết nối (`CHK-09`):** Toàn bộ Publisher và Consumer dùng `aio_pika.connect_robust`, kết hợp healthcheck + `depends_on: service_healthy` ở tầng Docker Compose (`G2-02`/`G2-05`).

---

## 2. Message Schema Chuẩn (JSON Contract)

### 2.1. Cấu trúc Payload Canonical

Thân thông điệp được đóng gói theo lớp `TuitionMessagePayload` (Pydantic v2), tuân thủ chuẩn UTC ISO-8601 mili-giây (`CHK-08`):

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

| Trường | Kiểu | Ràng buộc | Ý nghĩa |
| :--- | :--- | :--- | :--- |
| `request_id` | `UUID` | bắt buộc, duy nhất | Correlation ID xuyên suốt mọi tầng (`CHK-14`). |
| `student_id` | `string` | tối đa 32 ký tự | Mã sinh viên (có thể rỗng để test Poison Message — `G4-10`). |
| `student_name` | `string` | tối đa 120 ký tự | Họ tên sinh viên. |
| `semester` | `string` | tối đa 20 ký tự | Mã học kỳ (ví dụ `2026-1`). |
| `credits` | `int` | `> 0` ở tầng nghiệp vụ | Số tín chỉ đăng ký. |
| `amount` | `Decimal(14,2)` | `> 0` ở tầng nghiệp vụ | Số tiền học phí (VND). |
| `sent_at` | `UtcDatetime` | UTC ISO-8601 `...mmmZ` | Thời điểm `Academic` phát yêu cầu đi. |

> **Lưu ý Poison Message (`CHK-05`):** `TuitionCreateRequest` ở `Academic` chỉ kiểm tra **kiểu dữ liệu cú pháp**, **không** chặn cứng `amount <= 0` hay `student_id` rỗng, để Kịch bản 7 (`G4-10`) có thể đẩy thông điệp lỗi qua RabbitMQ và kiểm chứng cơ chế `nack(requeue=False) → tuition.dlq`.

### 2.2. Thuộc tính AMQP bắt buộc khi Publish

| Thuộc tính AMQP | Giá trị chuẩn | Mục đích |
| :--- | :--- | :--- |
| `delivery_mode` | `2` | Lưu bền vững thông điệp xuống đĩa (Persistent). |
| `content_type` | `application/json` | Khai báo định dạng thân thông điệp. |
| `message_id` | `"<request_id>"` | Định danh thông điệp (dùng cho đối chiếu / chống trùng publish). |
| `correlation_id` | `"<request_id>"` | Truy vết tương quan xuyên dịch vụ (`CHK-14`). |
| `mandatory` | `true` | Bắt Broker trả `basic.return` nếu tin không routable (`CHK-10`). |

---

## 3. RabbitMQ Topology Tổng thể

### 3.1. Sơ đồ Topology

```mermaid
flowchart LR
    A[academic-service<br/>Publisher] -->|routing_key: tuition.created<br/>delivery_mode=2, mandatory=true| EX{{tuition.exchange<br/>type: direct, durable}}
    EX -->|binding: tuition.created| Q[tuition.queue<br/>durable<br/>DLX=tuition.dlx]
    Q -->|deliver| C[finance-consumer<br/>manual_ack, prefetch=1]

    C -- lỗi dữ liệu / quá 3 lần retry -->|nack(requeue=false)| DLX{{tuition.dlx<br/>type: direct, durable}}
    DLX -->|binding: tuition.dead| DLQ[tuition.dlq<br/>durable]

    C -- lỗi tạm thời, x-death count < 3 -->|publish persistent + confirm| EX2{{tuition.exchange<br/>routing_key: tuition.retry}}
    EX2 -->|binding: tuition.retry| RQ[tuition.retry<br/>durable<br/>TTL=3000ms<br/>DLX=tuition.exchange]
    RQ -->|sau TTL, dead-letter| EX3{{tuition.exchange<br/>routing_key: tuition.created}}
    EX3 --> Q
```

### 3.2. Bảng đặc tả Exchange

| Tên Exchange | Type | Durable | Routing Key Binding | Đích định tuyến |
| :--- | :---: | :---: | :--- | :--- |
| `tuition.exchange` | `direct` | ✅ | `tuition.created` | `tuition.queue` |
| `tuition.exchange` | `direct` | ✅ | `tuition.retry` | `tuition.retry` |
| `tuition.dlx` | `direct` | ✅ | `tuition.dead` | `tuition.dlq` |

### 3.3. Bảng đặc tả Queue

| Tên Queue | Durable | Tham số `x-arguments` quan trọng | Vai trò |
| :--- | :---: | :--- | :--- |
| `tuition.queue` | ✅ | `x-dead-letter-exchange: tuition.dlx`<br/>`x-dead-letter-routing-key: tuition.dead` | Hàng đợi chính nhận mọi yêu cầu tạo học phí. |
| `tuition.retry` | ✅ | `x-message-ttl: 3000`<br/>`x-dead-letter-exchange: tuition.exchange`<br/>`x-dead-letter-routing-key: tuition.created` | Hàng đợi trì hoãn thử lại (3 giây) cho lỗi tạm thời. |
| `tuition.dlq` | ✅ | *(không đặc biệt)* | Hàng đợi cách ly Poison Message / quá số lần retry. |

### 3.4. Định danh Routing Key

| Routing Key | Hướng đi | Mục đích |
| :--- | :--- | :--- |
| `tuition.created` | `Academic → tuition.queue` | Định tuyến thông điệp nghiệp vụ thông thường. |
| `tuition.retry` | `finance-consumer → tuition.retry` | Đưa thông điệp lỗi tạm thời vào vòng thử lại. |
| `tuition.dead` | `tuition.dlx → tuition.dlq` | Cách ly thông điệp lỗi vĩnh viễn. |

---

## 4. Luồng Xử lý Lỗi & Phân luồng Retry / DLQ (`G3-09`)

### 4.1. Ba nhánh quyết định của `finance-consumer`

Khi nhận một thông điệp từ `tuition.queue`, Consumer thực thi tuần tự:

1. **Kiểm tra dữ liệu hợp lệ (Validation):**
   - `amount <= 0`, thiếu `student_id`, hoặc lỗi parse JSON → **Poison Message**.
   - Hành động: `nack(requeue=False)` → thông điệp dead-letter theo `x-dead-letter-exchange=tuition.dlx` → `tuition.dlq`, ghi log `VALIDATION_REJECTED`.
2. **Lỗi tạm thời (Transient Error — giả lập DB bận qua `simulate_transient_db_error=true`):**
   - Đọc số lần thử lại từ header `x-death`: tổng `count` của các mục có `reason = "expired"` và `queue = "tuition.retry"` (mặc định `0`).
   - Nếu số lần đã hết hạn ở `tuition.retry` `< 3`: **tái publish** bản sao `delivery_mode=2` lên `tuition.exchange` với routing key `tuition.retry`, **chờ Publisher Confirm** rồi mới `ack()` thông điệp gốc → thông điệp đi vào `tuition.retry`, sau 3 giây (`TTL`) dead-letter quay lại `tuition.queue`; RabbitMQ tự tăng `x-death.count` cho lần hết hạn kế tiếp.
   - Nếu `x-death` expiration count `>= 3`: `nack(requeue=False)` → `tuition.dlq`, ghi log `TRANSIENT_RETRY` (lần cuối).
3. **Xử lý thành công:** ghi `tuition_invoices` + `finance_processing_logs`, `COMMIT`, rồi `message.ack()`.
4. **Lỗi bất ngờ khác:** cũng đi theo vòng Retry Queue có giới hạn (`x-death < 3`) rồi mới `nack(requeue=False)` sang DLQ — không còn nhánh `nack(requeue=True)` không giới hạn.

### 4.2. Cơ chế đếm số lần thử lại (Retry Counting)

- **Bộ đếm duy nhất:** header `x-death` do RabbitMQ quản lý. Mỗi lần `tuition.retry` hết `TTL` và dead-letter quay lại `tuition.exchange`, RabbitMQ thêm/cập nhật mục `x-death` (`reason: "expired"`, `queue: "tuition.retry"`) và tăng `count`. Consumer cộng các `count` này để quyết định Retry hay DLQ, nên bộ đếm không phụ thuộc header tự đặt và không thể tăng vô hạn.
- Consumer sao chép nguyên header (bao gồm `x-death`) khi tái publish để chuỗi đếm được bảo toàn qua các vòng; đây là bằng chứng hiển thị trên RabbitMQ UI khi kiểm chứng Kịch bản 7 (`G4-10`).

### 4.3. Sơ đồ tuần tự luồng lỗi

```text
[Academic] --(publish tuition.created)--> [tuition.queue] --(deliver)--> [finance-consumer]
                                                                              |
                                      +-----------------+---------------------+
                                      |                 |                     |
                              amount<=0 / JSON hỏng   DB bận (transient)    thành công
                                      |                 |                     |
                        nack(requeue=false)     publish persistent + confirm      insert invoice
                                      |              routing tuition.retry          COMMIT + ack()
                                      v                 v
                                [tuition.dlx]      [tuition.retry] --TTL 3s--> [tuition.exchange]
                                      |           (x-death.count = 1..3)        (routing tuition.created)
                                      v                                              v
                                [tuition.dlq]                                [tuition.queue] (xử lý lại)
```

---

## 5. Cơ chế Bền vững & Chống Crash-Loop

### 5.1. Đảm bảo không mất thông điệp (`CHK-02`)
- Exchange/Queue `durable = true`, thông điệp `delivery_mode = 2`, kết hợp **named volume `rabbitmq_data:/var/lib/rabbitmq`** và **cố định `hostname: rabbitmq` + `RABBITMQ_NODENAME=rabbit@rabbitmq`** để Mnesia giữ nguyên định danh node khi recreate container — ngăn mất sạch hàng đợi khi `docker restart rabbitmq` (Kịch bản 3 — `G4-06`).

### 5.2. Chống Crash-Loop khi mô phỏng lặp thông điệp (`CHK-07`)
Khi cờ `simulate_crash_before_ack=true`, `finance-consumer` chỉ được phép `os._exit(1)` trước `ack()` **khi và chỉ khi** `message.redelivered == False`:
- Lần đầu (`redelivered=False`): ghi xong hóa đơn vào `finance_db`, rồi thoát tiến trình trước ACK → RabbitMQ thu hồi kết nối và giao lại thông điệp với `redelivered=true`.
- Lần giao lại (`redelivered=True`): chạy tiếp bình thường (có/không bị chặn tùy cờ `idempotency_enabled`) — tránh vòng lặp crash vô hạn.

### 5.3. Xử lý khi chính Broker gián đoạn (`CHK-10`)
- `mandatory = true` + `Publisher Confirms`: nếu RabbitMQ tắt hoặc tin không routable, `Academic` nhận lỗi xác nhận, ghi trạng thái `PUBLISH_FAILED` và trả `HTTP 503` — là cơ sở dữ liệu thực nghiệm cho phân tích **Transactional Outbox Pattern** ở Chương 5 (`G5-04`).

---

## 6. Ánh xạ sang các Đầu việc Tiếp theo

| Đầu việc | Nội dung triển khai dựa trên thiết kế này |
| :--- | :--- |
| `G2-03` (Phúc) | Hiện thực hóa topology thành `infra/rabbitmq/definitions.json` + `rabbitmq.conf` (khai báo 2 exchange, 3 queue, 3 binding, `x-arguments`). |
| `G3-04` / `G3-05` (Linh) | Publisher `aio_pika` `connect_robust`, `delivery_mode=2`, `mandatory=True`, Publisher Confirms. |
| `G3-08` (Phúc) | Consumer `connect_robust`, `auto_ack=False`, `prefetch_count=1`, ACK sau khi commit DB. |
| `G3-09` (Phúc) | Hiện thực hóa 3 nhánh lỗi: Poison → DLQ, Transient → Retry (≤3), Thành công → ACK. |
| `G3-10` (Phúc) | Crash-Before-ACK gắn điều kiện `redelivered == False`. |
| `G3-11` (Phúc) | Idempotency qua bảng `processed_requests` (đã có schema `G1-07`). |
