# QUY ƯỚC GIT & QUY TẮC LÀM VIỆC NHÓM (NHÓM 05 — CHỦ ĐỀ 06)

Tài liệu này quy định bắt buộc về **quy ước nhánh (Branching)**, **thông điệp commit (Conventional Commits)**, **luồng Review/Merge**, và **ranh giới trách nhiệm** giữa 3 thành viên (**Linh**, **Phúc**, **Đức**) nhằm đảm bảo mã nguồn sạch, không xung đột và bám sát [KE_HOACH.md](./KE_HOACH.md).

---

## 1. Quy tắc bảo vệ nhánh & Chiến lược Branching

### 1.1. Quy tắc tối thượng cho nhánh `main`
- **CẤM push/commit trực tiếp lên `main`** đối với mọi thay đổi tính năng, hạ tầng, tài liệu hay sửa lỗi (chỉ commit gốc khởi tạo được phép trực tiếp trên `main`).
- Nhánh `main` phải luôn ở trạng thái **sạch và chạy được** (`docker compose up -d` và `pytest` pass sau khi hoàn tất GĐ2/GĐ3).
- Mọi công việc đều phải **checkout nhánh riêng từ `main`**, hoàn thiện, tự kiểm tra và **merge vào `main` bằng `--no-ff`** (hoặc Pull Request trên GitHub) để lưu dấu vết lịch sử rõ ràng theo từng mã công việc (`G1-01` → `G6-06`).

### 1.2. Quy ước đặt tên nhánh
Định dạng chuẩn (chữ thường, dùng dấu gạch ngang `-`, gắn mã công việc trong `KE_HOACH.md`):

```text
<type>/<task-id>-<short-kebab-description>
```

| Prefix `<type>` | Mục đích sử dụng | Ví dụ chuẩn |
| :--- | :--- | :--- |
| `feat/` | Tính năng mới (API, Consumer, Dashboard, Benchmark) | `feat/g3-02-academic-sync-rest` |
| `fix/` | Sửa lỗi logic, lỗi cấu hình, lỗi demo | `fix/g3-10-crash-before-ack-loop` |
| `infra/` | Hạ tầng Docker Compose, Dockerfile, DB init, RabbitMQ config | `infra/g2-02-docker-compose-6-containers` |
| `docs/` | Tài liệu lý thuyết, đặc tả API/Topology, báo cáo, slide, kế hoạch | `docs/g1-02-middleware-sync-async-theory` |
| `test/` | Kiểm thử tích hợp (`pytest`), smoke test, kịch bản benchmark | `test/g3-15-integration-pytest` |
| `chore/` | Khởi tạo repo, cấu trúc thư mục, rules, dọn dẹp đóng gói | `chore/g1-01-tech-stack-git-convention` |

### 1.3. Luồng thao tác Git chuẩn hàng ngày

```bash
# 1. Cập nhật main mới nhất
git checkout main
git pull origin main

# 2. Tạo nhánh mới đúng mã công việc
git checkout -b feat/g3-12-monitor-overview-api

# 3. Code và commit chia nhỏ theo từng bước logic
git add <files>
git commit -m "feat(monitor): add /monitor/overview with 0.4s timeout fallback"

# 4. Đồng bộ lại main trước khi merge (nếu main có commit mới)
git fetch origin
git rebase origin/main

# 5. Merge về main (local dùng --no-ff; trên GitHub mở PR và đợi Reviewer duyệt)
git checkout main
git merge --no-ff feat/g3-12-monitor-overview-api -m "Merge branch 'feat/g3-12-monitor-overview-api'"
git push origin main
```

---

## 2. Quy ước Commit (Conventional Commits)

Mọi commit message bắt buộc tuân theo định dạng:

```text
<type>(<scope>): <subject>

[optional body]
[optional footer: Refs Gx-yy, CHK-zz]
```

### 2.1. Danh sách `<type>` hợp lệ
- `feat`: Thêm tính năng mới (endpoint, consumer, dashboard widget, benchmark script).
- `fix`: Sửa lỗi (bug fix).
- `infra`: Thay đổi Docker, RabbitMQ config, DB init scripts, CI/healthcheck.
- `docs`: Cập nhật tài liệu, README, lý thuyết, sơ đồ, báo cáo, `KE_HOACH.md`.
- `test`: Thêm hoặc sửa test (`pytest`, smoke test).
- `refactor`: Tái cấu trúc code không đổi hành vi.
- `chore`: Cấu hình repo, `.gitignore`, `.editorconfig`, cấu trúc thư mục, dọn dẹp.

### 2.2. Danh sách `<scope>` chuẩn của dự án
`init`, `git`, `plan`, `theory`, `monorepo`, `docker`, `rabbitmq`, `db`, `academic`, `finance-api`, `finance-consumer`, `monitor`, `dashboard`, `benchmark`, `report`, `slides`, `demo`.

### 2.3. Quy tắc viết `<subject>`
- Viết bằng **tiếng Anh ngắn gọn** (dưới 72 ký tự), dùng động từ nguyên mẫu (imperative mood: `add`, `fix`, `update`, `remove`), không dấu chấm cuối câu.
- **Ví dụ ĐÚNG:**
  - `chore(g1-01): add git conventions, rules, and project README`
  - `docs(g1-02): add middleware and sync-async integration theory draft`
  - `feat(monitor): add /monitor/overview endpoint with graceful fallback`
- **Ví dụ SAI:**
  - `update code`
  - `fix bug abc xyz.`
  - `WIP`

---

## 3. Quy tắc Ranh giới Trách nhiệm & Review chéo

### 3.1. Không làm lấn phạm vi & tôn trọng phụ thuộc
1. **Ai phụ trách mã CV nào thì người đó sở hữu nhánh và PR của mã CV đó** theo đúng bảng phân công trong [KE_HOACH.md](./KE_HOACH.md).
2. **Không tự ý sửa code/file thuộc phạm vi người khác** khi chưa có sự đồng thuận hoặc PR review từ chủ sở hữu.
3. **Không làm trước phần phụ thuộc**: nếu đầu việc của mình cần schema, API contract, hoặc hạ tầng từ thành viên khác chưa merge vào `main`, phải chờ bản chốt (Design Freeze `G1-10` hoặc PR đã merge) thay vì tự bịa contract.

### 3.2. Quy tắc Review bắt buộc theo cặp trong `KE_HOACH.md`
Mỗi PR trước khi merge vào `main` cần được **Người hỗ trợ / Review** được chỉ định trong `KE_HOACH.md` kiểm tra ít nhất 3 điểm:
1. Đúng phạm vi đầu việc (`Gx-yy`) và không phá vỡ phần của người khác.
2. Không vi phạm các bẫy kỹ thuật trong **Checklist `CHK-01` → `CHK-15`** (ví dụ: không đặt `UNIQUE` cứng lên `tuition_invoices`, bắt buộc `TIMESTAMPTZ` UTC, bắt buộc `hostname: rabbitmq`, timeout `0.4s` cho `/monitor/overview`, kiểm tra `redelivered` chống crash-loop...).
3. File cấu hình/script dùng chuẩn kết thúc dòng **LF** (`.gitattributes`), không commit `.env`, `__pycache__`, file rác hoặc dữ liệu tạm.

---

## 4. Quy chuẩn Kỹ thuật Bắt buộc (Engineering Rules)

1. **Tech Stack cố định (`CHK-06`):**
   - Backend: Python 3.11+, FastAPI, `uvicorn`, `aio-pika`, `httpx`, `asyncpg` / SQLAlchemy Async, Pydantic v2.
   - Database: PostgreSQL (2 instance độc lập `academic-db` & `finance-db`).
   - Message Broker: RabbitMQ 3-management.
   - Frontend Dashboard: HTML5 + Tailwind CSS CDN + Vanilla JS phục vụ tĩnh từ `academic-service` (không dùng React/Node build pipeline, tránh CORS).
   - Testing & Visualization: `pytest`, Python `asyncio` benchmark, `matplotlib`.
2. **Múi giờ & Log chuẩn (`CHK-08`, `CHK-14`):**
   - Mọi cột thời gian trong PostgreSQL dùng `TIMESTAMPTZ` (UTC ISO-8601 độ chính xác mili-giây).
   - Mọi log ra `stdout` dùng JSON structured logging kèm `request_id` (UUID Correlation ID).
3. **Không commit bí mật (Secrets):**
   - Không bao giờ commit file `.env` chứa mật khẩu thật; chỉ commit `.env.example` với giá trị mẫu cho môi trường Docker local.
4. **Cập nhật tiến độ:**
   - Khi hoàn thành một mã công việc `Gx-yy` và merge vào `main`, cập nhật checkbox `[x]` và bảng thống kê trong [KE_HOACH.md](./KE_HOACH.md).
