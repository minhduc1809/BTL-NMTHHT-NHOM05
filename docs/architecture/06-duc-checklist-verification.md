# BIÊN BẢN KIỂM CHỨNG CHECKLIST KỸ THUẬT & BẪY DEMO — PHẦN CỦA ĐỨC

> **Người kiểm chứng:** Đức  
> **Phạm vi:** Toàn bộ **5 hạng mục Checklist (`CHK-04`, `CHK-06`, `CHK-12`, `CHK-13`, `CHK-15`)** được phân công cho Đức trong [KE_HOACH.md](../../KE_HOACH.md)  
> **Bộ kiểm thử tự động thực thi:** [test_duc_checklists.py](../../tests/integration/test_duc_checklists.py) & [test_monitor_and_e2e.py](../../tests/integration/test_monitor_and_e2e.py)

---

## 1. Kết quả Kiểm chứng Tự động (5/5 PASS)

Lệnh chạy tái lập trên máy local (chỉ dùng Python + thư viện đã cài, không cần chỉnh sửa code):

```bash
python tests/integration/test_duc_checklists.py -v
```

| Mã chuẩn | Hạng mục | Tiêu chí kiểm chứng thực tế | Bằng chứng & Mã nguồn | Kết quả |
| :---: | :--- | :--- | :--- | :---: |
| **`CHK-04`** | Dashboard Fallback (Góp ý #4) | `MONITOR_UPSTREAM_TIMEOUT_SEC == 0.4`; giả lập `httpx.ReadTimeout` từ `finance-api` → `/monitor/overview` vẫn trả **`HTTP 200`**, `finance_online: false`, `academic_online: true`, giữ nguyên `sent_at` UTC `.mmmZ` và `rabbitmq.ready = 10`; Dashboard `app.js` auto-poll `1000ms`. | [monitor.py](../../academic-service/app/routers/monitor.py), [app.js](../../academic-service/static/dashboard/app.js), `test_chk04_*` (`OK`) | ✅ **PASS** |
| **`CHK-06`** | Chốt Tech Stack (Góp ý #6) | `academic-service/app/main.py` tự sinh đặc tả **OpenAPI 3.x** gồm đủ 9 route (`/health`, `/academic/*`, `/monitor/*`); `GET /` phục vụ tĩnh [index.html](../../academic-service/static/dashboard/index.html) (`200 OK`, `text/html`, Tailwind CDN + `/app.js`), **0 lời gọi cross-origin** tới `:8002` trong `app.js` (không CORS). | [main.py](../../academic-service/app/main.py), [index.html](../../academic-service/static/dashboard/index.html), `test_chk06_*` (`OK`) | ✅ **PASS** |
| **`CHK-12`** | Reset 1-Click & CSV (Bổ sung #6) | `POST /monitor/reset` xóa `academic_db`, gọi `POST /api/reset` phía Finance, gửi `DELETE .../contents` purge đủ 3 queue (`tuition.queue`, `tuition.retry`, `tuition.dlq`) trả `warnings == []`; đối chiếu [definitions.json](../../infra/rabbitmq/definitions.json) xác nhận `tuition_app` có quyền `read: ^tuition\..*`; `GET /monitor/export.csv` stream UTF-8 chuẩn UTC `.mmmZ` đủ 4 chỉ số; UI có đủ nút Reset & Xuất CSV. | [monitor.py](../../academic-service/app/routers/monitor.py), [definitions.json](../../infra/rabbitmq/definitions.json), `test_chk12_*` (`OK`) | ✅ **PASS** |
| **`CHK-13`** | Sync Retry công bằng (Bổ sung #7) | Gọi trực tiếp `send_tuition_sync`: (1) `retry_enabled=False` khi Finance down → gọi đúng **1 lần**, `retry_count=0`, trả `503 CONNECTION_REFUSED`; (2) `retry_enabled=True, max_retries=2` khi Finance down → gọi đúng **3 lần** (`1 + 2 retry`), vẫn trả `503` (chứng minh không vượt qua được downtime kéo dài); (3) HTTP `400` → **không retry** (`1` lần). Dashboard có công tắc `sw-sync-retry`; [run_benchmark.py](../../scripts/benchmark/run_benchmark.py) có đủ pha `1_spike_sync_no_retry` & `2_spike_sync_retry_2x`. | [sync_client.py](../../academic-service/app/sync_client.py), [run_benchmark.py](../../scripts/benchmark/run_benchmark.py), `test_chk13_*` (`OK`) | ✅ **PASS** |
| **`CHK-15`** | Ma trận đề & Pytest (Bổ sung #9) | [05-design-freeze-and-requirement-matrix.md](./05-design-freeze-and-requirement-matrix.md) (`G1-10`) đối chiếu đủ `R01` → `R11` và `CHK-01` → `CHK-15`; thư mục `tests/integration/` có đủ 6 bộ test (`test_finance_api_contracts`, `test_finance_hardening`, `test_finance_sync_audit`, `test_rabbitmq_definitions`, `test_monitor_and_e2e`, `test_duc_checklists`). | [05-design-freeze-and-requirement-matrix.md](./05-design-freeze-and-requirement-matrix.md), `tests/integration/`, `test_chk15_*` (`OK`) | ✅ **PASS** |

---

## 2. Kết quả chạy tổng hợp Contract Tests trên máy local (05/12/2026)

- `tests/integration/test_duc_checklists.py`: **5 passed, 0 failed** (`0.462s`).
- `tests/integration/test_monitor_and_e2e.py` (offline contracts): **5 passed, 0 failed** (3 test E2E live tự động skip khi Docker Desktop tắt).
- `tests/integration/test_finance_api_contracts.py` & `test_rabbitmq_definitions.py`: **8 passed, 0 failed**.
- **Tổng offline suite đã xác thực:** **18/18 PASS, 0 FAIL**.

---

## 3. Các bước nghiệm thu Live trên Docker Desktop (sau khi bật Docker)

Để khép kín 100% thực nghiệm định lượng và các mục liên kết sang GĐ4/GĐ5/GĐ6 (`G2-07`, `G3-15` live E2E, `G4-04`, `G4-07`, `G4-12`):
1. `./scripts/check_env.sh --up` *(xác nhận 6/6 container `healthy` — chốt `G2-07`)*
2. `pytest -v tests/integration/` *(chạy đủ 100% kể cả 3 live E2E tests — chốt `G3-15`)*
3. `python scripts/benchmark/run_benchmark.py --scenario all` *(thu số liệu thật Kịch bản 1 & 4 — chốt `G4-04`, `G4-07`)*
4. `python scripts/benchmark/plot_charts.py` *(xuất 5 biểu đồ PNG 300 DPI — chốt `G4-12`)*
5. Nhắc Linh chạy lại `python scripts/export_openapi.py` để cập nhật 5 route `/monitor/*` mới vào [openapi-academic.yaml](../openapi/openapi-academic.yaml).
