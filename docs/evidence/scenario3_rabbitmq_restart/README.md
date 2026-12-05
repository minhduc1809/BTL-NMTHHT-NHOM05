# Kịch bản 3 (`G4-06`): Khởi động lại RabbitMQ — Kiểm chứng Persistence

> **Mã công việc:** `G4-06` | **Phụ trách:** Phúc | **Review:** Linh | **Checklist:** `CHK-02`, `CHK-09`

---

## 1. Mục tiêu Thực nghiệm

Chứng minh **message không bị mất khi chính Broker bị restart** — điều kiện cốt lõi của *Lưu thông điệp bền vững* trong đề bài. Ba yếu tố phải cùng đúng:

1. `hostname: rabbitmq` + `RABBITMQ_NODENAME=rabbit@rabbitmq` cố định ⇒ Mnesia giữ nguyên danh tính node, không sinh node mới.
2. Named volume `rabbitmq_data:/var/lib/rabbitmq` ⇒ dữ liệu queue tồn tại qua vòng đời container.
3. Exchange/Queue `durable: true` + message `delivery_mode=2` ⇒ 10 thông điệp `Ready` vẫn còn sau restart.

---

## 2. Quy trình Tái lập

```bash
docker compose up -d --build
python scripts/evidence/run_scenario.py --scenario 3
```

Script: reset → `docker compose stop finance-api finance-consumer` (để tin nằm trong queue) → bắn 10 request Async → `docker restart rabbitmq` → chụp lại counter → `docker compose start finance-*` → chờ drain.

---

## 3. Kết quả Đo đạc Thực tế

### 3.1. Bộ đếm Queue qua 3 pha (`rabbitmq_queue_state.csv`)

| Pha | Thời điểm (UTC) | `tuition.queue` Ready | Unacked | Consumers | Diễn giải |
| :--- | :---: | :---: | :---: | :---: | :--- |
| **1. Trước restart** | `13:41:05.959Z` | **10** | 0 | 0 | Finance tắt, 10 tin đã vào queue bền vững |
| **2. Sau `docker restart rabbitmq`** | `13:41:26.535Z` | **10** | 0 | 0 | **Không mất tin nào** sau ~20,6 s Broker ngừng hoạt động |
| **3. Sau khi consumer kết nối lại & drain** | `13:41:33.682Z` | 0 | 0 | 1 | Consumer tự reconnect, xử lý sạch 10/10 |

### 3.2. Số liệu 10 giao dịch (`test3_rabbitmq_restart.csv`)

| Chỉ số | Giá trị đo được |
| :--- | :--- |
| Số request Async | 10/10 |
| HTTP trả về lúc publish | `202 Accepted` (10/10), `api_response_time_ms` p50 `7,3` / max `12,4` |
| Trạng thái `academic_db` | `QUEUED` (10/10) — Broker đã confirm trước khi trả 202 |
| `queue_wait_time_ms` | **24.298 – 26.898 ms** (trung bình `25.602 ms`) |
| `processing_time_ms` | `301–305 ms` (delay giả lập 300 ms) |
| `e2e_latency_ms` | `24.603 – 27.200 ms` (trung bình `25.904 ms`) |
| Kết quả cuối | `PROCESSED` 10/10, không tin nào bị mất hoặc lặp |

> **Đọc số liệu:** `queue_wait ≈ 24–27 s` chính là khoảng thời gian 10 tin nằm chờ **xuyên qua một lần restart Broker**. Đây là bằng chứng định lượng mạnh nhất cho tính bền vững: nếu mất Mnesia hoặc message không persistent, 10 tin này sẽ biến mất và không có `queue_wait` nào để đo.

### Bộ Bằng chứng

- [`test3_rabbitmq_restart.csv`](./test3_rabbitmq_restart.csv) — 10 giao dịch chi tiết
- [`rabbitmq_queue_state.csv`](./rabbitmq_queue_state.csv) — 3 pha bộ đếm queue
- [`container_logs_scenario3.jsonl`](./container_logs_scenario3.jsonl) — log JSON của consumer/academic. Bằng chứng kết nối lại là **5 dòng `CONSUMER_READY`**, trong đó lần cuối `13:41:28.890Z` nằm **sau** thời điểm Broker sống lại (`13:41:26.5Z`). File chỉ có **1** dòng `RABBITMQ_PUBLISHER_READY` (`13:37:35Z` — lúc `academic-service` kết nối ban đầu, trước khi restart) vì Kịch bản 3 **không** publish thêm request Async nào sau khi Broker trở lại.

---

## 4. Kiểm toán

- **`CHK-02`:** `docker inspect rabbitmq` cho thấy `hostname=rabbitmq`, env `RABBITMQ_NODENAME=rabbit@rabbitmq`, volume `rabbitmq_data` được mount tại `/var/lib/rabbitmq`. Sau restart, 3 queue `tuition.queue / tuition.retry / tuition.dlq` vẫn tồn tại với `durable=true`.
- **`CHK-09`:** `finance-consumer` dùng `aio_pika.connect_robust` nên sau khi Broker trở lại container tự khởi động lại và kết nối lại — log ghi `CONSUMER_READY` lúc `13:41:28.890Z`, tức **sau** mốc Broker sống lại `13:41:26.5Z`. `academic-service` không bị ảnh hưởng (không cần restart); log của nó chỉ có **một** `RABBITMQ_PUBLISHER_READY` ở `13:37:35Z` (kết nối ban đầu) vì kịch bản này không gửi request Async nào sau restart.
- **`CHK-08`:** 10/10 dòng `sent_at` UTC `mmmZ`, mọi chỉ số độ trễ `>= 0`.

---

## 5. Nhận xét Kỹ thuật (dùng cho Chương 4)

1. **Thời gian chết thực tế của Broker ~20,6 s** (từ `13:41:05.9` đến `13:41:26.5`) nhưng **không mất một thông điệp nào** — minh chứng cho câu "middleware bền vững che chắn downtime của cả hai phía".
2. **`queue_wait` tăng tuyến tính theo thời gian Broker chết**, khác hẳn nhánh Sync (nơi thời gian chết biến thành lỗi 504 ngay lập tức). Đây là đối lập định lượng đẹp nhất giữa Sync và Async cho báo cáo.
3. **Điều kiện tiên quyết khi demo:** phải giữ `hostname` cố định. Nếu đổi `container_name`/`hostname` mà không dọn volume, node Mnesia mới sẽ không đọc được dữ liệu cũ ⇒ mất queue (đúng bẫy `CHK-02`).
