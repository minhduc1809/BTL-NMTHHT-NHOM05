# PHỤ LỤC KỸ THUẬT VÀ MA TRẬN ĐỐI CHIẾU YÊU CẦU ĐỀ BÀI (`G5-06`)

> **Mã công việc:** `G5-06`  
> **Người phụ trách:** Linh | **Hỗ trợ / Review:** Đức | **Checklist liên quan:** `CHK-15`  
> **Đề tài:** *So sánh tích hợp đồng bộ và bất đồng bộ thông qua Middleware — Bài toán truyền yêu cầu tạo khoản học phí từ Academic sang Finance*

---

# PHỤ LỤC A. MA TRẬN ĐỐI CHIẾU YÊU CẦU ĐỀ BÀI CHỦ ĐỀ 06 VÀ 15 CHECKLIST KỸ THUẬT

## A.1. Đối chiếu 1–1 với Yêu cầu Chính thức của Chủ đề 06

| Mã | Yêu cầu nguyên văn từ Đề bài Chủ đề 06 | Giải pháp thiết kế & Mã nguồn thực hiện | Kịch bản & Bằng chứng định lượng | Mục trong Báo cáo |
| :-: | :--- | :--- | :--- | :---: |
| **R01** | Trình bày kiến thức: **Middleware; tích hợp đồng bộ/bất đồng bộ; Request–Response, Message-Oriented Middleware (MOM)** | Hệ thống hóa 4 thách thức phân tán, 4 nhóm Middleware, AMQP 0-9-1 và các mẫu EIP (`G1-02`) | Đối chứng xuyên suốt 8 kịch bản (`549` giao dịch) | Chương 1, Mục 2.1–2.3 |
| **R02** | Trình bày **5 thuộc tính chất lượng:** *Tính sẵn sàng, Xác nhận xử lý, Lưu thông điệp bền vững, Tính nhất quán, Cơ chế xử lý lỗi* | Phân tích sâu từng thuộc tính (`G1-03`) và hiện thực hóa thành 5 cơ chế bật/tắt động trên 6 container | Bảng đánh đổi 8 tiêu chí định lượng từ KB1 → KB8 | Mục 2.4–2.5, Chương 5 |
| **R03** | Cách 1: **Gọi REST API trực tiếp và nhận phản hồi** (Đồng bộ) | [`sync_client.py`](../../academic-service/app/sync_client.py) (`POST /academic/tuition/sync`, `timeout=3.0s`, `sync_retry<=2`) → [`tuition.py`](../../finance-service/app/routers/tuition.py) (`POST /api/tuition`) | KB1 (`310,41 ms`), KB2 (`504`), KB4 (`488,63 ms` / `1223,38 ms`), KB8 (`325,75 ms`) | Mục 3.2, 3.5.1–3.5.2, Chương 4 |
| **R04** | Cách 2: **Gửi thông điệp qua RabbitMQ để Finance Consumer xử lý** (Bất đồng bộ) | [`rabbitmq_publisher.py`](../../academic-service/app/rabbitmq_publisher.py) (`POST /academic/tuition/async`, `connect_robust`) → `tuition.exchange` → `tuition.queue` → [`consumer.py`](../../finance-service/app/consumer.py) | KB1 (`4,31 ms`), KB2–KB8 | Mục 3.3, 3.5.3–3.5.5, Chương 4 |
| **R05** | Thử nghiệm trạng thái **Finance hoạt động bình thường** | Độ trễ nghiệp vụ chuẩn `artificial_delay_ms = 300 ms`; đo tự động qua [`run_benchmark.py`](../../scripts/benchmark/run_benchmark.py) | [`test1_normal.csv`](../evidence/scenario1_baseline/test1_normal.csv) (40 mẫu) & [`test4_spike_load.csv`](../evidence/scenario4_spike_load/test4_spike_load.csv) (450 mẫu) | Mục 4.2.1, 4.2.4 |
| **R06** | Thử nghiệm trạng thái **Finance tạm ngừng rồi khởi động lại** | Dừng cả `finance-api` và `finance-consumer`, bắn 10 Sync + 10 Async rồi khởi động lại qua [`run_scenario.py`](../../scripts/evidence/run_scenario.py) | [`test2_downtime.csv`](../evidence/scenario2_finance_downtime/test2_downtime.csv) (Sync `0/10`, Async `10/10` bảo toàn & drain sạch) | Mục 4.2.2 |
| **R07** | Cấu hình **queue/message persistence** và **acknowledgement** phù hợp phạm vi demo | `hostname: rabbitmq`, `RABBITMQ_NODENAME=rabbit@rabbitmq`, volume `rabbitmq_data`, `durable=true`, `delivery_mode=2`, `publisher_confirms=True`, `auto_ack=False`, `prefetch_count=1` | [`test3_rabbitmq_restart.csv`](../evidence/scenario3_rabbitmq_restart/test3_rabbitmq_restart.csv) (`Ready: 10 → 10 → 0` qua `docker restart rabbitmq`) | Mục 3.3, 4.2.3, 5.4 |
| **R08** | **Lưu thời điểm gửi, tiếp nhận và xử lý, trạng thái phản hồi hoặc thông điệp** | 5 mốc `TIMESTAMPTZ` UTC (`sent_at`, `response_received_at`, `broker_confirmed_at`, `received_at`, `processed_at`) trong `tuition_requests` & `finance_processing_logs`; xuất qua `GET /monitor/export.csv` | 100% trong 549 dòng CSV có đuôi `.mmmZ`, 4 chỉ số độ trễ `>= 0` | Mục 3.4, 3.6, 4.1.2 |
| **R09** | **Minh họa yêu cầu tồn tại khi Finance gián đoạn** ở phương án bất đồng bộ | `/monitor/overview` fallback `0.4s` giữ Dashboard sống khỏe hiển thị `finance_online: false` cùng bộ đếm `tuition.queue Ready = 10` | [`rabbitmq_queue_state.csv`](../evidence/scenario2_finance_downtime/rabbitmq_queue_state.csv) (KB2 & KB3) | Mục 3.6, 4.2.2–4.2.3 |
| **R10** | **Thảo luận và thực nghiệm trường hợp thông điệp được xử lý lặp** | Tách bảng khóa `processed_requests(request_id PK)` + mô phỏng `os._exit(1)` trước `ACK` ở lần giao đầu (`not message.redelivered`) | KB5 (`2` hóa đơn trùng khi tắt Idempotency) vs KB6 (`1` hóa đơn + `DUPLICATE_SKIPPED` khi bật) | Mục 3.4.2, 4.2.5, 5.1–5.2 |
| **R11** | *(Mở rộng nâng cao)* **Cách ly Poison Message (DLQ), Retry có biên & Phân tích SPOF / Transactional Outbox** | `tuition.retry` (`TTL=3000ms`, đếm `x-death <= 3`), `tuition.dlx` → `tuition.dlq`, `mandatory=True`, thực nghiệm dừng Broker | KB7 (`tuition.dlq Ready=2`, 5 tin đúng thông suốt) & KB8 (`5/5` Async `503 PUBLISH_FAILED`, Sync `200`) | Mục 3.3, 4.2.6–4.2.7, 5.3, 6.3 |

---

## A.2. Bảng Kiểm chứng 15 Hạng mục Kỹ thuật & Chống Bẫy Demo (`CHK-01` → `CHK-15`)

| Mã CHK | Hạng mục kỹ thuật | Vị trí cấu hình / Mã nguồn minh chứng | Trạng thái |
| :---: | :--- | :--- | :---: |
| `CHK-01` | Bỏ `UNIQUE` trên `tuition_invoices`, tách bảng `processed_requests` | [`init_finance.sql`](../../infra/postgres/init_finance.sql), [`processing.py`](../../finance-service/app/processing.py) | ✅ Đã kiểm chứng |
| `CHK-02` | Cố định `hostname: rabbitmq` & `RABBITMQ_NODENAME=rabbit@rabbitmq` + named volume | [`docker-compose.yml`](../../docker-compose.yml) (dòng 64–76) | ✅ Đã kiểm chứng |
| `CHK-03` | Tách rời 2 container `finance-api` và `finance-consumer` (`restart: always`) | [`docker-compose.yml`](../../docker-compose.yml) (dòng 133–215), [`07-linh-checklist-verification.md`](../architecture/07-linh-checklist-verification.md) | ✅ Đã kiểm chứng |
| `CHK-04` | `/monitor/overview` đặt timeout `0.4s` & `return_exceptions=True` chống treo UI | [`monitor.py`](../../academic-service/app/routers/monitor.py), [`06-duc-checklist-verification.md`](../architecture/06-duc-checklist-verification.md) | ✅ Đã kiểm chứng |
| `CHK-05` | Thực nghiệm Poison Message sang `tuition.dlq` không gây tắc hàng đợi chính | [`consumer.py`](../../finance-service/app/consumer.py), [`scenario7_poison_dlq/`](../evidence/scenario7_poison_dlq/README.md) | ✅ Đã kiểm chứng |
| `CHK-06` | FastAPI tự xuất OpenAPI 3.1 + Dashboard tĩnh cùng origin không lỗi CORS | [`export_openapi.py`](../../scripts/export_openapi.py), [`main.py`](../../academic-service/app/main.py) | ✅ Đã kiểm chứng |
| `CHK-07` | Chống crash-loop: chỉ `os._exit(1)` khi `simulate_crash_before_ack` và `not redelivered` | [`consumer.py`](../../finance-service/app/consumer.py) (dòng 333–365) | ✅ Đã kiểm chứng |
| `CHK-08` | Chuẩn hóa `TIMESTAMPTZ` UTC `.mmmZ` và 4 chỉ số độ trễ không âm (`>= 0`) | [`logger.py`](../../shared/logger.py), 549 dòng CSV trong `docs/evidence/` | ✅ Đã kiểm chứng |
| `CHK-09` | Healthcheck 6/6 container + `aio_pika.connect_robust` tự động kết nối lại | [`docker-compose.yml`](../../docker-compose.yml), [`rabbitmq_publisher.py`](../../academic-service/app/rabbitmq_publisher.py), [`consumer.py`](../../finance-service/app/consumer.py) | ✅ Đã kiểm chứng |
| `CHK-10` | Bật `mandatory=True` + Publisher Confirms, trả `503 PUBLISH_FAILED` khi Broker tắt | [`rabbitmq_publisher.py`](../../academic-service/app/rabbitmq_publisher.py), [`scenario8_broker_failure/`](../evidence/scenario8_broker_failure/README.md) | ✅ Đã kiểm chứng |
| `CHK-11` | Tách biệt Poison (`nack requeue=False` → DLQ) và lỗi tạm (`tuition.retry`, `x-death <= 3`) | [`definitions.json`](../../infra/rabbitmq/definitions.json), [`consumer.py`](../../finance-service/app/consumer.py) | ✅ Đã kiểm chứng |
| `CHK-12` | API Reset 1-Click (`POST /monitor/reset`) xóa 3 queue + 2 DB (`RESTART IDENTITY`) & Export CSV | [`monitor.py`](../../academic-service/app/routers/monitor.py), [`admin.py`](../../finance-service/app/routers/admin.py), [`repository.py`](../../academic-service/app/repository.py) | ✅ Đã kiểm chứng |
| `CHK-13` | Tùy chọn `sync_retry` công bằng (tối đa 2 lần cho lỗi mạng/5xx, không retry 4xx) | [`sync_client.py`](../../academic-service/app/sync_client.py), [`test4_spike_load.csv`](../evidence/scenario4_spike_load/test4_spike_load.csv) | ✅ Đã kiểm chứng |
| `CHK-14` | JSON Structured Logging gắn `request_id` xuyên suốt các container | [`logger.py`](../../shared/logger.py), 2.129 dòng `.jsonl` trong `docs/evidence/` | ✅ Đã kiểm chứng |
| `CHK-15` | Bộ kiểm thử tự động `pytest` & Ma trận đối chiếu yêu cầu đề bài | [`tests/integration/`](../../tests/integration/README.md), Phụ lục A & B | ✅ Đã kiểm chứng |

---

# PHỤ LỤC B. HƯỚNG DẪN TÁI LẬP TOÀN BỘ 8 KỊCH BẢN THỰC NGHIỆM (REPRODUCIBILITY GUIDE)

## B.1. Khởi chạy Hạ tầng 1 Lệnh & Kiểm định Tự động

Yêu cầu duy nhất trên máy chấm bài: **Docker Desktop** (kèm Docker Compose v2) và **Python 3.11+**.

```bash
# 1. Khởi dựng và bật toàn bộ 6 container ở chế độ nền
docker compose up -d --build

# 2. Chạy Smoke Test xác nhận 6/6 container (healthy), DB schema & RabbitMQ topology
bash scripts/check_env.sh --timeout 90

# 3. Chạy bộ kiểm thử tự động pytest (gồm cả contract tests và live E2E tests)
LIVE_E2E=1 pytest tests/ -v
```

- **Demo Dashboard trực quan:** `http://localhost:8001`
- **Academic Swagger UI:** `http://localhost:8001/docs` | **Finance Swagger UI:** `http://localhost:8002/docs`
- **RabbitMQ Management UI:** `http://localhost:15672` *(Tài khoản: `tuition_app` / Mật khẩu mặc định trong `.env.example`: `topic06-demo-only-2026-change-me`)*

---

## B.2. Lệnh Tái lập Từng Kịch bản Thực nghiệm (Kịch bản 1 → Kịch bản 8)

> Mỗi kịch bản tự động gọi `POST /monitor/reset` để xóa sạch 3 queue RabbitMQ và `TRUNCATE ... RESTART IDENTITY` cả 2 CSDL trước khi chạy.

### 1. Kịch bản 1 (`G4-04`) — Hoạt động bình thường (20 Sync vs 20 Async, Delay `300 ms`)
```bash
python scripts/benchmark/run_benchmark.py --scenario baseline --baseline-count 20 --delay-ms 300
```
- **Kết quả kỳ vọng:** Xuất `docs/evidence/scenario1_baseline/test1_normal.csv`; cả 20 Sync (`200 OK`, P50 `~310 ms`) và 20 Async (`202 Accepted`, P50 `~4–6 ms`) đều được tạo đủ hóa đơn trong `finance_db`.

### 2. Kịch bản 2 (`G4-05`) — Finance gián đoạn & khôi phục
```bash
python scripts/evidence/run_scenario.py --scenario 2
```
- **Kết quả kỳ vọng:** Khi `finance-api` và `finance-consumer` dừng, 10 request Sync trả `504 TIMEOUT` (`0/10`), trong khi 10 request Async trả `202 QUEUED` (`tuition.queue Ready = 10`, Dashboard báo `finance_online: false` không bị treo). Sau khi bật lại, 10/10 thông điệp tự động drain về `0` và tạo đủ hóa đơn.

### 3. Kịch bản 3 (`G4-06`) — Khởi động lại RabbitMQ kiểm chứng Persistence
```bash
python scripts/evidence/run_scenario.py --scenario 3
```
- **Kết quả kỳ vọng:** 10 thông điệp đang `Ready = 10` trong `tuition.queue` được bảo toàn nguyên vẹn `Ready = 10` sau lệnh `docker restart rabbitmq`, rồi được `finance-consumer` tự động kết nối lại và xử lý đủ `10/10`.

### 4. Kịch bản 4 (`G4-07`) — Tải đột biến 150 Request đồng thời & `sync_retry`
```bash
python scripts/benchmark/run_benchmark.py --scenario spike --spike-count 150 --delay-ms 300
python scripts/benchmark/plot_charts.py
```
- **Kết quả kỳ vọng:** Xuất `docs/evidence/scenario4_spike_load/test4_spike_load.csv` (450 dòng qua 3 pha: Sync không retry, Sync retry ×2, Async) và vẽ mới trọn bộ 5 biểu đồ PNG 300 DPI trong `docs/evidence/charts/`.

### 5. Kịch bản 5 (`G4-08`) — Xử lý lặp khi TẮT Idempotency (`Crash-before-ACK`)
```bash
python scripts/evidence/run_scenario.py --scenario 5
```
- **Kết quả kỳ vọng:** Bật `simulate_crash_before_ack=true`, `idempotency_enabled=false`, gửi 1 request Async → `finance-consumer` crash trước ACK rồi tự bật lại nhận bản tin `redelivered=true` → truy vấn `SELECT invoice_id, request_id FROM tuition_invoices;` thấy **2 hóa đơn trùng nhau** cho cùng 1 `request_id` (`finance-api` vẫn sống khỏe suốt quá trình).

### 6. Kịch bản 6 (`G4-09`) — Chặn lặp tuyệt đối khi BẬT Idempotency
```bash
python scripts/evidence/run_scenario.py --scenario 6
```
- **Kết quả kỳ vọng:** Cùng điều kiện crash trước ACK nhưng `idempotency_enabled=true` → lần giao lại `redelivered=true` bị bảng `processed_requests` chặn ngay trong transaction, ghi `action_result = 'DUPLICATE_SKIPPED'` vào `finance_processing_logs`, `ACK` sạch queue và chỉ có **đúng 1 hóa đơn duy nhất** trong `tuition_invoices`.

### 7. Kịch bản 7 (`G4-10`) — Cách ly Poison Message vào `tuition.dlq`
```bash
python scripts/evidence/run_scenario.py --scenario 7
```
- **Kết quả kỳ vọng:** 2 thông điệp sai nghiệp vụ (`amount = -500000`, `student_id = ""`) bị đẩy thẳng vào `tuition.dlq` (`Ready = 2`, `tuition.retry = 0`), trong khi 5 thông điệp hợp lệ gửi xen kẽ vẫn được tạo hóa đơn `invoice_id 1 → 5` bình thường.

### 8. Kịch bản 8 (`G4-11`) — Khi chính RabbitMQ gián đoạn (Broker Failure)
```bash
# 1. Reset sạch môi trường và gửi thử 1 request Async khi Broker đang sống -> HTTP 202 QUEUED
curl -X POST http://localhost:8001/monitor/reset

# 2. Tắt container RabbitMQ
docker stop rabbitmq

# 3. Gửi Async -> Nhận ngay HTTP 503 PUBLISH_FAILED (RABBITMQ_UNAVAILABLE) trong ~1s
curl -i -X POST http://localhost:8001/academic/tuition/async \
  -H "Content-Type: application/json" \
  -d '{"student_id":"B22DCCN804","student_name":"Test Broker Down","semester":"2026-1","credits":15,"amount":"7500000.00"}'

# 4. Đối chứng gửi Sync lúc RabbitMQ đang tắt -> Vẫn nhận HTTP 200 COMPLETED bình thường!
curl -i -X POST http://localhost:8001/academic/tuition/sync \
  -H "Content-Type: application/json" \
  -d '{"student_id":"B22DCCN809","student_name":"Test Sync Alive","semester":"2026-1","credits":15,"amount":"7500000.00"}'

# 5. Bật lại RabbitMQ -> Academic tự kết nối lại, gửi Async trả về HTTP 202 QUEUED
docker start rabbitmq
```

---

## B.3. Các Truy vấn SQL Đối soát Nhanh khi Vấn đáp Bảo vệ

```sql
-- 1. Kiểm tra yêu cầu phía Academic (academic-db)
docker exec -it academic-db psql -U academic_user -d academic_db -c \
  "SELECT request_id, mode, status, retry_count, api_response_time_ms, sent_at FROM tuition_requests ORDER BY sent_at DESC LIMIT 10;"

-- 2. Đối chứng số hóa đơn thực tế và khóa lũy đẳng phía Finance (finance-db)
docker exec -it finance-db psql -U finance_user -d finance_db -c \
  "SELECT invoice_id, request_id, student_id, amount, source_mode, processed_at FROM tuition_invoices ORDER BY invoice_id DESC LIMIT 10;"

-- 3. Xem nhật ký phân rã Queue Wait, Processing Time, E2E Latency & cờ redelivered (finance-db)
docker exec -it finance-db psql -U finance_user -d finance_db -c \
  "SELECT log_id, request_id, channel, redelivered, retry_attempt, action_result, queue_wait_time_ms, processing_time_ms, e2e_latency_ms FROM finance_processing_logs ORDER BY log_id DESC LIMIT 10;"
```
