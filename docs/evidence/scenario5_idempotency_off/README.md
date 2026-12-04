# Kịch bản 5 (`G4-08`): Giả lập Xử lý lặp — TẮT Idempotency

> **Mã công việc:** `G4-08` | **Phụ trách:** Phúc | **Review:** Đức | **Checklist:** `CHK-01`, `CHK-07`

---

## 1. Mục tiêu Thực nghiệm

Mô phỏng đúng ngữ nghĩa **At-least-once delivery** của RabbitMQ: consumer **chết trước khi ACK** ⇒ Broker giao lại thông điệp với `redelivered = true`. Khi **tắt Idempotency**, lần giao thứ hai tạo **hóa đơn trùng thứ hai** — đây là lỗ hổng nghiệp vụ mà Kịch bản 6 sẽ bịt lại.

Điều kiện kỹ thuật bắt buộc:

1. `finance-consumer` commit DB **rồi mới** `os._exit(1)` (crash sau commit, trước ACK).
2. Guard `message.redelivered == False` để **không crash vô hạn** (`CHK-07`).
3. `finance_runtime_config.idempotency_enabled = FALSE` ⇒ bỏ qua bảng khóa `processed_requests`.
4. `tuition_invoices` **không có** `UNIQUE(request_id)` (`CHK-01`) ⇒ PostgreSQL cho phép 2 dòng trùng.

---

## 2. Quy trình Tái lập

```bash
python scripts/evidence/run_scenario.py --scenario 5
```

Script: reset mọi DB/queue → `PATCH /api/config {artificial_delay_ms: 0, simulate_crash_before_ack: true, idempotency_enabled: false}` → gửi **1** request Async → chờ container `finance-consumer` tự bật lại (`restart: always`) → chờ xuất hiện bản ghi `redelivered=true` → xuất hóa đơn + log.

---

## 3. Kết quả Đo đạc Thực tế

### 3.1. Giao dịch (`test5_idempotency_off.csv`)

| Trường | Giá trị |
| :--- | :--- |
| `request_id` | `72a7b1ff-af12-4690-a379-843b37d23e49` |
| HTTP trả về | `202 Accepted` (thời điểm publish, trước khi crash) |
| `api_response_time_ms` | `11,453` |
| `academic_status` | `QUEUED` |
| `sent_at` (UTC) | `2026-12-04T13:41:43.778Z` |

### 3.2. Hai hóa đơn trùng trong `tuition_invoices` (`tuition_invoices_off.csv`)

| `invoice_id` | `request_id` | `student_id` | `amount` | `source_mode` | `received_at` | `processed_at` |
| :---: | :--- | :--- | :--- | :---: | :--- | :--- |
| **1** | `72a7b1ff…` | B22DCCN777 | 9.900.000,00 | ASYNC | `13:41:43.787Z` | `13:41:43.789Z` |
| **2** | `72a7b1ff…` | B22DCCN777 | 9.900.000,00 | ASYNC | `13:41:45.581Z` | `13:41:45.586Z` |

> Cùng một `request_id`, **2 hóa đơn**, lệch nhau `1,794 s` — chính là thời gian Docker khởi động lại container consumer.

### 3.3. Nhật ký xử lý (`finance_processing_logs_off.csv`) — bằng chứng chuỗi sự kiện

| `log_id` | `action_result` | `redelivered` | `idempotency_enabled` | `queue_wait_time_ms` | `received_at` |
| :---: | :--- | :---: | :---: | :---: | :--- |
| 1 | **`CRASH_BEFORE_ACK`** | `False` | `False` | `9,513` | `13:41:43.787Z` |
| 2 | **`PROCESSED`** | `True` | `False` | `1803,731` | `13:41:45.581Z` |

### Bộ Bằng chứng

- [`test5_idempotency_off.csv`](./test5_idempotency_off.csv) — giao dịch gốc
- [`tuition_invoices_off.csv`](./tuition_invoices_off.csv) — **2 hóa đơn trùng**
- [`finance_processing_logs_off.csv`](./finance_processing_logs_off.csv) — chuỗi `CRASH_BEFORE_ACK → PROCESSED` với `redelivered=true`
- [`container_logs_scenario5.jsonl`](./container_logs_scenario5.jsonl) — log JSON container (`*.jsonl`), gồm dòng `CRASH_BEFORE_ACK` và `TUITION_RECEIVED redelivered=true`

---

## 4. Kiểm toán

- **`CHK-07` (chống crash-loop):** điều kiện `simulate_crash_before_ack AND NOT message.redelivered` đúng — lần giao lại có `redelivered=True` nên consumer xử lý bình thường, không crash lần hai. Log chỉ có **đúng 1** bản ghi `CRASH_BEFORE_ACK`.
- **`CHK-01` (bẫy UNIQUE):** nếu `tuition_invoices` còn `UNIQUE(request_id)`, lệnh `INSERT` thứ hai sẽ bị PostgreSQL chặn và kịch bản này **không thể tạo 2 dòng** — đây là lý do schema tách bảng khóa `processed_requests`.
- **`CHK-08`:** hai dòng log đều `>= 0`, `received_at`/`processed_at` UTC `mmmZ`.

---

## 5. Nhận xét Kỹ thuật (dùng cho Chương 4 & 5)

1. **Đây là bằng chứng trực tiếp của "hiệu ứng lặp" mà đề bài yêu cầu thảo luận:** Broker không biết consumer đã ghi DB thành công hay chưa, nó chỉ biết chưa nhận ACK ⇒ giao lại. Hệ quả nghiệp vụ: sinh viên bị **tính tiền 2 lần** cho cùng một khoản học phí.
2. **Crash xảy ra *sau* khi commit** (không phải trước) — đây là kịch bản khó nhất, vì dữ liệu đã ghi nhưng ACK chưa gửi. Nếu crash trước commit thì không có gì để mất.
3. **`queue_wait` lần 2 = 1803,731 ms** đo chính xác chi phí hạ tầng khi consumer chết: Broker phải chờ container restart xong mới giao lại được.
4. **Kết luận chuyển sang Kịch bản 6:** biện pháp duy nhất để vừa giữ *at-least-once* vừa bảo đảm *exactly-once về nghiệp vụ* là khóa lũy đẳng `processed_requests` — chạy cùng transaction với `INSERT tuition_invoices`.
