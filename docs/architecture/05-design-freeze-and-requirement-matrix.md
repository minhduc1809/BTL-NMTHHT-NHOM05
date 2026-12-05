# BIÊN BẢN CHỐT THIẾT KẾ (DESIGN FREEZE) & MA TRẬN BÁM SÁT ĐỀ BÀI CHỦ ĐỀ 06 (`G1-10`)

> **Mã công việc:** `G1-10`  
> **Người phụ trách:** Cả nhóm (Linh, Phúc, Đức) — Tổng hợp rà soát & đóng băng: Đức  
> **Checklist kỹ thuật liên quan:** `CHK-01` → `CHK-15` (trọng tâm `CHK-15`)  
> **Mục tiêu:** Đối chiếu 100% yêu cầu đề bài **Chủ đề 06** với toàn bộ hồ sơ thiết kế Giai đoạn 1 (`G1-01` → `G1-09`), xác nhận tính nhất quán liên tầng (API ↔ Message ↔ DB ↔ Topology ↔ Metrics) và làm nền tảng trực tiếp cho **Phụ lục A/B (`G5-06`)**.

---

## 1. Biên bản Chốt Thiết kế Giai đoạn 1 (Design Freeze Sign-off)

Toàn bộ **9/9 hạng mục nền tảng** của Giai đoạn 1 đã được hoàn thiện, rà soát chéo theo đúng cặp Reviewer quy định trong [KE_HOACH.md](../../KE_HOACH.md) và đóng băng làm chuẩn thống nhất:

| Mã CV | Hạng mục Thiết kế / Lý thuyết | Chủ sở hữu | Reviewer | Hồ sơ / Artifact đóng băng | Trạng thái chốt |
| :---: | :--- | :---: | :---: | :--- | :---: |
| `G1-01` | Tech Stack chuẩn hóa & Quy ước Git | Đức | Cả nhóm | [README.md](../../README.md), [CONTRIBUTING.md](../../CONTRIBUTING.md), [.gitattributes](../../.gitattributes) | ✅ Đã chốt |
| `G1-02` | Cơ sở lý thuyết Middleware & Sync/Async | Đức | Linh | [01-middleware-sync-async.md](../theory/01-middleware-sync-async.md) | ✅ Đã chốt |
| `G1-03` | Phân tích 5 thuộc tính chất lượng hệ thống | Phúc | Đức | [02-five-quality-attributes.md](../theory/02-five-quality-attributes.md) | ✅ Đã chốt |
| `G1-04` | Kiến trúc tổng thể 6 container | Linh | Phúc | [01-system-architecture.md](./01-system-architecture.md), [architecture-6-containers.svg](../diagrams/architecture-6-containers.svg) | ✅ Đã chốt |
| `G1-05` | Hợp đồng API & chuẩn xuất OpenAPI từ FastAPI | Linh | Phúc | [02-api-contract.md](./02-api-contract.md), [shared/schemas.py](../../shared/schemas.py) | ✅ Đã chốt |
| `G1-06` | Message Schema & RabbitMQ Topology (Retry/DLQ) | Phúc | Linh | [04-rabbitmq-topology.md](./04-rabbitmq-topology.md), [definitions.json](../../infra/rabbitmq/definitions.json) | ✅ Đã chốt |
| `G1-07` | DB Schema tách bảng khóa `processed_requests` | Linh | Phúc | [03-database-schema.md](./03-database-schema.md), [init_academic.sql](../../infra/postgres/init_academic.sql), [init_finance.sql](../../infra/postgres/init_finance.sql) | ✅ Đã chốt |
| `G1-08` | Chuẩn UTC `.mmmZ`, Correlation ID & 4 chỉ số | Linh | Đức | [metrics-and-logging-spec.md](./metrics-and-logging-spec.md), [shared/logger.py](../../shared/logger.py) | ✅ Đã chốt *(1 lưu ý đồng bộ tên event dòng 78)* |
| `G1-09` | Bộ 5 Sơ đồ tuần tự (Sequence Diagrams) | Đức | Linh | [02-sequence-diagrams.md](../diagrams/02-sequence-diagrams.md) + `seq-01`..`seq-05` (`.mmd`/`.svg`) | ✅ Đã chốt |

### 1.1. Các Quyết định Kiến trúc Đóng băng (Frozen Decisions)

1. **Tech Stack cố định (`CHK-06`):** Python 3.12, FastAPI, `httpx`, `aio-pika`, `asyncpg`, Pydantic v2, PostgreSQL 16 (2 instance độc lập), RabbitMQ 3.13 Management, Web Dashboard tĩnh HTML5 + Tailwind CDN + Vanilla JS phục vụ trực tiếp trên `academic-service` (`:8001`, cùng origin — không CORS; thao tác cấu hình Finance đi qua proxy `PATCH /monitor/finance-config`).
2. **Kiến trúc 6 Container (`CHK-02`, `CHK-03`, `CHK-09`):** Tách `finance-api` và `finance-consumer` (`restart: always`) thành 2 container dùng chung image; cố định `hostname: rabbitmq` & `RABBITMQ_NODENAME=rabbit@rabbitmq` + volume `rabbitmq_data`; `healthcheck` đầy đủ 6/6 container + `depends_on: condition: service_healthy`.
3. **Database-per-Service & Khóa Lũy đẳng Linh hoạt (`CHK-01`):** Không đặt `UNIQUE(request_id)` cứng trên `tuition_invoices`; tách riêng bảng khóa `processed_requests(request_id PK)` chạy chung giao dịch ACID và lưu cờ cấu hình bền vững tại `finance_runtime_config` & `academic_runtime_config`.
4. **RabbitMQ Topology & Phân luồng Lỗi (`CHK-05`, `CHK-10`, `CHK-11`):**
   - `tuition.exchange` (`direct`, durable) → `tuition.queue` (`rk=tuition.created`, `DLX=tuition.dlx`) và `tuition.retry` (`rk=tuition.retry`, `TTL=3000ms`, `DLX=tuition.exchange` → `tuition.created`).
   - `tuition.dlx` (`direct`, durable) → `tuition.dlq` (`rk=tuition.dead`).
   - Đếm số lần retry lỗi tạm thời qua header native **`x-death` (`reason=expired`, `queue=tuition.retry`)** tối đa 3 lần; Poison Message (`amount <= 0`, `credits <= 0`, `student_id` rỗng, JSON hỏng) gọi `nack(requeue=False)` đẩy thẳng `tuition.dlq`.
   - User `tuition_app` áp dụng nguyên tắc quyền tối thiểu theo namespace `tuition.*` (`configure: ^tuition\..*`, `write: ^tuition\.exchange$`, `read: ^tuition\..*`) cho phép cả consume lẫn `POST /monitor/reset` purge sạch 3 queue.
5. **Đo lường Độ trễ & Truy vết (`CHK-08`, `CHK-14`):** Toàn bộ DB dùng `TIMESTAMPTZ` UTC (`SET TIME ZONE 'UTC'`), chuỗi JSON/CSV chuẩn `YYYY-MM-DDTHH:MM:SS.mmmZ`, `calc_duration_ms >= 0.0`, `request_id` (UUID v4) gắn xuyên suốt HTTP Header, AMQP properties, DB và JSON stdout logs; ở nhánh `SYNC`, `e2e_latency_ms` trên Dashboard/CSV lấy toàn trình tại Academic (`t_resp - t_sent`) để bao gồm cả chiều HTTP trả về và `sync_retry`.

---

## 2. Ma trận Đối chiếu 1–1 Yêu cầu Đề bài Chủ đề 06 (Requirement Traceability Matrix)

Bảng dưới đây đối chiếu **từng yêu cầu nguyên văn** trong đề bài Chủ đề 06 với thiết kế, mã nguồn, kịch bản thực nghiệm và chương báo cáo tương ứng:

| STT | Yêu cầu nguyên văn từ Đề bài Chủ đề 06 | Thiết kế & Lý thuyết (GĐ1) | Hạ tầng & Mã nguồn (GĐ2–GĐ3) | Kịch bản & Bằng chứng (GĐ4) | Chương Báo cáo (GĐ5) |
| :-: | :--- | :--- | :--- | :--- | :---: |
| **R01** | Trình bày kiến thức: **Middleware; tích hợp đồng bộ/bất đồng bộ; Request–Response, Message-Oriented Middleware (MOM)** | `G1-02` ([01-middleware-sync-async.md](../theory/01-middleware-sync-async.md)) | Toàn bộ kiến trúc 6 container (`G2-02`) | Đối chứng xuyên suốt 8 kịch bản | Chương 1 & 2 (`G5-01`) |
| **R02** | Trình bày **5 thuộc tính chất lượng:** *Tính sẵn sàng, Xác nhận xử lý, Lưu thông điệp bền vững, Tính nhất quán, Cơ chế xử lý lỗi* | `G1-03` ([02-five-quality-attributes.md](../theory/02-five-quality-attributes.md)) | `Publisher Confirms`, `Manual ACK`, `durable + delivery_mode=2`, `Retry/DLQ`, `Idempotency`, `Timeout/SyncRetry` | Kịch bản 1–8 (`G4-04` → `G4-11`) | Chương 2 (`G5-01`) & Chương 5 (`G5-04`) |
| **R03** | Xây dựng cách (i): **Truyền yêu cầu tạo học phí Academic → Finance bằng gọi REST API trực tiếp và nhận phản hồi** | `G1-04`, `G1-05`, `G1-09` (`seq-01`, `seq-02`) | `POST /academic/tuition/sync` (`G3-02`, `G3-03`) → `POST /api/tuition` (`G3-07`) | Kịch bản 1 (`G4-04`), Kịch bản 2 (`G4-05`), Kịch bản 4 (`G4-07`) | Chương 3 (`G5-02`) & Chương 4 (`G5-03`) |
| **R04** | Xây dựng cách (ii): **Gửi thông điệp qua RabbitMQ để Finance Consumer xử lý** | `G1-04`, `G1-06`, `G1-09` (`seq-03`..`seq-05`) | `POST /academic/tuition/async` (`G3-04`, `G3-05`) → `tuition.queue` → `finance-consumer` (`G3-08`, `G3-09`) | Kịch bản 1–8 (`G4-04` → `G4-11`) | Chương 3 (`G5-02`) & Chương 4 (`G5-03`) |
| **R05** | Thử nghiệm khi **Finance hoạt động bình thường** | `G1-08`, `G1-09` (`seq-01`) | `artificial_delay_ms = 300`, Dashboard (`G4-01`, `G4-02`), `run_benchmark.py` (`G4-03`) | Kịch bản 1 — Baseline 20 Sync / 20 Async (`G4-04`) & Kịch bản 4 — 150 req (`G4-07`) | Chương 4 (`G5-03`) |
| **R06** | Thử nghiệm khi **Finance tạm ngừng rồi khởi động lại** | `G1-09` (`seq-02`, `seq-03`) | `docker stop/start finance-api finance-consumer`, `/monitor/overview` fallback `0.4s` (`G3-12`) | Kịch bản 2 — `test2_downtime.csv` (`G4-05`: Sync 0/10, Async 10/10 tồn tại & xử lý đủ sau bật lại) | Chương 4 (`G5-03`) |
| **R07** | Cấu hình **queue/message persistence** và **acknowledgement** phù hợp phạm vi demo | `G1-03`, `G1-06` | `definitions.json` (`durable=true`), `delivery_mode=2`, `hostname: rabbitmq` + `rabbitmq_data`, `Publisher Confirms`, `auto_ack=False`, `prefetch=1` (`G2-02`, `G2-03`, `G3-04`, `G3-08`) | Kịch bản 3 — `docker restart rabbitmq` vẫn còn 10/10 tin (`G4-06`) & Kịch bản 8 — Broker Failure (`G4-11`) | Chương 3 (`G5-02`) & Chương 4 (`G5-03`) |
| **R08** | **Lưu thời điểm gửi, tiếp nhận và xử lý, trạng thái phản hồi hoặc thông điệp** | `G1-07`, `G1-08` | `tuition_requests` (`sent_at`, `response_received_at`, `broker_confirmed_at`, `status`) + `finance_processing_logs` (`received_at`, `processed_at`, `action_result`, 4 chỉ số ms) + `/monitor/export.csv` (`G3-12`, `G3-13`) | 100% file CSV & `.jsonl` chuẩn UTC `.mmmZ`, 0 độ trễ âm (`G4-04` → `G4-11`) | Chương 3 (`G5-02`) & Chương 4 (`G5-03`) |
| **R09** | **Minh họa yêu cầu tồn tại khi Finance gián đoạn** trong phương án bất đồng bộ đã cấu hình | `G1-04`, `G1-09` (`seq-03`) | Dashboard live hiển thị `finance_online: false` + `tuition.queue Ready = 10` (`G3-12`, `G4-01`, `G4-02`) | Kịch bản 2 (`G4-05`, `rabbitmq_queue_state.csv`: Ready=10, Consumers=0 → drain 0) & Kịch bản 3 (`G4-06`) | Chương 4 (`G5-03`) & Live Demo (`G6-02`) |
| **R10** | **Thảo luận (và thực nghiệm vượt chuẩn) trường hợp thông điệp được xử lý lặp** | `G1-03`, `G1-07`, `G1-09` (`seq-04`) | Tách `processed_requests`, Crash-before-ACK guard `redelivered == False` (`G3-10`, `G3-11`) | Kịch bản 5 — Tắt Idempotency tạo 2 hóa đơn trùng (`G4-08`) vs Kịch bản 6 — Bật Idempotency chặn lặp `DUPLICATE_SKIPPED`, đúng 1 hóa đơn (`G4-09`) | Chương 4 (`G5-03`) & Chương 5 (`G5-04`) |
| **R11** | *(Mở rộng nâng cao chất lượng)* **Phân luồng Poison Message (DLQ) vs Retry Queue, Sync Retry công bằng & Outbox Pattern** | `G1-06`, `G1-09` (`seq-02`, `seq-05`) | `tuition.retry` (`x-death <= 3`), `tuition.dlq`, `sync_retry` (`CHK-13`), `mandatory=True` (`CHK-10`) | Kịch bản 4 (`G4-07`), Kịch bản 7 (`G4-10`: `tuition.dlq Ready=2`), Kịch bản 8 (`G4-11`: `PUBLISH_FAILED` + phân tích Outbox) | Chương 4 (`G5-03`), Chương 5 (`G5-04`) & Chương 6 (`G5-05`) |

---

## 3. Rà soát 15 Bẫy Kỹ thuật (`CHK-01` → `CHK-15`) & Nhật ký Khắc phục Lỗ hổng Logic

Toàn bộ 15 hạng mục rủi ro đã được đối chiếu chéo từ thiết kế sang mã nguồn thực tế:

| Nhóm Checklist | Tình trạng đối chiếu thiết kế ↔ mã nguồn | Ghi chú kiểm chứng |
| :--- | :--- | :--- |
| `CHK-01`, `CHK-02`, `CHK-03`, `CHK-05`, `CHK-07`, `CHK-09`, `CHK-10`, `CHK-11` | ✅ Đã khớp 100% thiết kế & code | Đã được chứng minh bằng số liệu chạy Docker thật qua Kịch bản 2, 3, 5, 6, 7, 8 (`G4-05`, `G4-06`, `G4-08`, `G4-09`, `G4-10`, `G4-11`). |
| `CHK-04`, `CHK-06`, `CHK-12`, `CHK-13` | ✅ Đã khớp 100% thiết kế & code | `/monitor/overview` (`0.4s` fallback), `/monitor/reset`, `/monitor/export.csv`, proxy `/monitor/finance-config`, Dashboard tĩnh và `run_benchmark.py` đã merge lên `main`; sẵn sàng nghiệm thu live trên Docker. |
| `CHK-08`, `CHK-14` | ✅ Đã khớp 100% tầng code & CSV/JSONL | Lưu ý đồng bộ 1 dòng tài liệu: cập nhật dòng 78 [metrics-and-logging-spec.md](./metrics-and-logging-spec.md) theo tên event thực tế phía Finance (`PROCESSED`, `TRANSIENT_RETRY`, `CRASH_BEFORE_ACK`). |
| `CHK-15` | 🔄 Đang hoàn tất | Bộ `pytest` (`test_finance_*`, `test_rabbitmq_definitions.py`, `test_monitor_and_e2e.py`) và Ma trận đề bài (`G1-10`) đã có; sẽ chạy xanh toàn bộ bộ test trước đóng băng `G4-13` và đưa vào Phụ lục `G5-06`. |

### Nhật ký các Lỗ hổng Logic đã Phát hiện & Chốt Khắc phục trong Rà soát Chéo
1. **Lệch bộ đếm retry (`x-retry-count` vs `x-death`):** Đã chuẩn hóa toàn bộ code (`consumer.py`), topology (`04-rabbitmq-topology.md`), sơ đồ (`seq-05`), lý thuyết (`02-five-quality-attributes.md`) và báo cáo Chương 1–2 dùng thống nhất header native `x-death` (`reason=expired`, `queue=tuition.retry`).
2. **Quyền RabbitMQ chặn Reset 1-Click:** Đã mở quyền `read` của `tuition_app` từ `^tuition\.queue$` thành `^tuition\..*` trong `definitions.json` (`c2a8ab9`) để `POST /monitor/reset` purge sạch cả `tuition.retry` và `tuition.dlq` qua HTTP API mà vẫn giữ nguyên giới hạn `write: ^tuition\.exchange$`.
3. **Chặn lỗi CORS khi Dashboard cập nhật cấu hình Finance:** Do trình duyệt mở Dashboard tại `:8001` còn `finance-api` ở `:8002`, đã thiết kế bổ sung proxy cùng origin `PATCH /monitor/finance-config` & `GET /monitor/invoices` trên `academic-service` (`G3-12`).
4. **Định dạng thuần JSONL & Công thức `e2e_latency_ms` nhánh Sync:** Đã loại bỏ dòng comment `#` ở đầu các file `.jsonl` và chuẩn hóa `e2e_latency_ms = api_response_time_ms` cho các giao dịch Sync thành công (`04b325d`), triệt tiêu tình trạng `E2E < API Response Time`.
5. **Tách `finance-consumer` healthcheck cho Smoke Test 6/6:** Đã bổ sung `healthcheck` cho `finance-consumer` trong `docker-compose.yml` (`284a310`) và ép kiểm tra `6/6 healthy` trong `scripts/check_env.sh` (`e2e83e3`).
