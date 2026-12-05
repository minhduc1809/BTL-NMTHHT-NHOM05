# BÁO CÁO BÀI TẬP LỚN HỌC PHẦN NHẬP MÔN TÍCH HỢP HỆ THỐNG

- **Chủ đề 06:** *So sánh tích hợp đồng bộ (REST API) và bất đồng bộ (RabbitMQ) thông qua Middleware*
- **Bài toán thực nghiệm:** *Truyền yêu cầu tạo khoản học phí từ phân hệ Đào tạo (`Academic Service`) sang phân hệ Tài chính (`Finance Service`)*
- **Giảng viên hướng dẫn:** Nguyễn Huy Trung
- **Nhóm thực hiện:** **Nhóm 05** (Vũ Thị Diệu Linh – `B24DCCC181` · Đoàn Vũ Phúc – `B24DCCC226` · Trần Lê Minh Đức – `B24DCCC073`)
- **Quy mô thực nghiệm:** 6 Docker Containers · 8 Kịch bản đối chứng · 549 Giao dịch định lượng (`request_id` truy vết 1–1) · 42/42 Kiểm thử tự động đạt chuẩn

---

## TÓM TẮT

Báo cáo này trình bày nghiên cứu lý thuyết và đánh giá thực nghiệm đối chứng giữa hai mô hình tích hợp hệ thống phân tán phổ biến: tích hợp đồng bộ qua REST API và tích hợp bất đồng bộ qua Message-Oriented Middleware (RabbitMQ/AMQP), trên bài toán thực tế truyền yêu cầu tạo khoản học phí từ phân hệ Đào tạo (Academic Service) sang phân hệ Tài chính (Finance Service). Nhóm thực hiện xây dựng hạ tầng thực nghiệm gồm 6 Docker Containers độc lập (Python FastAPI, PostgreSQL 16, RabbitMQ 3.13) theo kiến trúc Database-per-Service, đồng bộ mốc thời gian UTC nhằm tách bạch 4 chỉ số độ trễ (API Response Time, Queue Wait Time, Processing Time, End-to-End Latency) qua 8 kịch bản đối chứng với 549 giao dịch có truy vết request_id 1–1 cùng 42/42 kiểm thử tự động đạt chuẩn. Kết quả thực nghiệm chứng minh tích hợp bất đồng bộ rút ngắn thời gian phản hồi API (trung vị P50) gấp ~72 lần ở tải cơ sở (4,31 ms so với 310,41 ms, độ trễ Finance 300 ms) và giữ độ trễ phản hồi P95 dưới tải đột biến 150 yêu cầu đồng thời chỉ 249,81 ms (P50 229,34 ms) — nhanh hơn 1,96 lần so với REST không retry (488,63 ms) và 4,90 lần so với REST bật sync_retry 2 lần (1.223,38 ms). Khi phân hệ Tài chính ngừng hoạt động (Kịch bản 2), REST thất bại 10/10 trong pha downtime trong khi RabbitMQ tiếp nhận và tự động xử lý hoàn tất 10/10 (100%); khi khởi động lại RabbitMQ ~20,6 giây (Kịch bản 3), cấu hình bền vững bảo toàn nguyên vẹn 10/10 thông điệp. Bên cạnh đó, thực nghiệm cũng định lượng khách quan các đánh đổi bắt buộc của kiến trúc hàng đợi: hiện tượng tạo 2 hóa đơn trùng theo ngữ nghĩa At-least-once khi consumer gặp sự cố trước bước ACK (triệt tiêu hoàn toàn bằng bảng khóa processed_requests nguyên tử với chi phí dưới 1 ms), cách ly Poison Message qua Dead Letter Queue (tuition.dlq), và rủi ro điểm lỗi đơn (SPOF) khi chính RabbitMQ ngừng hoạt động (5/5 Async trả 503 PUBLISH_FAILED trong khi 2/2 Sync vẫn hoàn tất 200 OK sau 325,75 ms). Từ đó, báo cáo đề xuất Ma trận quyết định lựa chọn kiến trúc (Sync, Async, Hybrid) cùng lộ trình nâng cấp Production với Transactional Outbox Pattern và Quorum Queues.

**Từ khóa:** *Tích hợp hệ thống (System Integration); REST API đồng bộ; RabbitMQ bất đồng bộ (MOM); Lũy đẳng (Idempotent Consumer); Chịu lỗi và Dead Letter Queue (DLQ).*

**Mã nguồn GitHub:** https://github.com/minhduc1809/BTL-NMTHHT-NHOM05 
**Video Demo dự phòng (Google Drive):** https://drive.google.com/drive/folders/1R75f07T4eyv-MnVAMmO7hXM0Plv3I5NM?usp=drive_link

## DANH MỤC TỪ VIẾT TẮT

| Từ viết tắt | Giải thích đầy đủ |
|:--- |:--- |
| `ACK / NACK` | Acknowledgement / Negative Acknowledgement — Xác nhận / Từ chối xử lý thông điệp AMQP |
| `AMQP` | Advanced Message Queuing Protocol — Giao thức hàng đợi thông điệp nâng cao (0-9-1) |
| `API` | Application Programming Interface — Giao diện lập trình ứng dụng |
| `CSV` | Comma-Separated Values — Định dạng tệp dữ liệu bảng phân tách bằng dấu phẩy |
| `DLQ / DLX` | Dead Letter Queue / Dead Letter Exchange — Hàng đợi / Bộ định tuyến cách ly thông điệp lỗi |
| `E2E` | End-to-End Latency — Tổng độ trễ đầu cuối từ lúc gửi yêu cầu đến khi hoàn tất ghi CSDL |
| `HTTP` | Hypertext Transfer Protocol — Giao thức truyền tải siêu văn bản |
| `MOM` | Message-Oriented Middleware — Phần mềm trung gian hướng thông điệp |
| `REST` | Representational State Transfer — Kiến trúc dịch vụ web hướng tài nguyên |
| `SPOF` | Single Point of Failure — Điểm lỗi đơn làm gián đoạn toàn tuyến tích hợp |
| `TTL` | Time-To-Live — Thời gian sống của thông điệp trong hàng đợi trước khi định tuyến lại |
| `UTC` | Coordinated Universal Time — Giờ phối hợp quốc tế (chuẩn ISO-8601 mili-giây) |

---

# CHƯƠNG 1. ĐẶT VẤN ĐỀ VÀ TỔNG QUAN BÀI TOÁN

## 1.1. Bối cảnh thực tiễn của bài toán tích hợp `Academic` ↔ `Finance`

Trong hệ thống thông tin của một trường đại học hiện đại, các phân hệ nghiệp vụ cốt lõi thường được xây dựng và vận hành độc lập theo mô hình hướng dịch vụ (*Service-Oriented / Microservices Architecture*) kèm cơ sở dữ liệu riêng biệt (*Database-per-Service*). Hai phân hệ có tần suất tương tác cao và độ nhạy cảm dữ liệu lớn nhất là:

- **Phân hệ Đào tạo (`Academic`):** chịu trách nhiệm quản lý hồ sơ sinh viên, mở lớp học phần và tiếp nhận đăng ký tín chỉ của sinh viên theo từng học kỳ.
- **Phân hệ Tài chính (`Finance`):** chịu trách nhiệm tiếp nhận yêu cầu thu phí, khởi tạo khoản công nợ/hóa đơn học phí (`tuition_invoices`), đối soát giao dịch và đảm bảo tính chính xác tuyệt đối về mặt kế toán (không thất thoát hóa đơn và không thu trùng hai lần cho cùng một yêu cầu).

Trong mỗi đợt mở cổng đăng ký tín chỉ đầu kỳ, lưu lượng truy cập tại `Academic` thường tăng đột biến theo dạng xung (*Traffic Spike*), đồng thời yêu cầu phát sinh khoản học phí phải được chuyển sang `Finance`. Tuy nhiên, trong môi trường hệ thống phân tán thực tế, các sự cố cục bộ là không thể tránh khỏi:

1. **Gián đoạn cục bộ (*Partial Failure*):** Dịch vụ `Finance` có thể tạm ngừng để bảo trì định kỳ, nâng cấp phần mềm hoặc gặp sự cố quá tải CSDL đúng thời điểm sinh viên đang đăng ký học phần trên `Academic`.
2. **Độ trễ lan truyền (*Latency Propagation*):** Nếu `Finance` phản hồi chậm do tải cao, mọi luồng xử lý gọi trực tiếp từ `Academic` sẽ bị giữ kết nối chờ, dẫn đến nghẽn cổ chai và suy giảm trải nghiệm người dùng.
3. **Rủi ro mất hoặc lặp dữ liệu tài chính:** Khi sử dụng trung gian hàng đợi để đệm yêu cầu lúc `Finance` gặp sự cố, nếu không cấu hình lưu trữ bền vững (*Persistence*), xác nhận xử lý (*Acknowledgement*) và kiểm soát lũy đẳng (*Idempotency*), hệ thống có thể làm mất hóa đơn khi khởi động lại hoặc tạo ra nhiều hóa đơn trùng nhau cho cùng một sinh viên khi tiến trình xử lý gặp sự cố trước khi gửi xác nhận.

Chính từ những mâu thuẫn kỹ thuật thực tế này, việc lựa chọn cơ chế tích hợp phù hợp giữa **tích hợp đồng bộ (REST API)** và **tích hợp bất đồng bộ qua Middleware (RabbitMQ)** trở thành quyết định kiến trúc mang tính sống còn đối với chất lượng hệ thống.

## 1.2. Phát biểu bài toán và yêu cầu của Chủ đề 06

Bám sát yêu cầu chính thức của **Chủ đề 06 — So sánh tích hợp đồng bộ và bất đồng bộ thông qua Middleware**, đồ án giải quyết trọn vẹn 3 nhóm mục tiêu sau:

1. **Cơ sở kiến thức cần làm rõ:** Hệ thống hóa lý thuyết về *Middleware*, tích hợp đồng bộ và bất đồng bộ, mô hình *Request–Response* và *Message-Oriented Middleware (MOM)*; phân tích chuyên sâu 5 thuộc tính chất lượng gồm *tính sẵn sàng*, *xác nhận xử lý*, *lưu thông điệp bền vững*, *tính nhất quán* và *cơ chế xử lý lỗi*.
2. **Bài toán triển khai thực nghiệm:** Xây dựng đồng thời hai kênh truyền yêu cầu tạo khoản học phí từ `Academic` sang `Finance` trên kiến trúc container độc lập:
   - **Phương án 1 (Đồng bộ — Synchronous):** `Academic` gọi trực tiếp REST API (`POST /api/tuition`) sang `Finance API` và chờ phản hồi (có ngưỡng *timeout* rõ ràng và tùy chọn bật/tắt *sync retry* để đánh giá công bằng).
   - **Phương án 2 (Bất đồng bộ — Asynchronous):** `Academic` đóng gói thông điệp bền vững đẩy qua **RabbitMQ** (kèm *Publisher Confirms*) để tiến trình độc lập `Finance Consumer` tiêu thụ và xử lý (kèm *Manual ACK*, *Retry Queue*, *DLX/DLQ* và cơ chế bật/tắt *Idempotency*).
   - Thực nghiệm đối chứng khi `Finance` hoạt động bình thường, khi `Finance` tạm ngừng rồi khởi động lại, khi khởi động lại `RabbitMQ`, khi chịu tải đột biến, khi phát sinh thông điệp hỏng (*Poison Message*) và khi `Consumer` gặp sự cố trước bước xác nhận (`ACK`).
3. **Sản phẩm và minh chứng định lượng cần đạt:**
   - Lưu đầy đủ 5 mốc thời gian chuẩn UTC (độ chính xác mili-giây): thời điểm **gửi** (`sent_at`), **nhận phản hồi HTTP** (`response_received_at` ở nhánh đồng bộ) hoặc **Broker xác nhận lưu hàng đợi** (`broker_confirmed_at` ở nhánh bất đồng bộ), **tiếp nhận xử lý** (`received_at`), **xử lý hoàn tất** (`processed_at`), cùng trạng thái phản hồi/thông điệp để tách bạch 4 chỉ số: *API Response Time*, *Queue Wait Time*, *Processing Time* và *End-to-End Latency*.
   - Minh họa trực quan yêu cầu vẫn tồn tại bền vững trong hàng đợi khi `Finance` gián đoạn ở phương án bất đồng bộ và được xử lý trọn vẹn sau khi khôi phục.
   - Thực nghiệm và thảo luận chuyên sâu hiện tượng **thông điệp được xử lý lặp** (*At-least-once delivery*), tác hại khi thiếu kiểm soát lũy đẳng và giải pháp ngăn chặn bằng bảng khóa `processed_requests`.

## 1.3. Phạm vi công nghệ và hướng tiếp cận thực nghiệm

Để đảm bảo tính nhất quán giữa thiết kế và thực nghiệm, nhóm chuẩn hóa toàn bộ hệ thống trên kiến trúc **6 Docker containers** tách biệt (gồm `academic-service`, `finance-api`, `finance-consumer`, `rabbitmq`, `academic-db` và `finance-db`) sử dụng Python FastAPI, `httpx`, `aio-pika`, PostgreSQL 16 và RabbitMQ 3.13. Việc tách riêng `finance-api` và `finance-consumer` cùng việc chuẩn hóa múi giờ UTC trên toàn hệ thống cho phép tái lập an toàn toàn bộ **8 kịch bản thực nghiệm định lượng** và đối chiếu trực tiếp qua Demo Dashboard cùng bộ kiểm thử tự động.

## 1.4. Bố cục báo cáo

Ngoài phần Mở đầu và Phụ lục, nội dung báo cáo được tổ chức thành 6 chương:
- **Chương 1:** Đặt vấn đề và tổng quan bài toán tích hợp `Academic` ↔ `Finance`.
- **Chương 2:** Cơ sở lý thuyết về Middleware, tích hợp đồng bộ/bất đồng bộ và 5 thuộc tính chất lượng hệ thống.
- **Chương 3:** Thiết kế kiến trúc 6 container, hợp đồng API, lược đồ CSDL, RabbitMQ Topology và các sơ đồ tuần tự.
- **Chương 4:** Kết quả thực nghiệm định lượng trên 8 kịch bản kiểm chứng và phân tích biểu đồ so sánh.
- **Chương 5:** Thảo luận chuyên sâu về xử lý lặp (*At-least-once* & *Idempotency*), bài toán *Dual-Write* / *Transactional Outbox Pattern* và ma trận đánh đổi kiến trúc.
- **Chương 6:** Kết luận, khuyến nghị lựa chọn công nghệ theo ngữ cảnh thực tế và hướng phát triển.

---

# CHƯƠNG 2. CƠ SỞ LÝ THUYẾT VỀ TÍCH HỢP HỆ THỐNG QUA MIDDLEWARE

## 2.1. Middleware trong Tích hợp Hệ thống Phân tán

### 2.1.1. Bốn thách thức cốt lõi của Tích hợp Hệ thống
Khác với lời gọi hàm cục bộ trong cùng một tiến trình bộ nhớ, giao tiếp giữa hai ứng dụng phân tán (`Academic` và `Finance`) luôn phải đối mặt với 4 đặc tính cố hữu:
1. **Tính không đồng nhất (*Heterogeneity*):** Khác biệt về ngôn ngữ lập trình, cấu trúc dữ liệu, nền tảng chạy và cơ chế lưu trữ giữa các phân hệ.
2. **Mạng không tin cậy (*Unreliable Network*):** Băng thông giới hạn, độ trễ biến thiên và khả năng đứt kết nối TCP bất ngờ giữa chừng.
3. **Lỗi cục bộ (*Partial Failure*):** Một dịch vụ có thể sập hoặc phản hồi cực chậm trong khi dịch vụ còn lại vẫn hoạt động bình thường.
4. **Liên kết chặt (*Tight Coupling*):** Nếu dịch vụ gọi phụ thuộc trực tiếp vào vị trí mạng, trạng thái sống và tốc độ xử lý của dịch vụ đích, sự cố nhỏ sẽ nhanh chóng gây sập dây chuyền (*Cascading Failure*).

### 2.1.2. Khái niệm và Phân loại Middleware
**Middleware** (phần mềm trung gian) là tầng hạ tầng phần mềm nằm giữa hệ điều hành/mạng và các ứng dụng nghiệp vụ phân tán. Middleware che giấu sự phức tạp của giao tiếp mạng liên tiến trình (*Inter-Process Communication*), đồng thời cung cấp các năng lực chuẩn hóa như định tuyến thông điệp, đệm dữ liệu, xác nhận giao nhận, chịu lỗi và giám sát [1], [2].

Bảng 2.1 tóm tắt 4 nhóm Middleware phổ biến trong kiến trúc hệ thống hiện đại:

| Nhóm Middleware | Cơ chế giao tiếp cốt lõi | Đại diện tiêu biểu | Ngữ cảnh áp dụng phù hợp |
|:--- |:--- |:--- |:--- |
| **RPC / API Middleware** | Gọi thủ tục/tài nguyên từ xa đồng bộ theo mô hình *Request–Response* | REST over HTTP/JSON, gRPC, SOAP | Thao tác truy vấn tức thời, xác thực, kiểm tra điều kiện cần kết quả ngay |
| **Message-Oriented Middleware (MOM)** | Trao đổi thông điệp bất đồng bộ qua trung gian hàng đợi (*Message Broker*) | RabbitMQ (AMQP), ActiveMQ, AWS SQS | Xử lý tác vụ hậu cảnh, tách rời dịch vụ, đệm tải đột biến, chịu lỗi downtime |
| **Event Streaming Platform** | Nhật ký sự kiện phân tán bất biến (*Append-only Distributed Log*) | Apache Kafka, Redpanda, Apache Pulsar | Luồng dữ liệu lưu lượng cực lớn, nhiều consumer đọc lại lịch sử sự kiện |
| **Transaction / Data Middleware** | Điều phối giao dịch phân tán hoặc đồng bộ dữ liệu tầng CSDL | XA/2PC Coordinators, Debezium (CDC) | Hệ thống yêu cầu đồng bộ dữ liệu tầng lưu trữ hoặc giao dịch nguyên tử |

Trong phạm vi Chủ đề 06, đồ án tập trung phân tích và thực nghiệm đối chứng hai nhóm đại diện thông dụng nhất: **REST API (Request–Response)** và **RabbitMQ (Message-Oriented Middleware)**.

---

## 2.2. Tích hợp Đồng bộ (Synchronous Integration) và Mô hình Request–Response

### 2.2.1. Cơ chế hoạt động
Trong mô hình tích hợp đồng bộ sử dụng REST over HTTP/1.1 [5]:
1. **Bên gọi (`Academic`)** mở kết nối trực tiếp tới endpoint của **bên nhận (`Finance API`)** thông qua địa chỉ định danh (`POST http://finance-api:8002/api/tuition`).
2. **Chặn luồng chờ (*Blocking Wait*):** `Academic` phải giữ phiên kết nối mở và chờ `Finance` hoàn tất toàn bộ quy trình kiểm tra dữ liệu, thực thi nghiệp vụ và `COMMIT` hóa đơn vào `finance_db` rồi trả về mã trạng thái HTTP (`201 Created`, `400 Bad Request` hoặc `5xx`).
3. **Giới hạn bởi Timeout:** Giao dịch buộc phải hoàn tất trong ngưỡng chờ tối đa (trong đồ án cấu hình `timeout = 3.0s`). Quá ngưỡng này hoặc khi `Finance` không lắng nghe cổng, cuộc gọi kết thúc bằng lỗi (`TIMEOUT` hoặc `CONNECTION_REFUSED`).

### 2.2.2. Ưu điểm và Hạn chế cấu trúc
- **Ưu điểm:**
  - Kiến trúc gọn nhẹ, không phát sinh thêm thành phần Broker trung gian để triển khai và vận hành.
  - Phản hồi tức thời (*Immediate Feedback*): bên gọi nhận biết ngay kết quả cuối cùng trong một vòng gọi duy nhất, thuận tiện cho các thao tác tương tác trực tiếp với người dùng.
  - Dễ kiểm thử và chuẩn hóa hợp đồng bằng đặc tả OpenAPI 3.x.
- **Hạn chế:**
  - **Liên kết chặt về thời gian (*Temporal Coupling*):** Cả `Academic` và `Finance` bắt buộc phải cùng hoạt động tại đúng thời điểm phát sinh giao dịch.
  - **Cộng dồn độ trễ (*Latency Accumulation*):** Thời gian phản hồi của `Academic` luôn lớn hơn hoặc bằng thời gian xử lý của `Finance` cộng chi phí mạng.
  - **Suy giảm mạnh khi tải đột biến (*Traffic Spike*) và giới hạn của *Sync Retry*:** Khi nhiều yêu cầu đồng thời đổ vào `Finance`, số lượng kết nối giữ mở tăng nhanh gây nghẽn hàng loạt. Việc bật thử lại đồng bộ (*Sync Retry*, ví dụ tối đa 2 lần) chỉ xử lý được lỗi thoáng qua trong tích tắc, nhưng hoàn toàn thất bại khi `Finance` ngừng hoạt động kéo dài và thậm chí làm trầm trọng thêm tình trạng quá tải (*Retry Storm*).

---

## 2.3. Tích hợp Bất đồng bộ (Asynchronous Integration) và Message-Oriented Middleware (MOM)

### 2.3.1. Mô hình AMQP 0-9-1 trên RabbitMQ
**Message-Oriented Middleware (MOM)** thay thế lời gọi trực tiếp bằng việc trao đổi **thông điệp (*Messages*)** thông qua **Message Broker** [1], [4]. Theo giao thức chuẩn **AMQP 0-9-1** triển khai trên RabbitMQ, luồng xử lý tách thành 4 thành phần độc lập:
1. **Producer / Publisher (`Academic`):** Đóng gói yêu cầu học phí thành bản tin JSON kèm mã tương quan duy nhất (`request_id`) và gửi vào **Exchange**. Ngay khi Broker xác nhận đã tiếp nhận bền vững (*Publisher Confirm*), `Academic` ghi trạng thái `QUEUED` và trả `HTTP 202 Accepted` cho người dùng mà không chờ `Finance` xử lý xong.
2. **Exchange:** Thành phần định tuyến thông điệp vào đúng hàng đợi đích dựa trên loại Exchange (đồ án sử dụng `Direct Exchange`: `tuition.exchange` và `tuition.dlx`) cùng *Routing Key* (`tuition.created`, `tuition.retry`, `tuition.dead`).
3. **Queue:** Hàng đợi lưu trữ thông điệp bền vững (có thể ghi xuống đĩa) làm bộ đệm giữa tốc độ gửi của `Academic` và tốc độ xử lý của `Finance`.
4. **Consumer (`Finance Consumer`):** Worker chạy ở tiến trình độc lập, đăng ký nhận tin theo ngưỡng điều tiết `prefetch_count = 1`, xử lý giao dịch vào `finance_db` và chủ động gửi xác nhận (`Manual ACK`) sau khi commit thành công.

### 2.3.2. Các mẫu Enterprise Integration Patterns (EIP) áp dụng
Theo hệ thống mẫu kinh điển *Enterprise Integration Patterns* của Hohpe & Woolf [1], thiết kế nhánh bất đồng bộ trong đồ án hiện thực hóa đồng bộ 7 mẫu kiến trúc cốt lõi (Bảng 2.2):

| Mẫu EIP | Ý nghĩa áp dụng trong bài toán `Academic` ↔ `Finance` |
|:--- |:--- |
| **Message Channel** | Tách biệt kênh vận chuyển thông điệp khỏi logic nghiệp vụ của hai phân hệ. |
| **Point-to-Point Channel** | Mỗi thông điệp học phí trong `tuition.queue` chỉ được giao cho đúng một `Finance Consumer` xử lý. |
| **Command Message** | Thông điệp mang mệnh lệnh tạo khoản học phí kèm đầy đủ dữ liệu chuẩn hóa (`TuitionMessagePayload`). |
| **Guaranteed Delivery** | Đảm bảo thông điệp không bị thất thoát kể cả khi `Finance` dừng hoặc `RabbitMQ` khởi động lại. |
| **Dead Letter Channel (DLQ)** | Cách ly thông điệp lỗi dữ liệu (*Poison Message*) sang `tuition.dlq` để không làm tắc luồng hợp lệ. |
| **Idempotent Receiver** | Nhận diện thông điệp giao lại (*redelivered*) theo `request_id` để ngăn tạo hóa đơn trùng lặp. |
| **Correlation Identifier** | Truyền thống nhất `request_id` (UUID v4) xuyên suốt HTTP, AMQP, DB và JSON log để truy vết đầu-cuối. |

### 2.3.3. Lợi ích Tách rời Hệ thống (Decoupling)
Giá trị kiến trúc quan trọng nhất của MOM so với REST đồng bộ thể hiện ở 4 chiều tách rời:
1. **Tách rời về Thời gian (*Temporal Decoupling*):** `Academic` và `Finance` không cần cùng hoạt động tại một thời điểm; yêu cầu vẫn tồn tại an toàn trong RabbitMQ suốt thời gian `Finance` bảo trì và tự động được giải quyết khi `Finance` khôi phục.
2. **Tách rời về Vị trí (*Spatial Decoupling*):** `Academic` chỉ cần biết tên Exchange và Routing Key trên Broker, không phụ thuộc vào địa chỉ IP hay số lượng thực thể của `Finance Consumer`, cho phép mở rộng ngang (*Competing Consumers*) không cần sửa mã nguồn bên gửi.
3. **Tách rời về Nhịp độ và Điều tiết tải (*Flow / Load Leveling Decoupling*):** Queue đóng vai trò bộ giảm chấn hấp thụ các xung tải đột biến (như 150 yêu cầu đồng thời), chuyển đổi đỉnh tải thành nhịp tiêu thụ ổn định phù hợp năng lực của `finance_db`.
4. **Tách rời Trải nghiệm người dùng khỏi Thời gian xử lý hậu cảnh:** Thời gian phản hồi API (*API Response Time*) ở `Academic` chỉ tính đến lúc Broker xác nhận lưu tin (vài mili-giây), tách khỏi độ trễ thực thi thực tế ở `Finance` (*Processing Time*) và độ trễ đầu-cuối (*End-to-End Latency*).

---

## 2.4. Phân tích chuyên sâu 5 Thuộc tính Chất lượng Hệ thống

Bám sát trực tiếp 5 thuộc tính trọng tâm của Chủ đề 06, mục này tổng hợp và phân tích sâu cơ chế đảm bảo từng thuộc tính trên cả hai nhánh đồng bộ và bất đồng bộ.

### 2.4.1. Tính sẵn sàng (*Availability*)
Trong hệ thống phân tán, **tính sẵn sàng** được đo bằng khả năng duy trì các chức năng cốt lõi cho người dùng ngay cả khi một số thành phần phụ thuộc gặp sự cố cục bộ [2], [3].
- **Nhánh Đồng bộ (REST):** Tính sẵn sàng của thao tác tạo học phí bị phụ thuộc tích số vào cả `Academic` lẫn `Finance API`. Khi `Finance` tạm ngừng, `Academic` nhận ngay `CONNECTION_REFUSED` hoặc `TIMEOUT`, dẫn đến gián đoạn hoàn toàn trải nghiệm đăng ký của người dùng.
- **Nhánh Bất đồng bộ (RabbitMQ):** `Academic` vẫn tiếp nhận yêu cầu bình thường và trả `HTTP 202 (QUEUED)`, đưa thông điệp vào hàng đợi bền vững `tuition.queue` chờ `Finance Consumer` khôi phục. Ở tầng giám sát, cơ chế timeout ngắn (`0.4s`) và *Graceful Fallback* trên `/monitor/overview` đảm bảo Dashboard luôn trả `HTTP 200` (kèm cờ `finance_online: false` và số tin đang `Ready`) thay vì treo hoặc lỗi `500`.

### 2.4.2. Xác nhận xử lý (*Acknowledgement & Publisher Confirms*)
Để đạt truyền tin tin cậy (*Reliable Delivery*), hệ thống phải phân biệt rõ 3 trạng thái: *đã gửi*, *đã vào hàng đợi an toàn* và *đã xử lý xong nghiệp vụ*. RabbitMQ giải quyết bài toán này qua **hai tầng xác nhận tường minh** [4]:

| Tầng xác nhận | Cơ chế kỹ thuật | Trạng thái ghi nhận | Ý nghĩa phòng lỗi |
|:--- |:--- |:--- |:--- |
| **Tầng 1: Producer → Broker** | **Publisher Confirms** + `mandatory = True` | `QUEUED` (Broker đã `basic.ack`) hoặc `PUBLISH_FAILED` (`HTTP 503`) | Ngăn "gửi mù" (*fire-and-forget*): phát hiện ngay nếu Broker sập hoặc tin sai Routing Key không thể định tuyến. |
| **Tầng 2: Broker → Consumer** | **Manual ACK** (`auto_ack = False`) + `prefetch_count = 1` | `PROCESSED` / `DUPLICATE_SKIPPED` / `VALIDATION_REJECTED` / `CRASH_BEFORE_ACK` | Bảo đảm thông điệp chỉ bị xóa khỏi Queue **sau khi** giao dịch ghi `finance_db` đã `COMMIT`. |

Nếu sử dụng `auto_ack = True`, Broker xóa thông điệp ngay lúc giao tới Consumer; khi tiến trình Consumer sập giữa chừng, khoản học phí sẽ biến mất vĩnh viễn. Ngược lại, với `Manual ACK`, khi mất kết nối TCP trước lúc `basic.ack()`, RabbitMQ tự động đưa thông điệp trở lại trạng thái `Ready` và giao lại với cờ `redelivered = true` — tạo nên bảo đảm giao tin **ít nhất một lần (*At-least-once delivery*)**.

### 2.4.3. Lưu thông điệp bền vững (*Durability & Persistence*)
**Lưu bền vững** là khả năng bảo toàn thông điệp không thất thoát khi dịch vụ đích dừng hoặc khi chính Message Broker khởi động lại. Trong triển khai thực tế bằng RabbitMQ trên Docker, độ bền vững đòi hỏi đồng thời **3 lớp bảo vệ** (thiếu bất kỳ lớp nào đều dẫn tới mất tin nhắn) [4]:

1. **Lớp 1 — Bền vững cấu trúc (*Durable Topology*):** Cả Exchange (`tuition.exchange`, `tuition.dlx`) và Queue (`tuition.queue`, `tuition.retry`, `tuition.dlq`) đều phải khai báo `durable = true` để định nghĩa hàng đợi được phục hồi sau khi Broker khởi động lại.
2. **Lớp 2 — Bền vững thông điệp (*Persistent Message*):** Mỗi thông điệp khi publish phải gắn thuộc tính `delivery_mode = 2` (Persistent) để Broker ghi nội dung xuống đĩa thay vì chỉ giữ trên RAM.
3. **Lớp 3 — Bền vững lưu trữ Mnesia trong Docker:** RabbitMQ lưu dữ liệu nội bộ Mnesia theo đường dẫn gắn với tên node (`rabbit@<hostname>`). Do đó, container bắt buộc phải gắn *named volume* (`rabbitmq_data:/var/lib/rabbitmq`) **đồng thời cố định** `hostname: rabbitmq` và `RABBITMQ_NODENAME=rabbit@rabbitmq`. Nếu chỉ gắn volume mà quên cố định hostname, mỗi lần tái tạo container sẽ sinh tên node mới làm mất sạch hàng đợi cũ.

### 2.4.4. Tính nhất quán (*Strong Consistency* vs *Eventual Consistency*) và *Idempotency*
- **Nhất quán mạnh (*Strong Consistency*):** Ở nhánh Đồng bộ (REST), ngay tại thời điểm `Academic` nhận mã `HTTP 201 Created` từ `Finance API`, bản ghi hóa đơn đã tồn tại chắc chắn trong `finance_db`; mọi truy vấn đọc kế tiếp đều nhìn thấy dữ liệu nhất quán ngay lập tức [2].
- **Nhất quán cuối cùng (*Eventual Consistency*):** Ở nhánh Bất đồng bộ (RabbitMQ), giữa thời điểm `Academic` nhận `202 QUEUED` và thời điểm `Finance Consumer` hoàn tất ghi `finance_db` luôn tồn tại một khoảng trễ bằng tổng *Queue Wait Time* và *Processing Time*. Hai cơ sở dữ liệu tạm thời lệch trạng thái trong khoảng này và chỉ **hội tụ về cùng trạng thái** sau khi Consumer xử lý xong [2], [3].
- **Thách thức lặp thông điệp và vai trò của *Idempotency*:** Do cơ chế *Manual ACK* cung cấp ngữ nghĩa *At-least-once delivery*, nếu Consumer đã `COMMIT` hóa đơn vào `finance_db` nhưng gặp sự cố trước khi kịp gửi `basic.ack()`, RabbitMQ sẽ giao lại đúng thông điệp đó (`redelivered = true`).
  - Nếu thiếu cơ chế kiểm soát lũy đẳng (*Idempotency*), hóa đơn học phí sẽ bị tạo **lặp 2 lần** cho cùng một `request_id`.
  - Khi áp dụng **Idempotent Receiver** (sử dụng bảng khóa riêng `processed_requests` với khóa chính `request_id` trong cùng giao dịch ACID với `tuition_invoices` [6]), lần xử lý lặp bị phát hiện bằng `INSERT... ON CONFLICT DO NOTHING`, bỏ qua thao tác tạo hóa đơn trùng, ghi log `DUPLICATE_SKIPPED` và gửi `ACK` dọn sạch hàng đợi — nâng kết quả nghiệp vụ từ *At-least-once* lên hiệu quả **Exactly-once** [2], [3].

### 2.4.5. Cơ chế xử lý lỗi (*Timeout*, *Retry*, *DLQ*, Chống *Crash-Loop* và *Broker Failure*)
Một kiến trúc tích hợp hoàn chỉnh phải phân biệt rõ bản chất từng loại lỗi để áp dụng đúng chiến lược xử lý thay vì gộp chung một hướng:

| Loại sự cố / Lỗi | Kênh áp dụng | Chiến lược xử lý chuẩn | Mục tiêu kỹ thuật |
|:--- |:--- |:--- |:--- |
| **Mất kết nối / Chậm phản hồi** | Đồng bộ (REST) | Timeout cố định (`3.0s`) + tùy chọn `sync_retry` (tối đa 2 lần cho lỗi mạng/5xx; không retry 4xx) | Tránh treo luồng vô hạn; đánh giá thực chứng giới hạn của Sync Retry khi downtime kéo dài. |
| **Lỗi dữ liệu hỏng (*Poison Message*)** | Bất đồng bộ (MOM) | Validate thất bại (`amount <= 0`, `credits <= 0`, thiếu `student_id`, JSON hỏng) → `nack(requeue=False)` đẩy thẳng qua `tuition.dlx` → `tuition.dlq` | Cách ly ngay bản tin hỏng, không thử lại vô ích và không làm tắc các học phí hợp lệ phía sau. |
| **Lỗi hạ tầng tạm thời (*Transient Error*)** | Bất đồng bộ (MOM) | Đẩy sang `tuition.retry` (`TTL = 3000ms`), đếm số lần hết hạn qua header `x-death` (`reason=expired`, `queue=tuition.retry`) của RabbitMQ tối đa 3 lần rồi mới chuyển `tuition.dlq` | Cho hệ thống thời gian tự hồi phục sau lỗi DB bận thoáng qua mà không gây vòng lặp vô hạn. |
| **Crash trước ACK khi mô phỏng lặp** | Bất đồng bộ (MOM) | Chỉ kích hoạt thoát tiến trình (`os._exit(1)`) khi cờ bật **VÀ** `message.redelivered == False` | Tạo kịch bản giao lại trung thực nhưng ngăn Consumer rơi vào vòng lặp crash vô tận (*Crash-Loop*). |
| **Chính RabbitMQ gián đoạn (*Broker Failure*)** | Bất đồng bộ (MOM) | Bật `Publisher Confirms` + `mandatory = True` → ghi `PUBLISH_FAILED` & trả `HTTP 503`; kết hợp `connect_robust` | Phát hiện điểm lỗi đơn (*Single Point of Failure*) làm cơ sở thảo luận *Transactional Outbox Pattern* ở Chương 5. |

---

## 2.5. Bảng tổng hợp đối chiếu lý thuyết: Đồng bộ (REST) vs Bất đồng bộ (RabbitMQ)

Bảng 2.3 tổng hợp các điểm khác biệt cốt lõi giữa hai mô hình tích hợp, đóng vai trò giả thuyết lý thuyết sẽ được kiểm chứng định lượng ở Chương 4 và phân tích đánh đổi sâu ở Chương 5:

| Tiêu chí so sánh | Tích hợp Đồng bộ (REST API — Request–Response) | Tích hợp Bất đồng bộ (RabbitMQ — MOM) |
|:--- |:--- |:--- |
| **Mức độ liên kết** | Chặt về thời gian và vị trí (*Tight Coupling*) | Lỏng về thời gian, vị trí và nhịp tải (*Loose Coupling*) |
| **Tính sẵn sàng khi `Finance` sập** | Thấp — yêu cầu thất bại ngay (`CONNECTION_REFUSED` / `TIMEOUT`) | Cao — `Academic` trả `202 QUEUED`, tin nằm bền vững trong hàng đợi |
| **Độ trễ phản hồi cho bên gọi** | Cao hơn — chờ trọn thời gian xử lý của `Finance` + mạng | Rất thấp — chỉ gồm thời gian publish và Broker confirm |
| **Khả năng đệm tải đột biến** | Kém — dễ nghẽn kết nối, tăng tỷ lệ timeout | Tốt — hàng đợi đóng vai trò *Load Leveling* cùng `prefetch` |
| **Xác nhận xử lý** | Ngầm định qua mã phản hồi HTTP (`200/201/4xx/5xx`) | Tường minh 2 tầng: *Publisher Confirms* + *Manual ACK* |
| **Lưu thông điệp bền vững** | Không có tầng lưu đệm trung gian | 3 lớp: *Durable Topology* + `delivery_mode=2` + Volume/Hostname cố định |
| **Tính nhất quán dữ liệu** | Nhất quán mạnh tức thời (*Strong Consistency*) | Nhất quán cuối cùng (*Eventual Consistency*) + *Idempotency* chống lặp |
| **Cơ chế xử lý lỗi & Độ phức tạp** | Đơn giản (*Timeout* + *Sync Retry*), ít hạ tầng vận hành | Phức tạp hơn (*Retry Queue*, *DLQ*, *Idempotency*, *Outbox*) nhưng chịu lỗi vượt trội |

---

# CHƯƠNG 3. THIẾT KẾ KIẾN TRÚC 6 CONTAINER VÀ CẤU HÌNH KỸ THUẬT

Từ cơ sở lý thuyết ở Chương 2, Chương 3 trình bày chi tiết bản thiết kế kỹ thuật của hệ thống nguyên mẫu đối chứng **Academic ↔ Finance**. Toàn bộ kiến trúc được xây dựng nhằm đảm bảo sự **công bằng về nghiệp vụ** giữa hai kênh tích hợp (cùng bộ dữ liệu đầu vào, cùng độ trễ xử lý giả lập, cùng lược đồ lưu trữ hóa đơn), đồng thời cho phép **bật/tắt linh hoạt từng biến số kỹ thuật** (*Sync Retry*, *Artificial Delay*, *Crash-before-ACK*, *Transient DB Error*, *Idempotency*) ngay trong lúc hệ thống đang vận hành mà không cần biên dịch lại mã nguồn.

---

## 3.1. Kiến trúc tổng thể hệ thống 6 Container

Hệ thống tuân thủ mô hình *Microservices* với cơ sở dữ liệu tách biệt theo từng phân hệ (*Database-per-Service*) `[3]`, đóng gói trên **6 container Docker** giao tiếp qua mạng cầu nối nội bộ `btl_net`:

![Sơ đồ kiến trúc tổng thể 6 container](../diagrams/architecture-6-containers.svg)

*Hình 3.1: Kiến trúc tổng thể 6 container đối chứng tích hợp Đồng bộ (REST API) và Bất đồng bộ (RabbitMQ).*

### Bảng 3.1. Phân bổ trách nhiệm và cấu hình mạng của 6 Container

| Container | Image / Công nghệ | Cổng Host → Container | Vai trò kỹ thuật cốt lõi | Cấu hình độ tin cậy (`docker-compose.yml`) |
|:--- |:--- |:---: |:--- |:--- |
| `academic-service` | Python 3.12-slim / FastAPI, `httpx`, `aio-pika`, `asyncpg` | `8001 → 8001` | Cổng tiếp nhận yêu cầu học phí (`SYNC` & `ASYNC`), API giám sát `/monitor/*` và phục vụ tĩnh Demo Dashboard tại `/` | `depends_on: academic-db (healthy)`; lazy-reconnect RabbitMQ (`N3`) |
| `finance-api` | Python 3.12-slim / FastAPI, `asyncpg` | `8002 → 8002` | Xử lý REST đồng bộ (`POST /api/tuition`), quản lý cấu hình động (`GET/PATCH /api/config`) và truy vấn nhật ký/hóa đơn | `depends_on: finance-db (healthy)`, healthcheck `/health` |
| `finance-consumer` | Cùng image `finance-service` (`python -m app.consumer`) | *(Nội bộ)* | Worker độc lập tiêu thụ `tuition.queue` (`auto_ack=False`, `prefetch_count=1`), phân luồng Retry/DLQ và kiểm tra lũy đẳng | `restart: always`, `depends_on: finance-db, rabbitmq`, healthcheck `/proc` |
| `rabbitmq` | `rabbitmq:3.13-management-alpine` | `5672`, UI `15672` | Message Broker lưu trữ bền vững Mnesia, tự nạp topology từ `definitions.json` | `hostname: rabbitmq`, `RABBITMQ_NODENAME=rabbit@rabbitmq`, volume `rabbitmq_data` |
| `academic-db` | `postgres:16-alpine` | `5433 → 5432` | CSDL độc lập của Đào tạo (`tuition_requests`, `academic_runtime_config`) | Volume `academic_pg_data`, `init_academic.sql`, `pg_isready`, `TZ=UTC` |
| `finance-db` | `postgres:16-alpine` | `5434 → 5432` | CSDL độc lập của Tài chính (`tuition_invoices`, `processed_requests`, `finance_processing_logs`, `finance_runtime_config`) | Volume `finance_pg_data`, `init_finance.sql`, `pg_isready`, `TZ=UTC` |

### Ba quyết định kiến trúc trọng tâm

1. **Tách rời `finance-api` và `finance-consumer` trên cùng một codebase:** Trong Kịch bản 5 và 6, tiến trình xử lý thông điệp phải cố ý sập bằng `os._exit(1)` ngay sau khi `COMMIT` CSDL nhưng trước khi gửi `basic.ack`. Nếu gộp chung Consumer chạy ngầm trong cùng tiến trình `uvicorn` của `finance-api`, lệnh `os._exit(1)` sẽ đánh sập luôn cả REST API điều khiển. Việc tách thành 2 container độc lập dùng chung `finance-service/Dockerfile` và chia sẻ cờ cấu hình qua bảng `finance_runtime_config` trong `finance_db` giúp `finance-api` luôn sống khỏe 100% trong khi `finance-consumer` tự động khởi động lại qua chính sách `restart: always`.
2. **Không khóa cứng `academic-service` vào trạng thái khởi động của `rabbitmq`:** `academic-service` chỉ đặt `depends_on` cứng đối với `academic-db` và khởi tạo kết nối RabbitMQ theo cơ chế *lazy-reconnect*, đảm bảo phân hệ Đào tạo và nhánh REST đồng bộ vẫn khởi động và phục vụ bình thường ngay cả khi Broker đang bảo trì (Kịch bản 8).
3. **Phục vụ tĩnh Demo Dashboard cùng nguồn gốc (*Same-Origin*):** Giao diện HTML5/Tailwind/Vanilla JS được gắn trực tiếp tại `/` trên `academic-service` (`:8001`), và mọi thao tác đọc/ghi cấu hình Finance đều đi qua proxy nội bộ `/monitor/finance-config`, triệt tiêu hoàn toàn lỗi *CORS* trên trình duyệt.

---

## 3.2. Thiết kế hợp đồng giao tiếp (API Contract & Message Schema)

Toàn bộ hợp đồng dữ liệu giữa `academic-service` và `finance-service` được định nghĩa tập trung bằng Pydantic v2 tại [`shared/schemas.py`](../../shared/schemas.py) và trích xuất tự động ra đặc tả chuẩn OpenAPI 3.1 ([`openapi-academic.yaml`](../openapi/openapi-academic.yaml), [`openapi-finance.yaml`](../openapi/openapi-finance.yaml)) qua công cụ [`scripts/export_openapi.py`](../../scripts/export_openapi.py) `[12]`.

### 3.2.1. Các Endpoint REST cốt lõi

| Phân hệ | Phương thức & Đường dẫn | Vai trò nghiệp vụ | Mã HTTP trả về chuẩn hóa |
|:--- |:--- |:--- |:--- |
| **Academic (`:8001`)** | `POST /academic/tuition/sync` | Tạo khoản học phí theo luồng **Đồng bộ** (`timeout = 3.0s`, hỗ trợ `sync_retry` tối đa `2` lần cho lỗi mạng/timeout/`5xx`, không retry lỗi `4xx`) | `200` (`COMPLETED`), `400` (`HTTP_4XX`), `502` (`HTTP_5XX`), `503` (`CONNECTION_REFUSED`), `504` (`TIMEOUT`) |
| **Academic (`:8001`)** | `POST /academic/tuition/async` | Tạo khoản học phí theo luồng **Bất đồng bộ** qua RabbitMQ (chờ *Publisher Confirm* trong `3.0s`, bật `mandatory=True`) | `202` (`QUEUED`), `503` (`PUBLISH_FAILED` khi Broker tắt hoặc tin unroutable) |
| **Academic (`:8001`)** | `GET /monitor/overview` | Hợp nhất dữ liệu `academic_db` + `finance-api` + RabbitMQ Management API với ngưỡng chờ `0.4s` và cơ chế *Graceful Fallback* | Luôn trả `200 OK` kèm cờ `finance_online`, `rabbitmq_online` và 4 chỉ số độ trễ |
| **Academic (`:8001`)** | `POST /monitor/reset` & `GET /monitor/export.csv` | Xóa sạch 3 hàng đợi RabbitMQ trước rồi chờ `messages_unacknowledged == 0` trên cả 3 queue (timeout `3.0s`) trước khi `TRUNCATE... RESTART IDENTITY` cả 2 CSDL (`MONITOR_RESET_TOKEN` là lớp xác thực chính, kiểm tra `Host`/`Origin` cục bộ chỉ là chốt chống lộ nhầm ra LAN); xuất CSV UTF-8 kèm cột `warnings`, header `X-Finance-Online` và khử *CSV Formula Injection* | `200 OK` (`MonitorResetResponse` / `text/csv`), `401` (thiếu/sai `X-Monitor-Token`), `403` (`Host`/`Origin` lạ ngoài localhost) |
| **Finance (`:8002`)** | `POST /api/tuition` | Tiếp nhận yêu cầu học phí đồng bộ, kiểm tra nghiệp vụ, áp dụng `artificial_delay_ms`, kiểm tra lũy đẳng và ghi hóa đơn | `201` (`CREATED`), `200` (`DUPLICATE_SKIPPED`), `400` (`VALIDATION_REJECTED`), `503` (`TRANSIENT_RETRY`) |
| **Finance (`:8002`)** | `GET / PATCH /api/config` & `POST /api/reset` | Đọc/cập nhật bảng `finance_runtime_config` (`artificial_delay_ms`, `simulate_crash_before_ack`, `idempotency_enabled`, `simulate_transient_db_error`) và làm sạch CSDL | `200 OK` |

### 3.2.2. Cấu trúc Payload Thông điệp chuẩn hóa (`TuitionMessagePayload`)

Mỗi giao dịch được `academic-service` cấp một mã định danh toàn cục `request_id` (`UUID v4`) ngay khi tiếp nhận và truyền đồng nhất trên cả kênh HTTP (body JSON + header `X-Request-ID`) lẫn kênh AMQP (`message_id`, `correlation_id`, `content_type="application/json"`, `delivery_mode=2`):

```json
{
  "request_id": "1a2135d5-7746-417a-bd03-0c44395000a5",
  "student_id": "B22DCCN101",
  "student_name": "Nguyen Van A",
  "semester": "2026-1",
  "credits": 18,
  "amount": "8500000.00",
  "sent_at": "2026-12-04T04:29:04.255Z"
}
```

---

## 3.3. Thiết kế RabbitMQ Topology, Lưu bền vững và Phân luồng lỗi

Cấu hình RabbitMQ được khởi tạo tự động ngay khi Broker khởi chạy thông qua [`infra/rabbitmq/rabbitmq.conf`](../../infra/rabbitmq/rabbitmq.conf) và [`infra/rabbitmq/definitions.json`](../../infra/rabbitmq/definitions.json) với tài khoản dịch vụ phân quyền tối thiểu `tuition_app` (`configure: ^tuition\..*`, `write: ^tuition\.exchange$`, `read: ^tuition\..*`).

### 3.3.1. Topology 2 Exchange – 3 Queue chống vòng lặp vô hạn

| Thành phần AMQP | Loại | Thuộc tính bền vững & Tham số kỹ thuật | Định tuyến (`Source → Routing Key → Destination`) |
|:--- |:---: |:--- |:--- |
| `tuition.exchange` | `direct` | `durable=true`, `auto_delete=false` | Điểm vào chính của `academic-service` và điểm quay vòng sau TTL |
| `tuition.dlx` | `direct` | `durable=true`, `auto_delete=false` | Dead Letter Exchange chuyên trách cách ly thông điệp chết |
| `tuition.queue` | `classic` | `durable=true`, `x-dead-letter-exchange="tuition.dlx"`, `x-dead-letter-routing-key="tuition.dead"` | Nhận từ `tuition.exchange` qua khóa **`tuition.created`** |
| `tuition.retry` | `classic` | `durable=true`, `x-message-ttl=3000`, `x-dead-letter-exchange="tuition.exchange"`, `x-dead-letter-routing-key="tuition.created"` | Nhận từ `tuition.exchange` qua khóa **`tuition.retry`**; tự đẩy về `tuition.queue` sau `3000 ms` |
| `tuition.dlq` | `classic` | `durable=true` | Nhận từ `tuition.dlx` qua khóa **`tuition.dead`** |

### 3.3.2. Năm chốt chặn kỹ thuật đảm bảo không mất và không kẹt tin

1. **Bảo toàn Mnesia qua khởi động lại:** RabbitMQ lưu cơ sở dữ liệu Mnesia theo tên node (`rabbit@<hostname>`). Nếu không cố định `hostname: rabbitmq` và `RABBITMQ_NODENAME: rabbit@rabbitmq` trong `docker-compose.yml`, việc tạo lại container sẽ sinh hostname ngẫu nhiên khiến Broker tạo thư mục Mnesia rỗng mới dù đã gắn named volume `rabbitmq_data` `[4]`.
2. **Xác nhận chiều gửi (*Publisher Confirms* & `mandatory=True`):** Trong [`rabbitmq_publisher.py`](../../academic-service/app/rabbitmq_publisher.py), channel được mở với `publisher_confirms=True` và `on_return_raises=True`. `academic-service` chỉ cập nhật `QUEUED` sau khi nhận khung `Basic.Ack` từ Broker; nếu Broker tắt hoặc khóa định tuyến không khớp queue nào (`Basic.Return`), hệ thống lập tức ghi `PUBLISH_FAILED` và trả HTTP `503`.
3. **Điều tiết và xác nhận chiều nhận (*Manual ACK* & `prefetch_count=1`):** Trong [`consumer.py`](../../finance-service/app/consumer.py), `finance-consumer` đặt `channel.set_qos(prefetch_count=1)` để xử lý tuần tự từng thông điệp và chỉ gọi `await message.ack()` **sau khi** giao dịch PostgreSQL đã `COMMIT` thành công.
4. **Phân tách lỗi độc hại (*Poison Message*) và lỗi tạm thời (*Transient Error*):**
   - Với thông điệp hỏng định dạng JSON hoặc vi phạm ràng buộc nghiệp vụ (`amount <= 0`, `credits <= 0`, `student_id` rỗng): gọi ngay `await message.nack(requeue=False)` để RabbitMQ chuyển thẳng qua `tuition.dlx` vào `tuition.dlq` (0 lần retry vô ích).
   - Với lỗi tạm thời (`simulate_transient_db_error` hoặc sự cố kết nối CSDL): worker đọc tổng `count` trong mảng header `x-death` (`reason="expired"`, `queue="tuition.retry"`). Nếu `< 3`, worker publish bản tin sang `tuition.retry` (có xác nhận *Publisher Confirm*) rồi mới `ack` bản tin gốc; khi `x-death count >= 3`, worker gọi `nack(requeue=False)` đưa sang `tuition.dlq`, chấm dứt vòng lặp có biên `[1]`, `[4]`.
5. **Tự động khôi phục kết nối và xử lý an toàn khi đóng kênh:** Cả chiều gửi (`academic-service`) lẫn chiều nhận (`finance-consumer`) đều kết nối qua `aio_pika.connect_robust` để tự động nối lại sau khi `rabbitmq` khởi động lại, đồng thời bọc ngoại lệ `(AMQPException, RuntimeError, ConnectionError)` quanh thao tác `ack()`/`nack()` nhằm giữ nguyên thông điệp chưa xác nhận để giao lại mà không làm sập tiến trình `[4]`.

---

## 3.4. Thiết kế Cơ sở dữ liệu độc lập và Khóa lũy đẳng linh hoạt

### 3.4.1. Lược đồ 2 Cơ sở dữ liệu (`academic_db` & `finance_db`)

Hai tập tin khởi tạo [`init_academic.sql`](../../infra/postgres/init_academic.sql) và [`init_finance.sql`](../../infra/postgres/init_finance.sql) ép `SET TIME ZONE 'UTC'` và sử dụng hoàn toàn kiểu `TIMESTAMPTZ` cho mọi cột thời gian:

| CSDL | Tên bảng | Khóa chính & Cột trọng yếu | Mục đích thiết kế |
|:--- |:--- |:--- |:--- |
| **`academic_db`** | `tuition_requests` | `request_id UUID PK`, `mode`, `status`, `retry_count`, `sent_at`, `response_received_at`, `broker_confirmed_at`, `api_response_time_ms` | Theo dõi vòng đời yêu cầu phía gửi (`PENDING`, `COMPLETED`, `QUEUED`, `TIMEOUT`, `CONNECTION_REFUSED`, `HTTP_4XX`, `HTTP_5XX`, `PUBLISH_FAILED`) |
| **`academic_db`** | `academic_runtime_config` | `id SMALLINT PK (=1)`, `sync_retry_enabled`, `sync_max_retries`, `sync_timeout_sec` | Lưu bền vững cấu hình `sync_retry` phía Đào tạo |
| **`finance_db`** | `tuition_invoices` | `invoice_id BIGSERIAL PK`, `request_id UUID` *(chỉ đánh Index, **không** `UNIQUE`)*, `student_id`, `amount`, `source_mode`, `sent_at`, `received_at`, `processed_at` | Lưu hóa đơn học phí thực tế phát sinh |
| **`finance_db`** | `processed_requests` | **`request_id UUID PRIMARY KEY`**, `processed_at TIMESTAMPTZ` | **Bảng khóa lũy đẳng nguyên tử (*Idempotency Key Store*)** |
| **`finance_db`** | `finance_processing_logs` | `log_id BIGSERIAL PK`, `request_id`, `channel`, `redelivered`, `retry_attempt`, `idempotency_enabled`, `action_result`, `queue_wait_time_ms`, `processing_time_ms`, `e2e_latency_ms` | Nhật ký kiểm toán mọi lần xử lý, từ chối, retry hoặc bỏ qua bản tin trùng |
| **`finance_db`** | `finance_runtime_config` | `id SMALLINT PK (=1)`, `artificial_delay_ms`, `simulate_crash_before_ack`, `idempotency_enabled`, `simulate_transient_db_error` | Lưu cờ điều khiển thực nghiệm bền vững xuyên qua các lần `finance-consumer` khởi động lại |

### 3.4.2. Giải thích quyết định tách bảng `processed_requests`

Nếu đặt ràng buộc `UNIQUE(request_id)` cứng trực tiếp trên bảng `tuition_invoices`, PostgreSQL sẽ luôn ném lỗi `UniqueViolationError` ngay cả khi người vận hành muốn **tắt Idempotency** để minh họa trực quan hậu quả tạo 2 hóa đơn trùng ở Kịch bản 5. Do đó, nhóm tách khóa duy nhất sang bảng riêng `processed_requests` và thực thi trong cùng một giao dịch ACID tại [`processing.py`](../../finance-service/app/processing.py) `[6]`, `[9]`:

```sql
-- Khi idempotency_enabled = TRUE (trong cùng 1 BEGIN... COMMIT với INSERT tuition_invoices):
INSERT INTO processed_requests (request_id, processed_at)
VALUES ($1, $2)
ON CONFLICT (request_id) DO NOTHING
RETURNING request_id;
```

- **Khi `idempotency_enabled = TRUE` (Kịch bản 6):** Nếu `RETURNING` trả về `NULL` (khóa `request_id` đã tồn tại), giao dịch bỏ qua bước chèn `tuition_invoices`, ghi một dòng kiểm toán `action_result = 'DUPLICATE_SKIPPED'` vào `finance_processing_logs`, `COMMIT` và gửi `basic.ack` làm sạch hàng đợi.
- **Khi `idempotency_enabled = FALSE` (Kịch bản 5):** Hệ thống bỏ qua bảng `processed_requests`, cho phép bản tin giao lại (`redelivered = true`) chèn dòng hóa đơn thứ hai vào `tuition_invoices` để chứng minh thực nghiệm tính chất *At-least-once delivery*.

---

## 3.5. Phân tích 5 Sơ đồ tuần tự (Sequence Diagrams)

Năm sơ đồ tuần tự dưới đây mô hình hóa chính xác trình tự tương tác liên tiến trình của hệ thống qua các kịch bản hoạt động bình thường và sự cố:

### 3.5.1. Luồng 1 — Tích hợp Đồng bộ (REST) hoạt động bình thường

![Sơ đồ 1: Sync hoạt động bình thường](../diagrams/seq-01-sync-normal.svg)

*Hình 3.2: Sơ đồ tuần tự luồng Đồng bộ (REST) khi Finance hoạt động bình thường.*

`academic-service` lưu trạng thái `PENDING`, gửi `POST /api/tuition` kèm `X-Request-ID` và giữ kết nối chờ trọn thời gian `artificial_delay_ms` cùng bước `COMMIT` tại `finance_db` rồi mới nhận `201 Created` để cập nhật `COMPLETED` và trả `200 OK` về Client.

### 3.5.2. Luồng 2 — Tích hợp Đồng bộ khi Finance gián đoạn và cơ chế `sync_retry`

![Sơ đồ 2: Sync khi Finance sập và retry](../diagrams/seq-02-sync-finance-down-retry.svg)

*Hình 3.3: Sơ đồ tuần tự luồng Đồng bộ khi Finance sập hoặc quá thời gian chờ kèm `sync_retry`.*

Khi `finance-api` ngừng hoạt động hoặc quá tải vượt ngưỡng `3.0s`, ngay cả khi bật `sync_retry` tối đa 2 lần (`backoff = 0.15s`), cả 3 nỗ lực gọi HTTP đều thất bại trong cùng cửa sổ sự cố ngắn, kéo dài thời gian treo kết nối của người dùng và kết thúc bằng mã lỗi `503 CONNECTION_REFUSED` hoặc `504 TIMEOUT`.

### 3.5.3. Luồng 3 — Tích hợp Bất đồng bộ khi Finance tạm ngừng và khôi phục

![Sơ đồ 3: Async khi Finance sập và bật lại](../diagrams/seq-03-async-finance-down-recover.svg)

*Hình 3.4: Sơ đồ tuần tự luồng Bất đồng bộ bảo toàn thông điệp khi Finance tạm ngừng và tự động xử lý khi khôi phục.*

`academic-service` chỉ cần nhận *Publisher Confirm* từ `rabbitmq` để cập nhật `QUEUED` và giải phóng người dùng với `202 Accepted` sau vài mili-giây. Thông điệp nằm bền vững trên đĩa trong `tuition.queue` suốt thời gian `Finance` tắt và được `finance-consumer` tự động kéo về xử lý ngay khi khởi động lại.

### 3.5.4. Luồng 4 — Crash trước bước ACK và đối chứng Idempotency (ON / OFF)

![Sơ đồ 4: Async crash trước ACK và Idempotency](../diagrams/seq-04-async-crash-before-ack-idempotency.svg)

*Hình 3.5: Sơ đồ tuần tự hiện tượng giao lại thông điệp khi Consumer crash trước ACK và cơ chế chặn lặp bằng `processed_requests`.*

Ở lần giao đầu tiên (`redelivered = False`), `finance-consumer` đã `COMMIT` hóa đơn xong nhưng thoát đột ngột bằng `os._exit(1)` trước khi gửi `basic.ack`. RabbitMQ thu hồi thông điệp chưa xác nhận và giao lại với `redelivered = True` cho tiến trình consumer mới: nếu tắt Idempotency sẽ sinh hóa đơn thứ hai; nếu bật Idempotency, bảng khóa `processed_requests` chặn trùng ngay trong CSDL và ghi `DUPLICATE_SKIPPED`.

### 3.5.5. Luồng 5 — Phân luồng Poison Message sang DLQ và Lỗi tạm thời qua Retry Queue

![Sơ đồ 5: Poison Message DLQ và Retry Queue](../diagrams/seq-05-poison-message-retry-dlq.svg)

*Hình 3.6: Sơ đồ tuần tự cách ly Poison Message sang `tuition.dlq` và thử lại có biên qua `tuition.retry` (`x-death <= 3`).*

Thông điệp sai dữ liệu (`amount <= 0`, `credits <= 0`, thiếu `student_id` hoặc JSON hỏng) bị từ chối tức thời bằng `nack(requeue=False)` sang `tuition.dlq` để không gây nghẽn đầu hàng; trong khi lỗi tạm thời được đưa qua `tuition.retry` (`TTL = 3000ms`), đếm chính xác qua header `x-death` tối đa 3 chu kỳ trước khi chuyển sang `tuition.dlq`.

---

## 3.6. Chuẩn hóa đo lường độ trễ UTC, Nhật ký JSON và Giám sát Fallback

1. **Năm mốc thời gian UTC & Bốn chỉ số độ trễ:** Mọi container đặt `TZ=UTC` và phiên PostgreSQL chạy `SET TIME ZONE 'UTC'`. Hệ thống ghi nhận 5 mốc ISO-8601 mili-giây (`sent_at`, `response_received_at`, `broker_confirmed_at`, `received_at`, `processed_at`) và áp dụng hàm bảo vệ biên `calc_duration_ms(start, end) = round(max(0.0, (end - start) * 1000), 3)` để chống sai số đồng hồ phân tán `[2]` và tách bạch *API Response Time*, *Queue Wait Time*, *Processing Time* cùng *End-to-End Latency*.
2. **Nhật ký cấu trúc NDJSON gắn Correlation ID:** Module dùng chung [`shared/logger.py`](../../shared/logger.py) gắn `JsonLogFormatter` cho cả logger ứng dụng lẫn `root` / `uvicorn` / `aio_pika`, kết hợp `contextvars.ContextVar("request_id")` an toàn đồng thời trên `asyncio` để mọi dòng log in ra `stdout` của cả 3 container Python đều mang đúng `request_id`.
3. **Giám sát chống treo `0.4s`:** Endpoint `GET /monitor/overview` tại [`monitor.py`](../../academic-service/app/routers/monitor.py) truy vấn song song `finance-api` và RabbitMQ Management API bằng `asyncio.gather(..., return_exceptions=True)` với `timeout = 0.4s`. Khi `Finance` bị tắt trong thực nghiệm, API không bao giờ trả lỗi `500` hay làm đơ giao diện mà trả ngay `200 OK` kèm `finance_online: false`, danh sách yêu cầu từ `academic_db` và số lượng tin `Ready` đang tích tụ trong `tuition.queue`.

---

# CHƯƠNG 4. KẾT QUẢ THỰC NGHIỆM VÀ ĐÁNH GIÁ ĐỊNH LƯỢNG

Chương này trình bày toàn bộ kết quả đo đạc thực nghiệm được thực hiện trên hệ thống nguyên mẫu hoàn chỉnh gồm 6 container Docker độc lập. Mọi số liệu, bảng biểu và biểu đồ đều được trích xuất trực tiếp từ các tệp bằng chứng CSV/JSONL của **8 kịch bản thực nghiệm** (tổng cộng **549 giao dịch** đo đạc có mã tương quan `request_id` duy nhất), nhằm trả lời định lượng cho sự đánh đổi giữa **Tích hợp đồng bộ (REST API)** và **Tích hợp bất đồng bộ qua Middleware (RabbitMQ)**.

---

## 4.1. Môi trường thực nghiệm, Quy chuẩn đo lường và Kiểm chứng hạ tầng

### 4.1.1. Cấu hình môi trường và kiểm chứng sẵn sàng hạ tầng

Toàn bộ thí nghiệm được thực thi cục bộ trên Docker Desktop (`v29.1.3`, WSL2 backend) với mạng nội bộ tách biệt `btl_net`, cấu trúc 6 container và kiểm tra tự động trước khi đo đạc:

| Thành phần Container | Công nghệ / Phiên bản | Vai trò trong thực nghiệm | Cổng giao tiếp |
|:--- |:--- |:--- |:---: |
| `academic-db` | PostgreSQL `16-alpine` | CSDL riêng của phân hệ Đào tạo (`tuition_requests`), `TZ=UTC` | nội bộ `5432` |
| `finance-db` | PostgreSQL `16-alpine` | CSDL riêng của phân hệ Tài chính (`tuition_invoices`, `processed_requests`, `finance_processing_logs`, `finance_runtime_config`), `TZ=UTC` | nội bộ `5432` |
| `rabbitmq` | RabbitMQ `3.13.7-management` | Message Broker bền vững (`RABBITMQ_NODENAME=rabbit@rabbitmq`, volume `rabbitmq_data`, 3 queue `durable=true`) | `5672`, UI `15672` |
| `academic-service` | Python 3.12 / FastAPI / `httpx` / `aio-pika` | Cổng nhận yêu cầu `SYNC`/`ASYNC`, Monitor API (`/monitor/*`) và Demo Dashboard tĩnh | `8001` |
| `finance-api` | Python 3.12 / FastAPI / `asyncpg` | REST server xử lý đồng bộ (`POST /api/tuition`) và API cấu hình runtime (`PATCH /api/config`) | `8002` |
| `finance-consumer` | Python 3.12 / `aio-pika` / `asyncpg` | Worker độc lập đọc `tuition.queue` (`prefetch_count=1`, Manual ACK, `restart: always`) | nội bộ |

Trước khi khởi chạy bộ benchmark, hệ thống đã vượt qua hai vòng kiểm định tự động bắt buộc:
- **Smoke Test hạ tầng (`scripts/check_env.sh --up --timeout 120`):** Đạt **18/18 bài kiểm tra PASS** — xác nhận đủ 6/6 container ở trạng thái `running (healthy)`, tên node cố định `rabbit@rabbitmq`, 3 queue bền vững (`tuition.queue`, `tuition.retry`, `tuition.dlq`), `consumers = 1`, cấu trúc schema không đặt `UNIQUE(request_id)` trên `tuition_invoices`, và kết nối mạng nội bộ `btl_net` thông suốt.
- **Kiểm thử tích hợp & Checklist kỹ thuật ([`tests/integration/`](../../tests/integration/README.md)):** Đạt **42/42 bài kiểm tra PASS** khi chạy với cờ bắt buộc `LIVE_E2E=1` (gồm **39/39 bài kiểm thử offline** cho hợp đồng API, Idempotency/Retry, thứ tự purge → chờ `messages_unacknowledged == 0` → `TRUNCATE`, xác thực `MONITOR_RESET_TOKEN` + chốt Host/Origin cục bộ, cột `warnings` cùng chống CSV formula injection, ánh xạ `retry_attempt` Async; cộng **3/3 bài E2E `@pytest.mark.live`** chạy trực tiếp trên 6 container sống cho Happy Path Sync/Async + Export CSV, Idempotency ON vs OFF và Poison Message → DLQ — không skip âm thầm).

### 4.1.2. Chuẩn mốc thời gian UTC và công thức 4 chỉ số độ trễ

Bám sát đặc tả đo lường, toàn bộ 6 container đồng bộ múi giờ `UTC` và lưu đầy đủ 5 mốc thời gian chuẩn ISO-8601 có độ chính xác mili-giây (`.mmmZ`) gắn với cùng một `request_id` (`UUID v4`) để tính 4 chỉ số định lượng:

1. **API Response Time (`api_response_time_ms`):**
   - Nhánh `SYNC`: $t_{\text{response\_received}} - t_{\text{sent}}$ (thời gian `Academic` chờ `Finance` xử lý xong và trả HTTP).
   - Nhánh `ASYNC`: $t_{\text{broker\_confirmed}} - t_{\text{sent}}$ (thời gian `Academic` publish lên RabbitMQ và nhận *Publisher Confirm*).
2. **Queue Wait Time (`queue_wait_time_ms`):**
   - Nhánh `SYNC`: luôn bằng $0\text{ ms}$ (không đi qua hàng đợi).
   - Nhánh `ASYNC`: $\max(0,\; t_{\text{received}} - t_{\text{broker\_confirmed}})$ — thời gian thông điệp nằm chờ trong hàng đợi trước khi `finance-consumer` tiếp nhận.
3. **Processing Time (`processing_time_ms`):** $\max(0,\; t_{\text{processed}} - t_{\text{received}})$ — thời gian xử lý nghiệp vụ và ghi CSDL tại `Finance` (chịu tác động của `artificial_delay_ms`).
4. **End-to-End Latency (`e2e_latency_ms`):**
   - Nhánh `SYNC`: theo quy ước thống nhất, đo tại phía gọi `academic-service` là $t_{\text{response\_received}} - t_{\text{sent}}$ (bằng `api_response_time_ms`, luôn $\ge$ `processing_time_ms` do bao gồm overhead mạng HTTP/JSON; để trống nếu giao dịch `TIMEOUT` chưa hoàn tất).
   - Nhánh `ASYNC`: $\max(0,\; t_{\text{processed}} - t_{\text{sent}})$ — tổng thời gian từ lúc sinh viên bấm gửi tại `Academic` đến khi hóa đơn được ghi hoàn tất trong `finance_db`.

> **Lưu ý phương pháp luận về đồng hồ ảo hóa (WSL2 Wall-Clock Step):** Trong quá trình chạy Kịch bản 1 và Kịch bản 4 trên Docker Desktop (WSL2), cơ chế đồng bộ thời gian nền giữa Windows Host và Linux VM (*Hyper-V time-sync*) đôi khi tạo ra bước nhảy đồng hồ tường (*wall-clock step*) $\pm 5{,}56\text{ s}$ trên một số ít mẫu (ví dụ mẫu `#1`, `#12`, `#13` ở Kịch bản 1), trong khi đồng hồ đơn điệu phía client (`client_wall_ms` đo bằng `time.perf_counter()`) hoàn toàn ổn định (`317,2–339,6 ms`). Hiện tượng này minh họa trực tiếp cảnh báo kinh điển của Kleppmann về *Unreliable Clocks* trong hệ phân tán `[2]` (tính khoảng thời gian bằng hiệu hai mốc đồng hồ tường có thể bị lệch khi tiến trình NTP/Hyper-V chỉnh giờ đột ngột). Để loại bỏ độ méo của trung bình cộng (`Avg`) trước các điểm ngoại lai này, nhóm sử dụng **Trung vị (`P50`) và Phân vị thứ 95 (`P95`)** làm thước đo chuẩn trên toàn bộ các biểu đồ phân tích hiệu năng, đồng thời công bố minh bạch cả giá trị `Avg`, `Min`, `Max` trong các tệp bằng chứng gốc.

---

## 4.2. Kết quả và phân tích chi tiết 8 Kịch bản thực nghiệm

### 4.2.1. Kịch bản 1: Baseline — Hoạt động bình thường (20 Sync vs 20 Async)

- **Thiết lập:** Cả 6 container ở trạng thái `healthy`, độ trễ xử lý giả lập `artificial_delay_ms = 300 ms`, `idempotency_enabled = TRUE`, `sync_retry_enabled = FALSE`. Script `run_benchmark.py` gửi tuần tự 20 request `SYNC` và 20 request `ASYNC` (tổng 40 giao dịch trong [`test1_normal.csv`](../evidence/scenario1_baseline/test1_normal.csv)).

| Pha thực nghiệm | Kênh | n | Tỷ lệ thành công | HTTP trả về | `api_response_time_ms` (P50 / P95) | `queue_wait_time_ms` (P50 / P95) | `processing_time_ms` (P50 / P95) | `e2e_latency_ms` (P50 / P95) | `client_wall_ms` (min–max) |
|:--- |:---: |:---: |:---: |:---: |:---: |:---: |:---: |:---: |:---: |
| **1. Baseline Sync** | `SYNC` | 20 | **20/20 (100%)** | `200 OK` | **`310,41`** / `314,37` | `0,00` / `0,00` | `300,81` / `301,72` | **`310,41`** / `314,37` | `317,2–339,6` |
| **2. Baseline Async** | `ASYNC` | 20 | **20/20 (100%)** | `202 Accepted` | **`4,31`** / `5,95` | `2941,99` / `5547,58` | `301,22` / `301,51` | **`2949,38`** / `5565,42` | `8,7–22,3` |

![Biểu đồ 1: So sánh API Response Time và End-to-End Latency](../evidence/charts/chart1_response_vs_e2e.png)

*Hình 4.1: So sánh độ trễ phản hồi API (`api_response_time_ms`) và độ trễ đầu-cuối (`e2e_latency_ms`) tại trung vị P50 trong Kịch bản 1 (Delay Finance 300 ms).*

![Biểu đồ 2: Phân rã Thời gian chờ hàng đợi và Thời gian xử lý Finance](../evidence/charts/chart2_latency_breakdown.png)

*Hình 4.2: Phân rã thời gian xử lý thành Queue Wait Time và Finance Processing Time (P50) giữa nhánh Đồng bộ và Bất đồng bộ.*

![Giao diện Web Monitor Dashboard đối chứng Baseline Sync và Async](../evidence/scenario1_baseline/dashboard_baseline_ui.png)

*Hình 4.3: Ảnh chụp giao diện Web Monitor Dashboard (`http://localhost:8001`) đối chứng trực tiếp luồng Đồng bộ (REST) và Bất đồng bộ (RabbitMQ) với độ trễ Finance 300 ms.*

**Phân tích định lượng:**
1. **Tốc độ phản hồi phía người dùng của Async vượt trội ~72 lần:** Ở mức trung vị P50, `POST /academic/tuition/async` trả `202 Accepted` chỉ sau **`4,31 ms`** (P95 `5,95 ms`), trong khi `POST /academic/tuition/sync` phải giữ kết nối chờ trọn **`310,41 ms`** (gồm `300,81 ms` xử lý tại Finance cộng `~9,6 ms` overhead HTTP/DB). Toàn bộ 20 request Async được phía client gửi hoàn tất chỉ trong **`~0,274 giây`**, nhanh hơn **~24 lần** so với **`~6,5 giây`** ở chế độ Sync tuần tự.
2. **Bản chất của độ trễ E2E Async (`2949,38 ms`) lớn hơn Sync (`310,41 ms`):** Hình 4.2 chứng minh phần lớn độ trễ E2E ở nhánh Async không đến từ tốc độ xử lý (`processing_time_ms` của hai bên tương đương nhau: `300,81 ms` vs `301,22 ms`) mà đến từ `queue_wait_time_ms` (`2941,99 ms` tại P50). Nguyên nhân tuân theo lý thuyết hàng đợi *M/D/1*: do nhánh Async giải phóng client cực nhanh, cả 20 yêu cầu được bơm vào `tuition.queue` gần như tức thời trong `0,274 s`, tạo thành hàng đợi cho **1 consumer duy nhất** đang giới hạn `prefetch_count = 1`. Thông điệp thứ $k$ ($k = 1 \dots 20$) phải chờ tuyến tính xấp xỉ $(k - 1) \times 301\text{ ms}$ (từ `4,86 ms` ở tin `#1` tăng đều đến `5547,58 ms` ở tin `#20`). Ngược lại, ở nhánh Sync, chính việc buộc client đứng chờ `310 ms/request` đã vô tình điều tiết tốc độ gửi xuống thấp hơn công suất Finance nên không hình thành hàng đợi.

---

### 4.2.2. Kịch bản 2: Finance tạm ngừng và khôi phục

- **Thiết lập:** Sau pha baseline kiểm chứng 2 Sync + 2 Async, thực nghiệm chạy `docker compose stop finance-api finance-consumer` để mô phỏng phân hệ Tài chính ngừng hoạt động hoàn toàn, bắn 10 request Sync (`sync_retry_enabled = FALSE`) và 10 request Async, sau đó chạy `docker compose start` để đo quá trình khôi phục và drain hàng đợi (tổng 27 giao dịch trong [`test2_downtime.csv`](../evidence/scenario2_finance_downtime/test2_downtime.csv)).

| Pha | Trạng thái Finance | Kênh | n | HTTP trả về | Trạng thái `academic_db` | Kết quả `finance_db` | `api_response_time_ms` (P50 / Max) | `queue_wait_time_ms` (min–max) | `e2e_latency_ms` (min–max) |
|:--- |:---: |:---: |:---: |:---: |:---: |:---: |:---: |:---: |:---: |
| **1. Baseline** | `up` | `SYNC` | 2 | `200 OK` | `COMPLETED` (2/2) | `PROCESSED` (2/2) | `319,9` / `326,3` | `0,0` | `313,4–326,3` |
| **1. Baseline** | `up` | `ASYNC` | 2 | `202 Accepted` | `QUEUED` (2/2) | `PROCESSED` (2/2) | `7,3` / `9,0` | `6,8–298,9` | `309,3–600,1` |
| **2. Finance TẮT** | `exited` | `SYNC` | 10 | **`504 Gateway Timeout`** | `TIMEOUT` (10/10) | **0/10** *(mất yêu cầu)* | **`3005,4`** / `3012,2` | — | — |
| **2. Finance TẮT** | `exited` | `ASYNC` | 10 | **`202 Accepted`** | `QUEUED` (10/10) | **10/10** *(sau khi bật)* | **`5,5`** / `6,5` | **`3359,2–5950,5`** | `3665,0–6252,1` |
| **3. Finance BẬT LẠI** | `up` | `ASYNC` | 3 | `202 Accepted` | `QUEUED` (3/3) | `PROCESSED` (3/3) | `5,3` / `5,8` | `5,2–592,6` | `307,0–894,3` |

![Biểu đồ 3: Tỷ lệ thành công khi Finance gián đoạn và khôi phục](../evidence/charts/chart3_downtime_success_rate.png)

*Hình 4.4: Tỷ lệ thành công giữa SYNC (0,0%) và ASYNC (100,0% tiếp nhận lúc tắt & 100,0% xử lý sau khôi phục) trong Kịch bản 2.*

![Giao diện Web Dashboard khi Finance tạm ngừng hoạt động](../evidence/scenario2_finance_down/dashboard_finance_down_ui.png)

*Hình 4.5: Ảnh chụp giao diện Web Dashboard ở chế độ Graceful Fallback khi dừng `finance-api` và `finance-consumer` (SYNC báo `TIMEOUT`, ASYNC vẫn tiếp nhận `202 QUEUED`).*

![Giao diện RabbitMQ Management UI khi thông điệp chờ trong tuition.queue](../evidence/scenario2_finance_down/rabbitmq_queue_ready_ui.png)

*Hình 4.6: Ảnh chụp giao diện Web RabbitMQ Management UI (`http://localhost:15672/#/queues`) ghi nhận `tuition.queue` lưu giữ bền vững các thông điệp ở trạng thái `Ready` khi Consumer tạm ngừng.*

![Giao diện Web Dashboard sau khi khởi động lại Finance và tự động xử lý xong hàng đợi](../evidence/scenario2_finance_down/dashboard_recovered_ui.png)

*Hình 4.7: Ảnh chụp giao diện Web Dashboard sau khi khởi động lại `finance-api` và `finance-consumer`: toàn bộ yêu cầu ASYNC tự động chuyển sang `PROCESSED` trong khi các yêu cầu SYNC trước đó không thể tự phục hồi.*

**Phân tích định lượng:**
1. **Đứt gãy tính sẵn sàng trên nhánh Đồng bộ (0/10 thành công):** Khi `finance-api` dừng bằng `docker compose stop`, endpoint mạng vẫn lưu trên `btl_net` khiến gói TCP SYN bị drop thay vì trả RST; `httpx` phía `academic-service` phải chờ kịch ngưỡng `SYNC_TIMEOUT_SECONDS = 3,0 s` rồi trả **`504 Gateway Timeout`** (`error_code = FINANCE_TIMEOUT`, `api_response_time_ms` P50 = `3005,4 ms`). Tổng cộng 10 yêu cầu Sync đã khiến người dùng bị treo **`30,06 giây`** vô ích và **100% yêu cầu bị thất bại hoàn toàn**.
2. **Bảo toàn 100% yêu cầu nhờ RabbitMQ (10/10 tiếp nhận & 10/10 xử lý):** Trong đúng khoảng thời gian Finance tắt, nhánh Async vẫn trả **`202 Accepted`** trong **`5,5 ms`** (`P50`). Ảnh chụp bộ đếm hàng đợi (`rabbitmq_queue_state.csv`) xác nhận `tuition.queue` giữ nguyên **`Ready = 10`, `Unacked = 0`, `Consumers = 0`**, trong khi Demo Dashboard vẫn hiển thị khỏe mạnh nhờ cơ chế timeout `0,4 s` + fallback an toàn của `GET /monitor/overview`. Ngay khi `finance-consumer` khởi động lại, toàn bộ 10 thông điệp được tự động xử lý nối đuôi với `queue_wait_time_ms` từ `3,36 s` đến `5,95 s` (phản ánh chính xác khoảng thời gian Finance bị tắt), đạt **15/15 (100%)** hoàn tất mà sinh viên không phải thao tác gửi lại.

---

### 4.2.3. Kịch bản 3: Khởi động lại RabbitMQ — Kiểm chứng tính bền vững (Persistence)

- **Thiết lập:** Tạm dừng `finance-api` và `finance-consumer` để thông điệp tích tụ trong hàng đợi → bắn 10 request Async (`delivery_mode = 2`, `durable = true`, Publisher Confirms bật) → thực thi **`docker restart rabbitmq`** (gây gián đoạn Broker thực tế `~20,6 giây`) → kiểm tra lại số lượng tin trong hàng đợi → bật lại `finance-consumer` để xác nhận xử lý đủ 10/10 (tổng 10 giao dịch trong [`test3_rabbitmq_restart.csv`](../evidence/scenario3_rabbitmq_restart/test3_rabbitmq_restart.csv)).

| Pha đo đạc (`rabbitmq_queue_state.csv`) | Thời điểm (UTC) | `tuition.queue` Ready | Unacked | Consumers | Diễn giải kỹ thuật |
|:--- |:---: |:---: |:---: |:---: |:--- |
| **1. Trước khi restart Broker** | `13:41:05.959Z` | **10** | 0 | 0 | 10 thông điệp đã được Broker confirm và ghi bền vững xuống đĩa |
| **2. Sau `docker restart rabbitmq`** | `13:41:26.535Z` | **10** | 0 | 0 | **Bảo toàn 10/10 thông điệp** sau ~20,6 s Broker khởi động lại |
| **3. Sau khi Consumer reconnect & drain** | `13:41:33.682Z` | **0** | 0 | 1 | `aio_pika.connect_robust` tự nối lại, xử lý sạch 10/10 hóa đơn |

**Các chỉ số đo được trên 10 giao dịch:**
- Tỷ lệ tiếp nhận lúc gửi: **10/10 (`202 Accepted`, `QUEUED`)**, `api_response_time_ms` P50 = **`7,3 ms`** (Max `12,4 ms`).
- Thời gian chờ xuyên qua chu kỳ restart Broker (`queue_wait_time_ms`): **`24.298 – 26.898 ms`** (trung bình **`25.602 ms`**).
- Thời gian xử lý (`processing_time_ms`): `301–305 ms`; độ trễ đầu-cuối (`e2e_latency_ms`): **`24.603 – 27.200 ms`** (trung bình `25.904 ms`).
- Tỷ lệ hoàn tất cuối cùng: **10/10 (`PROCESSED`)**, **0 tin bị mất, 0 tin bị trùng**.

**Phân tích định lượng:** Ba lớp phòng vệ bền vững (`RABBITMQ_NODENAME=rabbit@rabbitmq` cố định giữ nguyên định danh Mnesia + named volume `rabbitmq_data` + `durable=true` & `delivery_mode=2`) hoạt động đồng bộ `[4]`. Thời gian gián đoạn của Broker chỉ chuyển hóa tuyến tính vào `queue_wait_time_ms` (`~25,6 s`) thay vì biến thành mất mát dữ liệu. Đồng thời, cả `academic-service` lẫn `finance-consumer` đều tự khôi phục kết nối AMQP nhờ `connect_robust` mà không cần khởi động lại tiến trình ứng dụng.

---

### 4.2.4. Kịch bản 4: Tải đột biến 150 Request đồng thời (3 pha, 450 giao dịch)

- **Thiết lập:** Mô phỏng đỉnh tải mở cổng đăng ký tín chỉ bằng `asyncio.gather` bắn đồng thời **150 request** vào `academic-service` ở độ trễ Finance `300 ms` (`SYNC_TIMEOUT_SECONDS = 3,0 s`) qua 3 pha tách biệt: (1) `SYNC` tắt Retry, (2) `SYNC` bật Retry tối đa 2 lần, và (3) `ASYNC` qua RabbitMQ (tổng **450 giao dịch** trong [`test4_spike_load.csv`](../evidence/scenario4_spike_load/test4_spike_load.csv)).

| Pha thực nghiệm | Chế độ | n | Thành công | `api_response_time_ms` (Avg / P50 / P95 / Max) | `queue_wait_time_ms` (P50 / P95 / Max) | `processing_time_ms` (P50) | `e2e_latency_ms` (P50 / P95) |
|:--- |:---: |:---: |:---: |:---: |:---: |:---: |:---: |
| **Pha 1** | `SYNC` (Không retry) | 150 | **150/150 (100%)** | `409,05` / `403,44` / **`488,63`** / `513,11` | `0,00` / `0,00` / `0,00` | `300,88` | `403,44` / `488,63` |
| **Pha 2** | `SYNC` (Retry ×2) | 150 | **150/150 (100%)** | `713,53` / `677,67` / **`1223,38`** / `1378,76` | `0,00` / `0,00` / `0,00` | `301,07` | `677,67` / `1223,38` |
| **Pha 3** | `ASYNC` (RabbitMQ) | 150 | **150/150 (100%)** | `197,30` / `229,34` / **`249,81`** / `253,33` | `22911,71` / `43506,99` / `47858,40` | `301,29` | `23118,70` / `43808,08` |

![Biểu đồ 4: Hiệu năng dưới Tải đột biến 150 Request đồng thời](../evidence/charts/chart4_spike_load_150.png)

*Hình 4.8: Tỷ lệ thành công và P95 API Response Time dưới tải đột biến 150 request đồng thời ở 3 chế độ (Kịch bản 4).*

**Phân tích định lượng:**
1. **Độ trễ phản hồi P95 phía Academic của Async nhanh gấp 1,96× đến 4,90× so với Sync:** Khi 150 kết nối đồng loạt ập tới, nhánh `ASYNC` giữ P95 chỉ **`249,81 ms`** (Max `253,33 ms` — không một sinh viên nào phải chờ quá 0,26 s). Trái lại, nhánh `SYNC (Không retry)` tăng P95 lên **`488,63 ms`**, và khi bật `SYNC (Retry ×2)` P95 vọt lên **`1223,38 ms`** (Max `1378,76 ms`) do cạnh tranh đồng thời trên pool kết nối HTTP/DB.
2. **Đánh giá khách quan hai yếu tố kỹ thuật (`asyncio.sleep` phía Server & `ThreadPoolExecutor` phía Client):**
   - *Phía Server (`finance-api`):* Hai pha Sync vẫn đạt tỷ lệ thành công 100% tại mốc `delay = 300 ms` là vì `finance-api` dùng kiến trúc event-loop phi đồng bộ của FastAPI (`asyncio.sleep(0.3)` không khóa CPU) và độ trễ giả lập `300 ms` nhỏ hơn nhiều lần ngưỡng `timeout = 3000 ms`. Nếu tải nghiệp vụ phía Finance là truy vấn khóa bảng CSDL nặng hoặc thời gian xử lý tiến gần ngưỡng timeout (như Kịch bản 2), toàn bộ 150 luồng Sync sẽ đồng loạt rơi vào `504 TIMEOUT`, và cơ chế `Retry ×2` lúc đó sẽ nhân lưu lượng gấp 3 lần (*Retry Storm*), khiến hệ thống suy sụp nhanh hơn.
   - *Phía bộ tạo tải (`run_benchmark.py`):* Để chạy độc lập bằng thư viện chuẩn Python (zero third-party dependency), script tạo tải 150 request đồng thời bằng `ThreadPoolExecutor(max_workers=150)` kết hợp `urllib.request` blocking. Chi phí khởi tạo 150 luồng hệ điều hành và chuyển ngữ cảnh GIL làm thời gian tường phía client (`client_wall_ms`: `69,9–529,7 ms` ở Async, lên tới `1517,5 ms` ở Sync Retry ×2) và nhịp đẩy kết nối vào socket nhạy cảm nhất định với cấu hình CPU của máy chạy test; tuy nhiên chỉ số `api_response_time_ms` trong Bảng và Hình 4.8 được đóng dấu trực tiếp phía server `academic-service`, nên phản ánh trung thực sự chênh lệch tải nội tại giữa hai cơ chế tích hợp trên cùng một phần cứng.
3. **Hiệu ứng làm phẳng tải (*Queue-Based Load Leveling* `[1]`):** RabbitMQ tiếp nhận toàn bộ 150 yêu cầu trong `~0,25 s` rồi xả đều đặn sang `finance-consumer` theo nhịp `prefetch_count = 1`, giúp tải CPU và kết nối DB của Finance hoàn toàn phẳng suốt `~47,8 s` drain (`queue_wait_time_ms` tăng tuyến tính tới Max `47.858,40 ms` ≈ $150 \times 301\text{ ms}$ + overhead DB/ACK). Đây là minh chứng trực tiếp cho đánh đổi cốt lõi: *bảo vệ hạ tầng hậu trường và giữ phản hồi người dùng dưới 250 ms, đổi lấy sự chấp nhận độ trễ xử lý nền theo mô hình nhất quán cuối cùng (Eventual Consistency)*.

---

### 4.2.5. Kịch bản 5 & Kịch bản 6: Đối chứng Xử lý lặp khi Consumer Crash trước ACK (Idempotency OFF vs ON)

- **Thiết lập:** Cả hai kịch bản cùng bật cờ `simulate_crash_before_ack = TRUE` (`artificial_delay_ms = 0 ms`) và gửi **1 yêu cầu Async duy nhất** (`student_id = B22DCCN777`, `amount = 9.900.000 VNĐ`). Sau khi `finance-consumer` commit hóa đơn vào `finance_db`, tiến trình cố ý thoát đột ngột (`os._exit(1)`) **trước khi gửi `basic.ack`** về RabbitMQ. Nhờ điều kiện bảo vệ `NOT message.redelivered`, khi Docker tự khởi động lại `finance-consumer` (`restart: always`), Broker giao lại đúng thông điệp đó với cờ `redelivered = true` và consumer không bị vòng lặp crash. Điểm khác biệt duy nhất giữa hai kịch bản là trạng thái khóa lũy đẳng `idempotency_enabled` (`FALSE` ở Kịch bản 5 so với `TRUE` ở Kịch bản 6).

| Tiêu chí đối chứng | Kịch bản 5 (**TẮT Idempotency**) | Kịch bản 6 (**BẬT Idempotency**) |
|:--- |:---: |:---: |
| `request_id` thử nghiệm | `72a7b1ff-af12-4690-a379-843b37d23e49` | `e1a4a62f-eab5-4ca7-b391-19fa7a9156b4` |
| Số yêu cầu sinh viên gửi | `1` (`202 Accepted`, `11,45 ms`) | `1` (`202 Accepted`, `12,17 ms`) |
| Số lần Consumer nhận tin (At-least-once) | **2 lần** (`redelivered=False` → `True`) | **2 lần** (`redelivered=False` → `True`) |
| Chuỗi `action_result` trong `finance_processing_logs` | `CRASH_BEFORE_ACK` → **`PROCESSED`** | `CRASH_BEFORE_ACK` → **`DUPLICATE_SKIPPED`** |
| Thời gian phục hồi & giao lại (`queue_wait` lần 2) | `1803,73 ms` *(~1,79 s restart)* | `1762,51 ms` *(~1,76 s restart)* |
| **Số hóa đơn tạo trong `tuition_invoices`** | **2 hóa đơn trùng (`#1`, `#2` — 19.800.000 đ)** | **1 hóa đơn duy nhất (`#1` — 9.900.000 đ)** |
| Thời gian xử lý lần đầu (`processing_time_ms`) | `4,50 ms` | `5,28 ms` *(chi phí khóa < 1 ms)* |

![Biểu đồ 5: Tác động của Idempotency khi Consumer Crash trước ACK](../evidence/charts/chart5_idempotency_comparison.png)

*Hình 4.9: Đối chứng số lần Consumer nhận tin (At-least-once) và số hóa đơn được tạo trong `finance_db` khi TẮT vs BẬT Idempotency (Kịch bản 5 & 6).*

![Giao diện Web Dashboard kiểm chứng Idempotency ON chặn trùng lặp sau Crash-Before-ACK](../evidence/scenario6_idempotency_on/dashboard_idempotency_on_ui.png)

*Hình 4.10: Ảnh chụp giao diện Web Dashboard kiểm chứng Kịch bản 6 (Bật Idempotency): sau sự cố Crash-Before-ACK (`Crash: 1`), bản tin giao lại (`REDELIVERED`) bị chặn trùng (`DUPLICATE_SKIPPED`, `Chặn lặp: 1`) và chỉ tồn tại duy nhất 1 hóa đơn trong `finance_db`.*

**Phân tích định lượng:**
1. **Bằng chứng thực nghiệm của "hiệu ứng lặp" (*At-least-once Delivery*):** Do RabbitMQ không thể biết tiến trình consumer đã commit DB thành công hay chưa trước khi mất kết nối TCP, Broker buộc phải giao lại thông điệp chưa được ACK. Khi tắt Idempotency (Kịch bản 5), bảng `tuition_invoices` (không đặt `UNIQUE(request_id)`) ghi nhận **2 bản ghi hóa đơn giống hệt nhau** (`invoice_id = 1` lúc `13:41:43.789Z` và `invoice_id = 2` lúc `13:41:45.586Z`), gây sai lệch tài chính nghiêm trọng (thu học phí 2 lần cho 1 lượt đăng ký).
2. **Đạt *Exactly-Once về mặt nghiệp vụ* với chi phí gần như bằng 0:** Khi bật Idempotency (Kịch bản 6), lệnh `INSERT INTO processed_requests(request_id) ON CONFLICT DO NOTHING` được thực thi **nguyên tử trong cùng một local ACID transaction** với `INSERT INTO tuition_invoices` `[1]`, `[3]`. Ở lần giao lại (`redelivered = true`), xung đột khóa chính được phát hiện ngay lập tức, consumer ghi nhận `DUPLICATE_SKIPPED`, bỏ qua tạo hóa đơn thứ hai và gửi `ACK` làm sạch hàng đợi. Tổng chi phí thời gian của khóa lũy đẳng trong PostgreSQL chỉ dưới **`1 ms`** (`5,28 ms` vs `4,50 ms`), nhưng loại bỏ hoàn toàn cửa sổ *race condition* so với việc dùng khóa rời trên Redis.

---

### 4.2.6. Kịch bản 7: Phân luồng lỗi và cách ly Poison Message vào DLQ

- **Thiết lập:** Thiết lập `artificial_delay_ms = 100 ms`, `idempotency_enabled = TRUE`, gửi xen kẽ **7 request Async** gồm 5 yêu cầu hợp lệ và 2 *Poison Message* (`amount = -500.000` và `student_id = ""`) cách nhau `350 ms` (bằng chứng trong [`test7_poison_dlq.csv`](../evidence/scenario7_poison_dlq/test7_poison_dlq.csv) và [`tuition_dlq_messages.json`](../evidence/scenario7_poison_dlq/tuition_dlq_messages.json)).

| STT | Pha kiểm thử | Dữ liệu đầu vào | HTTP | `action_result` | `invoice_id` | `processing_time_ms` | Điểm đến cuối cùng |
|:---: |:--- |:--- |:---: |:--- |:---: |:---: |:--- |
| 1 | `2_valid_before` | `B22DCCN801` (hợp lệ) | `202` | `PROCESSED` | **1** | `102,94` | `tuition_invoices` |
| 2 | `3_poison_negative_amount` | `B22DCCN802`, `amount = -500.000` | `202` | **`VALIDATION_REJECTED`** | — | `0,00` | **`tuition.dlq`** (`x-death: rejected`) |
| 3 | `4_valid_middle` | `B22DCCN803` (hợp lệ) | `202` | `PROCESSED` | **2** | `101,65` | `tuition_invoices` |
| 4 | `5_poison_missing_student_id` | `student_id = ""` (rỗng) | `202` | **`VALIDATION_REJECTED`** | — | `0,00` | **`tuition.dlq`** (`x-death: rejected`) |
| 5 | `6_valid_after` | `B22DCCN804` (hợp lệ) | `202` | `PROCESSED` | **3** | `102,05` | `tuition_invoices` |
| 6 | `6_valid_after` | `B22DCCN805` (hợp lệ) | `202` | `PROCESSED` | **4** | `102,56` | `tuition_invoices` |
| 7 | `6_valid_after` | `B22DCCN806` (hợp lệ) | `202` | `PROCESSED` | **5** | `102,04` | `tuition_invoices` |

**Trạng thái hàng đợi sau kết thúc (`rabbitmq_queue_state.csv`):**
- `tuition.queue`: `Ready = 0`, `Unacked = 0`, `Consumers = 1` (thông suốt hoàn toàn, không bị tắc nghẽn đầu hàng — *Head-of-Line Blocking*).
- `tuition.retry`: **`Ready = 0`** — xác nhận đúng nguyên tắc phân loại lỗi: lỗi nghiệp vụ bất biến (*Poison Message*) không bị retry vô ích.
- `tuition.dlq`: **`Ready = 2`** — lưu nguyên vẹn 2 payload lỗi kèm header `x-death.reason = rejected` và routing key `tuition.dead`.

**Phân tích định lượng:** Toàn bộ 5 yêu cầu hợp lệ xen kẽ trước, giữa và sau 2 thông điệp lỗi đều được xử lý liên tục (`invoice_id` 1 → 5 không đứt đoạn, `processing_time_ms` ổn định `101,65–102,94 ms`, `e2e_latency_ms ≈ 107 ms`). Cơ chế `message.nack(requeue=False)` kết hợp Dead Letter Exchange (`tuition.dlx`) đã cách ly triệt để dữ liệu độc hại để kỹ sư vận hành có thể kiểm tra ngoại tuyến, thay vì làm sập hoặc treo vòng lặp vô hạn trên luồng sản xuất chính `[1]`, `[4]`.

---

### 4.2.7. Kịch bản 8: Khi chính RabbitMQ gián đoạn (Broker Failure) & Đối chứng SPOF

- **Thiết lập:** Nhằm tránh góc nhìn phiến diện chỉ đề cao Middleware, Kịch bản 8 đảo ngược bài toán: giữ `academic-service` và `finance-api` đang sống bình thường (`delay = 300 ms`), nhưng chủ động dừng chính Message Broker bằng **`docker stop rabbitmq`**, gửi 5 request `ASYNC` và 2 request `SYNC` đối chứng, sau đó bật lại `docker start rabbitmq` để kiểm chứng tự phục hồi (tổng 13 giao dịch trong [`test8_broker_failure.csv`](../evidence/scenario8_broker_failure/test8_broker_failure.csv)).

| Pha thực nghiệm | Trạng thái `rabbitmq` | Kênh | n | HTTP trả về | Trạng thái `academic_db` | Kết quả `finance_db` | `api_response_time_ms` (Avg) | `e2e_latency_ms` (Avg) |
|:--- |:---: |:---: |:---: |:---: |:---: |:---: |:---: |:---: |
| **Pha 1: Trước sự cố** | `healthy` | `ASYNC` | 3 | `202 Accepted` | `QUEUED` (3/3) | `PROCESSED` (3/3) | `14,00 ms` | `607,00 ms` |
| **Pha 2: Dừng Broker** | `exited` | `ASYNC` | 5 | **`503 Service Unavailable`** | **`PUBLISH_FAILED` (5/5)** | **0/5** | **`1004,96 ms`** | — |
| **Pha 3: Đối chứng lúc Broker tắt** | `exited` | `SYNC` | 2 | **`200 OK`** | **`COMPLETED` (2/2)** | **`PROCESSED` (2/2)** | **`325,75 ms`** | **`325,75 ms`** |
| **Pha 4: Bật lại Broker** | `healthy` | `ASYNC` | 3 | `202 Accepted` | `QUEUED` (3/3) | `PROCESSED` (3/3) | `14,30 ms` | `602,16 ms` |

![Minh chứng Kịch bản 8 Broker Failure](../evidence/scenario8_broker_failure/scenario8_publish_failed_log.svg)

*Hình 4.11: Nhật ký `PUBLISH_FAILED` (`RABBITMQ_UNAVAILABLE`) và đối chứng 4 pha khi dừng/khởi động lại RabbitMQ trong Kịch bản 8.*

**Phân tích định lượng:**
1. **Không báo thành công giả tạo nhờ Publisher Confirms:** Khi RabbitMQ dừng ở Pha 2, `academic-service` phát hiện lỗi publish trong `~1,00 s` (`<= 3,5 s`), cập nhật chính xác trạng thái `PUBLISH_FAILED` (`error_code = RABBITMQ_UNAVAILABLE`) vào `academic_db` và trả HTTP `503 Service Unavailable` cho cả 5/5 yêu cầu, giúp phía client nhận biết rõ lỗi để xử lý.
2. **Điểm lỗi đơn (SPOF) và bài toán Dual-Write của kênh Async trực tiếp:** Trong khi 5/5 request Async thất bại ở Pha 2, cả **2/2 request Sync ở Pha 3 vẫn hoàn tất `200 COMPLETED` (`325,75 ms`)** vì gọi trực tiếp sang `finance-api` mà không phụ thuộc Broker. Kết quả này phơi bày trung thực điểm yếu lớn nhất của kiến trúc MOM triển khai đơn node không có tầng đệm cục bộ: bản thân RabbitMQ trở thành một **Single Point of Failure (SPOF)** mới, đồng thời tồn tại rủi ro ghi kép (*Dual-Write*) giữa `academic_db` và Broker. Ngay sau khi `docker start rabbitmq`, `aio_pika.connect_robust` tự khôi phục phiên và xử lý 3/3 yêu cầu Pha 4 thành công (`14,30 ms`). Để khắc phục triệt để hạn chế này ở môi trường sản xuất, kiến trúc cần kết hợp RabbitMQ Cluster (Quorum Queues) với **Transactional Outbox Pattern** `[3]` — nội dung sẽ được phân tích chuyên sâu ở Chương 5.

---

## 4.3. Tổng hợp định lượng 8 Kịch bản và Kết luận thực nghiệm

Bảng dưới đây tổng hợp toàn bộ **549 giao dịch thực nghiệm** trên 8 kịch bản, tạo nền tảng định lượng trực tiếp cho đánh giá đa chiều và khuyến nghị lựa chọn kiến trúc ở Chương 5:

| Kịch bản | Số mẫu | Chỉ số định lượng nổi bật | Thuộc tính chất lượng được kiểm chứng |
|:--- |:---: |:--- |:--- |
| **KB1: Baseline bình thường** | 40 | API Resp P50: Async **`4,31 ms`** vs Sync **`310,41 ms`** (~72×); E2E P50: Async `2949,38 ms` (do queue 20 tin / 1 consumer) vs Sync `310,41 ms` | Độ trễ phản hồi vs Độ trễ đầu-cuối (Queueing Theory) |
| **KB2: Finance gián đoạn** | 27 | Sync: **`0/10` (`504`, `3005,4 ms`)**; Async: **`10/10` (`202`, `5,5 ms`)**, `Ready = 10`, **`10/10` xử lý sau bật lại** | **Tính sẵn sàng (Availability)** & tách rời thời gian |
| **KB3: Restart RabbitMQ** | 10 | Broker chết `~20,6 s`; `Ready: 10 → 10 → 0`; `queue_wait = 24,3–26,9 s`; **0 tin mất** | **Lưu thông điệp bền vững (Persistence)** & tự reconnect |
| **KB4: Tải đột biến 150 req** | 450 | P95 API Resp: Async **`249,81 ms`** vs Sync no-retry **`488,63 ms`** (1,96×) vs Sync retry×2 **`1223,38 ms`** (4,90×); `queue_wait` max `47,86 s` | **Làm phẳng tải (Load Leveling)** & chống Retry Storm |
| **KB5: Crash trước ACK (Idem OFF)** | 1 | 1 yêu cầu → 2 lần nhận (`redelivered=True`) → **2 hóa đơn trùng** (`#1`, `#2`) | Rủi ro **At-least-once delivery** & **Tính nhất quán** |
| **KB6: Crash trước ACK (Idem ON)** | 1 | 1 yêu cầu → 2 lần nhận → `DUPLICATE_SKIPPED` → **1 hóa đơn duy nhất** (chi phí `< 1 ms`) | **Xác nhận xử lý (ACK)** + **Idempotency** = Exactly-once nghiệp vụ |
| **KB7: Poison Message → DLQ** | 7 | 2 tin lỗi → **`tuition.dlq = 2`**, `tuition.retry = 0`; 5 tin hợp lệ → `invoice_id 1→5` (`~102 ms`) | **Cơ chế xử lý lỗi (Error Handling)** & cách ly Poison |
| **KB8: RabbitMQ sập (SPOF)** | 13 | Async: **`5/5` `503 PUBLISH_FAILED`** (`1004,96 ms`); Sync: **`2/2` `200 COMPLETED`** (`325,75 ms`); tự reconnect ở Pha 4 | Giới hạn **SPOF** của Broker & nhu cầu **Transactional Outbox** |

**Ba kết luận thực nghiệm cốt lõi rút ra từ Chương 4:**
1. **Không có phương án nào thắng tuyệt đối trên mọi tiêu chí:** Tích hợp bất đồng bộ (RabbitMQ) áp đảo về tốc độ phản hồi API (`~72×` ở tải thường, `~2,0–4,9×` ở P95 tải đột biến 150 req), tính sẵn sàng khi dịch vụ đích chết (`100%` vs `0%`), khả năng bảo toàn dữ liệu xuyên qua khởi động lại Broker (`10/10`) và khả năng cách ly lỗi độc hại (`DLQ`). Tuy nhiên, đổi lại là độ trễ E2E phụ thuộc tốc độ tiêu thụ của consumer, chi phí vận hành hạ tầng Broker, rủi ro lặp giao dịch nếu thiếu Idempotency và điểm lỗi đơn nếu Broker sập mà chưa có Transactional Outbox.
2. **Idempotency và DLQ là điều kiện *bắt buộc*, không phải tùy chọn, khi dùng MOM:** Kịch bản 5–7 chứng minh rằng chỉ triển khai hàng đợi bền vững là chưa đủ cho nghiệp vụ tài chính; phải kết hợp đồng bộ *Manual ACK* + *bảng khóa `processed_requests` trong cùng transaction DB* + *DLX/DLQ* mới bảo toàn được tính toàn vẹn kế toán.
3. **Tính minh bạch của số liệu đo đạc:** Toàn bộ 549 giao dịch trong 8 kịch bản đều vượt qua kiểm toán chuẩn thời gian UTC `.mmmZ`, độ trễ không âm và truy vết `request_id` 1–1, đồng thời ghi nhận trung thực cả ưu điểm lẫn giới hạn kỹ thuật (sai số wall-clock WSL2, hành vi `asyncio.sleep` ở Kịch bản 4 và SPOF của Broker ở Kịch bản 8) làm cơ sở khoa học vững chắc cho phần thảo luận kiến trúc ở Chương 5.

---

# CHƯƠNG 5. THẢO LUẬN CHUYÊN SÂU

Chương 4 đã trả lời câu hỏi **"cái gì xảy ra"** bằng số đo: phương án bất đồng bộ phản hồi nhanh hơn `~72×` ở tải thường (P50 `4,31 ms` so với `310,41 ms`), giữ được `10/10` yêu cầu khi Finance sập trong khi Đồng bộ mất trắng `10/10`, nhưng lại tạo ra **hai hóa đơn trùng** cho cùng một `request_id` ở Kịch bản 5 và **từ chối `5/5` yêu cầu** khi chính Broker sập ở Kịch bản 8.

Chương 5 trả lời câu hỏi **"vì sao"** và **"phải làm gì"**: bản chất của ngữ nghĩa *at-least-once* và cái giá phải trả để biến nó thành *exactly-once về nghiệp vụ*; các lựa chọn đặt khóa lũy đẳng và đánh đổi giữa chúng; bài toán *Dual-Write* cùng **Transactional Outbox Pattern**; giới hạn của một Broker đơn node và **Quorum Queues**; cuối cùng là bảng đánh đổi 8 tiêu chí để ra quyết định kiến trúc theo ngữ cảnh.

---

## 5.1. Ngữ nghĩa chuyển thông điệp (Delivery Semantics) và nguồn gốc của việc xử lý lặp

### 5.1.1. Cơ chế không thể tránh của ACK sau khi commit

Trong mô hình AMQP 0-9-1 `[4]`, Broker chỉ biết một điều về consumer: **đã nhận hay chưa nhận ACK**. Broker hoàn toàn không biết consumer đã ghi dữ liệu vào PostgreSQL hay chưa. Vì vậy, mọi thiết kế trung thực đều buộc consumer phải **commit DB trước, ACK sau** — thứ tự ngược lại (ACK trước, commit sau) sẽ biến một lần sập thành mất dữ liệu vĩnh viễn.

Chính thứ tự này tạo ra một khe hở không thể bịt bằng cấu hình:

```text
Consumer nhận message → BEGIN → INSERT invoice → COMMIT → [SẬP] → chưa kịp ACK
                                                                   ↑
                                          Broker coi như chưa giao được
                                          → giao lại với redelivered = true
```

Đồ án đã mô phỏng đúng khe hở đó bằng cờ `simulate_crash_before_ack`: consumer ghi hóa đơn, `COMMIT`, rồi gọi `os._exit(1)` **trước** `message.ack()`. Kết quả đo ở Kịch bản 5 và Kịch bản 6 là hai lần nhận tin cho **cùng một** `request_id`:

| Quan sát | Kịch bản 5 (Idempotency **OFF**) | Kịch bản 6 (Idempotency **ON**) |
|:--- |:--- |:--- |
| Số lần consumer nhận tin | **2** (`redelivered=False` rồi `True`) | **2** (`redelivered=False` rồi `True`) |
| `action_result` lần 1 | `CRASH_BEFORE_ACK` | `CRASH_BEFORE_ACK` |
| `action_result` lần 2 | `PROCESSED` | **`DUPLICATE_SKIPPED`** |
| Số hóa đơn trong `tuition_invoices` | **2** (`#1`, `#2` — tổng `19.800.000 đ`) | **1** (`#1` — `9.900.000 đ`) |
| `processing_time_ms` lần 2 | `4,502 ms` | `5,281 ms` |
| `queue_wait_time_ms` lần 2 | `1803,731 ms` | `1762,507 ms` |

> `queue_wait` của lần giao lại (`~1,76–1,80 s`) chính là **chi phí hạ tầng của một lần sập**: Broker phải chờ Docker khởi động lại container rồi mới giao lại được. Con số này chỉ xuất hiện ở kiến trúc bất đồng bộ; ở nhánh Đồng bộ, sự cố tương đương biểu hiện thành `504` sau `3 s` và **không có cơ chế giao lại nào cả**.

### 5.1.2. Bốn mức ngữ nghĩa và giới hạn lý thuyết

| Ngữ nghĩa | Cơ chế đạt được | Rủi ro còn lại | Liên hệ thực nghiệm |
|:--- |:--- |:--- |:--- |
| **At-most-once** | ACK trước khi xử lý (`auto_ack`) | **Mất tin** khi consumer sập | Không dùng trong đồ án — vi phạm yêu cầu kế toán |
| **At-least-once** | Commit DB → ACK (`auto_ack=False`, `prefetch=1`) | **Xử lý lặp** khi ACK thất bại | Kịch bản 5: 2 hóa đơn |
| **Exactly-once tầng vận chuyển** | Giao thức 2PC/XA giữa Broker và DB | Chi phí khóa phân tán, không phải mọi Broker/DB hỗ trợ | Không triển khai (xem 5.1.3) |
| **Exactly-once tầng nghiệp vụ** | At-least-once + **khóa lũy đẳng** trong cùng transaction | Không có (nếu khóa được bảo vệ đúng) | Kịch bản 6: 1 hóa đơn |

**At-least-once là mức thấp nhất còn chấp nhận được cho nghiệp vụ tài chính**, vì nó chỉ sai theo hướng "thừa" — và cái "thừa" đó có thể bị chặn ở tầng nghiệp vụ. Ngược lại, at-most-once sai theo hướng "thiếu", tức sinh viên đã đóng tiền nhưng hệ thống không có hóa đơn, và không có cách nào phát hiện nếu không có đối soát thủ công.

### 5.1.3. Vì sao "Exactly-once ở tầng vận chuyển" là bất khả thi trong thực tế

Để Broker và CSDL cùng cam kết trong một giao dịch nguyên tử, cần giao thức **2PC/XA** `[6]`: Broker phải giữ khóa tài nguyên cho tới khi CSDL xác nhận. Hệ quả là (i) giảm mạnh thông lượng vì mọi message đều phải qua pha *prepare* và *commit* phân tán; (ii) tăng thời gian giữ khóa, dễ tạo deadlock giữa nhiều consumer; (iii) phụ thuộc vào việc **cả** Broker **và** driver CSDL hỗ trợ XA — điều mà `aio-pika` + `asyncpg` không cung cấp.

Kleppmann gọi đây là *"exactly-once delivery is a lie"* `[2]`: 2PC/XA tốn khóa phân tán và không phải Broker/DB nào cũng hỗ trợ `[6]`. chỉ có thể đạt **exactly-once processing** (xử lý đúng một lần về mặt hiệu ứng), bằng cách kết hợp giao lại tự do với **thao tác lũy đẳng**. Đồ án chọn đúng con đường này.

---

## 5.2. Cơ chế Idempotency: đặt khóa ở đâu là quyết định kiến trúc

### 5.2.1. Phương án đã chọn — khóa trong PostgreSQL, cùng transaction với nghiệp vụ

Bảng `processed_requests` với `request_id` là khóa chính, được chèn **trong cùng transaction** với `tuition_invoices` — hiện thực hoá *idempotent receiver* `[7]` bằng upsert của PostgreSQL `[9]`:

```sql
BEGIN;
INSERT INTO processed_requests (request_id, processed_at)
VALUES ($1, $2)
ON CONFLICT (request_id) DO NOTHING
RETURNING request_id; -- NULL ⇒ request này đã được xử lý trước đó

-- Nếu RETURNING trả về NULL: không INSERT hóa đơn, ghi log DUPLICATE_SKIPPED rồi ACK.
-- Nếu trả về request_id: INSERT INTO tuition_invoices (...) rồi ghi log PROCESSED.
COMMIT;
```

Ba tính chất quan trọng của phương án này:

1. **Nguyên tử với nghiệp vụ.** Việc "đánh dấu đã xử lý" và việc "tạo hóa đơn" nằm trong **một** ranh giới transaction của PostgreSQL. Không tồn tại trạng thái trung gian "đã đánh dấu nhưng chưa có hóa đơn" (hoặc ngược lại) — đây chính là điểm mà mọi phương án khóa bên ngoài CSDL đều thất bại.
2. **Khóa thắng cuộc đua tự nhiên.** `ON CONFLICT DO NOTHING` dựa trên ràng buộc khóa chính, nên hai consumer chạy song song (khi mở rộng ngang) cũng chỉ một bên nhận được `RETURNING`. Không cần phân tán khóa, không cần TTL.
3. **Chi phí gần như bằng 0.** Đo được ở Kịch bản 5 và 6: lần xử lý thứ hai mất `4,502 ms` (tạo hóa đơn) so với `5,281 ms` (kiểm tra trùng + ghi log). Chênh lệch `0,779 ms` — **nhỏ hơn 1 ms**, tức dưới `0,3 %` so với `artificial_delay_ms = 300 ms` của nghiệp vụ, và nằm trong biên nhiễu đo đạc. Kết luận: **khóa lũy đẳng gần như miễn phí so với lợi ích chống trùng**.

### 5.2.2. Vì sao không đặt `UNIQUE(request_id)` trên chính bảng hóa đơn

Đây là bẫy thiết kế mà đồ án chủ động phòng tránh. Ba lý do:

1. **Ràng buộc cứng không bật/tắt được.** Đề bài yêu cầu **thực nghiệm cả hai trạng thái** (Kịch bản 5 tạo 2 hóa đơn trùng, Kịch bản 6 chặn trùng). Một `UNIQUE` ở schema là vĩnh viễn — muốn demo trạng thái "OFF" phải `ALTER TABLE` giữa phiên, không trung thực và không tái lập được.
2. **`UNIQUE` chặn sai ngữ nghĩa nghiệp vụ.** Một `request_id` có thể tương ứng **nhiều hóa đơn hợp lệ** (ví dụ: học phí chia 2 đợt, hoặc một yêu cầu đăng ký tạo hóa đơn học phí + hóa đơn phụ phí). `UNIQUE` sẽ chặn nhầm và biến lỗi nghiệp vụ thành lỗi ràng buộc dữ liệu.
3. **Khóa ở bảng riêng cho phép lưu ngữ cảnh.** `processed_requests` có thể mở rộng thêm `processed_at`, `channel`, `trace_id`… phục vụ truy vết và đối soát, điều mà một index `UNIQUE` không làm được.

### 5.2.3. So sánh bốn phương án đặt khóa

| Tiêu chí | **DB transaction (đã chọn)** | Redis `SET NX` + TTL | `UNIQUE` trên bảng nghiệp vụ | Không khóa |
|:--- |:--- |:--- |:--- |:--- |
| Nguyên tử với `INSERT` hóa đơn | ✅ Cùng một transaction | ❌ Hai hệ thống độc lập | ✅ Cùng DB | — |
| Hiệu năng (chi phí mỗi lần chặn) | `~5,3 ms` (đo được) | `~0,3–1 ms` (ước tính, **chưa đo** trong đồ án) | `~0 ms` nhưng **chặn cả trường hợp hợp lệ** | `0 ms` |
| Bật/tắt được để thực nghiệm | ✅ Cờ `idempotency_enabled` trong DB | ✅ (nhưng phải xóa key) | ❌ Phải `ALTER TABLE` | ✅ (chính là chế độ OFF) |
| Rủi ro mất đồng bộ | Không có | ⚠️ Chết giữa `SET NX` và `INSERT` ⇒ khóa tồn tại nhưng **mất hóa đơn**; TTL hết hạn trước khi commit ⇒ mất khóa | Không | ✅ Rủi ro cao nhất: 2 hóa đơn |
| Chi phí vận hành | Không thêm hạ tầng | **+1 hệ thống** (Redis, HA, backup) | Không | Không |
| Phù hợp làm khóa chống lặp DLQ replay | ✅ Nếu giữ nguyên `request_id` | ⚠️ Cần đồng bộ TTL với thời gian replay | ❌ | ❌ |

**Kết luận:** Redis `SET NX` `[11]` nhanh hơn nhưng **không nguyên tử với nghiệp vụ**, nên chỉ phù hợp làm lớp giảm tải phía trước, không phải lớp bảo đảm cuối cùng. Với quy mô đồ án (`prefetch=1`, hàng trăm giao dịch), PostgreSQL là lựa chọn đúng: chậm hơn `~5 ms` nhưng đúng đắn tuyệt đối.

### 5.2.4. Giới hạn cần nêu trung thực

Khóa lũy đẳng chỉ bảo vệ **trong phạm vi dữ liệu còn tồn tại**. Nếu chạy `POST /monitor/reset` — vốn `TRUNCATE processed_requests` — rồi Broker giao lại một thông điệp cũ, hệ thống sẽ tạo hóa đơn lần nữa. Vì vậy quy trình vận hành bắt buộc là: **reset phải đi kèm purge cả 3 queue** (script thực nghiệm và `/monitor/reset` đều làm đúng thứ tự này). Với dữ liệu thật, `processed_requests` phải có chính sách lưu trữ dài hơn **thời gian sống tối đa của message trong Broker** (kể cả DLQ) — nếu không, khóa sẽ bị dọn trước khi tin được giao lại.

---

## 5.3. Bài toán Dual-Write và Transactional Outbox Pattern

### 5.3.1. Ghi kép — nơi hệ thống mất tính nguyên tử

Luồng Async hiện tại của `academic-service` gồm ba bước trên **hai hệ thống lưu trữ khác nhau**:

| Bước | Thao tác | Hệ thống | Thời điểm đo được |
|:--- |:--- |:--- |:--- |
| **A** | `INSERT INTO tuition_requests (status='PENDING')` | `academic-db` | trước khi publish |
| **B** | `exchange.publish(..., mandatory=True)` + chờ **Publisher Confirm** | `rabbitmq` | Tổng bước A+B khi Broker sống: `~4,3–17,0 ms` tuỳ kịch bản (Kịch bản 1: `4,31–5,95 ms`; Kịch bản 2: `5,2–6,5 ms`; Kịch bản 8: `12,0–17,0 ms`); khi Broker sập: **`1004,96 ms` rồi thất bại** (Kịch bản 8) |
| **C** | `UPDATE tuition_requests SET status='QUEUED'` | `academic-db` | sau khi có confirm |

Vì PostgreSQL và RabbitMQ không chia sẻ một giao dịch 2PC, tồn tại hai cửa sổ hỏng:

- **Hỏng sau A, trước B:** bản ghi `PENDING` nằm kẹt vĩnh viễn, không bao giờ tới hàng đợi. Sinh viên đã "đăng ký" nhưng Finance không có hóa đơn.
- **Hỏng sau B, trước C:** Finance đã tạo hóa đơn nhưng `academic_db` vẫn hiển thị `PENDING` — sai lệch trạng thái giữa hai phân hệ.

Kịch bản 8 cho thấy **rủi ro thứ ba, phổ biến hơn cả**: Broker chết làm bước B thất bại **ngay lập tức và toàn bộ** — `5/5` yêu cầu Async nhận `503 PUBLISH_FAILED` sau `1004,96 ms` mỗi yêu cầu, trong khi `academic-service` và `finance-api` vẫn sống bình thường (đối chứng: `2/2` yêu cầu Sync vẫn `200 COMPLETED` ở `325,75 ms`). Nghĩa là khả năng tiếp nhận của phân hệ Đào tạo bị **treo theo Broker**, dù nghiệp vụ không hề phụ thuộc trực tiếp vào Broker.

### 5.3.2. Nguyên lý Outbox: biến hai lần ghi thành một lần ghi

**Transactional Outbox Pattern** `[3]` đảo ngược thứ tự: thay vì "ghi DB rồi gửi Broker", hệ thống **ghi cả hai việc vào cùng một CSDL**: bản ghi nghiệp vụ + một bản ghi sự kiện trong bảng `outbox_events`. Một tiến trình nền (relay) đọc bảng đó và publish lên Broker.

```sql
BEGIN;
  INSERT INTO tuition_requests (..., status) VALUES (..., 'OUTBOX_PENDING');
  INSERT INTO outbox_events (event_id, aggregate_id, event_type, routing_key, payload, status)
  VALUES ($1, $2, 'TUITION_CREATED', 'tuition.created', $3::jsonb, 'NEW');
COMMIT; -- một giao dịch ACID duy nhất trên academic-db
-- API trả 202 ngay sau COMMIT, kể cả khi RabbitMQ đang chết.
```

```sql
-- Relay (chạy mỗi 500 ms, có thể nhiều replica an toàn nhờ SKIP LOCKED)
SELECT event_id, routing_key, payload
FROM outbox_events
WHERE status = 'NEW' AND available_at <= NOW()
ORDER BY created_at
LIMIT 50
FOR UPDATE SKIP LOCKED;

-- Với từng dòng: publish + Publisher Confirm
-- Confirm ACK -> UPDATE outbox_events SET status='PUBLISHED' WHERE event_id=$1
-- Lỗi/timeout -> UPDATE outbox_events SET attempts=attempts+1,
-- available_at = NOW() + (backoff) WHERE event_id=$1
```

**Vì sao Outbox xóa được cả ba cửa sổ hỏng:**

1. Bước A và bước "ghi sự kiện" là **một** transaction ⇒ không còn trạng thái "đã tạo yêu cầu mà mất sự kiện".
2. API trả `202` **ngay sau COMMIT**, không chờ Broker ⇒ Broker chết **không còn làm treo** phân hệ Đào tạo. Đây là điều Kịch bản 8 chứng minh là cần thiết.
3. Relay publish **at-least-once** (có thể gửi lại nếu sập sau khi publish, trước khi đánh dấu `PUBLISHED`) ⇒ **bắt buộc** phải có Idempotency ở consumer — chính là cơ chế ở mục 5.2. Hai cơ chế này **phải đi thành cặp**, thiếu một là hỏng.

### 5.3.3. Cái giá của Outbox

| Khía cạnh | Hệ quả | Định lượng / ghi chú |
|:--- |:--- |:--- |
| **Độ trễ phát sinh thêm** | API trả `202` trước khi tin vào queue; tin thực sự vào queue sau 1 chu kỳ relay | Với polling `500 ms`: E2E tăng thêm `0–500 ms` (trung bình `250 ms`) — chấp nhận được so với `artificial_delay_ms = 300 ms`, nhưng **phải nêu rõ trong Chương 4 nếu triển khai** |
| **Thêm một bảng và một tiến trình** | Phải giám sát relay, độ trễ backlog, số lần `attempts` | Cần metric `outbox_pending_count`, alert khi > ngưỡng |
| **Dọn dẹp** | Bảng `outbox_events` tăng vô hạn | Chính sách retention (ví dụ xóa `PUBLISHED` quá 7 ngày) hoặc partition theo ngày |
| **Không thay thế được Idempotency** | Relay gửi lặp ⇒ consumer vẫn phải lũy đẳng | Kịch bản 6 chính là bằng chứng cơ chế thứ hai đã sẵn sàng |
| **Thay thế bằng CDC** | Debezium đọc WAL thay vì polling ⇒ giảm độ trễ xuống `~10 ms`, không cần bảng `status` | Tăng độ phức tạp vận hành (Kafka Connect), ngoài phạm vi đồ án |

> **Trung thực học thuật:** Outbox **chưa được triển khai** trong mã nguồn đồ án. Kịch bản 8 chỉ chứng minh **sự cần thiết** của nó; các con số `~0–500 ms` ở trên là **tính toán lý thuyết từ chu kỳ relay giả định**, không phải số đo. Phần 5.3.2 là thiết kế đề xuất, không phải kết quả thực nghiệm — cần phân biệt rõ khi trình bày.

---

## 5.4. Từ một Broker đơn node đến Quorum Queues

### 5.4.1. Điều Kịch bản 3 đã chứng minh — và điều nó chưa chứng minh

Kịch bản 3 chứng minh **bền vững qua khởi động lại tiến trình**: 10 thông điệp ở trạng thái `Ready` vẫn còn nguyên `10 → 10` sau `docker restart rabbitmq` (`~20,6 s`), nhờ ba lớp: `hostname: rabbitmq` cố định (Mnesia không sinh node mới), named volume `rabbitmq_data`, và `durable queue` + `delivery_mode=2` `[4]`. Sau khi consumer kết nối lại, toàn bộ được xử lý với `queue_wait = 24,3–26,9 s`.

Nhưng phép đo này **không chứng minh** khả năng chịu lỗi **phần cứng**: chỉ có **một** node và **một** volume. Nếu ổ đĩa chứa `rabbitmq_data` hỏng, hoặc container bị xóa kèm volume (`docker compose down -v`), 10 thông điệp đó mất vĩnh viễn. *Durable* nghĩa là "sống qua restart", không phải "sống qua mất đĩa".

### 5.4.2. Quorum Queue — bền vững thật sự cần đồng thuận

Quorum Queue (RabbitMQ 3.8+, mặc định từ 3.13/4.0) `[8]` thay mô hình mirror cổ điển bằng **Raft consensus**: mỗi queue là một log được replicate trên **đa số** node, và một publish chỉ được coi là thành công khi **đa số** node đã ghi nhận.

| Tiêu chí | Classic queue durable (hiện tại) | **Quorum queue** |
|:--- |:--- |:--- |
| Replicate dữ liệu | ❌ Một node | ✅ Raft, đa số node |
| Mất một node | ❌ Mất toàn bộ queue nếu node đó giữ dữ liệu | ✅ Cụm tiếp tục chạy nếu còn đa số |
| Yêu cầu hạ tầng | 1 node (như đồ án) | **≥ 3 node** (`3` là tối thiểu thực tế) |
| Độ trễ publish | Thấp nhất | Cao hơn (chờ đa số ACK) — nhưng vẫn trong `~ms` ở LAN |
| Publisher Confirm | Báo "đã ghi xuống đĩa cục bộ" | Báo "đã ghi trên đa số node" — **mạnh hơn** |
| Phù hợp | Demo, môi trường học tập | Sản xuất, dữ liệu tài chính |

**Đánh đổi cốt lõi:** Quorum Queue biến tính bền vững từ "phụ thuộc một ổ đĩa" thành "phụ thuộc đồng thuận đa số", đổi lại là yêu cầu ít nhất 3 node và độ trễ publish cao hơn. Với đồ án chạy trên một máy, dựng 3 Broker node là khả thi về kỹ thuật nhưng **vượt phạm vi** (tăng gấp ba tài nguyên, phức tạp cấu hình cluster); vì vậy đồ án chọn classic durable **và nêu rõ giới hạn này** thay vì tuyên bố quá mức.

### 5.4.3. Khuyến nghị cho môi trường sản xuất

1. Dùng **Quorum Queue** (`x-queue-type: quorum`) cho `tuition.queue` và `tuition.retry`, cluster **≥ 3 node** khác rack/zone.
2. Giữ **Publisher Confirms** (đã có) — với quorum, confirm mang nghĩa mạnh hơn: đa số node đã nhận.
3. Giữ **Manual ACK + `prefetch` hợp lý** (đồ án dùng `prefetch=1`; sản xuất nên `10–50` cho thông lượng, vẫn nhỏ hơn nhiều so với khối lượng xử lý một lô).
4. DLQ cũng nên là quorum queue; bổ sung chính sách **replay có kiểm soát** (xem 5.5.4).

---

## 5.5. Những vấn đề chưa được giải quyết trong phạm vi đồ án

### 5.5.1. Một consumer, `prefetch = 1` — đúng cho demo, không đủ cho tải thật

Ở Kịch bản 4, 150 request Async được chấp nhận trong `229,34 ms` (P50; trung bình `197,30 ms`) nhưng `queue_wait` lên tới `47,86 s` (max) vì chỉ có **một** consumer xử lý `~301 ms/tin`. Đây là hành vi **đúng theo thiết kế** (đo được *Load Leveling* `[1]`), nhưng cũng là **giới hạn năng lực tiêu thụ**. Giải pháp là mở rộng ngang consumer — và chính đây là lúc khóa lũy đẳng trong PostgreSQL (mục 5.2.1) phát huy tác dụng: nhiều consumer chạy song song vẫn an toàn vì `ON CONFLICT` phân xử ở tầng CSDL, không cần thêm cơ chế phân tán nào.

### 5.5.2. Sai số đồng hồ ảo hóa — bài học về đo lường

Kịch bản 1 và 4 ghi nhận bước nhảy đồng hồ tường `±5,56 s` do WSL2/Hyper-V, khiến `Avg` bị kéo lệch trong khi `client_wall_ms` (đồng hồ đơn điệu) vẫn ổn định `317,2–339,6 ms`. Đồ án xử lý bằng cách dùng **P50/P95** làm thước đo chuẩn và ghi chú minh bạch — đúng tinh thần cảnh báo *Unreliable Clocks* của Kleppmann `[2]`. Đây là ví dụ thực tế cho thấy **số đo phân tán phải được kiểm chứng chéo bằng hai nguồn đồng hồ độc lập**.

### 5.5.3. Chưa có observability thực sự

Hiện tại chẩn đoán dựa trên JSON log + truy vấn CSDL với `request_id`. Thiếu: **distributed tracing** (OpenTelemetry `[10]`) để thấy một `request_id` đi qua Academic → RabbitMQ → Consumer → DB dưới dạng span; thiếu metric time-series (Prometheus) cho `queue_wait` p95, `dlq_depth`, `outbox_lag`; thiếu alert. Đây là hướng mở rộng tự nhiên và cần thiết trước khi chạy thật.

### 5.5.4. DLQ chỉ "chứa" chứ chưa "chữa"

Kịch bản 7 chứng minh cách ly đúng: 2 poison message nằm ở `tuition.dlq` (`Ready = 2`) trong khi 5 yêu cầu hợp lệ vẫn được xử lý (`invoice_id 1→5`, `~102 ms` mỗi tin), `tuition.retry = 0` — tức dữ liệu sai **không** bị retry vô ích. Nhưng đồ án **chưa có cơ chế replay** sau khi sửa dữ liệu. Thiết kế đề xuất:

1. Endpoint `POST /monitor/dlq/replay` đọc tin với `ackmode=ack_requeue_false` (tiêu thụ thật).
2. **Giữ nguyên `request_id` gốc** khi publish lại ⇒ `processed_requests` sẽ chặn nếu trước đó tin đã được xử lý thành công (chống tạo hóa đơn trùng khi replay).
3. Ghi log `DLQ_REPLAYED` để đối soát; nếu tin vẫn lỗi, phải có giới hạn số lần replay để tránh vòng lặp.

Lưu ý quyền: để đọc/tiêu thụ tin trong `tuition.dlq`, user `tuition_app` cần quyền `read` trên `tuition.dlq` — hiện đã mở thành `^tuition\..*` (phục vụ `/monitor/reset`), nên điều kiện kỹ thuật đã sẵn sàng.

---

## 5.6. Bảng đánh đổi 8 tiêu chí: Đồng bộ (REST) và Bất đồng bộ (RabbitMQ)

Bảng dưới đây là **kết luận định lượng** của Chương 4, diễn giải thành tiêu chí ra quyết định. Mọi con số đều trích từ 8 kịch bản thực nghiệm. Cách phân biệt hai kênh theo mô hình *Request–Response* và *Message-Oriented* bám theo Fielding `[5]` và Hohpe–Woolf `[1]`.

| # | Tiêu chí | Tích hợp **Đồng bộ (REST)** | Tích hợp **Bất đồng bộ (RabbitMQ)** | Số liệu chứng minh |
|:-: |:--- |:--- |:--- |:--- |
| **1** | **Độ trễ phản hồi phía client** | Phụ thuộc trực tiếp thời gian xử lý Finance: **`310,41 ms`** (P50), `314,37 ms` (P95) | Gần như tức thời sau Publisher Confirm: **`4,31 ms`** (P50), `5,95 ms` (P95) — **nhanh hơn `~72×`** | KB1 |
| **2** | **Độ trễ đầu-cuối (E2E)** | **`310,41 ms`** — bằng đúng độ trễ phản hồi, không có hàng đợi | **`2949,38 ms`** (P50) ở tải 20 tin do `prefetch=1`; `23118,70 ms` (P50) khi 150 tin dồn | KB1, KB4 |
| **3** | **Tính sẵn sàng khi Finance sập** | **`0/10` thành công** — toàn bộ `504`, mỗi yêu cầu treo `~3,0 s` (tổng `~30,06 s` bị chặn) | **`10/10` được chấp nhận `202`** (`5,5 ms`), nằm chờ trong queue; **`10/10` xử lý xong** khi Finance trở lại | KB2 |
| **4** | **Chịu tải đột biến (150 đồng thời)** | P95 `488,63 ms` (không retry), **`1223,38 ms`** (retry ×2 — **`4,90×`** so với Async) | P95 **`249,81 ms`**, `queue_wait` hấp thụ tới `47,86 s` — **làm phẳng tải** | KB4 |
| **5** | **Tính nhất quán dữ liệu** | **Nhất quán mạnh tức thời** — Finance trả kết quả trong cùng request | **Nhất quán cuối cùng** + **bắt buộc** Idempotency: thiếu khóa ⇒ `2` hóa đơn trùng (`19.800.000 đ`); có khóa ⇒ `1` hóa đơn | KB5, KB6 |
| **6** | **Độ phức tạp triển khai & vận hành** | Thấp: 2 service + 2 DB, không thêm hạ tầng trung gian | Cao: **+1 Broker** (persistence, healthcheck, cluster), retry queue, DLX/DLQ, khóa lũy đẳng, relay Outbox | KB3, KB8 |
| **7** | **Xử lý lỗi & phục hồi** | Chỉ `timeout` + retry tuyến tính; retry làm **tăng** độ trễ và vẫn thất bại khi downtime dài | **Retry Queue có biên** (`x-death`, tối đa 3) + **DLQ cách ly poison**; Broker chết ⇒ `503` rõ ràng thay vì treo | KB4, KB7, KB8 |
| **8** | **Khả năng mở rộng & điểm lỗi** | Mở rộng bằng cách nhân bản `finance-api` (stateless) — nhưng mỗi lần đọc đều chặn client | Mở rộng bằng cách thêm consumer (**an toàn nhờ khóa DB**); đổi lại Broker là **SPOF** nếu chưa có Outbox: `5/5` Async thất bại `1004,96 ms` khi Broker chết | KB4, KB8 |

### Diễn giải: không có phương án thắng tuyệt đối

- **Đồng bộ thắng ở tiêu chí 2 và 5**: độ trễ đầu-cuối thấp và nhất quán tức thời. Nó phù hợp khi **người dùng cần kết quả ngay** (ví dụ: tra cứu số dư, xác nhận thanh toán tức thời, kiểm tra trùng ngay tại thời điểm nhập liệu).
- **Bất đồng bộ thắng ở tiêu chí 1, 3, 4, 7**: phản hồi nhanh, chịu được sự cố đích, chịu tải đột biến, và cách ly lỗi. Nó phù hợp khi **nghiệp vụ có thể hoàn tất sau** (đăng ký học phần → kế toán ghi hóa đơn sau vài trăm ms là hoàn toàn chấp nhận).
- **Tiêu chí 6 và 8 là cái giá**: Bất đồng bộ mua được sự bền bỉ bằng hạ tầng và độ phức tạp tăng thêm, và tự nó tạo ra SPOF mới nếu không có Outbox.

**Khuyến nghị cho bài toán học phí:** dùng **Bất đồng bộ làm kênh chính** (đăng ký học phần không nên treo theo phân hệ kế toán), kèm **Idempotency bắt buộc** và **Transactional Outbox** để loại SPOF; giữ **Đồng bộ cho các truy vấn cần kết quả tức thời** (tra cứu trạng thái hóa đơn, đối soát tức thời). Đây là kiến trúc **lai (hybrid)** — và chính là điều dữ liệu Chương 4 ủng hộ: mỗi kênh được dùng đúng chỗ mạnh của nó.

---

## 5.7. Kết luận Chương 5

1. **Xử lý lặp không phải lỗi cài đặt, mà là bản chất của at-least-once.** Kịch bản 5 chứng minh điều đó bằng `2` hóa đơn cho cùng `request_id`; Kịch bản 6 chứng minh có thể chặn bằng **một** bảng khóa trong cùng transaction, với chi phí đo được **dưới `1 ms`** (`4,502 ms` so với `5,281 ms`).
2. **Idempotency và DLQ là điều kiện bắt buộc, không phải tính năng phụ.** Một hệ thống MOM cho nghiệp vụ tài chính mà thiếu hai cơ chế này thì **không đủ tư cách** để vận hành, bất kể thông lượng cao đến đâu.
3. **Dual-Write là lỗ hổng kiến trúc, không phải lỗi vận hành.** Kịch bản 8 cho thấy khi Broker chết, `5/5` yêu cầu Async thất bại trong `1004,96 ms` dù hai service còn sống. **Transactional Outbox** là giải pháp chuẩn công nghiệp, nhưng phải đi kèm Idempotency ở consumer thì mới khép kín *exactly-once về nghiệp vụ*.
4. **Bền vững thật sự cần đồng thuận.** Kịch bản 3 chứng minh `10/10` thông điệp sống qua restart một node, nhưng chỉ **Quorum Queue** (Raft, ≥ 3 node) mới bảo vệ được khi mất node/ổ đĩa.
5. **Quyết định kiến trúc phải theo ngữ cảnh, không theo cảm tính.** Bảng 8 tiêu chí cho thấy Bất đồng bộ thắng ở 4 tiêu chí vận hành, Đồng bộ thắng ở 2 tiêu chí nhất quán/độ trễ, còn lại là đánh đổi về chi phí — nên kiến trúc lai là lựa chọn có cơ sở khoa học cho bài toán học phí.

Chương 6 sẽ tổng kết toàn bộ đồ án, đúc kết bài học chọn REST hay RabbitMQ theo ngữ cảnh thực tế, và đề xuất hướng mở rộng (Quorum Queue, OpenTelemetry, CDC-based Outbox) cùng danh mục tài liệu tham khảo chuẩn IEEE.

---

# CHƯƠNG 6. KẾT LUẬN, KHUYẾN NGHỊ KIẾN TRÚC VÀ HƯỚNG PHÁT TRIỂN

## 6.1. Tổng kết các kết quả đạt được của đồ án

Thông qua việc xây dựng nguyên mẫu thực chiến gồm **6 container Docker độc lập** (Python FastAPI `[12]`, PostgreSQL 16, RabbitMQ 3.13) và kiểm chứng định lượng trên **549 giao dịch thực nghiệm** qua 8 kịch bản đối chứng, đồ án đã giải quyết trọn vẹn toàn bộ mục tiêu của Chủ đề 06 bằng số liệu đo đạc thực tế:

1. **Về hiệu năng phản hồi và khả năng hấp thụ tải đột biến:**
   - Ở điều kiện hoạt động bình thường (Kịch bản 1, độ trễ xử lý tại Finance `300 ms`), tích hợp bất đồng bộ qua RabbitMQ rút ngắn thời gian phản hồi phía người dùng (*API Response Time* tại trung vị P50) từ **`310,41 ms`** xuống **`4,31 ms`** (**nhanh gấp `~72 lần`**).
   - Dưới đỉnh tải đột biến **150 yêu cầu đồng thời** (Kịch bản 4), RabbitMQ đóng vai trò bộ đệm làm phẳng tải (*Queue-Based Load Leveling* `[1]`), giữ độ trễ phản hồi P95 chỉ **`249,81 ms`**, nhanh hơn **`1,96 lần`** so với REST không retry (`488,63 ms`) và **`4,90 lần`** so với REST bật `sync_retry` 2 lần (`1223,38 ms`).
2. **Về tính sẵn sàng và độ bền dữ liệu trước sự cố hạ tầng:**
   - Khi phân hệ `Finance` ngừng hoạt động hoàn toàn (Kịch bản 2), trong pha downtime kênh REST đồng bộ thất bại **`10/10` (`0%` trong pha downtime; tổng kịch bản đạt `2/12` tính cả 2 mẫu baseline)** với tổng thời gian treo kết nối `30,06 giây` (`504 TIMEOUT`), trong khi kênh bất đồng bộ tiếp nhận **`10/10` trong pha downtime (`100%`, P50 `5,5 ms`)**, bảo toàn trong hàng đợi và tự động xử lý hoàn tất 100% ngay khi `Finance` khôi phục.
   - Khi chính RabbitMQ khởi động lại giữa chừng (Kịch bản 3, gián đoạn `~20,6 giây`), bộ ba cấu hình bền vững (`hostname: rabbitmq` cố định tên node Mnesia + named volume `rabbitmq_data` + `durable=true` & `delivery_mode=2`) bảo toàn nguyên vẹn **`10/10` thông điệp (`0` mất mát)** `[4]`.
3. **Về tính toàn vẹn tài chính, cách ly lỗi và nhận diện giới hạn kiến trúc:**
   - Thực nghiệm Kịch bản 5 và 6 chứng minh *At-least-once delivery* tất yếu dẫn tới tạo **2 hóa đơn trùng** nếu thiếu kiểm soát lũy đẳng, và việc kết hợp *Manual ACK* với bảng khóa nguyên tử `processed_requests(request_id PK)` trong cùng giao dịch ACID PostgreSQL `[6]` (an toàn hơn khóa rời trên Redis `[11]`) giúp đạt **Exactly-Once về mặt nghiệp vụ** với chi phí dưới **`1 ms`** (`5,28 ms` vs `4,50 ms`) `[3]`, `[7]`.
   - Kịch bản 7 xác nhận cơ chế `nack(requeue=False)` + `tuition.dlx` cách ly tức thời 2 *Poison Message* vào `tuition.dlq` (`Ready = 2`) mà không làm gián đoạn 5 yêu cầu hợp lệ xen kẽ (`invoice_id 1 → 5`).
   - Ngược lại, Kịch bản 8 chỉ ra khách quan rằng khi chính RabbitMQ dừng hoạt động, toàn bộ `5/5` yêu cầu Async bị từ chối với HTTP `503 PUBLISH_FAILED` (`~1005 ms`) trong khi `2/2` yêu cầu Sync gọi thẳng `finance-api` vẫn hoàn tất `200 COMPLETED` (`~326 ms`) — khẳng định Message Broker đơn lẻ sẽ trở thành *Single Point of Failure (SPOF)* nếu thiếu mẫu thiết kế *Transactional Outbox*.

---

## 6.2. Khuyến nghị lựa chọn kiến trúc theo ngữ cảnh thực tế (Decision Guide)

Từ số liệu thực nghiệm, việc lựa chọn giữa REST API đồng bộ và RabbitMQ bất đồng bộ không phải là bài toán thay thế một chiều, mà phải căn cứ vào **yêu cầu nhất quán tức thời** và **độ nhạy cảm với sự cố liên dịch vụ** của từng nghiệp vụ cụ thể:

| Nhóm nghiệp vụ thực tế trong Đại học / Doanh nghiệp | Kiến trúc khuyến nghị | Lý do kỹ thuật cốt lõi |
|:--- |:---: |:--- |
| Xác thực đăng nhập (SSO), kiểm tra điều kiện tiên quyết môn học, tra cứu số dư ví/công nợ tức thời, cổng xác nhận thanh toán QR tức thời | **Đồng bộ (REST / gRPC)** *(kèm Timeout ngắn & Circuit Breaker)* | Người dùng cần câu trả lời đúng/sai ngay trong phiên tương tác (*Strong Consistency*); hàng đợi bất đồng bộ không mang lại giá trị khi giao diện buộc phải đứng chờ kết quả `[5]`. |
| Phát sinh công nợ học phí sau khi chốt đăng ký tín chỉ, xuất hóa đơn điện tử, gửi biên lai Email/SMS, đồng bộ điểm sang LMS/Kho dữ liệu | **Bất đồng bộ qua MOM (RabbitMQ)** *(bắt buộc kèm Idempotency + Retry/DLQ + Outbox)* | Tách rời hoàn toàn trải nghiệm sinh viên khỏi tốc độ xử lý hậu trường; hấp thụ đỉnh tải đầu học kỳ và không làm mất giao dịch khi dịch vụ đích bảo trì `[1]`, `[3]`. |
| **Hệ thống Quản trị Đào tạo – Tài chính tổng thể cấp trường** | **Kiến trúc Lai (*Hybrid Architecture*)** | Dùng **Async MOM** cho luồng ghi/phát sinh chứng từ (Write/Command path) để tối ưu độ sẵn sàng, kết hợp **Sync REST** cho luồng tra cứu trạng thái tức thời (Read/Query path). |

---

## 6.3. Hạn chế trong phạm vi đồ án và Hướng phát triển mở rộng

Để giữ hệ thống nguyên mẫu gọn nhẹ, dễ tái lập bằng một lệnh duy nhất trên máy cá nhân phục vụ mục tiêu kiểm chứng học thuật, đồ án vẫn còn một số giới hạn có chủ đích và đề xuất **4 hướng nâng cấp trực tiếp lên chuẩn sản xuất (*Production-ready*)**:

1. **Triển khai *Transactional Outbox Pattern* kết hợp *Change Data Capture (Debezium)*:**
   Thay vì publish trực tiếp lên RabbitMQ trong luồng xử lý HTTP của `academic-service` (vẫn chịu lỗi `503` khi Broker tắt ở Kịch bản 8 và tiềm ẩn cửa sổ *Dual-Write*), nâng cấp lên ghi nguyên tử bảng `outbox_events` chung transaction với `tuition_requests`, sau đó dùng tiến trình Outbox Relay hoặc Debezium đọc nhật ký WAL của PostgreSQL đẩy sang RabbitMQ `[2]`, `[3]`.
2. **Nâng cấp từ Classic Durable Queue lên *RabbitMQ Quorum Queues* (cụm ≥ 3 node):**
   Chuyển `tuition.queue`, `tuition.retry` và `tuition.dlq` sang `x-queue-type: quorum` vận hành trên thuật toán đồng thuận **Raft** `[8]`. Khi đó, *Publisher Confirm* đảm bảo thông điệp đã được sao chép an toàn trên đa số node, chịu được lỗi hỏng ổ đĩa vật lý của một máy chủ Broker mà không mất dữ liệu.
3. **Mở rộng ngang (*Horizontal Scaling*) tầng `finance-consumer` và công cụ Replay DLQ có kiểm soát:**
   Nhờ bảng khóa `processed_requests` đã giải quyết triệt để tranh chấp đồng thời ở tầng PostgreSQL (`ON CONFLICT DO NOTHING` `[9]`), hệ thống có thể tăng số replica của `finance-consumer` và nâng `prefetch_count` lên `10–50` để giảm mạnh `queue_wait_time_ms` ở Kịch bản 4 mà vẫn an toàn tuyệt đối, đồng thời bổ sung công cụ quản trị duyệt và phát lại (*Controlled Replay*) các bản tin từ `tuition.dlq` sau khi đã khắc phục lỗi nguồn.
4. **Tích hợp quan sát phân tán toàn diện (*OpenTelemetry + Prometheus/Grafana*):**
   Nâng cấp cơ chế truyền `request_id` thủ công hiện tại lên chuẩn W3C `traceparent` với **OpenTelemetry** `[10]`, kết hợp thu thập chuỗi thời gian độ sâu hàng đợi, tỷ lệ retry và độ trễ phân vị P50/P95/P99 theo thời gian thực trên Prometheus & Grafana để cảnh báo chủ động trước khi hàng đợi dồn ứ.

---

# DANH MỤC TÀI LIỆU THAM KHẢO (CHUẨN IEEE)

- `[1]` G. Hohpe and B. Woolf, *Enterprise Integration Patterns: Designing, Building, and Deploying Messaging Solutions*. Boston, MA, USA: Addison-Wesley Professional, 2003.
- `[2]` M. Kleppmann, *Designing Data-Intensive Applications: The Big Ideas Behind Reliable, Scalable, and Maintainable Systems* (Ch. 8: *The Trouble with Distributed Systems*; Ch. 11: *Stream Processing*). Sebastopol, CA, USA: O'Reilly Media, 2017.
- `[3]` C. Richardson, *Microservices Patterns: With examples in Java* (Ch. 3: *Transactional Outbox & Idempotent Consumer*). Shelter Island, NY, USA: Manning Publications, 2018.
- `[4]` RabbitMQ Official Documentation, *AMQP 0-9-1 Model Explained & Reliability Guide (Publisher Confirms, Consumer Acknowledgements, Persistence & Dead Letter Exchanges)*. [Online]. Available: https://www.rabbitmq.com/docs/reliability
- `[5]` R. T. Fielding, *Architectural Styles and the Design of Network-based Software Architectures*, Ph.D. dissertation, Dept. Inf. Comput. Sci., Univ. of California, Irvine, CA, USA, 2000.
- `[6]` P. A. Bernstein and E. Newcomer, *Principles of Transaction Processing*, 2nd ed. Burlington, MA, USA: Morgan Kaufmann, 2009.
- `[7]` P. Helland, "Idempotence Is Not a Medical Condition," *ACM Queue*, vol. 10, no. 4, pp. 30–46, Apr. 2012.
- `[8]` RabbitMQ Official Documentation, *Quorum Queues: Raft-based Replication, Delivery Guarantees and Performance Characteristics*. [Online]. Available: https://www.rabbitmq.com/docs/quorum-queues
- `[9]` PostgreSQL Global Development Group, *PostgreSQL 16 Documentation: Concurrency Control (MVCC), Date/Time Types (TIMESTAMPTZ) & INSERT ON CONFLICT*. [Online]. Available: https://www.postgresql.org/docs/16/
- `[10]` Cloud Native Computing Foundation (CNCF), *OpenTelemetry Specification: Context Propagation & Distributed Tracing for Messaging Systems*. [Online]. Available: https://opentelemetry.io/docs/specs/otel/
- `[11]` Redis Ltd., *Redis Documentation: SET with NX/EX Options and Distributed Locks*. [Online]. Available: https://redis.io/docs/latest/commands/set/
- `[12]` S. Ramírez, *FastAPI Official Documentation: Async SQL Databases, Lifespan Events & OpenAPI 3.1 Generation*. [Online]. Available: https://fastapi.tiangolo.com/

---

# PHỤ LỤC A. MA TRẬN ĐỐI CHIẾU YÊU CẦU ĐỀ BÀI CHỦ ĐỀ 06 VÀ 15 CHECKLIST KỸ THUẬT

## A.1. Đối chiếu 1–1 với Yêu cầu Chính thức của Chủ đề 06

| Mã | Yêu cầu nguyên văn từ Đề bài Chủ đề 06 | Giải pháp thiết kế & Mã nguồn thực hiện | Kịch bản & Bằng chứng định lượng | Mục trong Báo cáo |
|:-: |:--- |:--- |:--- |:---: |
| **R01** | Trình bày kiến thức: **Middleware; tích hợp đồng bộ/bất đồng bộ; Request–Response, Message-Oriented Middleware (MOM)** | Hệ thống hóa 4 thách thức phân tán, 4 nhóm Middleware, AMQP 0-9-1 và các mẫu EIP | Đối chứng xuyên suốt 8 kịch bản (`549` giao dịch) | Chương 1, Mục 2.1–2.3 |
| **R02** | Trình bày **5 thuộc tính chất lượng:** *Tính sẵn sàng, Xác nhận xử lý, Lưu thông điệp bền vững, Tính nhất quán, Cơ chế xử lý lỗi* | Phân tích sâu từng thuộc tính và hiện thực hóa thành 5 cơ chế bật/tắt động trên 6 container | Bảng đánh đổi 8 tiêu chí định lượng từ KB1 → KB8 | Mục 2.4–2.5, Chương 5 |
| **R03** | Cách 1: **Gọi REST API trực tiếp và nhận phản hồi** (Đồng bộ) | [`sync_client.py`](../../academic-service/app/sync_client.py) (`POST /academic/tuition/sync`, `timeout=3.0s`, `sync_retry<=2`) → [`tuition.py`](../../finance-service/app/routers/tuition.py) (`POST /api/tuition`) | KB1 (`310,41 ms`), KB2 (`504`), KB4 (`488,63 ms` / `1223,38 ms`), KB8 (`325,75 ms`) | Mục 3.2, 3.5.1–3.5.2, Chương 4 |
| **R04** | Cách 2: **Gửi thông điệp qua RabbitMQ để Finance Consumer xử lý** (Bất đồng bộ) | [`rabbitmq_publisher.py`](../../academic-service/app/rabbitmq_publisher.py) (`POST /academic/tuition/async`, `connect_robust`) → `tuition.exchange` → `tuition.queue` → [`consumer.py`](../../finance-service/app/consumer.py) | KB1 (`4,31 ms`), KB2–KB8 | Mục 3.3, 3.5.3–3.5.5, Chương 4 |
| **R05** | Thử nghiệm trạng thái **Finance hoạt động bình thường** | Độ trễ nghiệp vụ chuẩn `artificial_delay_ms = 300 ms`; đo tự động qua [`run_benchmark.py`](../../scripts/benchmark/run_benchmark.py) | [`test1_normal.csv`](../evidence/scenario1_baseline/test1_normal.csv) (40 mẫu) & [`test4_spike_load.csv`](../evidence/scenario4_spike_load/test4_spike_load.csv) (450 mẫu) | Mục 4.2.1, 4.2.4 |
| **R06** | Thử nghiệm trạng thái **Finance tạm ngừng rồi khởi động lại** | Dừng cả `finance-api` và `finance-consumer`, bắn 10 Sync + 10 Async rồi khởi động lại qua [`run_scenario.py`](../../scripts/evidence/run_scenario.py) | [`test2_downtime.csv`](../evidence/scenario2_finance_downtime/test2_downtime.csv) (Sync `0/10`, Async `10/10` bảo toàn & drain sạch) | Mục 4.2.2 |
| **R07** | Cấu hình **queue/message persistence** và **acknowledgement** phù hợp phạm vi demo | `hostname: rabbitmq`, `RABBITMQ_NODENAME=rabbit@rabbitmq`, volume `rabbitmq_data`, `durable=true`, `delivery_mode=2`, `publisher_confirms=True`, `auto_ack=False`, `prefetch_count=1` | [`test3_rabbitmq_restart.csv`](../evidence/scenario3_rabbitmq_restart/test3_rabbitmq_restart.csv) (`Ready: 10 → 10 → 0` qua `docker restart rabbitmq`) | Mục 3.3, 4.2.3, 5.4 |
| **R08** | **Lưu thời điểm gửi, tiếp nhận và xử lý, trạng thái phản hồi hoặc thông điệp** | 5 mốc `TIMESTAMPTZ` UTC (`sent_at`, `response_received_at`, `broker_confirmed_at`, `received_at`, `processed_at`) trong `tuition_requests` & `finance_processing_logs`; xuất qua `GET /monitor/export.csv` | 100% trong 549 dòng CSV có đuôi `.mmmZ`, 4 chỉ số độ trễ `>= 0` | Mục 3.4, 3.6, 4.1.2 |
| **R09** | **Minh họa yêu cầu tồn tại khi Finance gián đoạn** ở phương án bất đồng bộ | `/monitor/overview` fallback `0.4s` giữ Dashboard sống khỏe hiển thị `finance_online: false` cùng bộ đếm `tuition.queue Ready = 10` | [`rabbitmq_queue_state.csv`](../evidence/scenario2_finance_downtime/rabbitmq_queue_state.csv) (KB2 & KB3) | Mục 3.6, 4.2.2–4.2.3 |
| **R10** | **Thảo luận và thực nghiệm trường hợp thông điệp được xử lý lặp** | Tách bảng khóa `processed_requests(request_id PK)` + mô phỏng `os._exit(1)` trước `ACK` ở lần giao đầu (`not message.redelivered`) | KB5 (`2` hóa đơn trùng khi tắt Idempotency) vs KB6 (`1` hóa đơn + `DUPLICATE_SKIPPED` khi bật) | Mục 3.4.2, 4.2.5, 5.1–5.2 |
| **R11** | *(Mở rộng nâng cao)* **Cách ly Poison Message (DLQ), Retry có biên & Phân tích SPOF / Transactional Outbox** | `tuition.retry` (`TTL=3000ms`, đếm `x-death <= 3`), `tuition.dlx` → `tuition.dlq`, `mandatory=True`, thực nghiệm dừng Broker | KB7 (`tuition.dlq Ready=2`, 5 tin đúng thông suốt) & KB8 (`5/5` Async `503 PUBLISH_FAILED`, Sync `200`) | Mục 3.3, 4.2.6–4.2.7, 5.3, 6.3 |

---

## A.2. Bảng Kiểm chứng 15 Hạng mục Kỹ thuật & Chống Bẫy Demo

| STT | Hạng mục kỹ thuật | Vị trí cấu hình / Mã nguồn minh chứng | Trạng thái |
|:---: |:--- |:--- |:---: |
| **01** | Bỏ `UNIQUE` trên `tuition_invoices`, tách bảng `processed_requests` | [`init_finance.sql`](../../infra/postgres/init_finance.sql), [`processing.py`](../../finance-service/app/processing.py) | ✅ Đã kiểm chứng |
| **02** | Cố định `hostname: rabbitmq` & `RABBITMQ_NODENAME=rabbit@rabbitmq` + named volume | [`docker-compose.yml`](../../docker-compose.yml) (dòng 64–76) | ✅ Đã kiểm chứng |
| **03** | Tách rời 2 container `finance-api` và `finance-consumer` (`restart: always`) | [`docker-compose.yml`](../../docker-compose.yml) (dòng 133–215), [`07-linh-checklist-verification.md`](../architecture/07-linh-checklist-verification.md) | ✅ Đã kiểm chứng |
| **04** | `/monitor/overview` đặt timeout `0.4s` & `return_exceptions=True` chống treo UI | [`monitor.py`](../../academic-service/app/routers/monitor.py), [`06-duc-checklist-verification.md`](../architecture/06-duc-checklist-verification.md) | ✅ Đã kiểm chứng |
| **05** | Thực nghiệm Poison Message sang `tuition.dlq` không gây tắc hàng đợi chính | [`consumer.py`](../../finance-service/app/consumer.py), [`scenario7_poison_dlq/`](../evidence/scenario7_poison_dlq/README.md) | ✅ Đã kiểm chứng |
| **06** | FastAPI tự xuất OpenAPI 3.1 + Dashboard tĩnh cùng origin không lỗi CORS | [`export_openapi.py`](../../scripts/export_openapi.py), [`main.py`](../../academic-service/app/main.py) | ✅ Đã kiểm chứng |
| **07** | Chống crash-loop: chỉ `os._exit(1)` khi `simulate_crash_before_ack` và `not redelivered` | [`consumer.py`](../../finance-service/app/consumer.py) (dòng 333–365) | ✅ Đã kiểm chứng |
| **08** | Chuẩn hóa `TIMESTAMPTZ` UTC `.mmmZ` và 4 chỉ số độ trễ không âm (`>= 0`) | [`logger.py`](../../shared/logger.py), 549 dòng CSV trong `docs/evidence/` | ✅ Đã kiểm chứng |
| **09** | Healthcheck 6/6 container + `aio_pika.connect_robust` tự động kết nối lại | [`docker-compose.yml`](../../docker-compose.yml), [`rabbitmq_publisher.py`](../../academic-service/app/rabbitmq_publisher.py), [`consumer.py`](../../finance-service/app/consumer.py) | ✅ Đã kiểm chứng |
| **10** | Bật `mandatory=True` + Publisher Confirms, trả `503 PUBLISH_FAILED` khi Broker tắt | [`rabbitmq_publisher.py`](../../academic-service/app/rabbitmq_publisher.py), [`scenario8_broker_failure/`](../evidence/scenario8_broker_failure/README.md) | ✅ Đã kiểm chứng |
| **11** | Tách biệt Poison (`nack requeue=False` → DLQ) và lỗi tạm (`tuition.retry`, `x-death <= 3`) | [`definitions.json`](../../infra/rabbitmq/definitions.json), [`consumer.py`](../../finance-service/app/consumer.py) | ✅ Đã kiểm chứng |
| **12** | API Reset 1-Click (`POST /monitor/reset`) xóa 3 queue + 2 DB (`RESTART IDENTITY`) & Export CSV | [`monitor.py`](../../academic-service/app/routers/monitor.py), [`admin.py`](../../finance-service/app/routers/admin.py), [`repository.py`](../../academic-service/app/repository.py) | ✅ Đã kiểm chứng |
| **13** | Tùy chọn `sync_retry` công bằng (tối đa 2 lần cho lỗi mạng/5xx, không retry 4xx) | [`sync_client.py`](../../academic-service/app/sync_client.py), [`test4_spike_load.csv`](../evidence/scenario4_spike_load/test4_spike_load.csv) | ✅ Đã kiểm chứng |
| **14** | JSON Structured Logging gắn `request_id` xuyên suốt các container | [`logger.py`](../../shared/logger.py), 2.129 dòng `.jsonl` trong `docs/evidence/` | ✅ Đã kiểm chứng |
| **15** | Bộ kiểm thử tự động `pytest` & Ma trận đối chiếu yêu cầu đề bài | [`tests/integration/`](../../tests/integration/README.md), Phụ lục A & B | ✅ Đã kiểm chứng |

---

# PHỤ LỤC B. HƯỚNG DẪN TÁI LẬP TOÀN BỘ 8 KỊCH BẢN THỰC NGHIỆM (REPRODUCIBILITY GUIDE)

## B.1. Khởi chạy Hạ tầng 1 Lệnh & Kiểm định Tự động

Yêu cầu duy nhất trên máy chấm bài: **Docker Desktop** (kèm Docker Compose v2) và **Python 3.11+**.

```bash
# 1. Khởi dựng và bật toàn bộ 6 container ở chế độ nền
docker compose up -d --build

# 2. Chạy Smoke Test xác nhận 6/6 container (healthy), DB schema & RabbitMQ topology
bash scripts/check_env.sh --timeout 90

# 3. Chạy bộ kiểm thử tự động pytest (gồm cả contract tests và live E2E tests)
LIVE_E2E=1 pytest tests/ -v
```

- **Demo Dashboard trực quan:** `http://localhost:8001`
- **Academic Swagger UI:** `http://localhost:8001/docs` | **Finance Swagger UI:** `http://localhost:8002/docs`
- **RabbitMQ Management UI:** `http://localhost:15672` *(Tài khoản: `tuition_app` / Mật khẩu mặc định trong `.env.example`: `topic06-demo-only-2026-change-me`)*

---

## B.2. Lệnh Tái lập Từng Kịch bản Thực nghiệm (Kịch bản 1 → Kịch bản 8)

> Mỗi kịch bản tự động gọi `POST /monitor/reset` để xóa sạch 3 queue RabbitMQ và `TRUNCATE... RESTART IDENTITY` cả 2 CSDL trước khi chạy.

### 1. Kịch bản 1 — Hoạt động bình thường (20 Sync vs 20 Async, Delay `300 ms`)
```bash
python scripts/benchmark/run_benchmark.py --scenario 1 --baseline-count 20 --delay-ms 300
```
- **Kết quả kỳ vọng:** Xuất `docs/evidence/scenario1_baseline/test1_normal.csv`; cả 20 Sync (`200 OK`, P50 `~310 ms`) và 20 Async (`202 Accepted`, P50 `~4–6 ms`) đều được tạo đủ hóa đơn trong `finance_db`.

### 2. Kịch bản 2 — Finance gián đoạn & khôi phục
```bash
python scripts/evidence/run_scenario.py --scenario 2
```
- **Kết quả kỳ vọng:** Khi `finance-api` và `finance-consumer` dừng, 10 request Sync trả `504 TIMEOUT` (`0/10`), trong khi 10 request Async trả `202 QUEUED` (`tuition.queue Ready = 10`, Dashboard báo `finance_online: false` không bị treo). Sau khi bật lại, 10/10 thông điệp tự động drain về `0` và tạo đủ hóa đơn.

### 3. Kịch bản 3 — Khởi động lại RabbitMQ kiểm chứng Persistence
```bash
python scripts/evidence/run_scenario.py --scenario 3
```
- **Kết quả kỳ vọng:** 10 thông điệp đang `Ready = 10` trong `tuition.queue` được bảo toàn nguyên vẹn `Ready = 10` sau lệnh `docker restart rabbitmq`, rồi được `finance-consumer` tự động kết nối lại và xử lý đủ `10/10`.

### 4. Kịch bản 4 — Tải đột biến 150 Request đồng thời & `sync_retry`
```bash
python scripts/benchmark/run_benchmark.py --scenario 4 --spike-count 150 --delay-ms 300
python scripts/benchmark/plot_charts.py
```
- **Kết quả kỳ vọng:** Xuất `docs/evidence/scenario4_spike_load/test4_spike_load.csv` (450 dòng qua 3 pha: Sync không retry, Sync retry ×2, Async) và vẽ mới trọn bộ 5 biểu đồ PNG 300 DPI trong `docs/evidence/charts/`.

### 5. Kịch bản 5 — Xử lý lặp khi TẮT Idempotency (`Crash-before-ACK`)
```bash
python scripts/evidence/run_scenario.py --scenario 5
```
- **Kết quả kỳ vọng:** Bật `simulate_crash_before_ack=true`, `idempotency_enabled=false`, gửi 1 request Async → `finance-consumer` crash trước ACK rồi tự bật lại nhận bản tin `redelivered=true` → truy vấn `SELECT invoice_id, request_id FROM tuition_invoices;` thấy **2 hóa đơn trùng nhau** cho cùng 1 `request_id` (`finance-api` vẫn sống khỏe suốt quá trình).

### 6. Kịch bản 6 — Chặn lặp tuyệt đối khi BẬT Idempotency
```bash
python scripts/evidence/run_scenario.py --scenario 6
```
- **Kết quả kỳ vọng:** Cùng điều kiện crash trước ACK nhưng `idempotency_enabled=true` → lần giao lại `redelivered=true` bị bảng `processed_requests` chặn ngay trong transaction, ghi `action_result = 'DUPLICATE_SKIPPED'` vào `finance_processing_logs`, `ACK` sạch queue và chỉ có **đúng 1 hóa đơn duy nhất** trong `tuition_invoices`.

### 7. Kịch bản 7 — Cách ly Poison Message vào `tuition.dlq`
```bash
python scripts/evidence/run_scenario.py --scenario 7
```
- **Kết quả kỳ vọng:** 2 thông điệp sai nghiệp vụ (`amount = -500000`, `student_id = ""`) bị đẩy thẳng vào `tuition.dlq` (`Ready = 2`, `tuition.retry = 0`), trong khi 5 thông điệp hợp lệ gửi xen kẽ vẫn được tạo hóa đơn `invoice_id 1 → 5` bình thường.

### 8. Kịch bản 8 — Khi chính RabbitMQ gián đoạn (Broker Failure)
```bash
# 1. Reset sạch môi trường và gửi thử 1 request Async khi Broker đang sống -> HTTP 202 QUEUED
curl -X POST http://localhost:8001/monitor/reset

# 2. Tắt container RabbitMQ
docker stop rabbitmq

# 3. Gửi Async -> Nhận ngay HTTP 503 PUBLISH_FAILED (RABBITMQ_UNAVAILABLE) trong ~1s
curl -i -X POST http://localhost:8001/academic/tuition/async \
  -H "Content-Type: application/json" \
  -d '{"student_id":"B22DCCN804","student_name":"Test Broker Down","semester":"2026-1","credits":15,"amount":"7500000.00"}'

# 4. Đối chứng gửi Sync lúc RabbitMQ đang tắt -> Vẫn nhận HTTP 200 COMPLETED bình thường!
curl -i -X POST http://localhost:8001/academic/tuition/sync \
  -H "Content-Type: application/json" \
  -d '{"student_id":"B22DCCN809","student_name":"Test Sync Alive","semester":"2026-1","credits":15,"amount":"7500000.00"}'

# 5. Bật lại RabbitMQ -> Academic tự kết nối lại, gửi Async trả về HTTP 202 QUEUED
docker start rabbitmq
```

---
