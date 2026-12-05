# Kịch bản 1 (`G4-04`): Baseline — Hoạt động Bình thường (20 Sync vs 20 Async)

> **Mã công việc:** `G4-04` | **Phụ trách:** Đức | **Review:** Linh | **Checklist kiểm chứng:** `CHK-08`, `CHK-14`

---

## 1. Mục tiêu Thực nghiệm

Kịch bản 1 thiết lập **đường cơ sở (*Baseline*)** đo lường hiệu năng ở trạng thái hệ thống khỏe mạnh (6/6 container `healthy`, độ trễ xử lý giả lập phía Finance `artificial_delay_ms = 300 ms`, `idempotency_enabled = TRUE`, `sync_retry_enabled = FALSE`). Ba mục tiêu định lượng cần làm rõ:

1. **Đối chiếu thời gian phản hồi phía Academic (`api_response_time_ms`)** giữa kênh Đồng bộ (REST `POST /academic/tuition/sync`, chờ Finance xử lý xong) và kênh Bất đồng bộ (RabbitMQ `POST /academic/tuition/async`, trả `202 Accepted` ngay sau Publisher Confirm).
2. **Phân rã độ trễ đầu-cuối (`e2e_latency_ms`)** thành hai thành phần: thời gian chờ trong hàng đợi (`queue_wait_time_ms`) và thời gian xử lý thực tế tại Finance (`processing_time_ms`).
3. **Làm rõ bản chất đánh đổi (*Trade-off*) giữa Latency phía Client và Queueing Delay phía Consumer** khi một consumer chạy `prefetch_count = 1` tiếp nhận loạt 20 yêu cầu liên tiếp.

---

## 2. Quy trình Tái lập

```bash
# Đảm bảo 6/6 container đang healthy (G2-07)
bash scripts/check_env.sh --up --timeout 120

# Chạy kịch bản Baseline (20 Sync + 20 Async, delay Finance = 300 ms)
python scripts/benchmark/run_benchmark.py --scenario 1 --baseline-count 20 --delay-ms 300

# Sinh biểu đồ 1 & 2 (300 DPI)
python scripts/benchmark/plot_charts.py
```

Script tự động thực hiện: `POST /monitor/reset` (làm sạch 2 CSDL & purge 3 queue) → `PATCH /monitor/finance-config` (`artificial_delay_ms=300`, `idempotency_enabled=true`, `simulate_crash_before_ack=false`) → gửi tuần tự 20 request `SYNC` → gửi tuần tự 20 request `ASYNC` → chờ `tuition.queue` drain hoàn toàn → đối chiếu với `GET /monitor/export.csv` theo `request_id` → xuất CSV & JSON tóm tắt.

---

## 3. Kết quả Đo đạc Thực tế (`delay = 300 ms`)

| Pha | Kênh | n | Thành công | HTTP trả về | `api_response_time_ms` (P50 / P95 / Avg) | `queue_wait_time_ms` (P50 / P95) | `processing_time_ms` (P50 / P95) | `e2e_latency_ms` (P50 / P95) | `client_wall_ms` (min–max) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **1. Baseline Sync** | `SYNC` | 20 | **20/20 (100%)** | `200 OK` | **`310,41`** / `314,37` / `558,01`* | `0,00` / `0,00` | `300,81` / `301,72` | **`310,41`** / `314,37` | `317,2–339,6` |
| **2. Baseline Async** | `ASYNC` | 20 | **20/20 (100%)** | `202 Accepted` | **`4,31`** / `5,95` / `4,99` | `2941,99` / `5547,58` | `301,22` / `301,51` | **`2949,38`** / `5565,42` | `8,7–22,3` |

> **\*Ghi chú minh bạch về sai số đồng hồ ảo hóa WSL2 (`Avg` vs `P50`):** Trong Pha 1 (`SYNC`), thời gian đo bằng đồng hồ đơn điệu phía client (`client_wall_ms`, dùng `time.perf_counter()`) ổn định tuyệt đối ở mức `317,2–339,6 ms` cho cả 20/20 mẫu. Tuy nhiên, tại mẫu `#1`, `#12`, `#13` (và mẫu `#28` của Pha 2), tiến trình đồng bộ giờ Hyper-V của WSL2 tạo một bước nhảy đồng hồ tường (*wall-clock step*) `±5,56 s` trong container khiến `Avg` bị kéo lên `558,01 ms` (1 mẫu nhảy lên `5875,41 ms`, 2 mẫu bị chặn dưới `0,0 ms` theo `calc_duration_ms`). Vì vậy, toàn bộ biểu đồ và phân tích sử dụng **Trung vị (`P50`) và Phân vị thứ 95 (`P95`)** làm thước đo chuẩn chống nhiễu ngoại lai — đồng thời là minh chứng thực tế cho cảnh báo về *Unreliable Wall-Clock* trong hệ phân tán.

### Bộ Bằng chứng

- **Số liệu thô 40 giao dịch:** [`test1_normal.csv`](./test1_normal.csv)
- **Tóm tắt thống kê (Avg / Min / Max / P50 / P95):** [`summary_baseline.json`](./summary_baseline.json)
- **Biểu đồ 300 DPI sinh trực tiếp từ CSV:**
  - [`../charts/chart1_response_vs_e2e.png`](../charts/chart1_response_vs_e2e.png) — So sánh API Response Time vs End-to-End Latency (P50)
  - [`../charts/chart2_latency_breakdown.png`](../charts/chart2_latency_breakdown.png) — Phân rã Queue Wait Time vs Processing Time (P50)

---

## 4. Kiểm toán `CHK-08` & `CHK-14`

- **`CHK-08` (Chuẩn UTC & độ trễ không âm):** 40/40 dòng có `sent_at` chuẩn ISO-8601 UTC (`.mmmZ`); 100% giá trị trong 4 cột độ trễ (`api_response_time_ms`, `queue_wait_time_ms`, `processing_time_ms`, `e2e_latency_ms`) đều `>= 0`.
- **`CHK-14` (Correlation ID):** 40/40 `request_id` trong `test1_normal.csv` là duy nhất và khớp 1–1 với `academic_db.tuition_requests` và `finance_db.finance_processing_logs` (trạng thái `PROCESSED`).
- **Quy ước `G1-08`:** Nhánh `SYNC` có `queue_wait_time_ms = 0,0 ms` và `e2e_latency_ms == api_response_time_ms` (`310,41 ms` tại P50, luôn lớn hơn `processing_time_ms = 300,81 ms` đúng phần overhead mạng HTTP/JSON `~9,6 ms`).

---

## 5. Nhận xét Kỹ thuật (dùng cho Chương 4)

1. **Phản hồi phía Academic nhanh hơn ~72 lần ở chế độ Async:** Tại P50, `POST /academic/tuition/async` chỉ mất **`4,31 ms`** (P95 `5,95 ms`) so với **`310,41 ms`** của `POST /academic/tuition/sync`. Toàn bộ 20 request Async được phía client gửi xong chỉ trong **`~0,274 s`** (từ `02:26:02.330Z` đến `02:26:02.604Z`), so với **`~6,5 s`** của 20 request Sync tuần tự (nhanh hơn **~24 lần** về tổng thời gian chờ của người dùng).
2. **Giải thích hiện tượng E2E Async (`2949,38 ms`) > E2E Sync (`310,41 ms`):** Đây không phải nhược điểm của RabbitMQ mà là hệ quả trực tiếp của **tốc độ nạp vào lớn hơn tốc độ tiêu thụ** (*Queueing Theory — M/D/1*):
   - Ở nhánh Sync, mỗi request buộc client đợi xong `~310 ms` rồi mới gửi request tiếp theo nên phía Finance không bao giờ có hàng đợi (`queue_wait = 0 ms`).
   - Ở nhánh Async, cả 20 request được bắn xong trong `0,274 s` tạo thành một cụm 20 thông điệp nằm trong `tuition.queue`. Với 1 consumer duy nhất cấu hình `prefetch_count = 1` và `processing_time ≈ 301 ms/tin`, thông điệp thứ $k$ ($k = 1 \dots 20$) phải chờ tuyến tính xấp xỉ $(k - 1) \times 300\text{ ms}$ (từ `4,86 ms` ở tin `#21` tăng đều lên `5547,58 ms` ở tin `#40`, trung vị đúng ở tin thứ 10 là `2941,99 ms`).
3. **Ý nghĩa kiến trúc:** Trong ngữ cảnh sinh viên đăng ký học phần, người dùng không cần đứng chờ Finance ghi xong hóa đơn kế toán mà chỉ cần xác nhận đăng ký đã được tiếp nhận (`202 Accepted` trong `~4 ms`). Phần xử lý `~301 ms/hóa đơn` hoàn toàn có thể diễn ra bất đồng bộ ở hậu trường, và nếu cần giảm `queue_wait_time_ms`, hệ thống dễ dàng mở rộng ngang (*horizontal scaling*) bằng cách chạy thêm bản sao `finance-consumer` mà không phải sửa đổi `academic-service`.
