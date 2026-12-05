# Bộ Bằng chứng Thực nghiệm Đã Đóng băng (`G4-04` → `G4-13`)

Thư mục này chứa trọn bộ **số liệu thô CSV + thống kê JSON + nhật ký kiểm toán CSDL + log NDJSON container + bộ biểu đồ trực quan** của **8 kịch bản thực nghiệm** (tổng cộng **549 giao dịch** có `request_id` duy nhất và **2.129 dòng log NDJSON**). Toàn bộ bộ bằng chứng đã vượt qua kiểm toán chéo và được **đóng băng (Evidence Freeze — `G4-13`)** để phục vụ Chương 4, Chương 5, Chương 6 và Slide bảo vệ.

> Toàn bộ số liệu dưới đây được đo trực tiếp trên **cụm 6 container Docker thật** (không mock), PostgreSQL `16-alpine`, RabbitMQ `3.13.7-management`, `TZ=UTC`, `artificial_delay_ms` mặc định `300 ms` nếu không ghi khác.

---

## 1. Danh mục 8 Kịch bản & Tài sản Bằng chứng Đóng băng

| Kịch bản | Mã CV | Phụ trách | Thư mục bằng chứng | Tệp CSV chính (`rows` / `SHA-256[:16]`) | Script tái lập |
| :--- | :---: | :---: | :--- | :--- | :--- |
| 1. Baseline (20 Sync vs 20 Async) | `G4-04` | Đức | [`scenario1_baseline/`](./scenario1_baseline/README.md) | [`test1_normal.csv`](./scenario1_baseline/test1_normal.csv) (`40` dòng / `23fcc0f798607741`) | `run_benchmark.py --scenario 1` |
| 2. Finance gián đoạn & khôi phục | `G4-05` | Phúc | [`scenario2_finance_downtime/`](./scenario2_finance_downtime/README.md) | [`test2_downtime.csv`](./scenario2_finance_downtime/test2_downtime.csv) (`27` dòng / `f031582681dcaef1`) | `run_scenario.py --scenario 2` |
| 3. Khởi động lại RabbitMQ | `G4-06` | Phúc | [`scenario3_rabbitmq_restart/`](./scenario3_rabbitmq_restart/README.md) | [`test3_rabbitmq_restart.csv`](./scenario3_rabbitmq_restart/test3_rabbitmq_restart.csv) (`10` dòng / `ecf15b83d0a097d4`) | `run_scenario.py --scenario 3` |
| 4. Tải đột biến 150 req (3 pha) | `G4-07` | Đức | [`scenario4_spike_load/`](./scenario4_spike_load/README.md) | [`test4_spike_load.csv`](./scenario4_spike_load/test4_spike_load.csv) (`450` dòng / `adddaef032eae18a`) | `run_benchmark.py --scenario 4` |
| 5. Xử lý lặp — Idempotency TẮT | `G4-08` | Phúc | [`scenario5_idempotency_off/`](./scenario5_idempotency_off/README.md) | [`test5_idempotency_off.csv`](./scenario5_idempotency_off/test5_idempotency_off.csv) (`1` dòng / `663694891066ff00`) | `run_scenario.py --scenario 5` |
| 6. Chặn lặp — Idempotency BẬT | `G4-09` | Phúc | [`scenario6_idempotency_on/`](./scenario6_idempotency_on/README.md) | [`test6_idempotency_on.csv`](./scenario6_idempotency_on/test6_idempotency_on.csv) (`1` dòng / `a26726dcaca47752`) | `run_scenario.py --scenario 6` |
| 7. Poison Message & DLQ | `G4-10` | Phúc | [`scenario7_poison_dlq/`](./scenario7_poison_dlq/README.md) | [`test7_poison_dlq.csv`](./scenario7_poison_dlq/test7_poison_dlq.csv) (`7` dòng / `2061b67be9da24b5`) | `run_scenario.py --scenario 7` |
| 8. Broker Failure & Outbox | `G4-11` | Linh | [`scenario8_broker_failure/`](./scenario8_broker_failure/README.md) | [`test8_broker_failure.csv`](./scenario8_broker_failure/test8_broker_failure.csv) (`13` dòng / `d82220ac7b29133a`) | `docker stop/start rabbitmq` |
| **Bộ 5 biểu đồ 300 DPI + Log SVG** | `G4-12` | Đức & Linh | [`charts/`](./charts/) & [`scenario8_publish_failed_log.svg`](./scenario8_broker_failure/scenario8_publish_failed_log.svg) | `chart1` → `chart5` (`.png`, 300 DPI) + `scenario8_publish_failed_log.svg` | `plot_charts.py` |

- **Tổng số giao dịch kiểm toán:** `40 + 27 + 10 + 450 + 1 + 1 + 7 + 13 =` **`549` giao dịch** (`0` dòng lỗi định dạng, `0` độ trễ âm).

---

## 2. Cách Tái lập Toàn bộ Bộ Bằng chứng

```bash
docker compose up -d --build
bash scripts/check_env.sh --timeout 90

# Kịch bản 1 (Baseline 20 Sync + 20 Async) & Kịch bản 4 (Spike 150 req × 3 pha) + Vẽ 5 biểu đồ
python scripts/benchmark/run_benchmark.py --scenario 1 --baseline-count 20 --delay-ms 300
python scripts/benchmark/run_benchmark.py --scenario 4 --spike-count 150 --delay-ms 300
python scripts/benchmark/plot_charts.py

# Kịch bản 2, 3, 5, 6, 7 (Sự cố Finance, Restart RabbitMQ, Idempotency OFF/ON, Poison DLQ)
python scripts/evidence/run_scenario.py --scenario 2
python scripts/evidence/run_scenario.py --scenario 3
python scripts/evidence/run_scenario.py --scenario 5
python scripts/evidence/run_scenario.py --scenario 6
python scripts/evidence/run_scenario.py --scenario 7
```

*(Quy trình tái lập chi tiết Kịch bản 8 `docker stop/start rabbitmq` xem tại [`scenario8_broker_failure/README.md`](./scenario8_broker_failure/README.md) và Phụ lục B).*  
Mỗi script tự động gọi `POST /monitor/reset` (purge sạch 3 queue RabbitMQ trước → chờ `0.2s` → `TRUNCATE ... RESTART IDENTITY` cả 2 CSDL) nên chạy độc lập theo bất kỳ thứ tự nào và chỉ dùng **thư viện chuẩn Python** (trừ `plot_charts.py` dùng `matplotlib`).

---

## 3. Quy ước Tệp trong Mỗi Thư mục

| Tệp | Nội dung |
| :--- | :--- |
| `README.md` | Mục tiêu, lệnh tái lập, bảng kết quả định lượng, kiểm toán `CHK`, nhận xét cho Chương 4/5 |
| `test{N}_*.csv` | Số liệu từng giao dịch: HTTP status, `request_id`, `sent_at` UTC `.mmmZ`, 4 chỉ số độ trễ |
| `summary_*.json` | Thống kê tổng hợp `avg`, `min`, `max`, `p50`, `p95`, `success_rate` (Kịch bản 1 & 4) |
| `rabbitmq_queue_state.csv` | Bộ đếm `Ready / Unacked / Consumers` của 3 queue tại từng pha (Kịch bản 2, 3, 7) |
| `tuition_invoices_*.csv` | Ảnh chụp bảng hóa đơn đối chứng `2` dòng trùng vs `1` dòng duy nhất / `5` dòng hợp lệ (KB 5, 6, 7) |
| `finance_processing_logs_*.csv` | Nhật ký `action_result` / `redelivered` / `idempotency_enabled` (Kịch bản 5, 6, 7) |
| `tuition_dlq_messages.json` | Nội dung payload gốc và header `x-death` trong `tuition.dlq` (Kịch bản 7) |
| `*.jsonl` | Nhật ký NDJSON nguyên bản từ container (`2.129` dòng hợp lệ 100%, gắn `request_id`) |

---

## 4. Biên bản Kiểm toán Chéo & Đóng băng Dữ liệu (`G4-13`)

1. **Chuẩn hóa UTC & Độ trễ không âm (`CHK-08`):** Kiểm toán tự động `549/549` dòng trên cả 8 tệp `test*.csv` đạt 100% định dạng `YYYY-MM-DDTHH:MM:SS.mmmZ`; toàn bộ 4 chỉ số `api_response_time_ms`, `queue_wait_time_ms`, `processing_time_ms`, `e2e_latency_ms` đều `>= 0.0`; ở nhánh `SYNC` hoàn tất (`COMPLETED`), 100% dòng thỏa quy ước `e2e_latency_ms == api_response_time_ms` trên cả Kịch bản 1, 2, 4 và 8.
2. **Truy vết Correlation ID đầu-cuối (`CHK-14`):** `request_id` khớp 1–1 tuyệt đối giữa `test{N}_*.csv` ↔ `finance_processing_logs_*.csv` ↔ `tuition_invoices_*.csv` ↔ `tuition_dlq_messages.json` ↔ `2.129` dòng log NDJSON container (`0` dòng JSON lỗi cú pháp).
3. **Tính đối chứng khoa học chéo kịch bản:**
   - Kịch bản 5 (`72a7b1ff-...`: `2` hóa đơn `#1, #2`, `19.800.000 đ`) và Kịch bản 6 (`e1a4a62f-...`: `1` hóa đơn `#1`, `9.900.000 đ`, `DUPLICATE_SKIPPED`) chạy trên cùng cơ chế `os._exit(1)` trước ACK (`not redelivered`, `CHK-07`), chỉ đổi duy nhất cờ `idempotency_enabled` (`CHK-01`).
   - Kịch bản 2 (`Finance` tắt → `Async` sống `10/10`, `Sync` chết `0/10`) và Kịch bản 8 (`RabbitMQ` tắt → `Async` `503` `5/5`, `Sync` sống `2/2`) đối xứng hai chiều, chứng minh khách quan cả ưu thế lẫn điểm lỗi đơn (*SPOF*) của Broker khi chưa có *Transactional Outbox*.
4. **Đồng bộ 100% với Báo cáo & Trực quan hóa:** Toàn bộ 5 biểu đồ trong [`charts/`](./charts/) và hình nhật ký [`scenario8_publish_failed_log.svg`](./scenario8_broker_failure/scenario8_publish_failed_log.svg) được sinh trực tiếp từ chính bộ CSV/JSONL đã đóng băng này.
