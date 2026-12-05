# CHƯƠNG 4 — BÁO CÁO HỌC THUẬT CHỦ ĐỀ 06

> **Mã công việc:** `G5-03`  
> **Người phụ trách:** Đức | **Hỗ trợ / Review:** Phúc  
> **Nguồn dữ liệu thực nghiệm:** Toàn bộ 8 kịch bản đo đạc thực tế trên hệ thống 6 container tại [`docs/evidence/`](../evidence/) (`G4-04` → `G4-12`)  
> **Đề tài:** *So sánh tích hợp đồng bộ và bất đồng bộ thông qua Middleware — Bài toán truyền yêu cầu tạo khoản học phí từ Academic sang Finance*

---

# CHƯƠNG 4. KẾT QUẢ THỰC NGHIỆM VÀ ĐÁNH GIÁ ĐỊNH LƯỢNG

Chương này trình bày toàn bộ kết quả đo đạc thực nghiệm được thực hiện trên hệ thống nguyên mẫu hoàn chỉnh gồm 6 container Docker độc lập. Mọi số liệu, bảng biểu và biểu đồ đều được trích xuất trực tiếp từ các tệp bằng chứng CSV/JSONL của **8 kịch bản thực nghiệm** (tổng cộng **549 giao dịch** đo đạc có mã tương quan `request_id` duy nhất), nhằm trả lời định lượng cho sự đánh đổi giữa **Tích hợp đồng bộ (REST API)** và **Tích hợp bất đồng bộ qua Middleware (RabbitMQ)**.

---

## 4.1. Môi trường thực nghiệm, Quy chuẩn đo lường và Kiểm chứng hạ tầng

### 4.1.1. Cấu hình môi trường và kiểm chứng sẵn sàng hạ tầng

Toàn bộ thí nghiệm được thực thi cục bộ trên Docker Desktop (`v29.1.3`, WSL2 backend) với mạng nội bộ tách biệt `btl_net`, cấu trúc 6 container và kiểm tra tự động trước khi đo đạc:

| Thành phần Container | Công nghệ / Phiên bản | Vai trò trong thực nghiệm | Cổng giao tiếp |
| :--- | :--- | :--- | :---: |
| `academic-db` | PostgreSQL `16-alpine` | CSDL riêng của phân hệ Đào tạo (`tuition_requests`), `TZ=UTC` | nội bộ `5432` |
| `finance-db` | PostgreSQL `16-alpine` | CSDL riêng của phân hệ Tài chính (`tuition_invoices`, `processed_requests`, `finance_processing_logs`, `finance_runtime_config`), `TZ=UTC` | nội bộ `5432` |
| `rabbitmq` | RabbitMQ `3.13.7-management` | Message Broker bền vững (`RABBITMQ_NODENAME=rabbit@rabbitmq`, volume `rabbitmq_data`, 3 queue `durable=true`) | `5672`, UI `15672` |
| `academic-service` | Python 3.12 / FastAPI / `httpx` / `aio-pika` | Cổng nhận yêu cầu `SYNC`/`ASYNC`, Monitor API (`/monitor/*`) và Demo Dashboard tĩnh | `8001` |
| `finance-api` | Python 3.12 / FastAPI / `asyncpg` | REST server xử lý đồng bộ (`POST /api/tuition`) và API cấu hình runtime (`PATCH /api/config`) | `8002` |
| `finance-consumer` | Python 3.12 / `aio-pika` / `asyncpg` | Worker độc lập đọc `tuition.queue` (`prefetch_count=1`, Manual ACK, `restart: always`) | nội bộ |

Trước khi khởi chạy bộ benchmark, hệ thống đã vượt qua hai vòng kiểm định tự động bắt buộc:
- **Smoke Test hạ tầng (`G2-07` — `scripts/check_env.sh --up --timeout 120`):** Đạt **18/18 bài kiểm tra PASS** — xác nhận đủ 6/6 container ở trạng thái `running (healthy)`, tên node cố định `rabbit@rabbitmq` (`CHK-02`), 3 queue bền vững (`tuition.queue`, `tuition.retry`, `tuition.dlq`), `consumers = 1`, cấu trúc schema không đặt `UNIQUE(request_id)` trên `tuition_invoices` (`CHK-01`), và kết nối mạng nội bộ `btl_net` thông suốt.
- **Kiểm thử tích hợp & Checklist kỹ thuật (`G3-15` — [`tests/integration/`](../../tests/integration/README.md)):** Đạt **42/42 bài kiểm tra PASS** khi chạy với cờ bắt buộc `LIVE_E2E=1` (gồm **39/39 bài kiểm thử offline** cho hợp đồng API, Idempotency/Retry, thứ tự purge → chờ `messages_unacknowledged == 0` → `TRUNCATE`, xác thực `MONITOR_RESET_TOKEN` + chốt Host/Origin cục bộ, cột `warnings` cùng chống CSV formula injection, ánh xạ `retry_attempt` Async và 5 checklist `CHK-04, 06, 12, 13, 15`; cộng **3/3 bài E2E `@pytest.mark.live`** chạy trực tiếp trên 6 container sống cho Happy Path Sync/Async + Export CSV, Idempotency ON vs OFF và Poison Message → DLQ — không skip âm thầm).

### 4.1.2. Chuẩn mốc thời gian UTC và công thức 4 chỉ số độ trễ

Bám sát đặc tả đo lường (`G1-08`), toàn bộ 6 container đồng bộ múi giờ `UTC` và lưu đầy đủ 5 mốc thời gian chuẩn ISO-8601 có độ chính xác mili-giây (`.mmmZ`) gắn với cùng một `request_id` (`UUID v4`) để tính 4 chỉ số định lượng:

1. **API Response Time (`api_response_time_ms`):**
   - Nhánh `SYNC`: $t_{\text{response\_received}} - t_{\text{sent}}$ (thời gian `Academic` chờ `Finance` xử lý xong và trả HTTP).
   - Nhánh `ASYNC`: $t_{\text{broker\_confirmed}} - t_{\text{sent}}$ (thời gian `Academic` publish lên RabbitMQ và nhận *Publisher Confirm*).
2. **Queue Wait Time (`queue_wait_time_ms`):**
   - Nhánh `SYNC`: luôn bằng $0\text{ ms}$ (không đi qua hàng đợi).
   - Nhánh `ASYNC`: $\max(0,\; t_{\text{received}} - t_{\text{broker\_confirmed}})$ — thời gian thông điệp nằm chờ trong hàng đợi trước khi `finance-consumer` tiếp nhận.
3. **Processing Time (`processing_time_ms`):** $\max(0,\; t_{\text{processed}} - t_{\text{received}})$ — thời gian xử lý nghiệp vụ và ghi CSDL tại `Finance` (chịu tác động của `artificial_delay_ms`).
4. **End-to-End Latency (`e2e_latency_ms`):**
   - Nhánh `SYNC`: theo quy ước `G1-08`, đo tại phía gọi `academic-service` là $t_{\text{response\_received}} - t_{\text{sent}}$ (bằng `api_response_time_ms`, luôn $\ge$ `processing_time_ms` do bao gồm overhead mạng HTTP/JSON; để trống nếu giao dịch `TIMEOUT` chưa hoàn tất).
   - Nhánh `ASYNC`: $\max(0,\; t_{\text{processed}} - t_{\text{sent}})$ — tổng thời gian từ lúc sinh viên bấm gửi tại `Academic` đến khi hóa đơn được ghi hoàn tất trong `finance_db`.

> **Lưu ý phương pháp luận về đồng hồ ảo hóa (WSL2 Wall-Clock Step):** Trong quá trình chạy Kịch bản 1 và Kịch bản 4 trên Docker Desktop (WSL2), cơ chế đồng bộ thời gian nền giữa Windows Host và Linux VM (*Hyper-V time-sync*) đôi khi tạo ra bước nhảy đồng hồ tường (*wall-clock step*) $\pm 5{,}56\text{ s}$ trên một số ít mẫu (ví dụ mẫu `#1`, `#12`, `#13` ở Kịch bản 1), trong khi đồng hồ đơn điệu phía client (`client_wall_ms` đo bằng `time.perf_counter()`) hoàn toàn ổn định (`317,2–339,6 ms`). Hiện tượng này minh họa trực tiếp cảnh báo kinh điển của Kleppmann về *Unreliable Clocks* trong hệ phân tán `[2]` (tính khoảng thời gian bằng hiệu hai mốc đồng hồ tường có thể bị lệch khi tiến trình NTP/Hyper-V chỉnh giờ đột ngột). Để loại bỏ độ méo của trung bình cộng (`Avg`) trước các điểm ngoại lai này, nhóm sử dụng **Trung vị (`P50`) và Phân vị thứ 95 (`P95`)** làm thước đo chuẩn trên toàn bộ các biểu đồ phân tích hiệu năng, đồng thời công bố minh bạch cả giá trị `Avg`, `Min`, `Max` trong các tệp bằng chứng gốc.

---

## 4.2. Kết quả và phân tích chi tiết 8 Kịch bản thực nghiệm

### 4.2.1. Kịch bản 1 (`G4-04`): Baseline — Hoạt động bình thường (20 Sync vs 20 Async)

- **Thiết lập:** Cả 6 container ở trạng thái `healthy`, độ trễ xử lý giả lập `artificial_delay_ms = 300 ms`, `idempotency_enabled = TRUE`, `sync_retry_enabled = FALSE`. Script `run_benchmark.py` gửi tuần tự 20 request `SYNC` và 20 request `ASYNC` (tổng 40 giao dịch trong [`test1_normal.csv`](../evidence/scenario1_baseline/test1_normal.csv)).

| Pha thực nghiệm | Kênh | n | Tỷ lệ thành công | HTTP trả về | `api_response_time_ms` (P50 / P95) | `queue_wait_time_ms` (P50 / P95) | `processing_time_ms` (P50 / P95) | `e2e_latency_ms` (P50 / P95) | `client_wall_ms` (min–max) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **1. Baseline Sync** | `SYNC` | 20 | **20/20 (100%)** | `200 OK` | **`310,41`** / `314,37` | `0,00` / `0,00` | `300,81` / `301,72` | **`310,41`** / `314,37` | `317,2–339,6` |
| **2. Baseline Async** | `ASYNC` | 20 | **20/20 (100%)** | `202 Accepted` | **`4,31`** / `5,95` | `2941,99` / `5547,58` | `301,22` / `301,51` | **`2949,38`** / `5565,42` | `8,7–22,3` |

![Biểu đồ 1: So sánh API Response Time và End-to-End Latency](../evidence/charts/chart1_response_vs_e2e.png)

*Hình 4.1: So sánh độ trễ phản hồi API (`api_response_time_ms`) và độ trễ đầu-cuối (`e2e_latency_ms`) tại trung vị P50 trong Kịch bản 1 (Delay Finance 300 ms).*

![Biểu đồ 2: Phân rã Thời gian chờ hàng đợi và Thời gian xử lý Finance](../evidence/charts/chart2_latency_breakdown.png)

*Hình 4.2: Phân rã thời gian xử lý thành Queue Wait Time và Finance Processing Time (P50) giữa nhánh Đồng bộ và Bất đồng bộ.*

![Giao diện Web Monitor Dashboard đối chứng Baseline Sync và Async](../evidence/scenario1_baseline/dashboard_baseline_ui.png)

*Hình 4.3: Ảnh chụp giao diện Web Monitor Dashboard (`http://localhost:8001`) đối chứng trực tiếp luồng Đồng bộ (REST) và Bất đồng bộ (RabbitMQ) với độ trễ Finance 300 ms.*

**Phân tích định lượng:**
1. **Tốc độ phản hồi phía người dùng của Async vượt trội ~72 lần:** Ở mức trung vị P50, `POST /academic/tuition/async` trả `202 Accepted` chỉ sau **`4,31 ms`** (P95 `5,95 ms`), trong khi `POST /academic/tuition/sync` phải giữ kết nối chờ trọn **`310,41 ms`** (gồm `300,81 ms` xử lý tại Finance cộng `~9,6 ms` overhead HTTP/DB). Toàn bộ 20 request Async được phía client gửi hoàn tất chỉ trong **`~0,274 giây`**, nhanh hơn **~24 lần** so với **`~6,5 giây`** ở chế độ Sync tuần tự.
2. **Bản chất của độ trễ E2E Async (`2949,38 ms`) lớn hơn Sync (`310,41 ms`):** Hình 4.2 chứng minh phần lớn độ trễ E2E ở nhánh Async không đến từ tốc độ xử lý (`processing_time_ms` của hai bên tương đương nhau: `300,81 ms` vs `301,22 ms`) mà đến từ `queue_wait_time_ms` (`2941,99 ms` tại P50). Nguyên nhân tuân theo lý thuyết hàng đợi *M/D/1*: do nhánh Async giải phóng client cực nhanh, cả 20 yêu cầu được bơm vào `tuition.queue` gần như tức thời trong `0,274 s`, tạo thành hàng đợi cho **1 consumer duy nhất** đang giới hạn `prefetch_count = 1`. Thông điệp thứ $k$ ($k = 1 \dots 20$) phải chờ tuyến tính xấp xỉ $(k - 1) \times 301\text{ ms}$ (từ `4,86 ms` ở tin `#1` tăng đều đến `5547,58 ms` ở tin `#20`). Ngược lại, ở nhánh Sync, chính việc buộc client đứng chờ `310 ms/request` đã vô tình điều tiết tốc độ gửi xuống thấp hơn công suất Finance nên không hình thành hàng đợi.

---

### 4.2.2. Kịch bản 2 (`G4-05`): Finance tạm ngừng và khôi phục

- **Thiết lập:** Sau pha baseline kiểm chứng 2 Sync + 2 Async, thực nghiệm chạy `docker compose stop finance-api finance-consumer` để mô phỏng phân hệ Tài chính ngừng hoạt động hoàn toàn, bắn 10 request Sync (`sync_retry_enabled = FALSE`) và 10 request Async, sau đó chạy `docker compose start` để đo quá trình khôi phục và drain hàng đợi (tổng 27 giao dịch trong [`test2_downtime.csv`](../evidence/scenario2_finance_downtime/test2_downtime.csv)).

| Pha | Trạng thái Finance | Kênh | n | HTTP trả về | Trạng thái `academic_db` | Kết quả `finance_db` | `api_response_time_ms` (P50 / Max) | `queue_wait_time_ms` (min–max) | `e2e_latency_ms` (min–max) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **1. Baseline** | `up` | `SYNC` | 2 | `200 OK` | `COMPLETED` (2/2) | `PROCESSED` (2/2) | `319,9` / `326,3` | `0,0` | `313,4–326,3` |
| **1. Baseline** | `up` | `ASYNC` | 2 | `202 Accepted` | `QUEUED` (2/2) | `PROCESSED` (2/2) | `7,3` / `9,0` | `6,8–298,9` | `309,3–600,1` |
| **2. Finance TẮT** | `exited` | `SYNC` | 10 | **`504 Gateway Timeout`** | `TIMEOUT` (10/10) | **0/10** *(mất yêu cầu)* | **`3005,4`** / `3012,2` | — | — |
| **2. Finance TẮT** | `exited` | `ASYNC` | 10 | **`202 Accepted`** | `QUEUED` (10/10) | **10/10** *(sau khi bật)* | **`5,5`** / `6,5` | **`3359,2–5950,5`** | `3665,0–6252,1` |
| **3. Finance BẬT LẠI** | `up` | `ASYNC` | 3 | `202 Accepted` | `QUEUED` (3/3) | `PROCESSED` (3/3) | `5,3` / `5,8` | `5,2–592,6` | `307,0–894,3` |

![Biểu đồ 3: Tỷ lệ thành công khi Finance gián đoạn và khôi phục](../evidence/charts/chart3_downtime_success_rate.png)

*Hình 4.4: Tỷ lệ thành công giữa SYNC (0,0%) và ASYNC (100,0% tiếp nhận lúc tắt & 100,0% xử lý sau khôi phục) trong Kịch bản 2.*

![Giao diện Web Dashboard khi Finance tạm ngừng hoạt động](../evidence/scenario2_finance_down/dashboard_finance_down_ui.png)

*Hình 4.5: Ảnh chụp giao diện Web Dashboard ở chế độ Graceful Fallback khi dừng `finance-api` và `finance-consumer` (SYNC báo `TIMEOUT`, ASYNC vẫn tiếp nhận `202 QUEUED`).*

![Giao diện RabbitMQ Management UI khi thông điệp chờ trong tuition.queue](../evidence/scenario2_finance_down/rabbitmq_queue_ready_ui.png)

*Hình 4.6: Ảnh chụp giao diện Web RabbitMQ Management UI (`http://localhost:15672/#/queues`) ghi nhận `tuition.queue` lưu giữ bền vững các thông điệp ở trạng thái `Ready` khi Consumer tạm ngừng.*

![Giao diện Web Dashboard sau khi khởi động lại Finance và tự động xử lý xong hàng đợi](../evidence/scenario2_finance_down/dashboard_recovered_ui.png)

*Hình 4.7: Ảnh chụp giao diện Web Dashboard sau khi khởi động lại `finance-api` và `finance-consumer`: toàn bộ yêu cầu ASYNC tự động chuyển sang `PROCESSED` trong khi các yêu cầu SYNC trước đó không thể tự phục hồi.*

**Phân tích định lượng:**
1. **Đứt gãy tính sẵn sàng trên nhánh Đồng bộ (0/10 thành công):** Khi `finance-api` dừng bằng `docker compose stop`, endpoint mạng vẫn lưu trên `btl_net` khiến gói TCP SYN bị drop thay vì trả RST; `httpx` phía `academic-service` phải chờ kịch ngưỡng `SYNC_TIMEOUT_SECONDS = 3,0 s` rồi trả **`504 Gateway Timeout`** (`error_code = FINANCE_TIMEOUT`, `api_response_time_ms` P50 = `3005,4 ms`). Tổng cộng 10 yêu cầu Sync đã khiến người dùng bị treo **`30,06 giây`** vô ích và **100% yêu cầu bị thất bại hoàn toàn**.
2. **Bảo toàn 100% yêu cầu nhờ RabbitMQ (10/10 tiếp nhận & 10/10 xử lý):** Trong đúng khoảng thời gian Finance tắt, nhánh Async vẫn trả **`202 Accepted`** trong **`5,5 ms`** (`P50`). Ảnh chụp bộ đếm hàng đợi (`rabbitmq_queue_state.csv`) xác nhận `tuition.queue` giữ nguyên **`Ready = 10`, `Unacked = 0`, `Consumers = 0`**, trong khi Demo Dashboard vẫn hiển thị khỏe mạnh nhờ cơ chế timeout `0,4 s` + fallback an toàn của `GET /monitor/overview` (`CHK-04`). Ngay khi `finance-consumer` khởi động lại, toàn bộ 10 thông điệp được tự động xử lý nối đuôi với `queue_wait_time_ms` từ `3,36 s` đến `5,95 s` (phản ánh chính xác khoảng thời gian Finance bị tắt), đạt **15/15 (100%)** hoàn tất mà sinh viên không phải thao tác gửi lại.

---

### 4.2.3. Kịch bản 3 (`G4-06`): Khởi động lại RabbitMQ — Kiểm chứng tính bền vững (Persistence)

- **Thiết lập:** Tạm dừng `finance-api` và `finance-consumer` để thông điệp tích tụ trong hàng đợi → bắn 10 request Async (`delivery_mode = 2`, `durable = true`, Publisher Confirms bật) → thực thi **`docker restart rabbitmq`** (gây gián đoạn Broker thực tế `~20,6 giây`) → kiểm tra lại số lượng tin trong hàng đợi → bật lại `finance-consumer` để xác nhận xử lý đủ 10/10 (tổng 10 giao dịch trong [`test3_rabbitmq_restart.csv`](../evidence/scenario3_rabbitmq_restart/test3_rabbitmq_restart.csv)).

| Pha đo đạc (`rabbitmq_queue_state.csv`) | Thời điểm (UTC) | `tuition.queue` Ready | Unacked | Consumers | Diễn giải kỹ thuật |
| :--- | :---: | :---: | :---: | :---: | :--- |
| **1. Trước khi restart Broker** | `13:41:05.959Z` | **10** | 0 | 0 | 10 thông điệp đã được Broker confirm và ghi bền vững xuống đĩa |
| **2. Sau `docker restart rabbitmq`** | `13:41:26.535Z` | **10** | 0 | 0 | **Bảo toàn 10/10 thông điệp** sau ~20,6 s Broker khởi động lại |
| **3. Sau khi Consumer reconnect & drain** | `13:41:33.682Z` | **0** | 0 | 1 | `aio_pika.connect_robust` tự nối lại, xử lý sạch 10/10 hóa đơn |

**Các chỉ số đo được trên 10 giao dịch:**
- Tỷ lệ tiếp nhận lúc gửi: **10/10 (`202 Accepted`, `QUEUED`)**, `api_response_time_ms` P50 = **`7,3 ms`** (Max `12,4 ms`).
- Thời gian chờ xuyên qua chu kỳ restart Broker (`queue_wait_time_ms`): **`24.298 – 26.898 ms`** (trung bình **`25.602 ms`**).
- Thời gian xử lý (`processing_time_ms`): `301–305 ms`; độ trễ đầu-cuối (`e2e_latency_ms`): **`24.603 – 27.200 ms`** (trung bình `25.904 ms`).
- Tỷ lệ hoàn tất cuối cùng: **10/10 (`PROCESSED`)**, **0 tin bị mất, 0 tin bị trùng**.

**Phân tích định lượng:** Ba lớp phòng vệ bền vững (`CHK-02`: `RABBITMQ_NODENAME=rabbit@rabbitmq` cố định giữ nguyên định danh Mnesia + named volume `rabbitmq_data` + `durable=true` & `delivery_mode=2`) hoạt động đồng bộ `[4]`. Thời gian gián đoạn của Broker chỉ chuyển hóa tuyến tính vào `queue_wait_time_ms` (`~25,6 s`) thay vì biến thành mất mát dữ liệu. Đồng thời, cả `academic-service` lẫn `finance-consumer` đều tự khôi phục kết nối AMQP nhờ `connect_robust` mà không cần khởi động lại tiến trình ứng dụng (`CHK-09`).

---

### 4.2.4. Kịch bản 4 (`G4-07`): Tải đột biến 150 Request đồng thời (3 pha, 450 giao dịch)

- **Thiết lập:** Mô phỏng đỉnh tải mở cổng đăng ký tín chỉ bằng `asyncio.gather` bắn đồng thời **150 request** vào `academic-service` ở độ trễ Finance `300 ms` (`SYNC_TIMEOUT_SECONDS = 3,0 s`) qua 3 pha tách biệt (`CHK-13`): (1) `SYNC` tắt Retry, (2) `SYNC` bật Retry tối đa 2 lần, và (3) `ASYNC` qua RabbitMQ (tổng **450 giao dịch** trong [`test4_spike_load.csv`](../evidence/scenario4_spike_load/test4_spike_load.csv)).

| Pha thực nghiệm | Chế độ | n | Thành công | `api_response_time_ms` (Avg / P50 / P95 / Max) | `queue_wait_time_ms` (P50 / P95 / Max) | `processing_time_ms` (P50) | `e2e_latency_ms` (P50 / P95) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **Pha 1** | `SYNC` (Không retry) | 150 | **150/150 (100%)** | `409,05` / `403,44` / **`488,63`** / `513,11` | `0,00` / `0,00` / `0,00` | `300,88` | `403,44` / `488,63` |
| **Pha 2** | `SYNC` (Retry ×2) | 150 | **150/150 (100%)** | `713,53` / `677,67` / **`1223,38`** / `1378,76` | `0,00` / `0,00` / `0,00` | `301,07` | `677,67` / `1223,38` |
| **Pha 3** | `ASYNC` (RabbitMQ) | 150 | **150/150 (100%)** | `197,30` / `229,34` / **`249,81`** / `253,33` | `22911,71` / `43506,99` / `47858,40` | `301,29` | `23118,70` / `43808,08` |

![Biểu đồ 4: Hiệu năng dưới Tải đột biến 150 Request đồng thời](../evidence/charts/chart4_spike_load_150.png)

*Hình 4.8: Tỷ lệ thành công và P95 API Response Time dưới tải đột biến 150 request đồng thời ở 3 chế độ (Kịch bản 4).*

**Phân tích định lượng:**
1. **Độ trễ phản hồi P95 phía Academic của Async nhanh gấp 1,96× đến 4,90× so với Sync:** Khi 150 kết nối đồng loạt ập tới, nhánh `ASYNC` giữ P95 chỉ **`249,81 ms`** (Max `253,33 ms` — không một sinh viên nào phải chờ quá 0,26 s). Trái lại, nhánh `SYNC (Không retry)` tăng P95 lên **`488,63 ms`**, và khi bật `SYNC (Retry ×2)` P95 vọt lên **`1223,38 ms`** (Max `1378,76 ms`) do cạnh tranh đồng thời trên pool kết nối HTTP/DB.
2. **Đánh giá khách quan hai yếu tố kỹ thuật (`asyncio.sleep` phía Server & `ThreadPoolExecutor` phía Client):**
   - *Phía Server (`finance-api`):* Hai pha Sync vẫn đạt tỷ lệ thành công 100% tại mốc `delay = 300 ms` là vì `finance-api` dùng kiến trúc event-loop phi đồng bộ của FastAPI (`asyncio.sleep(0.3)` không khóa CPU) và độ trễ giả lập `300 ms` nhỏ hơn nhiều lần ngưỡng `timeout = 3000 ms`. Nếu tải nghiệp vụ phía Finance là truy vấn khóa bảng CSDL nặng hoặc thời gian xử lý tiến gần ngưỡng timeout (như Kịch bản 2), toàn bộ 150 luồng Sync sẽ đồng loạt rơi vào `504 TIMEOUT`, và cơ chế `Retry ×2` lúc đó sẽ nhân lưu lượng gấp 3 lần (*Retry Storm*), khiến hệ thống suy sụp nhanh hơn.
   - *Phía bộ tạo tải (`run_benchmark.py`):* Để chạy độc lập bằng thư viện chuẩn Python (zero third-party dependency), script tạo tải 150 request đồng thời bằng `ThreadPoolExecutor(max_workers=150)` kết hợp `urllib.request` blocking. Chi phí khởi tạo 150 luồng hệ điều hành và chuyển ngữ cảnh GIL làm thời gian tường phía client (`client_wall_ms`: `69,9–529,7 ms` ở Async, lên tới `1517,5 ms` ở Sync Retry ×2) và nhịp đẩy kết nối vào socket nhạy cảm nhất định với cấu hình CPU của máy chạy test; tuy nhiên chỉ số `api_response_time_ms` trong Bảng và Hình 4.4 được đóng dấu trực tiếp phía server `academic-service`, nên phản ánh trung thực sự chênh lệch tải nội tại giữa hai cơ chế tích hợp trên cùng một phần cứng.
3. **Hiệu ứng làm phẳng tải (*Queue-Based Load Leveling* `[1]`):** RabbitMQ tiếp nhận toàn bộ 150 yêu cầu trong `~0,25 s` rồi xả đều đặn sang `finance-consumer` theo nhịp `prefetch_count = 1`, giúp tải CPU và kết nối DB của Finance hoàn toàn phẳng suốt `~47,8 s` drain (`queue_wait_time_ms` tăng tuyến tính tới Max `47.858,40 ms` ≈ $150 \times 301\text{ ms}$ + overhead DB/ACK). Đây là minh chứng trực tiếp cho đánh đổi cốt lõi: *bảo vệ hạ tầng hậu trường và giữ phản hồi người dùng dưới 250 ms, đổi lấy sự chấp nhận độ trễ xử lý nền theo mô hình nhất quán cuối cùng (Eventual Consistency)*.

---

### 4.2.5. Kịch bản 5 (`G4-08`) & Kịch bản 6 (`G4-09`): Đối chứng Xử lý lặp khi Consumer Crash trước ACK (Idempotency OFF vs ON)

- **Thiết lập:** Cả hai kịch bản cùng bật cờ `simulate_crash_before_ack = TRUE` (`artificial_delay_ms = 0 ms`) và gửi **1 yêu cầu Async duy nhất** (`student_id = B22DCCN777`, `amount = 9.900.000 VNĐ`). Sau khi `finance-consumer` commit hóa đơn vào `finance_db`, tiến trình cố ý thoát đột ngột (`os._exit(1)`) **trước khi gửi `basic.ack`** về RabbitMQ. Nhờ điều kiện bảo vệ `NOT message.redelivered` (`CHK-07`), khi Docker tự khởi động lại `finance-consumer` (`restart: always`), Broker giao lại đúng thông điệp đó với cờ `redelivered = true` và consumer không bị vòng lặp crash. Điểm khác biệt duy nhất giữa hai kịch bản là trạng thái khóa lũy đẳng `idempotency_enabled` (`FALSE` ở Kịch bản 5 so với `TRUE` ở Kịch bản 6).

| Tiêu chí đối chứng | Kịch bản 5 (`G4-08` — **TẮT Idempotency**) | Kịch bản 6 (`G4-09` — **BẬT Idempotency**) |
| :--- | :---: | :---: |
| `request_id` thử nghiệm | `72a7b1ff-af12-4690-a379-843b37d23e49` | `e1a4a62f-eab5-4ca7-b391-19fa7a9156b4` |
| Số yêu cầu sinh viên gửi | `1` (`202 Accepted`, `11,45 ms`) | `1` (`202 Accepted`, `12,17 ms`) |
| Số lần Consumer nhận tin (At-least-once) | **2 lần** (`redelivered=False` → `True`) | **2 lần** (`redelivered=False` → `True`) |
| Chuỗi `action_result` trong `finance_processing_logs` | `CRASH_BEFORE_ACK` → **`PROCESSED`** | `CRASH_BEFORE_ACK` → **`DUPLICATE_SKIPPED`** |
| Thời gian phục hồi & giao lại (`queue_wait` lần 2) | `1803,73 ms` *(~1,79 s restart)* | `1762,51 ms` *(~1,76 s restart)* |
| **Số hóa đơn tạo trong `tuition_invoices`** | **2 hóa đơn trùng (`#1`, `#2` — 19.800.000 đ)** | **1 hóa đơn duy nhất (`#1` — 9.900.000 đ)** |
| Thời gian xử lý lần đầu (`processing_time_ms`) | `4,50 ms` | `5,28 ms` *(chi phí khóa < 1 ms)* |

![Biểu đồ 5: Tác động của Idempotency khi Consumer Crash trước ACK](../evidence/charts/chart5_idempotency_comparison.png)

*Hình 4.9: Đối chứng số lần Consumer nhận tin (At-least-once) và số hóa đơn được tạo trong `finance_db` khi TẮT vs BẬT Idempotency (Kịch bản 5 & 6).*

![Giao diện Web Dashboard kiểm chứng Idempotency ON chặn trùng lặp sau Crash-Before-ACK](../evidence/scenario6_idempotency_on/dashboard_idempotency_on_ui.png)

*Hình 4.10: Ảnh chụp giao diện Web Dashboard kiểm chứng Kịch bản 6 (Bật Idempotency): sau sự cố Crash-Before-ACK (`Crash: 1`), bản tin giao lại (`REDELIVERED`) bị chặn trùng (`DUPLICATE_SKIPPED`, `Chặn lặp: 1`) và chỉ tồn tại duy nhất 1 hóa đơn trong `finance_db`.*

**Phân tích định lượng:**
1. **Bằng chứng thực nghiệm của "hiệu ứng lặp" (*At-least-once Delivery*):** Do RabbitMQ không thể biết tiến trình consumer đã commit DB thành công hay chưa trước khi mất kết nối TCP, Broker buộc phải giao lại thông điệp chưa được ACK. Khi tắt Idempotency (Kịch bản 5), bảng `tuition_invoices` (không đặt `UNIQUE(request_id)` theo `CHK-01`) ghi nhận **2 bản ghi hóa đơn giống hệt nhau** (`invoice_id = 1` lúc `13:41:43.789Z` và `invoice_id = 2` lúc `13:41:45.586Z`), gây sai lệch tài chính nghiêm trọng (thu học phí 2 lần cho 1 lượt đăng ký).
2. **Đạt *Exactly-Once về mặt nghiệp vụ* với chi phí gần như bằng 0:** Khi bật Idempotency (Kịch bản 6), lệnh `INSERT INTO processed_requests(request_id) ON CONFLICT DO NOTHING` được thực thi **nguyên tử trong cùng một local ACID transaction** với `INSERT INTO tuition_invoices` `[1]`, `[3]`. Ở lần giao lại (`redelivered = true`), xung đột khóa chính được phát hiện ngay lập tức, consumer ghi nhận `DUPLICATE_SKIPPED`, bỏ qua tạo hóa đơn thứ hai và gửi `ACK` làm sạch hàng đợi. Tổng chi phí thời gian của khóa lũy đẳng trong PostgreSQL chỉ dưới **`1 ms`** (`5,28 ms` vs `4,50 ms`), nhưng loại bỏ hoàn toàn cửa sổ *race condition* so với việc dùng khóa rời trên Redis.

---

### 4.2.6. Kịch bản 7 (`G4-10`): Phân luồng lỗi và cách ly Poison Message vào DLQ

- **Thiết lập:** Thiết lập `artificial_delay_ms = 100 ms`, `idempotency_enabled = TRUE`, gửi xen kẽ **7 request Async** gồm 5 yêu cầu hợp lệ và 2 *Poison Message* (`amount = -500.000` và `student_id = ""`) cách nhau `350 ms` (bằng chứng trong [`test7_poison_dlq.csv`](../evidence/scenario7_poison_dlq/test7_poison_dlq.csv) và [`tuition_dlq_messages.json`](../evidence/scenario7_poison_dlq/tuition_dlq_messages.json)).

| STT | Pha kiểm thử | Dữ liệu đầu vào | HTTP | `action_result` | `invoice_id` | `processing_time_ms` | Điểm đến cuối cùng |
| :---: | :--- | :--- | :---: | :--- | :---: | :---: | :--- |
| 1 | `2_valid_before` | `B22DCCN801` (hợp lệ) | `202` | `PROCESSED` | **1** | `102,94` | `tuition_invoices` |
| 2 | `3_poison_negative_amount` | `B22DCCN802`, `amount = -500.000` | `202` | **`VALIDATION_REJECTED`** | — | `0,00` | **`tuition.dlq`** (`x-death: rejected`) |
| 3 | `4_valid_middle` | `B22DCCN803` (hợp lệ) | `202` | `PROCESSED` | **2** | `101,65` | `tuition_invoices` |
| 4 | `5_poison_missing_student_id` | `student_id = ""` (rỗng) | `202` | **`VALIDATION_REJECTED`** | — | `0,00` | **`tuition.dlq`** (`x-death: rejected`) |
| 5 | `6_valid_after` | `B22DCCN804` (hợp lệ) | `202` | `PROCESSED` | **3** | `102,05` | `tuition_invoices` |
| 6 | `6_valid_after` | `B22DCCN805` (hợp lệ) | `202` | `PROCESSED` | **4** | `102,56` | `tuition_invoices` |
| 7 | `6_valid_after` | `B22DCCN806` (hợp lệ) | `202` | `PROCESSED` | **5** | `102,04` | `tuition_invoices` |

**Trạng thái hàng đợi sau kết thúc (`rabbitmq_queue_state.csv`):**
- `tuition.queue`: `Ready = 0`, `Unacked = 0`, `Consumers = 1` (thông suốt hoàn toàn, không bị tắc nghẽn đầu hàng — *Head-of-Line Blocking*).
- `tuition.retry`: **`Ready = 0`** — xác nhận đúng nguyên tắc phân loại lỗi (`CHK-11`): lỗi nghiệp vụ bất biến (*Poison Message*) không bị retry vô ích.
- `tuition.dlq`: **`Ready = 2`** — lưu nguyên vẹn 2 payload lỗi kèm header `x-death.reason = rejected` và routing key `tuition.dead` (`CHK-05`).

**Phân tích định lượng:** Toàn bộ 5 yêu cầu hợp lệ xen kẽ trước, giữa và sau 2 thông điệp lỗi đều được xử lý liên tục (`invoice_id` 1 → 5 không đứt đoạn, `processing_time_ms` ổn định `101,65–102,94 ms`, `e2e_latency_ms ≈ 107 ms`). Cơ chế `message.nack(requeue=False)` kết hợp Dead Letter Exchange (`tuition.dlx`) đã cách ly triệt để dữ liệu độc hại để kỹ sư vận hành có thể kiểm tra ngoại tuyến, thay vì làm sập hoặc treo vòng lặp vô hạn trên luồng sản xuất chính `[1]`, `[4]`.

---

### 4.2.7. Kịch bản 8 (`G4-11`): Khi chính RabbitMQ gián đoạn (Broker Failure) & Đối chứng SPOF

- **Thiết lập:** Nhằm tránh góc nhìn phiến diện chỉ đề cao Middleware, Kịch bản 8 đảo ngược bài toán: giữ `academic-service` và `finance-api` đang sống bình thường (`delay = 300 ms`), nhưng chủ động dừng chính Message Broker bằng **`docker stop rabbitmq`**, gửi 5 request `ASYNC` và 2 request `SYNC` đối chứng, sau đó bật lại `docker start rabbitmq` để kiểm chứng tự phục hồi (tổng 13 giao dịch trong [`test8_broker_failure.csv`](../evidence/scenario8_broker_failure/test8_broker_failure.csv)).

| Pha thực nghiệm | Trạng thái `rabbitmq` | Kênh | n | HTTP trả về | Trạng thái `academic_db` | Kết quả `finance_db` | `api_response_time_ms` (Avg) | `e2e_latency_ms` (Avg) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **Pha 1: Trước sự cố** | `healthy` | `ASYNC` | 3 | `202 Accepted` | `QUEUED` (3/3) | `PROCESSED` (3/3) | `14,00 ms` | `607,00 ms` |
| **Pha 2: Dừng Broker** | `exited` | `ASYNC` | 5 | **`503 Service Unavailable`** | **`PUBLISH_FAILED` (5/5)** | **0/5** | **`1004,96 ms`** | — |
| **Pha 3: Đối chứng lúc Broker tắt** | `exited` | `SYNC` | 2 | **`200 OK`** | **`COMPLETED` (2/2)** | **`PROCESSED` (2/2)** | **`325,75 ms`** | **`325,75 ms`** |
| **Pha 4: Bật lại Broker** | `healthy` | `ASYNC` | 3 | `202 Accepted` | `QUEUED` (3/3) | `PROCESSED` (3/3) | `14,30 ms` | `602,16 ms` |

![Minh chứng Kịch bản 8 Broker Failure](../evidence/scenario8_broker_failure/scenario8_publish_failed_log.svg)

*Hình 4.11: Nhật ký `PUBLISH_FAILED` (`RABBITMQ_UNAVAILABLE`) và đối chứng 4 pha khi dừng/khởi động lại RabbitMQ trong Kịch bản 8.*

**Phân tích định lượng:**
1. **Không báo thành công giả tạo nhờ Publisher Confirms (`CHK-10`):** Khi RabbitMQ dừng ở Pha 2, `academic-service` phát hiện lỗi publish trong `~1,00 s` (`<= 3,5 s`), cập nhật chính xác trạng thái `PUBLISH_FAILED` (`error_code = RABBITMQ_UNAVAILABLE`) vào `academic_db` và trả HTTP `503 Service Unavailable` cho cả 5/5 yêu cầu, giúp phía client nhận biết rõ lỗi để xử lý.
2. **Điểm lỗi đơn (SPOF) và bài toán Dual-Write của kênh Async trực tiếp:** Trong khi 5/5 request Async thất bại ở Pha 2, cả **2/2 request Sync ở Pha 3 vẫn hoàn tất `200 COMPLETED` (`325,75 ms`)** vì gọi trực tiếp sang `finance-api` mà không phụ thuộc Broker. Kết quả này phơi bày trung thực điểm yếu lớn nhất của kiến trúc MOM triển khai đơn node không có tầng đệm cục bộ: bản thân RabbitMQ trở thành một **Single Point of Failure (SPOF)** mới, đồng thời tồn tại rủi ro ghi kép (*Dual-Write*) giữa `academic_db` và Broker. Ngay sau khi `docker start rabbitmq`, `aio_pika.connect_robust` tự khôi phục phiên và xử lý 3/3 yêu cầu Pha 4 thành công (`14,30 ms`). Để khắc phục triệt để hạn chế này ở môi trường sản xuất, kiến trúc cần kết hợp RabbitMQ Cluster (Quorum Queues) với **Transactional Outbox Pattern** `[3]` — nội dung sẽ được phân tích chuyên sâu ở Chương 5.

---

## 4.3. Tổng hợp định lượng 8 Kịch bản và Kết luận thực nghiệm

Bảng dưới đây tổng hợp toàn bộ **549 giao dịch thực nghiệm** trên 8 kịch bản, tạo nền tảng định lượng trực tiếp cho đánh giá đa chiều và khuyến nghị lựa chọn kiến trúc ở Chương 5 (`G5-04`):

| Kịch bản | Mã công việc | Số mẫu | Chỉ số định lượng nổi bật | Thuộc tính chất lượng được kiểm chứng |
| :--- | :---: | :---: | :--- | :--- |
| **KB1: Baseline bình thường** | `G4-04` | 40 | API Resp P50: Async **`4,31 ms`** vs Sync **`310,41 ms`** (~72×); E2E P50: Async `2949,38 ms` (do queue 20 tin / 1 consumer) vs Sync `310,41 ms` | Độ trễ phản hồi vs Độ trễ đầu-cuối (Queueing Theory) |
| **KB2: Finance gián đoạn** | `G4-05` | 27 | Sync: **`0/10` (`504`, `3005,4 ms`)**; Async: **`10/10` (`202`, `5,5 ms`)**, `Ready = 10`, **`10/10` xử lý sau bật lại** | **Tính sẵn sàng (Availability)** & tách rời thời gian |
| **KB3: Restart RabbitMQ** | `G4-06` | 10 | Broker chết `~20,6 s`; `Ready: 10 → 10 → 0`; `queue_wait = 24,3–26,9 s`; **0 tin mất** | **Lưu thông điệp bền vững (Persistence)** & tự reconnect |
| **KB4: Tải đột biến 150 req** | `G4-07` | 450 | P95 API Resp: Async **`249,81 ms`** vs Sync no-retry **`488,63 ms`** (1,96×) vs Sync retry×2 **`1223,38 ms`** (4,90×); `queue_wait` max `47,86 s` | **Làm phẳng tải (Load Leveling)** & chống Retry Storm |
| **KB5: Crash trước ACK (Idem OFF)** | `G4-08` | 1 | 1 yêu cầu → 2 lần nhận (`redelivered=True`) → **2 hóa đơn trùng** (`#1`, `#2`) | Rủi ro **At-least-once delivery** & **Tính nhất quán** |
| **KB6: Crash trước ACK (Idem ON)** | `G4-09` | 1 | 1 yêu cầu → 2 lần nhận → `DUPLICATE_SKIPPED` → **1 hóa đơn duy nhất** (chi phí `< 1 ms`) | **Xác nhận xử lý (ACK)** + **Idempotency** = Exactly-once nghiệp vụ |
| **KB7: Poison Message → DLQ** | `G4-10` | 7 | 2 tin lỗi → **`tuition.dlq = 2`**, `tuition.retry = 0`; 5 tin hợp lệ → `invoice_id 1→5` (`~102 ms`) | **Cơ chế xử lý lỗi (Error Handling)** & cách ly Poison |
| **KB8: RabbitMQ sập (SPOF)** | `G4-11` | 13 | Async: **`5/5` `503 PUBLISH_FAILED`** (`1004,96 ms`); Sync: **`2/2` `200 COMPLETED`** (`325,75 ms`); tự reconnect ở Pha 4 | Giới hạn **SPOF** của Broker & nhu cầu **Transactional Outbox** |

**Ba kết luận thực nghiệm cốt lõi rút ra từ Chương 4:**
1. **Không có phương án nào thắng tuyệt đối trên mọi tiêu chí:** Tích hợp bất đồng bộ (RabbitMQ) áp đảo về tốc độ phản hồi API (`~72×` ở tải thường, `~2,0–4,9×` ở P95 tải đột biến 150 req), tính sẵn sàng khi dịch vụ đích chết (`100%` vs `0%`), khả năng bảo toàn dữ liệu xuyên qua khởi động lại Broker (`10/10`) và khả năng cách ly lỗi độc hại (`DLQ`). Tuy nhiên, đổi lại là độ trễ E2E phụ thuộc tốc độ tiêu thụ của consumer, chi phí vận hành hạ tầng Broker, rủi ro lặp giao dịch nếu thiếu Idempotency và điểm lỗi đơn nếu Broker sập mà chưa có Transactional Outbox.
2. **Idempotency và DLQ là điều kiện *bắt buộc*, không phải tùy chọn, khi dùng MOM:** Kịch bản 5–7 chứng minh rằng chỉ triển khai hàng đợi bền vững là chưa đủ cho nghiệp vụ tài chính; phải kết hợp đồng bộ *Manual ACK* + *bảng khóa `processed_requests` trong cùng transaction DB* + *DLX/DLQ* mới bảo toàn được tính toàn vẹn kế toán.
3. **Tính minh bạch của số liệu đo đạc:** Toàn bộ 549 giao dịch trong 8 kịch bản đều vượt qua kiểm toán `CHK-08` (UTC `.mmmZ`, độ trễ không âm) và `CHK-14` (truy vết `request_id` 1–1), đồng thời ghi nhận trung thực cả ưu điểm lẫn giới hạn kỹ thuật (sai số wall-clock WSL2, hành vi `asyncio.sleep` ở Kịch bản 4 và SPOF của Broker ở Kịch bản 8) làm cơ sở khoa học vững chắc cho phần thảo luận kiến trúc ở Chương 5.

---

## Tài liệu tham khảo (Chương 4 — Chuẩn IEEE)

- `[1]` G. Hohpe and B. Woolf, *Enterprise Integration Patterns: Designing, Building, and Deploying Messaging Solutions*. Boston, MA, USA: Addison-Wesley Professional, 2003.
- `[2]` M. Kleppmann, *Designing Data-Intensive Applications: The Big Ideas Behind Reliable, Scalable, and Maintainable Systems* (Ch. 8: *The Trouble with Distributed Systems — Unreliable Clocks*). Sebastopol, CA, USA: O'Reilly Media, 2017.
- `[3]` C. Richardson, *Microservices Patterns: With examples in Java* (Ch. 3: *Transactional Outbox & Idempotent Consumer*). Shelter Island, NY, USA: Manning Publications, 2018.
- `[4]` RabbitMQ Official Documentation, *Reliability Guide: Publisher Confirms, Consumer Acknowledgements, Dead Letter Exchanges & Persistence*. [Online]. Available: https://www.rabbitmq.com/docs/reliability
