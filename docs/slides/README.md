# Slide Bảo vệ Bài tập lớn — Nhóm 05 (Chủ đề 06)

- **Mã công việc:** `G6-01`
- **Tệp trình chiếu:** [`Slide_Bao_Ve_Nhom05_ChuDe06.pptx`](./Slide_Bao_Ve_Nhom05_ChuDe06.pptx)
- **Script biên dịch:** [`scripts/build_slides.js`](../../scripts/build_slides.js)
- **Định dạng:** Widescreen 16:9 (`LAYOUT_WIDE`), **18 slides**, tích hợp **Logo PTIT** ở trang bìa, toàn bộ **5 biểu đồ 300-DPI**, sơ đồ kiến trúc/tuần tự và **Speaker Notes** cho từng slide.

## Phân bổ 18 Slide theo thành viên (15 phút thuyết trình + 6 phút Live Demo)

| Slide | Nội dung chính | Người trình bày | Thời lượng |
| :---: | :--- | :---: | :---: |
| 1 | Trang bìa (Logo PTIT, Chủ đề 06, Nhóm 05, tổng quan số liệu) | Đức | 0,5 phút |
| 2 | Bài toán thực tế Academic → Finance & Động lực nghiên cứu | Đức | 0,75 phút |
| 3 | Cơ sở lý thuyết: So sánh REST Đồng bộ vs RabbitMQ Bất đồng bộ | Đức | 0,75 phút |
| 4 | Kiến trúc tổng thể 6 Docker Containers (Database-per-Service) | Linh | 1,0 phút |
| 5 | RabbitMQ Topology 2 Exchange – 3 Queue & 5 chốt chặn bền vững | Phúc | 1,0 phút |
| 6 | Hợp đồng API, Idempotency Schema & Giám sát Fallback 0,4s | Linh | 1,0 phút |
| 7 | Phương pháp thực nghiệm & Bản đồ 8 Kịch bản (549 giao dịch) | Đức | 0,75 phút |
| 8 | Kịch bản 1 (Baseline 20 req): API P50 nhanh gấp ~72× (`4,31` vs `310,41 ms`) | Đức | 0,75 phút |
| 9 | Biểu đồ 1 & 2: API Response vs E2E & Phân rã Queue Wait / Processing | Đức | 1,0 phút |
| 10 | KB2 (Finance Down), KB3 (RabbitMQ Restart 10/10) & KB4 (Spike 150 req — Biểu đồ 3 & 4) | Phúc | 1,0 phút |
| 11 | Kịch bản 5 & 6 (Crash trước ACK & Đối chứng Idempotency) | Phúc | 1,0 phút |
| 12 | Biểu đồ 5: Định lượng trùng lặp & Trade-off PostgreSQL vs Redis | Đức | 0,75 phút |
| 13 | Kịch bản 7: Cách ly Poison Message sang `tuition.dlq` & Retry Queue | Phúc | 0,75 phút |
| 14 | Thảo luận chuyên sâu: Transactional Outbox & Quorum Queues | Phúc | 1,0 phút |
| 15 | Kịch bản 8 (Broker Failure / SPOF): Async `503`, Sync `200 OK` (`325,75 ms`) | Linh | 1,0 phút |
| 16 | Ma trận quyết định kiến trúc (REST Sync vs RabbitMQ Async vs Hybrid) | Phúc | 0,75 phút |
| 17 | Giới thiệu 4 màn Live Demo trực tiếp (6 phút) | Phúc | 0,5 phút |
| 18 | Kết luận, Hạn chế, Hướng phát triển & Q&A | Linh | 0,75 phút |

## Cách biên dịch lại bộ Slide

```powershell
# Cần cài đặt pptxgenjs (npm install pptxgenjs) và cung cấp đường dẫn ảnh PNG rasterized nếu có
node scripts/build_slides.js
```
