# STORYBOARD QUAY VIDEO DEMO DỰ PHÒNG (`G6-03`)

> **Mã công việc:** `G6-03` | **Phụ trách:** Phúc | **Review:** Đức
> **Mục tiêu:** video **6–8 phút, 1080p**, có chú thích mốc sự kiện, dùng để chiếu thay live demo khi Docker / máy chiếu / máy cá nhân gặp sự cố.
> **Liên kết:** kịch bản nói & thao tác chi tiết ở [`demo-script.md`](./demo-script.md) — storyboard này chỉ bổ sung phần **quay**.

---

## 0. Thông số kỹ thuật bắt buộc

| Hạng mục | Yêu cầu |
| :--- | :--- |
| Độ phân giải / khung hình | **1920×1080**, 30 fps |
| Định dạng xuất | **MP4 / H.264**, audio AAC 48 kHz |
| Công cụ | OBS Studio (khuyến nghị) hoặc `Win + G` (Game Bar) |
| Vùng quay | Toàn màn hình 1 (Dashboard) + chuyển sang cửa sổ Terminal/RabbitMQ bằng `Alt + Tab` (không quay nhiều màn hình cùng lúc) |
| Zoom trình duyệt | **110–125 %** để chữ đọc được trên máy chiếu |
| Terminal | Font **≥ 16 pt**, nền tối, `cls` / `clear` trước khi quay, độ rộng ≥ 100 cột |
| Thời lượng | **6:30 – 7:30** (không quá 8 phút) |
| Dung lượng | Mục tiêu **< 150 MB**; nếu lớn hơn thì giảm bitrate ~4 Mbps hoặc để link Drive |

**Tắt trước khi quay:** Windows Focus Assist (không thông báo), Zalo/Telegram/Discord, email, mọi tab chứa tài khoản cá nhân. **Không quay** thanh địa chỉ có token, không mở `.env`, không để lộ mật khẩu trong terminal (dùng `history -c` / `Clear-History`).

---

## 1. Chuẩn bị 10 phút trước khi bấm Record

```bash
# 1) Hạ tầng
docker compose up -d --build
bash scripts/check_env.sh --timeout 90          # phải 6/6 healthy

# 2) Trạng thái mặc định để quay
curl -s -X PATCH localhost:8002/api/config -H 'Content-Type: application/json' \
  -d '{"artificial_delay_ms":300,"simulate_crash_before_ack":false,"idempotency_enabled":true}'
curl -s -X PATCH localhost:8001/academic/config -H 'Content-Type: application/json' -d '{"sync_retry_enabled":false}'

# 3) Dữ liệu sạch — CHỈ reset khi queue rỗng
docker exec rabbitmq rabbitmqctl -q list_queues name messages_ready
curl -s -X POST localhost:8001/monitor/reset | head -c 300
```

**Chuẩn bị cửa sổ:**
1. Chrome tab 1: `http://localhost:8001` (Dashboard, zoom 110 %).
2. Chrome tab 2: `http://localhost:15672` → tab **Queues** (để sẵn, chỉ `Alt+Tab` khi cần).
3. Terminal: đứng ở thư mục repo, đã chạy `docker compose ps` một lần cho nóng shell.
4. Bảng "số liệu phải khớp" (mục 7) in ra giấy hoặc để trên điện thoại — **không** mở trên màn hình đang quay.

---

## 2. Bảng phân cảnh (Scene sheet)

| # | Thời lượng | Màn hình | Thao tác | Kết quả **phải** thấy trên video | Chú thích overlay |
| :-: | :--- | :--- | :--- | :--- | :--- |
| **S1** | `0:00–0:20` | Dashboard | Không bấm gì, chỉ rê chuột qua 3 đèn + số Consumer | 3 đèn **xanh**, `Consumer = 1` | `6 container healthy · Academic ↔ Finance` |
| **S2** | `0:20–0:55` | Dashboard | Bấm **Gửi SYNC (REST)** 1 lần | Dòng `SYNC · 200 · COMPLETED`, `API ≈ 310 ms`, `Queue Wait = 0` | `Sync: client chờ Finance ghi xong` |
| **S3** | `0:55–1:25` | Dashboard | Bấm **Gửi ASYNC (MQ)** 1 lần | `ASYNC · 202 · QUEUED`, `API ≈ 4–9 ms`, `Queue Wait ≈ 300 ms` | `Async: xác nhận sau 5 ms` |
| **S4** | `1:25–2:00` | Dashboard | Bấm **Batch 20 Async** | 20 dòng mới; `Queue Wait` **tăng dần** theo hàng đợi | `prefetch=1 → hàng đợi xếp nối đuôi` |
| **S5** | `2:00–2:45` | Terminal → Dashboard | `docker compose stop finance-api finance-consumer` → chờ đèn Finance đỏ → bấm **Gửi SYNC (REST)** **1 lần** | `504 · TIMEOUT` sau **~3 s**, `error_code = FINANCE_TIMEOUT` | `Finance sập → Sync mất yêu cầu (504)` |
| **S6** | `2:45–3:20` | Dashboard → RabbitMQ UI | Bấm **Gửi ASYNC (MQ)** 10 lần → `Alt+Tab` sang tab Queues | `202 · QUEUED` (`≈ 5 ms`); `tuition.queue` **Ready = 10**, `Consumers = 0` | `Async vẫn nhận 10/10 · tin nằm trong queue` |
| **S7** | `3:20–4:00` | Terminal → Dashboard | `docker compose start finance-api finance-consumer` → để Dashboard tự cập nhật | `Ready: 10 → 0`; 10 dòng `PROCESSED` với `E2E ≈ 3,7–6,3 s` | `Bật lại Finance: 10/10 tự hoàn tất` |
| **S8** | `4:00–4:40` | Dashboard → RabbitMQ UI | Bấm **Bắn 2 Poison Test DLQ (Kịch bản 7)** **1 lần** → bấm **Gửi ASYNC (MQ)** 5 lần → tab Queues | `VALIDATION_REJECTED` ×2; 5 dòng `PROCESSED`; `tuition.dlq Ready = 2`, `retry = 0` | `Poison bị cách ly, tin hợp lệ vẫn xong` |
| **S9** | `4:40–5:40` | Dashboard | Bật **Crash-Before-ACK**, **TẮT Idempotency Lock** → **Gửi ASYNC (MQ)** 1 lần → panel hóa đơn: **Soi bảng** + **Tải lại** | Log `CRASH_BEFORE_ACK` → `PROCESSED` (`redelivered = true`); panel hiện **2 hóa đơn** cùng `request_id` | `At-least-once + không khóa = tính tiền 2 lần` |
| **S10** | `5:40–6:30` | Dashboard | **BẬT** lại **Idempotency Lock** → **Gửi ASYNC (MQ)** 1 lần → **Tải lại** panel hóa đơn | Log `CRASH_BEFORE_ACK` → **`DUPLICATE_SKIPPED`**; chỉ **1** hóa đơn | `Có khóa lũy đẳng = exactly-once nghiệp vụ` |
| **S11** | `6:30–7:00` | Dashboard → thư mục evidence | Tắt công tắc Crash; mở Explorer `docs/evidence/` (5 biểu đồ PNG) | 3 đèn xanh trở lại; 5 biểu đồ 300 DPI hiện ra | `549 giao dịch · 8 kịch bản · kiến trúc lai` |

> **Quy tắc nhịp:** mỗi cảnh **chỉ một hành động chính**, dừng 1–2 giây sau khi kết quả hiện ra để người xem kịp đọc. Không nói khi đang gõ lệnh.

---

## 3. Chú thích overlay theo mốc giây (dán khi hậu kỳ)

| Mốc | Nội dung chú thích |
| :--- | :--- |
| `00:12` | `6/6 container healthy · hai phân hệ tách biệt` |
| `00:40` | `SYNC 200 COMPLETED · API ≈ 310 ms · Queue Wait = 0` |
| `01:10` | `ASYNC 202 QUEUED · API ≈ 5 ms · xử lý ở hậu trường` |
| `01:45` | `Batch 20: Queue Wait tăng vì prefetch = 1` |
| `02:20` | `Finance tắt → đèn đỏ, Dashboard KHÔNG treo` |
| `02:40` | `SYNC 504 TIMEOUT sau 3 s · FINANCE_TIMEOUT` |
| `03:05` | `ASYNC vẫn 202 · tuition.queue Ready = 10` |
| `03:45` | `Khôi phục: 10/10 hóa đơn tự xong · không gửi lại` |
| `04:15` | `2 poison → tuition.dlq Ready = 2 · retry = 0` |
| `05:00` | `Crash trước ACK → Broker giao lại (redelivered=true)` |
| `05:25` | `Idempotency OFF → 2 hóa đơn · 19.800.000 đ` |
| `06:10` | `Idempotency ON → DUPLICATE_SKIPPED · 1 hóa đơn` |
| `06:50` | `549 giao dịch · 8 kịch bản · khuyến nghị kiến trúc lai` |

---

## 4. Cảnh quay bổ sung (B-roll) — dựng xen nếu thiếu nhịp

| Cảnh | Nguồn | Thời lượng | Dùng khi |
| :--- | :--- | :---: | :--- |
| 5 biểu đồ 300 DPI | `docs/evidence/charts/chart1..5*.png` | 3 s/ảnh | Đoạn kết, hoặc thay S4 |
| RabbitMQ UI chi tiết queue | `:15672` → Queues → `tuition.queue` → chi tiết | 5 s | Nhấn mạnh `Ready/Unacked/Consumers` |
| CSV evidence mở bằng Excel | `docs/evidence/scenario5_*/test5_*.csv` | 5 s | Khi giảng viên hỏi "số liệu ở đâu" |
| Truy vấn SQL đối chứng | `docker exec finance-db psql ...` | 8 s | Thay panel hóa đơn nếu UI bị lỗi |

---

## 5. Hậu kỳ

1. **Cắt**: bỏ đoạn gõ sai, bỏ thời gian chờ dài (`docker compose start` ~10 s, consumer restart ~2 s) bằng **tua 2×** — nhưng **giữ nguyên** đoạn `504` 3 giây vì đó là bằng chứng.
2. **Che dữ liệu nhạy cảm**: nếu lỡ lộ đường dẫn cá nhân hoặc token, làm mờ (blur) khung đó.
3. **Chú thích**: dán caption theo mục 3 (Clipchamp / CapCut / OBS).
4. **Xuất**: `docs/demo/demo_backup.mp4` (H.264, 1080p, ~4 Mbps).
5. **Kiểm tra**: phát lại toàn bộ một lượt trước khi đóng máy — không để phát hiện lỗi vào phút chót.

---

## 6. Checklist QA trước khi chốt video

- [ ] Đúng **1080p**, không giật, không vỡ chữ khi chiếu máy chiếu
- [ ] Tiếng nói rõ, không lẫn tiếng quạt/thông báo; nếu không tự tin giọng nói thì **chỉ dùng caption** + nhạc nền nhỏ
- [ ] Không lộ token, `.env`, tên tài khoản cá nhân
- [ ] **Số liệu trên video khớp mục 7** (sai một con số là mất điểm nhất quán với Chương 4)
- [ ] Thời lượng **≤ 8 phút**; tệp **< 150 MB**
- [ ] Thử mở trên **máy khác** hoặc điện thoại để chắc chắn không lỗi codec
- [ ] Đặt tên đúng `demo_backup.mp4` trong `docs/demo/`

---

## 7. Số liệu **phải khớp** (để caption không sai)

| Hạng mục | Giá trị đúng | Nguồn |
| :--- | :--- | :--- |
| Sync baseline API | `≈ 310 ms` (P50 `310,41`) | KB1 `scenario1_baseline/` |
| Async baseline API | `≈ 4–9 ms` (P50 `4,31`) | KB1 |
| Async queue wait khi 20 tin | `≈ 300 → 5.548 ms` | KB1 |
| Sync khi Finance tắt | `504`, `≈ 3005 ms/req`, tổng `30,06 s` cho 10 req | KB2 `scenario2_finance_downtime/` |
| Queue Ready khi Finance tắt | **`10`**, `Consumers = 0` | KB2 |
| Hồi phục | `10/10 PROCESSED`, `E2E ≈ 3.665–6.252 ms` | KB2 |
| DLQ | `Ready = 2`, `retry = 0`, 5 tin hợp lệ `invoice_id 1→5` | KB7 `scenario7_poison_dlq/` |
| Trùng khi Idempotency OFF | **2 hóa đơn**, tổng `19.800.000 đ` | KB5 `scenario5_idempotency_off/` |
| Idempotency ON | **1 hóa đơn** + `DUPLICATE_SKIPPED`, chi phí `0,779 ms` | KB6 `scenario6_idempotency_on/` |
| Tổng giao dịch toàn đồ án | **549** | Chương 4 / `docs/evidence/` |

---

## 8. Phương án khi quay bị lỗi

| Sự cố | Xử lý tại chỗ |
| :--- | :--- |
| Consumer crash không tự bật lại | Tắt **Crash-Before-ACK**, `docker compose start finance-consumer`, quay lại S9–S10 |
| `Ready` không tăng ở S6 | Kiểm tra `tuition.queue` đang rỗng trước S6; nếu không, stop consumer → Reset 1-Click → start |
| Reset ra bảng hóa đơn "bẩn" | Nguyên nhân: còn tin unacked lúc reset. Dừng `finance-consumer` → Reset → start → quay lại từ S1 |
| Dashboard đứng (không polling) | Bấm công tắc **Auto-poll 1s** hai lần; nếu vẫn đứng, `F5` rồi quay lại cảnh đó |
| Quên tắt Crash sau S10 | Tắt ngay và **quay lại S11**, đừng cắt sang cảnh khác khi công tắc còn bật |

---

## 9. Kết quả quay thực tế (đã hoàn thành)

Video đã được quay **tự động** bằng [`scripts/demo/record_demo.py`](../../scripts/demo/record_demo.py): script bật `ffmpeg` ghi màn hình, tự gọi API + `docker stop/start` theo đúng 11 cảnh dưới đây, rồi burn phụ đề và xuất file cuối.

| Thông số | Giá trị thực tế |
| :--- | :--- |
| File | [`demo_backup.mp4`](./demo_backup.mp4) |
| Độ phân giải / fps | **1920×1080 / 30 fps**, H.264 `yuv420p` |
| Thời lượng | **4 phút 48 giây** (286 s) |
| Dung lượng | **6,9 MB** |
| Phụ đề | **Có** (burn sẵn, tiếng Việt) + file rời [`demo_captions.srt`](./demo_captions.srt) |
| Mốc sự kiện | [`demo_recording_cues.json`](./demo_recording_cues.json) — 11 cue kèm `start_s`/`end_s` |

| Cảnh | Bắt đầu | Nội dung trên màn hình |
| :--- | :---: | :--- |
| S1 | `0:00` | 6 container healthy, 3 đèn xanh, `Consumer = 1` |
| S2 | `0:12` | `SYNC 200 COMPLETED`, API ≈ 310 ms, Queue Wait = 0 |
| S3 | `0:34` | `ASYNC 202 QUEUED`, API ≈ 5 ms |
| S4 | `0:56` | Batch 20 Async, `Queue Wait` tăng dần |
| S5 | `1:26` | `docker compose stop finance-*` → Finance **OFFLINE**, banner fallback, Sync `504` |
| S6 | `1:56` | 10 Async vẫn `202`, `tuition.queue Ready = 10` |
| S7 | `2:22` | Bật lại Finance → 10/10 `PROCESSED` |
| S8 | `2:56` | 2 poison → `tuition.dlq Ready = 2`, 5 tin hợp lệ `PROCESSED` |
| S9 | `3:24` | Crash-Before-ACK + Idempotency OFF → **+2 hóa đơn**, `Crash: 1` |
| S10 | `3:58` | Idempotency ON → `DUPLICATE_SKIPPED`, `Chặn lặp: 1` |
| S11 | `4:32` | Chốt: 549 giao dịch · 8 kịch bản |

**Cách quay lại khi cần** (video không có tiếng nói — thuyết minh trực tiếp khi chiếu):

```bash
# 1) Bật Docker + stack + Dashboard
docker compose up -d --build
start chrome --app=http://localhost:8001 --start-maximized

# 2) Quay tự động (~5 phút, không chạm máy)
python scripts/demo/record_demo.py            # -> demo_backup_clean.mp4 (không khoanh)
python scripts/demo/annotate_demo.py          # -> demo_backup.mp4 (có khoanh đỏ)
```

### Khoanh đỏ vùng cần chú ý (bản `demo_backup.mp4`)

Quy trình 2 bước, **không đặt toạ độ bằng mắt**:

```bash
python scripts/demo/detect_boxes.py    # dò khối UI trên chính frame -> demo_boxes.json
python scripts/demo/annotate_demo.py   # vẽ 23 khung đỏ theo toạ độ đã dò
```

[`detect_boxes.py`](../../scripts/demo/detect_boxes.py) lấy 3 frame cho mỗi cảnh rồi nhận diện:
**hàng đèn** (badge xanh/đỏ nhạt), **dải thẻ KPI** (khối trắng ở vùng trên), **bảng** (dòng tiêu đề có ≥ 8 cụm chữ = 8+ cột), **hai nút gửi** (màu xanh/cam), **banner** (vàng nhạt), **cột `Queue Wait`** (theo tỉ lệ trong bảng). Lấy hợp của 3 frame để khung phủ trọn cảnh.

| Cảnh | Vùng được khoanh |
| :--- | :--- |
| S1 | Hàng đèn trạng thái + dải 6 thẻ KPI |
| S2 | Hai nút **Gửi SYNC / Gửi ASYNC** + tiêu đề bảng & dòng kết quả đầu |
| S3 | Hai nút gửi + dòng `ASYNC 202 QUEUED` |
| S4 | Toàn bảng + **cột `Queue Wait`** (giá trị tăng `5426 → 3407 ms`) |
| S5 | Hàng đèn (Finance đỏ) + banner *Graceful Fallback* + dòng `504` |
| S6 | Dải KPI (`QUEUE READY = 10`) + vùng bảng các dòng `QUEUED` |
| S7 | Dải KPI (`READY → 0`) + dòng `PROCESSED` |
| S8 | Dải KPI (`DLQ = 2`) + vùng bảng chứa 2 dòng `VALIDATION_REJECTED` |
| S9 | Dải KPI (`HÓA ĐƠN`, `Crash: 1`) + dòng `REDELIVERED` |
| S10 | Dải KPI (`Chặn lặp: 1`) + dòng `DUPLICATE_SKIPPED` |
| S11 | Dải KPI tổng hợp + toàn bảng log |

> **Vì sao phải dò:** grid 6 thẻ KPI của Dashboard là *responsive* (5 thẻ hẹp + 1 thẻ rộng ở cảnh này, 6 thẻ đều ở cảnh khác) và banner fallback đẩy toàn bộ nội dung xuống ~40 px, nên toạ độ cố định luôn lệch ở một số cảnh. Toạ độ dò được lưu ở [`demo_boxes.json`](./demo_boxes.json) — muốn chỉnh tay thì sửa file đó rồi chạy lại `annotate_demo.py` (không cần quay lại).


> Lưu ý kỹ thuật: `gdigrab` phải khai báo `-video_size` đúng **độ phân giải vật lý** (máy này 2880×1800, Windows báo logic 2560×1440). Nếu bỏ tham số này, ffmpeg cắt mất một dải màn hình và video ra 1920×636 — script đã xử lý bằng `crop` + `scale` về đúng 1080p.

> Nếu một cảnh không thể quay đẹp sau **2 lần thử**: dùng **B-roll** (mục 4) với caption tương ứng thay vì tiếp tục thử — mục tiêu là có video hoàn chỉnh, không phải cảnh hoàn hảo.
