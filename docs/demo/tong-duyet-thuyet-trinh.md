# KỊCH BẢN TỔNG DUYỆT THUYẾT TRÌNH, LIVE DEMO & HỎI ĐÁP CHÉO (G6-06)

- **Học phần:** Nhập môn Tích hợp Hệ thống (PTIT)
- **Đề tài:** Chủ đề 06 — *So sánh tích hợp đồng bộ (REST API) và bất đồng bộ (RabbitMQ) thông qua Middleware*
- **Nhóm thực hiện:** Nhóm 05 (**Linh**, **Phúc**, **Đức**)
- **Tài liệu liên kết:**
  - Slide trình chiếu (18 slides): [`docs/slides/Slide_Bao_Ve_Nhom05_ChuDe06.pptx`](../slides/Slide_Bao_Ve_Nhom05_ChuDe06.pptx)
  - Kịch bản Live Demo chi tiết: [`docs/demo/demo-script.md`](./demo-script.md)
  - Ngân hàng 20 câu hỏi phản biện: [`docs/demo/QA-phan-bien.md`](./QA-phan-bien.md)
  - Báo cáo hoàn chỉnh: [`docs/report/BAO_CAO_HOAN_CHINH_NHOM05_CHU_DE_06.pdf`](../report/BAO_CAO_HOAN_CHINH_NHOM05_CHU_DE_06.pdf)

---

## 1. Phân bổ tổng thời lượng bảo vệ (21 phút trình bày + 10 phút Q&A)

| Giai đoạn | Thời lượng | Người phụ trách chính | Mục tiêu cốt lõi |
| :--- | :---: | :--- | :--- |
| **Phần A: Thuyết trình 18 Slide** | **15,0 phút** | Đức (5,0p) · Linh (4,5p) · Phúc (5,5p) | Trình bày mạch lạc từ bài toán → kiến trúc → thực nghiệm 8 kịch bản → thảo luận Production |
| **Phần B: Live Demo trực tiếp** | **6,0 phút** | Phúc (điều khiển chính) + Đức (giải thích Dashboard) + Linh (bấm lệnh Docker) | Trình diễn sống 4 màn đối chứng trên 6 containers (`:8001` & `:15672`) |
| **Phần C: Q&A Phản biện** | **~10,0 phút** | Cả 3 thành viên (theo ma trận chéo mục 4) | Trả lời thẳng trọng tâm, dẫn chứng bằng số liệu thực đo và dòng code thực tế |

---

## 2. Kịch bản chạy giờ chi tiết 18 Slide & Câu chuyển giao (Handoff)

| Mốc giờ | Slide | Người nói | Trọng tâm cần nhấn mạnh | Câu chuyển giao sang thành viên kế tiếp |
| :---: | :---: | :---: | :--- | :--- |
| `00:00 – 00:30` | **1** | **Đức** | Giới thiệu Nhóm 05, Chủ đề 06, quy mô 6 container / 8 kịch bản / 549 giao dịch / 42/42 test PASS. | *"Để thấy rõ lý do nhóm chọn bài toán Academic sang Finance, mời thầy/cô xem Slide 2."* |
| `00:30 – 01:15` | **2** | **Đức** | 3 điểm nghẽn của REST trực tiếp (Temporal Coupling, Burst Traffic, Cascading Failure) và mục tiêu đo đối chứng khách quan. | — |
| `01:15 – 02:00` | **3** | **Đức** | 6 trục lý thuyết khác biệt giữa REST và RabbitMQ (nhấn mạnh: không mô hình nào tốt tuyệt đối). | *"Từ cơ sở lý thuyết này, mời bạn **Linh** trình bày kiến trúc hệ thống thực nghiệm 6 container."* |
| `02:00 – 03:00` | **4** | **Linh** | Sơ đồ 6 containers, nguyên tắc Database-per-Service, tách `finance-api` và `finance-consumer` nhưng gọi chung 1 hàm lõi `process_tuition_request()`. | *"Tiếp theo, bạn **Phúc** sẽ phân tích thiết kế RabbitMQ Topology đảm bảo không mất tin."* |
| `03:00 – 04:00` | **5** | **Phúc** | Topology 2 Exchange – 3 Queue (`definitions.json`) và 5 chốt chặn bền vững (Nodename cố định, Publisher Confirms, Manual ACK `prefetch=1`, Idempotency, Retry có biên + DLQ). | *"Để đo đạc công bằng và giám sát không bị treo khi tắt dịch vụ, mời bạn **Linh** tiếp tục Slide 6."* |
| `04:00 – 05:00` | **6** | **Linh** | Hợp đồng Pydantic v2/OpenAPI 3.1, 5 mốc UTC → 4 chỉ số độ trễ, tách `processed_requests` (không đặt `UNIQUE` trên `tuition_invoices`), Monitor `0,4s` Fallback và Reset chờ `unacked == 0`. | *"Mời bạn **Đức** trình bày kết quả thực nghiệm 8 kịch bản và các biểu đồ đo đạc."* |
| `05:00 – 05:45` | **7** | **Đức** | Toàn cảnh 8 kịch bản đối chứng (549 giao dịch có CSV lưu vết 1–1). | — |
| `05:45 – 06:30` | **8** | **Đức** | **KB1 Baseline:** Async API nhanh gấp **19,2×** (`16,71 ms` vs `320,31 ms`); phí E2E qua Broker chỉ `+11 ms`. | — |
| `06:30 – 07:30` | **9** | **Đức** | **KB4 Burst (150 req / 50 concurrent) — Biểu đồ 1 & 2:** Async API P50 nhanh gấp **117×** (`25,1 ms` vs `2.949,4 ms`), nhưng E2E P50 kéo dài `24,5s` do 1 consumer đơn lẻ (cần scale ngang). | *"Tiếp theo, mời bạn **Phúc** phân tích các kịch bản chịu lỗi Downstream và sự cố Consumer."* |
| `07:30 – 08:30` | **10** | **Phúc** | **KB2 (Finance Down) & KB3 (Slow 3.500ms) — Biểu đồ 3 & 4:** Sync lỗi 100% (`503`/`504`); Async nhận 100% và tự xả sạch khi khôi phục. | — |
| `08:30 – 09:30` | **11** | **Phúc** | **KB5 vs KB6 (Crash trước ACK):** Sơ đồ tuần tự chứng minh `At-least-once` sinh 2 hóa đơn khi tắt Idempotency và chặn trùng (`DUPLICATE_SKIPPED`) khi bật. | *"Mời bạn **Đức** chốt lại định lượng tác động Idempotency trên Biểu đồ 5."* |
| `09:30 – 10:15` | **12** | **Đức** | **Biểu đồ 5:** Định lượng 200% hóa đơn trùng (KB5) vs 1 hóa đơn duy nhất (KB6); giải thích trade-off chọn PostgreSQL `ON CONFLICT` thay vì Redis `SET NX`. | *"Mời bạn **Phúc** trình bày Kịch bản 7 về Poison Message và giải pháp Production."* |
| `10:15 – 11:00` | **13** | **Phúc** | **KB7 Poison Message:** 2 tin lỗi (`credits=0`, `amount<0`) vào thẳng `tuition.dlq` (`x-death`), 5 đơn hợp lệ vẫn chạy thông (`~107 ms`); lỗi tạm thời đi qua `tuition.retry` tối đa 3 vòng. | — |
| `11:00 – 12:00` | **14** | **Phúc** | **Thảo luận Production:** Khắc phục Dual-Write bằng **Transactional Outbox Pattern** và nâng cấp HA bằng **Quorum Queues** (Raft 3–5 node) + Competing Consumers. | *"Để giữ góc nhìn khách quan, mời bạn **Linh** trình bày Kịch bản 8 khi chính RabbitMQ gặp sự cố."* |
| `12:00 – 13:00` | **15** | **Linh** | **KB8 Broker Failure (SPOF):** Dừng RabbitMQ → 5/5 Async trả `503 PUBLISH_FAILED` (không nuốt lỗi nhờ Publisher Confirms), trong khi 2/2 Sync vẫn `200 OK` (`325,75 ms`). Bật lại RabbitMQ tự hồi phục ngay. | *"Mời bạn **Phúc** tổng hợp Ma trận quyết định kiến trúc và giới thiệu phần Live Demo."* |
| `13:00 – 13:45` | **16** | **Phúc** | **Ma trận quyết định:** Khi nào chọn REST Sync, RabbitMQ Async hay Hybrid (khuyến nghị Hybrid cho bài toán Academic ↔ Finance). | — |
| `13:45 – 14:15` | **17** | **Phúc** | Giới thiệu nhanh 4 màn Live Demo 6 phút sắp thực hiện trực tiếp. | *"Trước khi vào Live Demo, mời bạn **Linh** tóm lược Kết luận ở Slide 18 (hoặc chạy Live Demo ngay sau Slide 17 rồi quay lại Slide 18 chốt hạ)."* |
| `14:15 – 15:00` | **18** | **Linh** | Tóm tắt 4 kết quả đạt được, thừa nhận thẳng hạn chế đơn node, hướng phát triển và mở phần Q&A. | *"Nhóm 05 xin cảm ơn và sẵn sàng trình diễn Live Demo / trả lời câu hỏi của thầy/cô."* |

---

## 3. Điều phối Live Demo 6 phút (Phối hợp 3 người không chết sân khấu)

Thực hiện đúng trình tự 4 màn trong [`docs/demo/demo-script.md`](./demo-script.md):

| Màn | Thời lượng | Thao tác trên màn hình (`Phúc` / `Linh`) | Thuyết minh trực tiếp (`Đức` / `Phúc`) |
| :---: | :---: | :--- | :--- |
| **Màn 1** | `1,5 phút` | Bấm **Reset sạch**, giữ `delay=300ms`, gửi 1 đơn **SYNC** và 1 đơn **ASYNC** trên Dashboard `:8001`. | Chỉ trực tiếp cột `API Response Time` (~320ms vs ~17ms) và `request_id` trùng khớp giữa Academic & Finance. |
| **Màn 2** | `1,5 phút` | `Linh` chạy `docker stop btl_finance_api btl_finance_consumer` → `Phúc` gửi 1 SYNC + 2 ASYNC → mở tab RabbitMQ `:15672` cho thấy `tuition.queue Ready = 2` → chạy `docker start ...`. | Nhấn mạnh Dashboard không bị treo (`finance_online: false` trong `0,4s`), Sync báo `503` đỏ, Async tự chuyển sang `PROCESSED` sau khi bật lại. |
| **Màn 3** | `1,5 phút` | Bật `simulate_crash_before_ack = ON`, tắt `idempotency_enabled = OFF` → gửi 1 ASYNC (thấy 2 hóa đơn trùng). Bật lại `idempotency_enabled = ON` → gửi 1 ASYNC (thấy 1 hóa đơn + `DUPLICATE_SKIPPED`). | Giải thích cơ chế `os._exit(1)` trước `basic.ack` và khóa `processed_requests`. |
| **Màn 4** | `1,5 phút` | Gửi 1 đơn ASYNC với `credits = 0` → mở tab RabbitMQ chỉ vào `tuition.dlq` (`Ready = 1`), gửi thêm 1 đơn hợp lệ vẫn xanh → bấm nút **Export CSV**. | Khẳng định luồng chính không bị nghẽn và file CSV tự động đính kèm cột `warnings` + chống CSV Formula Injection. |

> **Quy tắc dự phòng 10 giây:** Nếu máy chiếu hoặc Docker gặp sự cố không khắc phục được trong quá trình demo quá **15 giây**, `Phúc` lập tức mở video dự phòng `docs/demo/demo-backup.mp4` (`G6-03`) và cả nhóm tiếp tục thuyết minh trực tiếp trên video.

---

## 4. Ma trận luyện hỏi chéo 20 câu phản biện (Bắt buộc nắm chéo mảng)

Dựa trên 20 câu đã biên soạn chi tiết trong [`docs/demo/QA-phan-bien.md`](./QA-phan-bien.md), mỗi thành viên phải trả lời được **cả phần mình lẫn phần dự phòng**:

| Nhóm câu hỏi (`QA-phan-bien.md`) | Trả lời chính | Dự phòng chéo mảng | Kiến thức cốt lõi bắt buộc cả 3 người đều thuộc |
| :--- | :---: | :---: | :--- |
| **Câu 1–7:** Kiến trúc 6 container, `UNIQUE(request_id)` (`CHK-01`), chuẩn hóa UTC, `sync_retry`, Broker SPOF (KB8), Outbox/Quorum | **Linh** | **Phúc** / **Đức** | Tại sao không đặt `UNIQUE` trên `tuition_invoices`; KB8 Sync vẫn `200 OK` (`325,75 ms`) khi RabbitMQ tắt. |
| **Câu 8–14:** RabbitMQ Persistence (`CHK-02`), Manual ACK & `prefetch=1`, At-least-once vs Idempotency, PostgreSQL vs Redis, `x-death` Retry/DLQ, 2PC vs Outbox | **Phúc** | **Linh** / **Đức** | Chuỗi 3 chốt chống mất tin (`durable=true`, `delivery_mode=2`, `RABBITMQ_NODENAME` cố định); `nack(requeue=False)` cho Poison Message. |
| **Câu 15–20:** Monitor `0,4s` Fallback, thứ tự `POST /monitor/reset` (`purge` → poll `unacked==0` → `TRUNCATE`), bảo mật `MONITOR_RESET_TOKEN` + CSV `warnings`, phương pháp benchmark KB1/KB4, ý nghĩa E2E P50 `24,5s`, bằng chứng kiểm thử `42/42` | **Đức** | **Linh** / **Phúc** | Reset phải đợi `messages_unacknowledged == 0` (timeout `3s`) mới truncate DB; KB4 API P50 nhanh `117×` nhưng E2E cần scale consumer. |

---

## 5. Checklist kỹ thuật 15 phút trước giờ bảo vệ

- [ ] **1. Khởi động & kiểm tra 6 containers:**
  ```bash
  docker compose up -d
  bash scripts/check_env.sh --timeout 120   # Phải đạt 18/18 PASS
  ```
- [ ] **2. Chạy kiểm chứng nhanh Live E2E (tùy chọn trước khi vào phòng):**
  ```bash
  LIVE_E2E=1 pytest -q                      # Phải đạt 42/42 PASS
  ```
- [ ] **3. Mở sẵn 3 cửa sổ cần thiết (tắt thông báo hệ thống / Do Not Disturb):**
  - Tab 1: Demo Dashboard `http://localhost:8001` (đã bấm **Reset sạch** trước khi bắt đầu).
  - Tab 2: RabbitMQ Management UI `http://localhost:15672` (đã đăng nhập sẵn, mở tab **Queues and Streams**).
  - Cửa sổ 3: Terminal chuẩn bị sẵn lệnh `docker stop btl_finance_api btl_finance_consumer` & `docker start btl_finance_api btl_finance_consumer` (chỉ cần bấm phím mũi tên lên).
- [ ] **4. Chuẩn bị tệp trình chiếu & dự phòng:**
  - Mở sẵn `docs/slides/Slide_Bao_Ve_Nhom05_ChuDe06.pptx` ở chế độ Presenter View (hiện Speaker Notes).
  - Sẵn sàng file `docs/demo/demo-backup.mp4` và bản PDF `docs/report/BAO_CAO_HOAN_CHINH_NHOM05_CHU_DE_06.pdf` trong cùng thư mục.
- [ ] **5. Tổng duyệt thực tế 1 vòng bấm giờ:** Kiểm tra tổng thời gian Slide không vượt quá `15:30` và Live Demo không vượt quá `06:00`.
