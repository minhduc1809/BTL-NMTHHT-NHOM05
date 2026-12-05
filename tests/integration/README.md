# Bộ Kiểm thử Tích hợp & Checklist Tự động (`G3-15`, `CHK-15`)

Thư mục `tests/integration/` bao gồm **hai lớp kiểm thử tách biệt** nhằm vừa chạy tức thời khi phát triển offline, vừa kiểm định toàn diện trên hệ thống 6 container Docker sống trước khi chạy benchmark và bảo vệ đồ án.

---

## 1. Phân loại các Tệp Kiểm thử

| Tệp kiểm thử | Phạm vi kiểm chứng | Số bài test | Yêu cầu Docker |
| :--- | :--- | :---: | :---: |
| `test_finance_api_contracts.py` | Hợp đồng REST API Finance (`/api/tuition`, `/api/config`, `/api/reset`) | 4 | Không |
| `test_finance_hardening.py` | Idempotency `processed_requests`, Retry `x-death`, Crash-before-ACK | 13 | Không |
| `test_finance_sync_audit.py` | Audit log nhánh Sync & chuẩn hóa thời gian | 3 | Không |
| `test_rabbitmq_definitions.py` | Quyền user `tuition_app` & cấu hình durable topology trong `definitions.json` | 4 | Không |
| `test_duc_checklists.py` | Kiểm toán 5 bẫy kỹ thuật `CHK-04`, `CHK-06`, `CHK-12`, `CHK-13`, `CHK-15` | 5 | Không |
| `test_monitor_and_e2e.py` *(nhóm Offline)* | `/monitor/overview` fallback 0.4s, thứ tự purge→reset, khóa `X-Monitor-Token`/Host guard, `X-Monitor-Warnings`, chống CSV formula injection, ánh xạ `retry_attempt` Async | 10 | Không |
| `test_monitor_and_e2e.py` *(nhóm `@pytest.mark.live`)* | E2E thực tế xuyên 6 container: Happy Path Sync/Async + CSV, Poison → `tuition.dlq`, Idempotency ON vs OFF | **3** | **Có (`6/6 healthy`)** |

- **Tổng số bài kiểm thử:** **42 bài** (**39 bài offline** + **3 bài `@pytest.mark.live`**).

---

## 2. Cách Chạy Kiểm thử Minh bạch (Không Silent Skip)

Cấu hình `pytest.ini` ở thư mục gốc đã bật sẵn `-rs` (luôn in rõ lý do nếu có test bị skip) và đăng ký marker `live`:

### Chế độ 1 — Chỉ chạy Offline (khi chưa bật Docker, `< 1 giây`)
```bash
pytest -m "not live"
```
Kết quả kỳ vọng: **`39 passed, 3 deselected`** (0 failed, 0 skipped).

### Chế độ 2 — Chạy Toàn bộ 42/42 kèm bắt buộc Docker sống (`LIVE_E2E=1`)
```bash
bash scripts/check_env.sh --up --timeout 120
LIVE_E2E=1 pytest -v
```
> **Lưu ý quan trọng:** Khi đặt `LIVE_E2E=1` (hoặc `REQUIRE_LIVE_STACK=1`), nếu bất kỳ container nào của cụm `academic-service` (`:8001`) / `finance-api` (`:8002`) chưa sẵn sàng, 3 bài `@pytest.mark.live` sẽ **FAIL ngay lập tức** (`pytest.fail`) thay vì skip âm thầm — bảo đảm con số **100% PASS (42/42)** phản ánh đúng kiểm thử đầu-cuối thật trên 6 container.
