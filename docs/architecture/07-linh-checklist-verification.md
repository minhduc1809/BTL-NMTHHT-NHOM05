# BIÊN BẢN KIỂM CHỨNG CHECKLIST KỸ THUẬT & BẪY DEMO — PHẦN CỦA LINH

> **Người kiểm chứng:** Linh  
> **Phạm vi:** Toàn bộ **4 hạng mục Checklist (`CHK-03`, `CHK-08`, `CHK-10`, `CHK-14`)** được phân công cho Linh trong [KE_HOACH.md](../../KE_HOACH.md)

---

## Kết quả Kiểm toán Tự động trên Toàn bộ 8 Kịch bản Thực nghiệm (4/4 PASS)

| Mã chuẩn | Hạng mục | Tiêu chí kiểm chứng thực tế | Bằng chứng & Mã nguồn | Kết quả |
| :---: | :--- | :--- | :--- | :---: |
| **`CHK-03`** | Tách Container `finance-api` & `finance-consumer` | `docker-compose.yml` tách độc lập 2 container `finance-api` (`uvicorn app.api:app`) và `finance-consumer` (`python -m app.consumer`, `restart: always`) dùng chung `finance-service/Dockerfile`; khi `finance-consumer` thoát bằng `os._exit(1)` trước `ACK` ở Kịch bản 5 & 6, `finance-api` vẫn sống khỏe `200 OK` và worker tự khởi động lại. | [docker-compose.yml](../../docker-compose.yml), [scenario5_idempotency_off](../evidence/scenario5_idempotency_off/README.md), [scenario6_idempotency_on](../evidence/scenario6_idempotency_on/README.md) | ✅ **PASS** |
| **`CHK-08`** | Múi giờ UTC & 4 chỉ số độ trễ không âm | Quét tự động toàn bộ **8 file CSV thực nghiệm** (`test1_normal.csv` → `test8_broker_failure.csv`, tổng **549 dòng giao dịch**): 100% mốc thời gian kết thúc bằng `Z` / UTC ISO-8601 (`.mmmZ`); 100% giá trị `api_response_time_ms`, `queue_wait_time_ms`, `processing_time_ms`, `e2e_latency_ms` đều `>= 0.0` (`0` trường hợp âm). | [init_academic.sql](../../infra/postgres/init_academic.sql), [init_finance.sql](../../infra/postgres/init_finance.sql), [logger.py](../../shared/logger.py), `docs/evidence/scenario*/test*.csv` | ✅ **PASS** |
| **`CHK-10`** | Broker Failure & Publisher Confirms | Bật `publisher_confirms=True`, `on_return_raises=True`, `mandatory=True`; ở Kịch bản 8 khi chạy `docker stop rabbitmq`, cả 5/5 request Async đều trả **HTTP `503`** (`PUBLISH_FAILED`, `RABBITMQ_UNAVAILABLE`) trong `~1005 ms <= 3500 ms`, nhánh Sync đối chứng vẫn `200 COMPLETED` (`~326 ms`), và tự kết nối lại sau `docker start rabbitmq`; phân tích đầy đủ *Dual-Write* & *Transactional Outbox Pattern*. | [rabbitmq_publisher.py](../../academic-service/app/rabbitmq_publisher.py), [scenario8_broker_failure](../evidence/scenario8_broker_failure/README.md), [chuong-5-thao-luan-chuyen-sau.md](../report/chuong-5-thao-luan-chuyen-sau.md) | ✅ **PASS** |
| **`CHK-14`** | Correlation ID JSON Structured Log | Quét tự động toàn bộ **6 file nhật ký `.jsonl`** (`2.129 dòng log`) trích xuất từ các container: 100% dòng parse JSON hợp lệ, có mốc `timestamp` UTC `.mmmZ` và trường `request_id` xuyên suốt `academic-service` ↔ `finance-api` / `finance-consumer` (bao gồm cả log `uvicorn` và `aio_pika`). | [logger.py](../../shared/logger.py), [metrics-and-logging-spec.md](./metrics-and-logging-spec.md), `docs/evidence/scenario*/*.jsonl` | ✅ **PASS** |
