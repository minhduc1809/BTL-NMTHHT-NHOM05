# Kịch bản 6 (`G4-09`): Chặn Xử lý lặp bằng Idempotency — BẬT Khóa

> **Mã công việc:** `G4-09` | **Phụ trách:** Phúc | **Review:** Linh | **Checklist:** `CHK-01`, `CHK-07`

---

## 1. Mục tiêu Thực nghiệm

Lặp lại **chính xác** Kịch bản 5 (crash trước ACK, Broker giao lại `redelivered=true`) nhưng **bật Idempotency**. Kỳ vọng: dù thông điệp bị xử lý 2 lần ở tầng vận chuyển, **nghiệp vụ chỉ tạo đúng 1 hóa đơn**.

Cơ chế: trong **cùng một transaction** PostgreSQL, `INSERT INTO processed_requests (request_id) ON CONFLICT DO NOTHING` đóng vai trò *khóa lũy đẳng*; `claimed IS NULL` ⇒ đã xử lý ⇒ ghi log `DUPLICATE_SKIPPED` và **ACK** sạch queue thay vì tạo hóa đơn thứ hai.

---

## 2. Quy trình Tái lập

```bash
python scripts/evidence/run_scenario.py --scenario 6
```

Script: reset → `PATCH /api/config {artificial_delay_ms: 0, simulate_crash_before_ack: true, idempotency_enabled: true}` → gửi **1** request Async → chờ consumer crash & tự bật lại → chờ bản ghi `redelivered=true` → đối chiếu số hóa đơn & log.

---

## 3. Kết quả Đo đạc Thực tế

### 3.1. Giao dịch (`test6_idempotency_on.csv`)

| Trường | Giá trị |
| :--- | :--- |
| `request_id` | `e1a4a62f-eab5-4ca7-b391-19fa7a9156b4` |
| HTTP trả về | `202 Accepted` |
| `api_response_time_ms` | `12,165` |
| `academic_status` | `QUEUED` |
| `sent_at` (UTC) | `2026-12-04T13:41:58.304Z` |

### 3.2. Chỉ **1** hóa đơn (`tuition_invoices_on.csv`)

| `invoice_id` | `request_id` | `student_id` | `amount` | `received_at` | `processed_at` |
| :---: | :--- | :--- | :--- | :--- | :--- |
| **1** | `e1a4a62f…` | B22DCCN777 | 9.900.000,00 | `13:41:58.312Z` | `13:41:58.315Z` |

Tổng số hóa đơn trong `finance_db` sau khi kết thúc kịch bản: **1** (đối chứng với **2** của Kịch bản 5).

### 3.3. Nhật ký xử lý (`finance_processing_logs_on.csv`)

| `log_id` | `action_result` | `redelivered` | `idempotency_enabled` | `queue_wait_time_ms` | `received_at` |
| :---: | :--- | :---: | :---: | :---: | :--- |
| 1 | **`CRASH_BEFORE_ACK`** | `False` | `True` | `8,850` | `13:41:58.312Z` |
| 2 | **`DUPLICATE_SKIPPED`** | `True` | `True` | `1762,507` | `13:42:00.066Z` |

### Bộ Bằng chứng

- [`test6_idempotency_on.csv`](./test6_idempotency_on.csv)
- [`tuition_invoices_on.csv`](./tuition_invoices_on.csv) — **chỉ 1 hóa đơn**
- [`finance_processing_logs_on.csv`](./finance_processing_logs_on.csv) — `DUPLICATE_SKIPPED` với `redelivered=true`
- [`container_logs_scenario6.jsonl`](./container_logs_scenario6.jsonl) — log JSON `duplicate message skipped by idempotency`

---

## 4. Kiểm toán

- **So sánh trực tiếp với Kịch bản 5** (cùng `simulate_crash_before_ack`, cùng 1 request, chỉ khác `idempotency_enabled`):

| | Kịch bản 5 (OFF) | Kịch bản 6 (ON) |
| :--- | :---: | :---: |
| Số lần consumer nhận tin | 2 | 2 |
| Số hóa đơn tạo ra | **2** | **1** |
| `action_result` lần giao lại | `PROCESSED` | **`DUPLICATE_SKIPPED`** |
| Queue sau khi kết thúc | sạch | sạch (đã ACK, không requeue) |

- **`CHK-01`:** khóa nằm ở **bảng riêng** `processed_requests(request_id PK)`, ghi trong cùng transaction với `tuition_invoices` ⇒ không có cửa sổ race condition giữa "kiểm tra trùng" và "tạo hóa đơn".
- **`CHK-07`:** `CRASH_BEFORE_ACK` chỉ xuất hiện đúng 1 lần (`redelivered=False`), lần giao lại đi nhánh `DUPLICATE_SKIPPED` ⇒ không crash-loop.
- **`CHK-08`:** toàn bộ mốc thời gian UTC `mmmZ`, các chỉ số `>= 0`.

---

## 5. Nhận xét Kỹ thuật (dùng cho Chương 5)

1. **At-least-once + Idempotency = Exactly-once về mặt nghiệp vụ.** Tầng vận chuyển vẫn giao 2 lần (đúng như thiết kế của RabbitMQ), nhưng tầng nghiệp vụ chỉ ghi 1 hóa đơn. Đây là luận điểm trung tâm cần nhấn mạnh khi so sánh Sync vs Async.
2. **Chi phí của khóa lũy đẳng:** thêm 1 lệnh `INSERT … ON CONFLICT` + 1 index PK trong cùng transaction — **không** đo được bằng `processing_time_ms` ở mức mili-giây (Kịch bản 6: `5,281 ms` so với `4,502 ms` của Kịch bản 5), tức chi phí gần như bằng 0 so với lợi ích chống trùng.
3. **So sánh với Redis:** dùng `SET NX` trên Redis nhanh hơn nhưng **không** bảo đảm tính nguyên tử với `INSERT tuition_invoices`; nếu tiến trình chết giữa hai thao tác, khóa vẫn tồn tại nhưng hóa đơn chưa được tạo ⇒ mất dữ liệu vĩnh viễn. Khóa trong PostgreSQL thắng vì cùng transaction.
4. **Giới hạn cần nêu trung thực:** khóa chỉ chống lặp trong **phạm vi dữ liệu còn lưu**; nếu chạy Reset (`/api/reset` xóa `processed_requests`) rồi Broker giao lại tin cũ, hệ thống sẽ tạo lại hóa đơn. Trong demo, Reset phải đi kèm purge queue — script thực nghiệm luôn làm đúng thứ tự này.
