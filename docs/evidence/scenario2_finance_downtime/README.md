# Kịch bản 2 (`G4-05`): Finance Gián đoạn & Khôi phục

> **Mã công việc:** `G4-05` | **Phụ trách:** Phúc | **Review:** Đức | **Checklist:** `CHK-04`, `CHK-09`, `CHK-13`

---

## 1. Mục tiêu Thực nghiệm

Kịch bản 2 trả lời trực tiếp yêu cầu của đề bài: *"Thử nghiệm trong trạng thái Finance tạm ngừng"*. Ba điều kiện phải đo được:

1. **Nhánh Đồng bộ thất bại 10/10** khi `finance-api` ngừng hoạt động (không có phản hồi thành công giả tạo).
2. **Nhánh Bất đồng bộ vẫn nhận 10/10** (`202 Accepted`, trạng thái `QUEUED`) — thông điệp **tồn tại trong RabbitMQ** trong suốt thời gian Finance chết, Dashboard/monitor vẫn hoạt động vì `academic-service` còn sống.
3. **Khi Finance bật lại, 10/10 thông điệp được xử lý** mà không cần gửi lại — đúng bản chất **Load Leveling** của Message-Oriented Middleware.

---

## 2. Quy trình Tái lập

```bash
docker compose up -d --build          # 6 container healthy
python scripts/evidence/run_scenario.py --scenario 2
```

Script tự động: reset 2 DB + purge 3 queue → baseline (Finance sống) → `docker compose stop finance-api finance-consumer` → 10 request Sync + 10 request Async → `docker compose start` → chờ drain → xuất CSV + queue snapshot + log container.

---

## 3. Kết quả Đo đạc Thực tế (độ trễ giả lập Finance = `300 ms`)

| Pha | Finance | Kênh | n | HTTP trả về | Trạng thái `academic_db` | Kết quả `finance_db` | `api_response_time_ms` (p50 / max) | `queue_wait_time_ms` (min–max) | `e2e_latency_ms` |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **1. Baseline** | `up` | `SYNC` | 2 | `200 OK` | `COMPLETED` (2/2) | `PROCESSED` (2/2) | `319,9` / `326,3` | `0` | `313,4–326,3` |
| **1. Baseline** | `up` | `ASYNC` | 2 | `202 Accepted` | `QUEUED` (2/2) | `PROCESSED` (2/2) | `7,3` / `9,0` | `6,8–298,9` | `309,3–600,1` |
| **2. Finance TẮT** | `exited` | `SYNC` | 10 | **`504 Gateway Timeout`** (10/10) | `TIMEOUT` (10/10) | *không tới Finance* (0/10) | `3005,4` / `3012,2` | — | — |
| **2. Finance TẮT** | `exited` | `ASYNC` | 10 | **`202 Accepted`** (10/10) | `QUEUED` (10/10) | *chờ trong queue* (Ready = 10) | `5,5` / `6,5` | `3359,2–5950,5` *(chờ đến khi Finance bật)* | `3665,0–6252,1` |
| **3. Finance BẬT LẠI** | `up` | `ASYNC` | 3 | `202 Accepted` | `QUEUED` (3/3) | `PROCESSED` (3/3) | `5,3` / `5,8` | `5,2–592,6` | `307,0–894,3` |

**Tổng hợp:** 27 giao dịch. Sync thành công **2/12 (16,7%)** — 10 lần hỏng đều do Finance tắt. Async được chấp nhận **15/15 (100%)** và được Finance xử lý đủ **15/15 (100%)** sau khi bật lại.

> **Quy ước `G1-08` cho cột `e2e_latency_ms` ở nhánh `SYNC`:** cột này là số đo **tại `academic-service`**: $t_{\text{resp}} - t_{\text{sent}}$, tức **bằng đúng** `api_response_time_ms` (vì `t_{resp}` cũng là mốc Academic nhận phản hồi). Con số `processing_time_ms ≈ 301 ms` là số đo phía Finance nên nhỏ hơn — không dùng để tính E2E của nhánh Sync. Nhờ vậy trong bảng trên E2E luôn `≥` API Response Time; ở các dòng `TIMEOUT`, `e2e_latency_ms` **để trống** vì giao dịch chưa hoàn tất nên không có mốc kết thúc.

### Bộ Bằng chứng

- **Số liệu thô 27 giao dịch:** [`test2_downtime.csv`](./test2_downtime.csv)
- **Trạng thái queue tại từng pha (Ready/Unacked/Consumer):** [`rabbitmq_queue_state.csv`](./rabbitmq_queue_state.csv) — `tuition.queue` = `10 Ready / 0 consumer` khi Finance tắt.
- **Log JSON nguyên bản của các container (mỗi dòng 1 JSON, có trường `service`):** [`container_logs_scenario2.jsonl`](./container_logs_scenario2.jsonl)

---

## 4. Kiểm toán `CHK-08` / `CHK-14`

- **`CHK-08` (UTC, độ trễ không âm):** 27/27 dòng có `sent_at` dạng `...mmmZ`; mọi `api_response_time_ms`, `queue_wait_time_ms`, `processing_time_ms`, `e2e_latency_ms` đều `>= 0`. Sai số p95 giữa lần đo client (`client_wall_ms`) và `api_response_time_ms` chỉ `~10–20 ms` (overhead HTTP).
- **`CHK-14` (Correlation ID):** mỗi `request_id` trong CSV khớp 1–1 với bản ghi `finance_processing_logs` và `academic_db.tuition_requests`.
- **`CHK-13` (Sync Retry công bằng):** toàn bộ 10 request Sync trong Pha 2 chạy với `sync_retry_enabled = FALSE` (mặc định). Bật retry sẽ chỉ kéo dài thời gian treo `3s × 3 lần = 9s/request` mà vẫn thất bại, vì Finance chết hẳn — số liệu của Kịch bản 4 (`G4-07`) sẽ chứng minh điều này.

---

## 5. Nhận xét Kỹ thuật (dùng cho Chương 4)

1. **`504 TIMEOUT` thay vì `503 CONNECTION_REFUSED` — đây là hành vi thật, cần viết đúng trong báo cáo.** `docker compose stop` giữ container ở trạng thái `exited` nhưng **endpoint mạng vẫn gắn vào `btl_net`**, gói SYN bị drop thay vì bị RST ⇒ `httpx` chờ hết `timeout = 3s` rồi trả `504/FINANCE_TIMEOUT`. Muốn thấy `503/CONNECTION_REFUSED` phải `docker compose rm` (mất endpoint/DNS). Vì vậy trong Chương 4 nên định nghĩa rõ: "Finance ngừng hoạt động ở mức tiến trình ⇒ phía gọi thấy timeout 3s".
2. **Chi phí thật của tích hợp đồng bộ:** 10 request Sync × 3,0 s = **30,06 s khách hàng bị treo**, và đó là trường hợp *tốt nhất* (timeout ngắn). Trong lúc đó nhánh Async trả về **5,5 ms** và không mất yêu cầu nào.
3. **Queue Wait = 3,36 s – 5,95 s** ở Pha 2 chính là *thời gian yêu cầu nằm chờ trong queue* — chỉ số này chỉ tồn tại ở kiến trúc bất đồng bộ, không thể đo ở nhánh Sync.
4. **Đứt gãy được che chắn hoàn toàn khi bật lại Finance**: 10 thông điệp chờ sẵn được xử lý nối đuôi theo `prefetch=1` với `processing_time_ms ≈ 301 ms` mỗi tin, không có tin nào bị mất hoặc xử lý lặp.
