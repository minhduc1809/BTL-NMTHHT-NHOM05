# Kịch bản 7 (`G4-10`): Kiểm chứng DLX/DLQ với Poison Message

> **Mã công việc:** `G4-10` | **Phụ trách:** Phúc | **Review:** Đức | **Checklist:** `CHK-05`, `CHK-11`

---

## 1. Mục tiêu Thực nghiệm

Chứng minh **phân luồng lỗi** hoạt động đúng: dữ liệu hỏng nghiệp vụ (`amount = -500000`, thiếu `student_id`) **không được retry vô ích** mà bị đẩy thẳng vào `tuition.dlq`, trong khi các yêu cầu hợp lệ xen kẽ **vẫn xử lý bình thường và không bị tắc nghẽn** (`CHK-05`, `CHK-11`).

Cơ chế: consumer gọi `message.nack(requeue=False)` → DLX `tuition.dlx` (direct) → routing key `tuition.dead` → queue `tuition.dlq`.

---

## 2. Quy trình Tái lập

```bash
python scripts/evidence/run_scenario.py --scenario 7
```

Script: reset DB/queue → `PATCH /api/config {artificial_delay_ms: 100, simulate_crash_before_ack: false, idempotency_enabled: true}` → gửi **7** request Async xen kẽ `[valid, poison_âm, valid, poison_thiếu_ID, valid, valid, valid]`, cách nhau 350 ms → chờ `tuition.dlq` đạt `Ready = 2`.

---

## 3. Kết quả Đo đạc Thực tế

### 3.1. Bộ đếm Queue sau khi xử lý (`rabbitmq_queue_state.csv`)

| Queue | Ready | Unacked | Consumers | Ý nghĩa |
| :--- | :---: | :---: | :---: | :--- |
| `tuition.queue` | **0** | 0 | 1 | Không tắc nghẽn, đã xử lý hết |
| `tuition.retry` | **0** | 0 | 0 | Poison **không** bị retry (đúng `CHK-11`) |
| `tuition.dlq` | **2** | 0 | 0 | Đúng 2 tin hỏng được cách ly |

### 3.2. 7 giao dịch (`test7_poison_dlq.csv`)

| # | Pha | Payload | HTTP | `action_result` | `invoice_id` | `processing_time_ms` |
| :---: | :--- | :--- | :---: | :--- | :---: | :---: |
| 1 | `2_valid_before` | B22DCCN801 | `202` | `PROCESSED` | **1** | `102,940` |
| 2 | `3_poison_negative_amount` | B22DCCN802, amount **-500000** | `202` | **`VALIDATION_REJECTED`** | — | `0,0` |
| 3 | `4_valid_middle` | B22DCCN803 | `202` | `PROCESSED` | **2** | `101,653` |
| 4 | `5_poison_missing_student_id` | `student_id = ""` | `202` | **`VALIDATION_REJECTED`** | — | `0,0` |
| 5 | `6_valid_after` | B22DCCN804 | `202` | `PROCESSED` | **3** | `102,047` |
| 6 | `6_valid_after` | B22DCCN805 | `202` | `PROCESSED` | **4** | `102,564` |
| 7 | `6_valid_after` | B22DCCN806 | `202` | `PROCESSED` | **5** | `102,036` |

**Kết quả:** 5 hóa đơn hợp lệ (`invoice_id` 1→5, liên tục, **không** nhảy số) · 2 tin hỏng vào DLQ · `academic_db` ghi `QUEUED` cho cả 7 (vì poison được phát hiện ở tầng nghiệp vụ Finance, không phải ở API Academic — đúng thiết kế để test được DLQ).

### 3.3. Nội dung 2 thông điệp trong DLQ (`tuition_dlq_messages.json`)

| `routing_key` | `student_id` | `amount` | `x-death.reason` |
| :--- | :--- | :--- | :---: |
| `tuition.dead` | `B22DCCN802` | **-500000,00** | `rejected` |
| `tuition.dead` | `""` (rỗng) | `9900000,00` | `rejected` |

### Bộ Bằng chứng

- [`test7_poison_dlq.csv`](./test7_poison_dlq.csv) — 7 giao dịch
- [`rabbitmq_queue_state.csv`](./rabbitmq_queue_state.csv) — `dlq = 2`, `retry = 0`
- [`tuition_dlq_messages.json`](./tuition_dlq_messages.json) — payload gốc + header `x-death`
- [`tuition_invoices_scenario7.csv`](./tuition_invoices_scenario7.csv) — đúng 5 hóa đơn hợp lệ
- [`finance_processing_logs_dlq_cases.csv`](./finance_processing_logs_dlq_cases.csv) — 7 dòng log, 2 dòng `VALIDATION_REJECTED` kèm `error_detail`
- [`container_logs_scenario7.jsonl`](./container_logs_scenario7.jsonl) — log JSON container (`*.jsonl`)

---

## 4. Kiểm toán

- **`CHK-05` (bằng chứng DLQ):** `tuition.dlq Ready = 2` đúng bằng số poison gửi vào; nội dung 2 tin khớp chính xác 2 payload lỗi (đối chiếu `amount = -500000` và `student_id = ""`).
- **`CHK-11` (Retry vs Poison):** `tuition.retry = 0` — poison đi thẳng DLQ, **không** qua Retry Queue. Ngược lại, lỗi tạm thời (`simulate_transient_db_error`) mới đi đường Retry 3 lần rồi DLQ.
- **`CHK-14`:** `request_id` trong DLQ (`message_id`) khớp 1–1 với `finance_processing_logs` có `action_result = VALIDATION_REJECTED`.
- **`CHK-08`:** `processing_time_ms = 0,0` cho poison (bị từ chối ngay, không tạo hóa đơn) và `≈ 102 ms` cho tin hợp lệ (delay 100 ms) — không có giá trị âm.

> **Ghi chú kỹ thuật về cách trích xuất DLQ:** user `tuition_app` có quyền `configure ^tuition\..*` nên **đọc được metrics** của cả 3 queue qua Management API, nhưng quyền `read` chỉ có trên `tuition.queue` ⇒ **không đọc được nội dung tin** trong `tuition.dlq`. Để lấy payload, script dùng một user tạm `evidence_reader` (tag `management`, quyền trong `tuition.*`), chụp với `ackmode=ack_requeue_true` (**không** tiêu thụ tin), rồi xóa user ngay sau đó — DLQ vẫn giữ nguyên `Ready = 2`. Nếu sau này muốn làm tính năng *DLQ replay* trên Dashboard, cần mở `read` thành `^tuition\..*` trong `definitions.json`.

---

## 5. Nhận xét Kỹ thuật (dùng cho Chương 4 & 5)

1. **Cách ly lỗi hoạt động đúng:** 2 tin hỏng bị loại khỏi luồng chính và **không** làm chậm 5 tin hợp lệ — `e2e_latency_ms` của tin hợp lệ vẫn `≈ 107 ms`, đúng bằng delay giả lập.
2. **`invoice_id` liên tục 1→5** chứng minh poison **không** chiếm chỗ trong bảng hóa đơn (không tạo row rỗng), đồng thời xác nhận bản sửa `RESTART IDENTITY` ở `/api/reset` hoạt động (số bắt đầu lại từ 1).
3. **Poison "thiếu `student_id`" là lỗi định dạng nghiệp vụ, không phải lỗi JSON** — nếu là JSON hỏng, consumer sẽ `nack` ngay ở bước parse (`_audit_malformed`), vẫn vào DLQ nhưng không có `request_id` để đối chiếu. Cả hai đường đều được cài đặt; kịch bản này chọn đường có `request_id` để báo cáo đối chiếu được 1–1.
4. **Điểm cần nói khi phản biện:** DLQ hiện chỉ **lưu** tin hỏng, chưa có cơ chế *replay* sau khi sửa dữ liệu. Hướng mở rộng: thêm endpoint `/monitor/dlq/replay` (đọc tin, `ack` bản gốc, publish lại với `request_id` mới) — nhưng phải bảo đảm idempotency để không tạo hóa đơn trùng khi replay.
