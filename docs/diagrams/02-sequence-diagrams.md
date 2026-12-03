# BỘ 5 SƠ ĐỒ TUẦN TỰ HỆ THỐNG (SEQUENCE DIAGRAMS — `G1-09`)

> **Mã công việc:** `G1-09`  
> **Người phụ trách:** Đức | **Hỗ trợ / Review:** Linh  
> **Căn cứ thiết kế:** [01-system-architecture.md](../architecture/01-system-architecture.md) (`G1-04`), [02-api-contract.md](../architecture/02-api-contract.md) (`G1-05`), [04-rabbitmq-topology.md](../architecture/04-rabbitmq-topology.md) (`G1-06`), [03-database-schema.md](../architecture/03-database-schema.md) (`G1-07`), [metrics-and-logging-spec.md](../architecture/metrics-and-logging-spec.md) (`G1-08`).

---

## Danh mục 5 Sơ đồ chuẩn Báo cáo & Slide

| STT | Tên sơ đồ | File nguồn Mermaid (`.mmd`) | Ảnh vector chuẩn báo cáo (`.svg`) | Kịch bản & Checklist liên quan |
| :-: | :--- | :--- | :--- | :--- |
| 1 | Luồng Đồng bộ (REST) hoạt động bình thường | [seq-01-sync-normal.mmd](./seq-01-sync-normal.mmd) | [seq-01-sync-normal.svg](./seq-01-sync-normal.svg) | Kịch bản 1 (`G4-04`), `CHK-08` |
| 2 | Luồng Đồng bộ khi Finance sập / Timeout & `sync_retry` | [seq-02-sync-finance-down-retry.mmd](./seq-02-sync-finance-down-retry.mmd) | [seq-02-sync-finance-down-retry.svg](./seq-02-sync-finance-down-retry.svg) | Kịch bản 2 & 4 (`G4-05`, `G4-07`), `CHK-13` |
| 3 | Luồng Bất đồng bộ khi Finance tạm ngừng & khôi phục | [seq-03-async-finance-down-recover.mmd](./seq-03-async-finance-down-recover.mmd) | [seq-03-async-finance-down-recover.svg](./seq-03-async-finance-down-recover.svg) | Kịch bản 2 & 3 (`G4-05`, `G4-06`), `CHK-02`, `CHK-04`, `CHK-09` |
| 4 | Luồng Async Crash-before-ACK & Bật/Tắt Idempotency | [seq-04-async-crash-before-ack-idempotency.mmd](./seq-04-async-crash-before-ack-idempotency.mmd) | [seq-04-async-crash-before-ack-idempotency.svg](./seq-04-async-crash-before-ack-idempotency.svg) | Kịch bản 5 & 6 (`G4-08`, `G4-09`), `CHK-01`, `CHK-03`, `CHK-07` |
| 5 | Luồng Poison Message đẩy thẳng DLQ & Lỗi tạm thời qua Retry Queue | [seq-05-poison-message-retry-dlq.mmd](./seq-05-poison-message-retry-dlq.mmd) | [seq-05-poison-message-retry-dlq.svg](./seq-05-poison-message-retry-dlq.svg) | Kịch bản 7 (`G4-10`), `CHK-05`, `CHK-11` |

---

## 1. Sơ đồ 1 — Tích hợp Đồng bộ (REST) hoạt động bình thường
![Sơ đồ 1: Sync hoạt động bình thường](./seq-01-sync-normal.svg)

## 2. Sơ đồ 2 — Tích hợp Đồng bộ khi Finance sập / Timeout & Sync Retry
![Sơ đồ 2: Sync khi Finance sập và retry](./seq-02-sync-finance-down-retry.svg)

## 3. Sơ đồ 3 — Tích hợp Bất đồng bộ khi Finance tạm ngừng & khôi phục
![Sơ đồ 3: Async khi Finance sập và bật lại](./seq-03-async-finance-down-recover.svg)

## 4. Sơ đồ 4 — Async Crash-Before-ACK & Cơ chế Idempotency (ON / OFF)
![Sơ đồ 4: Async crash trước ACK và Idempotency](./seq-04-async-crash-before-ack-idempotency.svg)

## 5. Sơ đồ 5 — Phân luồng Lỗi: Poison Message sang DLQ & Lỗi tạm qua Retry Queue
![Sơ đồ 5: Poison Message DLQ và Retry Queue](./seq-05-poison-message-retry-dlq.svg)
