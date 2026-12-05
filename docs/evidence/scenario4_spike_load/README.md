# Kịch bản 4 (`G4-07`): Tải Đột biến 150 Request Đồng thời (Sync không Retry vs Sync Retry ×2 vs Async)

> **Mã công việc:** `G4-07` | **Phụ trách:** Đức | **Review:** Linh | **Checklist kiểm chứng:** `CHK-08`, `CHK-13`, `CHK-14`

---

## 1. Mục tiêu Thực nghiệm

Kịch bản 4 mô phỏng **đỉnh tải đăng ký tín chỉ đầu học kỳ** khi 150 sinh viên bấm xác nhận **cùng một thời điểm** (`concurrency = 150`), kiểm chứng 3 chế độ tích hợp dưới cùng điều kiện độ trễ giả lập Finance (`artificial_delay_ms = 300 ms`, `SYNC_TIMEOUT_SECONDS = 3.0 s`):

1. **Pha 1 (`1_spike_sync_no_retry`):** Đồng bộ REST mặc định (`sync_retry_enabled = FALSE`, tuân thủ `CHK-13`).
2. **Pha 2 (`2_spike_sync_retry_2x`):** Đồng bộ REST bật retry tối đa 2 lần (`sync_retry_enabled = TRUE`, kiểm chứng tác động khuếch đại độ trễ đuôi khi có tải đồng thời).
3. **Pha 3 (`3_spike_async_mq`):** Bất đồng bộ qua RabbitMQ (`POST /academic/tuition/async`, kiểm chứng cơ chế làm phẳng tải — *Queue-Based Load Leveling* với `prefetch_count = 1`).

---

## 2. Quy trình Tái lập

```bash
# Đảm bảo 6/6 container đang healthy (G2-07)
bash scripts/check_env.sh --up --timeout 120

# Chạy kịch bản Spike Load 150 concurrent × 3 pha (tổng 450 giao dịch)
python scripts/benchmark/run_benchmark.py --scenario 4 --spike-count 150 --delay-ms 300

# Sinh biểu đồ 4 (300 DPI)
python scripts/benchmark/plot_charts.py
```

Trước mỗi pha, script gọi `POST /monitor/reset` để bảo đảm trạng thái sạch, thiết lập `artificial_delay_ms = 300`, sau đó sử dụng `asyncio.gather` bắn đồng thời toàn bộ 150 request tới `academic-service` (port `8001`). Ở Pha 3, script tiếp tục chờ `tuition.queue` drain hết toàn bộ 150 thông điệp trước khi kết xuất và đối chiếu qua `GET /monitor/export.csv`.

---

## 3. Kết quả Đo đạc Thực tế (450 giao dịch, `delay = 300 ms`)

| Pha | Chế độ | n | Thành công | `api_response_time_ms` (Avg / P50 / P95 / Max) | `queue_wait_time_ms` (P50 / P95 / Max) | `processing_time_ms` (P50 / P95) | `e2e_latency_ms` (P50 / P95) | `client_wall_ms` (min–max) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **1. `1_spike_sync_no_retry`** | `SYNC` (Retry OFF) | 150 | **150/150 (100%)** | `409,05` / `403,44` / **`488,63`** / `513,11` | `0,00` / `0,00` / `0,00` | `300,88` / `302,72` | `403,44` / `488,63` | `368,1–1008,6` |
| **2. `2_spike_sync_retry_2x`** | `SYNC` (Retry ×2) | 150 | **150/150 (100%)** | `713,53` / `677,67` / **`1223,38`** / `1378,76` | `0,00` / `0,00` / `0,00` | `301,07` / `316,87` | `677,67` / `1223,38` | `421,8–1517,5` |
| **3. `3_spike_async_mq`** | `ASYNC` (RabbitMQ) | 150 | **150/150 (100%)** | `197,30` / `229,34` / **`249,81`** / `253,33` | `22911,71` / `43506,99` / `47858,40` | `301,29` / `5865,11`* | `23118,70` / `43808,08` | `69,9–529,7` |

> **\*Ghi chú kỹ thuật:** Ở Pha 3 (`3_spike_async_mq`), `processing_time_ms` có trung vị `P50 = 301,29 ms` (khớp chính xác độ trễ giả lập `300 ms`), nhưng `P95` ghi nhận ảnh hưởng của bước nhảy đồng hồ tường WSL2 Hyper-V (`+5,56 s`, tương tự Kịch bản 1) trên một số mẫu trong chu kỳ drain dài ~47,8 giây. Độ trễ phía client (`client_wall_ms`) và `api_response_time_ms` không bị ảnh hưởng (Max chỉ `253,33 ms`).

### Bộ Bằng chứng

- **Số liệu thô 450 giao dịch:** [`test4_spike_load.csv`](./test4_spike_load.csv)
- **Tóm tắt thống kê 3 pha:** [`summary_spike_load.json`](./summary_spike_load.json)
- **Biểu đồ 300 DPI sinh trực tiếp từ CSV:** [`../charts/chart4_spike_load_150.png`](../charts/chart4_spike_load_150.png)

---

## 4. Kiểm toán `CHK-08`, `CHK-13`, `CHK-14`

- **`CHK-08` (Chuẩn UTC & độ trễ không âm):** 450/450 dòng có `sent_at` định dạng UTC ISO-8601 (`.mmmZ`); 100% giá trị trong 4 cột độ trễ đều `>= 0`.
- **`CHK-13` (So sánh Sync có/không Retry công bằng):** Cả hai cấu hình `sync_retry_enabled = FALSE` (Pha 1) và `sync_retry_enabled = TRUE` (Pha 2) đều được đo tách biệt rõ ràng, ghi nhận trực tiếp trên cột `sync_retry_enabled` của `test4_spike_load.csv`.
- **`CHK-14` (Correlation ID):** 150 `request_id` duy nhất cho mỗi pha (tổng 450 `request_id` riêng biệt), khớp 1–1 giữa `academic_db` và `finance_db`.

---

## 5. Nhận xét Kỹ thuật (dùng cho Chương 4 & 5)

1. **P95 API Response Time của Async vượt trội gấp ~2,0× đến ~4,9× so với Sync:**
   - Khi 150 sinh viên gửi đồng thời, nhánh **Async** hoàn tất phản hồi cho 95% người dùng chỉ trong **`249,81 ms`** (Max `253,33 ms`, không có bất kỳ request nào vượt ngưỡng 0,26 s).
   - Nhánh **Sync (Không Retry)** đạt P95 **`488,63 ms`** (chậm hơn **1,96×** so với Async).
   - Nhánh **Sync (Retry ×2)** có P95 vọt lên **`1223,38 ms`** (Max `1378,76 ms`, chậm hơn **4,90×** so với Async) do tranh chấp kết nối trên cùng pool HTTP/DB khi cả 150 kết nối đồng thời cùng giữ socket mở trong thời gian chờ Finance.
2. **Giải thích khách quan hai lưu ý phương pháp luận (`asyncio.sleep` & `ThreadPoolExecutor`):**
   - *Phía `finance-api` (`asyncio.sleep`):* Cả 2 pha Sync vẫn đạt tỷ lệ thành công 100% ở mốc `delay = 300 ms` vì FastAPI sử dụng `asyncio.sleep(0.3)` (I/O non-blocking) kết hợp `asyncpg` connection pool, cho phép 150 coroutine chờ song song dưới ngưỡng `SYNC_TIMEOUT_SECONDS = 3,0 s`. Nếu tải phía Finance là tác vụ nặng CPU/DB lock (hoặc độ trễ xử lý vượt 3 s), Sync sẽ lập tức sụp đổ thành chuỗi `504 Gateway Timeout` (như Kịch bản 2 đã chứng minh), và bật `Retry ×2` lúc đó sẽ nhân 3 lưu lượng (*Retry Storm*).
   - *Phía bộ phát tải (`run_benchmark.py` — 150 OS threads + `urllib`):* Nhằm chạy thuần Python stdlib không phụ thuộc gói ngoài, `fire_batch` dùng `ThreadPoolExecutor(max_workers=150)` với `urllib.request` blocking. Overhead cấp phát 150 OS thread và chuyển ngữ cảnh GIL khiến `client_wall_ms` và phân vị P95 nhạy nhất định với cấu hình CPU máy trạm; dù vậy `api_response_time_ms` được đo trực tiếp bên trong `academic-service` và cả 3 pha đều chạy trên cùng điều kiện máy chủ nên tương quan so sánh hoàn toàn công bằng.
3. **Hiệu ứng Queue-Based Load Leveling trên nhánh Async:**
   - Thay vì đẩy toàn bộ 150 kết nối đồng thời đánh thẳng vào CSDL `finance_db`, RabbitMQ hấp thụ tức thời cả 150 thông điệp trong `~0,25 s` rồi cấp đều đặn từng tin một (`prefetch_count = 1`) sang `finance-consumer`.
   - Hệ quả tất yếu là `queue_wait_time_ms` trải đều từ `17,88 ms` (tin đầu tiên) lên `47.858,40 ms` (tin thứ 150, khớp chính xác $150 \times 301\text{ ms} \approx 45,15\text{ s}$ cộng overhead ACK/DB), bảo vệ tuyệt đối `finance_db` khỏi quá tải kết nối. Khi cần rút ngắn thời gian drain 45 giây này trong sản xuất, chỉ cần scale ngang số lượng worker `finance-consumer` (ví dụ 5 consumer sẽ hạ thời gian drain xuống còn ~9 giây).
