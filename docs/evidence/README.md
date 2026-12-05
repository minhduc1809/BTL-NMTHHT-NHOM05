# Bộ Bằng chứng Thực nghiệm (`G4-04` → `G4-11`)

Thư mục này chứa **số liệu thô + log + nhật ký kiểm toán** của 8 kịch bản thực nghiệm. Mỗi lần chạy lại script sẽ ghi đè đúng bộ file dưới đây, nên mọi con số trong báo cáo đều tái lập được.

> Toàn bộ số liệu dưới đây được đo trên **Docker thật** (không mock), PostgreSQL 16, RabbitMQ 3.13.7, `artificial_delay_ms` mặc định `300` nếu không ghi khác.

| Kịch bản | Mã CV | Phụ trách | Thư mục | Script |
| :--- | :---: | :---: | :--- | :--- |
| 1. Baseline (Sync vs Async) | `G4-04` | Đức | `scenario1_baseline/` | `run_benchmark.py` |
| 2. Finance gián đoạn & khôi phục | `G4-05` | Phúc | [`scenario2_finance_downtime/`](./scenario2_finance_downtime/README.md) | `run_scenario.py --scenario 2` |
| 3. Khởi động lại RabbitMQ | `G4-06` | Phúc | [`scenario3_rabbitmq_restart/`](./scenario3_rabbitmq_restart/README.md) | `run_scenario.py --scenario 3` |
| 4. Tải đột biến 150 req | `G4-07` | Đức | `scenario4_spike_load/` | `run_benchmark.py` |
| 5. Xử lý lặp — Idempotency TẮT | `G4-08` | Phúc | [`scenario5_idempotency_off/`](./scenario5_idempotency_off/README.md) | `run_scenario.py --scenario 5` |
| 6. Chặn lặp — Idempotency BẬT | `G4-09` | Phúc | [`scenario6_idempotency_on/`](./scenario6_idempotency_on/README.md) | `run_scenario.py --scenario 6` |
| 7. Poison Message & DLQ | `G4-10` | Phúc | [`scenario7_poison_dlq/`](./scenario7_poison_dlq/README.md) | `run_scenario.py --scenario 7` |
| 8. Broker Failure & Outbox | `G4-11` | Linh | [`scenario8_broker_failure/`](./scenario8_broker_failure/README.md) | thủ công (`docker stop rabbitmq`) |

## Cách tái lập toàn bộ

```bash
docker compose up -d --build
python scripts/evidence/run_scenario.py --scenario 2
python scripts/evidence/run_scenario.py --scenario 3
python scripts/evidence/run_scenario.py --scenario 5
python scripts/evidence/run_scenario.py --scenario 6
python scripts/evidence/run_scenario.py --scenario 7
```

Script tự `reset` (2 DB + purge 3 queue) trước mỗi kịch bản nên chạy độc lập được, không cần thứ tự. Mỗi kịch bản chỉ dùng **thư viện chuẩn Python** (không cần `pip install` thêm).

## Quy ước file trong mỗi thư mục

| File | Nội dung |
| :--- | :--- |
| `README.md` | Mục tiêu, lệnh tái lập, bảng kết quả, kiểm toán `CHK`, nhận xét cho Chương 4/5 |
| `test{N}_*.csv` | Số liệu từng giao dịch: HTTP status, `request_id`, `sent_at`, 4 chỉ số độ trễ |
| `rabbitmq_queue_state.csv` | Bộ đếm `Ready/Unacked/Consumers` của 3 queue tại từng pha |
| `tuition_invoices_*.csv` | Ảnh chụp bảng hóa đơn (đối chứng 1 vs 2 dòng) |
| `finance_processing_logs_*.csv` | Nhật ký `action_result` / `redelivered` / `idempotency_enabled` |
| `container_logs_*.jsonl` | Log JSON nguyên bản (mỗi dòng 1 JSON, có trường `service`) |

## Kiểm toán chéo đã thực hiện (`G4-13`)

- **UTC & độ trễ:** 100% dòng `sent_at` dạng `YYYY-MM-DDTHH:MM:SS.mmmZ`; mọi chỉ số độ trễ `>= 0`.
- **Correlation ID:** `request_id` khớp 1–1 giữa CSV thực nghiệm ↔ bảng `finance_processing_logs` ↔ bảng `tuition_invoices` ↔ log JSON của container.
- **Nhất quán chéo kịch bản:** Kịch bản 5 (2 hóa đơn) và Kịch bản 6 (1 hóa đơn) dùng **cùng** điều kiện crash, chỉ khác `idempotency_enabled` ⇒ chênh lệch là do cơ chế, không do môi trường.
