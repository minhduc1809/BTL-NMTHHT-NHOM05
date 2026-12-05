# KỊCH BẢN LIVE DEMO 6 PHÚT & CHEAT-SHEET LỆNH DOCKER (`G6-02`)

> **Mã công việc:** `G6-02` | **Phụ trách:** Phúc | **Hỗ trợ / Review:** Linh
> **Thời lượng:** 6 phút (đã trừ 30 giây đệm) · **Người trình bày:** Phúc
> **Điều kiện:** 6/6 container `healthy` · Dashboard `http://localhost:8001` · RabbitMQ UI `http://localhost:15672`

---

## 0. Chuẩn bị trước khi vào phòng (T-15 phút)

```bash
docker compose up -d --build
bash scripts/check_env.sh --timeout 90        # phải xanh 6/6 container
curl -s localhost:8001/monitor/overview | head -c 300
```

**Mở sẵn 3 cửa sổ theo thứ tự trái → phải (để mắt không phải tìm):**

| # | Nội dung | Địa chỉ / Lệnh |
| :-: | :--- | :--- |
| 1 | **Dashboard** (màn hình chính) | `http://localhost:8001` |
| 2 | **Terminal** (chạy docker) | thư mục repo |
| 3 | **RabbitMQ Management** | `http://localhost:15672` — user `tuition_app` / `topic06-demo-only-2026-change-me` (tab **Queues** để sẵn) |

**Trạng thái mặc định phải đúng trước khi bấm giờ:**

```bash
# Idempotency BẬT, Crash TẮT, delay 300ms
curl -s -X PATCH localhost:8002/api/config -H 'Content-Type: application/json' \
  -d '{"artificial_delay_ms":300,"simulate_crash_before_ack":false,"idempotency_enabled":true}'

# Dữ liệu sạch — CHỈ reset khi queue đang rỗng (xem mục 5, lỗi số 1)
docker exec rabbitmq rabbitmqctl -q list_queues name messages_ready
curl -s -X POST localhost:8001/monitor/reset | head -c 400
```

> Nếu môi trường có đặt `MONITOR_RESET_TOKEN`, Dashboard sẽ **hỏi token** khi bấm Reset (nhập token là xong); còn `curl` phải thêm `-H "X-Monitor-Token: <token>"`.

---

## 1. Timeline 6 phút

| Mốc | Phân đoạn | Thông điệp chốt (một câu) |
| :--- | :--- | :--- |
| `0:00–0:40` | Mở đầu & kiến trúc | "6 container, hai phân hệ, cùng một nghiệp vụ — khác nhau ở **thời điểm xác nhận**" |
| `0:40–1:40` | Baseline: Sync vs Async | "Sync bắt sinh viên chờ 310 ms; Async xác nhận trong 5 ms" |
| `1:40–2:40` | Finance sập | "Sync mất trắng 10/10; Async vẫn nhận 10/10 và giữ trong queue" |
| `2:40–3:20` | Khôi phục | "Bật lại Finance, 10/10 hóa đơn tự hoàn tất — không gửi lại" |
| `3:20–4:15` | Poison → DLQ | "Tin hỏng bị cách ly, 5 tin hợp lệ vẫn xong" |
| `4:15–5:30` | Xử lý lặp & Idempotency | "Không khóa: 2 hóa đơn. Có khóa: 1 hóa đơn" |
| `5:30–6:00` | Chốt | "549 giao dịch, 8 kịch bản, kiến trúc lai" |

---

## 2. Chi tiết từng phân đoạn (lời nói + thao tác)

### 2.1. `0:00–0:40` — Mở đầu

**Nói:** *"Đề tài so sánh hai cách truyền yêu cầu tạo học phí từ Academic sang Finance: gọi REST trực tiếp và gửi qua RabbitMQ. Hệ thống chạy 6 container: hai service, một worker consumer tách riêng, một broker, hai database độc lập."*

**Thao tác:** chỉ vào 3 đèn trên Dashboard (`Academic`, `Finance`, `RabbitMQ` — cả 3 **xanh**) và số **Consumer = 1**.

### 2.2. `0:40–1:40` — Baseline: Đồng bộ vs Bất đồng bộ

| Bước | Bấm / gõ | Kỳ vọng trên màn hình |
| :--- | :--- | :--- |
| 1 | Nút **Gửi SYNC (REST)** | Dòng mới: `SYNC · 200 · COMPLETED`, `API Response ≈ 310 ms`, `E2E ≈ 310 ms`, `Queue Wait = 0` |
| 2 | Nút **Gửi ASYNC (MQ)** | Dòng mới: `ASYNC · 202 · QUEUED`, `API Response ≈ 4–9 ms`, `Queue Wait` tăng dần `~300 ms`, `E2E ≈ 600 ms` |

**Nói:** *"Cùng một khoản học phí, cùng một hóa đơn. Sync: client phải chờ Finance ghi xong. Async: Academic trả 202 ngay khi Broker xác nhận đã lưu tin — phần xử lý diễn ra sau, nên E2E vẫn ~300 ms nhưng client được giải phóng sau 5 ms."*

> Muốn ấn tượng hơn: bấm **Batch 20 Async** và chỉ vào cột `Queue Wait` tăng dần theo hàng đợi (`prefetch = 1`).

### 2.3. `1:40–2:40` — Tắt hẳn Finance

```bash
docker compose stop finance-api finance-consumer
```

| Bước | Thao tác | Kỳ vọng |
| :--- | :--- | :--- |
| 1 | Chờ ~2 giây | Đèn **Finance** chuyển **đỏ**, đèn RabbitMQ vẫn xanh, Dashboard **không treo** (banner vàng: Finance offline) |
| 2 | Bấm **Gửi SYNC (REST)** | `SYNC · 504 · TIMEOUT` sau **~3 s**, `error_code = FINANCE_TIMEOUT` |
| 3 | Bấm **Gửi ASYNC (MQ)** 10 lần (hoặc **Batch 20 Async** rồi bỏ qua 10 tin dư) | `ASYNC · 202 · QUEUED` với `API Response ≈ 5 ms` |
| 4 | Sang tab RabbitMQ → **Queues** | `tuition.queue` **Ready = 10**, `Consumers = 0` |

**Nói:** *"Sync không có chỗ nào để giữ yêu cầu — 10/10 thất bại, mỗi lần treo 3 giây. Async vẫn nhận đủ 10/10 vì Broker khỏe; tin nằm chờ trong queue. Đây là **lưu thông điệp bền vững** + **tính sẵn sàng**."*

### 2.4. `2:40–3:20` — Bật lại Finance

```bash
docker compose start finance-api finance-consumer
```

**Nói trong lúc chờ:** *"Consumer dùng `connect_robust` nên tự kết nối lại, không cần restart Academic."*

| Bước | Kỳ vọng |
| :--- | :--- |
| 1 | Đèn **Finance** xanh lại, `Consumer = 1` |
| 2 | `queue Ready: 10 → 0`, bảng log xuất hiện 10 dòng `PROCESSED` với `E2E ≈ 3,7–6,3 s` (`Queue Wait` chính là thời gian chờ lúc Finance tắt) |
| 3 | (Tuỳ chọn) tab RabbitMQ: `tuition.queue` về 0 |

**Nói:** *"Không gửi lại yêu cầu nào — 10/10 hóa đơn tự hoàn tất. Đây là *load leveling*."*

### 2.5. `3:20–4:15` — Poison Message → DLQ

| Bước | Thao tác | Kỳ vọng |
| :--- | :--- | :--- |
| 1 | Bấm **một lần** nút **Bắn 2 Poison Test DLQ (Kịch bản 7)** — nút này tự gửi 2 tin: `amount = -500000` và `student_id = ""` | 2 dòng `ASYNC · 202` nhưng `finance_action = VALIDATION_REJECTED` |
| 2 | Bấm **Gửi ASYNC (MQ)** 5 lần (tin hợp lệ) | 5 dòng `PROCESSED` |
| 3 | Tab RabbitMQ | `tuition.dlq` **Ready = 2**, `tuition.retry = 0`, `tuition.queue = 0` |

**Nói:** *"Tin sai dữ liệu đi thẳng DLQ, **không** bị retry vô ích; 5 tin hợp lệ xen kẽ vẫn xong bình thường — lỗi được cách ly, không làm tắc luồng chính."*

### 2.6. `4:15–5:30` — Xử lý lặp & Idempotency (phần ăn điểm)

| Bước | Thao tác | Kỳ vọng |
| :--- | :--- | :--- |
| 1 | Bật công tắc **Crash-Before-ACK**, **TẮT** công tắc **Idempotency Lock** | 2 công tắc đúng trạng thái (đỏ/xám) |
| 2 | Bấm **Gửi ASYNC (MQ)** **1 lần** | Consumer tự sập rồi tự bật lại (`restart: always`); bảng log có `CRASH_BEFORE_ACK` rồi `PROCESSED` với `redelivered = true` |
| 3 | Panel hóa đơn: bấm **Soi bảng** rồi **Tải lại** | **2 hóa đơn** cùng một `request_id`, tổng `19.800.000 đ` |
| 4 | **BẬT** lại **Idempotency Lock** (giữ Crash bật) | — |
| 5 | Bấm **Gửi ASYNC (MQ)** **1 lần** | Log: `CRASH_BEFORE_ACK` → **`DUPLICATE_SKIPPED`**; panel hóa đơn chỉ **1** dòng cho `request_id` mới |

**Nói:** *"Broker phải giao lại vì consumer chết trước khi ACK — đó là *at-least-once*, không tránh được. Không có khóa lũy đẳng: sinh viên bị tính tiền 2 lần. Có khóa `processed_requests` trong cùng transaction: đúng 1 hóa đơn, `DUPLICATE_SKIPPED`, chi phí dưới 1 ms."*

> **Nhớ tắt công tắc Crash** sau phân đoạn này trước khi chuyển sang mục 3 hoặc kết thúc.

### 2.7. `5:30–6:00` — Chốt

**Nói:** *"549 giao dịch trên 8 kịch bản: Sync nhanh hơn về E2E nhưng mất trắng khi Finance sập; Async chịu được gián đoạn nhưng đòi Idempotency, DLQ và — nếu Broker sập — Outbox. Vì vậy nhóm khuyến nghị **kiến trúc lai**: Async cho luồng ghi, Sync cho tra cứu tức thời."*

---

## 3. Cheat-sheet lệnh copy-paste

```bash
# ===== Docker: mô phỏng sự cố =====
docker compose stop finance-api finance-consumer      # Finance sập
docker compose start finance-api finance-consumer     # Finance hồi phục
docker restart rabbitmq                               # Broker restart (Kịch bản 3)
docker compose ps --format '{{.Name}}\t{{.Status}}'

# ===== Bộ đếm queue (không cần UI) =====
docker exec rabbitmq rabbitmqctl -q list_queues name messages_ready messages_unacknowledged consumers

# ===== Reset 1-Click (chỉ khi Ready = 0) =====
curl -s -X POST localhost:8001/monitor/reset
curl -s "localhost:8001/monitor/overview?limit=5" | head -c 400
curl -s "localhost:8001/monitor/export.csv" -o /tmp/evidence.csv

# ===== Cấu hình runtime =====
curl -s -X PATCH localhost:8002/api/config -H 'Content-Type: application/json' \
  -d '{"artificial_delay_ms":300,"simulate_crash_before_ack":false,"idempotency_enabled":true}'
curl -s -X PATCH localhost:8001/academic/config -H 'Content-Type: application/json' \
  -d '{"sync_retry_enabled":false}'

# ===== Gửi request bằng curl (dự phòng nếu Dashboard lỗi) =====
curl -s -X POST localhost:8001/academic/tuition/sync -H 'Content-Type: application/json' \
  -d '{"student_id":"B22DCCN999","student_name":"Demo","semester":"2026-1","credits":18,"amount":"9900000.00"}'
curl -s -X POST localhost:8001/academic/tuition/async -H 'Content-Type: application/json' \
  -d '{"student_id":"B22DCCN998","student_name":"Demo","semester":"2026-1","credits":18,"amount":"9900000.00"}'
# Tin poison (amount âm) — phải bị Finance từ chối và vào DLQ
curl -s -X POST localhost:8001/academic/tuition/async -H 'Content-Type: application/json' \
  -d '{"student_id":"B22DCCN997","semester":"2026-1","credits":18,"amount":"-500000"}'

# ===== Truy vấn DB khi cần chứng minh bằng số =====
docker exec finance-db psql -U finance_user -d finance_db -c \
  "SELECT invoice_id, request_id, amount, processed_at FROM tuition_invoices ORDER BY invoice_id;"
docker exec finance-db psql -U finance_user -d finance_db -c \
  "SELECT action_result, redelivered, idempotency_enabled, processing_time_ms FROM finance_processing_logs ORDER BY log_id DESC LIMIT 5;"
```

---

## 4. Phương án dự phòng

| Tình huống | Xử lý |
| :--- | :--- |
| **Docker không lên kịp** | Chiếu `docs/evidence/scenario*/` + 5 biểu đồ PNG và thuyết trình theo bảng số liệu Chương 4 — **không** cố sửa Docker trước mặt giảng viên |
| **Dashboard không polling** | Bấm công tắc **Auto-poll 1s** để bật/tắt lại; nếu vẫn trắng, reload trang. Số liệu vẫn lấy được bằng `curl /monitor/overview` |
| **Sắp hết giờ** | Bỏ phân đoạn **3:20–4:15** (DLQ), giữ lại 4:15–5:30 (Idempotency) vì đây là phần đề bài yêu cầu thảo luận |
| **Consumer crash lặp** | Tắt `simulate_crash_before_ack` bằng `curl` ở mục 3, rồi `docker compose start finance-consumer` |
| **Bị hỏi "số liệu này ở đâu?"** | Mở `docs/evidence/scenarioN_*/README.md` — mỗi kịch bản có CSV + log + kết luận, tái lập bằng `python scripts/evidence/run_scenario.py --scenario N` |

---

## 5. Lỗi thường gặp tại chỗ

1. **Reset khi còn tin trong queue** → tin đang xử lý có thể ghi hóa đơn **sau** khi DB bị truncate, làm bảng hóa đơn "bẩn" ngay trước mặt giảng viên. **Luôn kiểm tra `Ready = 0` trước khi Reset**; nếu chưa rỗng thì `docker compose stop finance-consumer` → Reset → `start`.
2. **Quên tắt Crash-Before-ACK** sau phân đoạn 2.6 → tin kế tiếp lại làm consumer sập, mất 2–3 giây vô ích.
3. **Đèn Finance đỏ nhưng vẫn bấm Sync** → mỗi lần mất 3 giây; chỉ bấm 1 lần để minh họa `504`.
4. **Mở RabbitMQ UI sai tab** → cần tab **Queues** (không phải Overview) để thấy `Ready / Unacked / Consumers`.
5. **Tab Dashboard bị thu nhỏ** → panel hóa đơn và bảng log dùng `overflow`, phải phóng to 100% để thấy hết cột.

---

## 6. Checklist 60 giây trước khi bấm giờ

- [ ] `docker compose ps` → 6/6 `Up ... (healthy)`
- [ ] Dashboard mở, 3 đèn xanh, `Consumer = 1`
- [ ] `tuition.queue / retry / dlq` đều `Ready = 0`
- [ ] `idempotency_enabled = true`, `simulate_crash_before_ack = false`, `artificial_delay_ms = 300`
- [ ] Tab RabbitMQ đã mở sẵn ở **Queues**
- [ ] Đã tắt thông báo/chat, cỡ chữ terminal ≥ 14pt
- [ ] Video dự phòng [`demo_full.mp4`](https://drive.google.com/drive/folders/1R75f07T4eyv-MnVAMmO7hXM0Plv3I5NM) (4:59, 1080p — 2 slide mở đầu + 11 cảnh, có giọng đọc nam) mở sẵn ở cửa sổ khác, đặt chế độ toàn màn hình
