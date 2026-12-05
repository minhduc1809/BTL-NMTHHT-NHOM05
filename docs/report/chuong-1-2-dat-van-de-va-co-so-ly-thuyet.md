# CHƯƠNG 1 & CHƯƠNG 2 — BÁO CÁO HỌC THUẬT CHỦ ĐỀ 06

> **Mã công việc:** `G5-01`  
> **Người phụ trách:** Đức | **Hỗ trợ / Review:** Linh  
> **Nguồn kế thừa:** [01-middleware-sync-async.md](../theory/01-middleware-sync-async.md) (`G1-02` — Đức) & [02-five-quality-attributes.md](../theory/02-five-quality-attributes.md) (`G1-03` — Phúc)  
> **Đề tài:** *So sánh tích hợp đồng bộ và bất đồng bộ thông qua Middleware — Bài toán truyền yêu cầu tạo khoản học phí từ Academic sang Finance*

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
| :--- | :--- | :--- | :--- |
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
| :--- | :--- |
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
| :--- | :--- | :--- | :--- |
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
  - Khi áp dụng **Idempotent Receiver** (sử dụng bảng khóa riêng `processed_requests` với khóa chính `request_id` trong cùng giao dịch ACID với `tuition_invoices` [6]), lần xử lý lặp bị phát hiện bằng `INSERT ... ON CONFLICT DO NOTHING`, bỏ qua thao tác tạo hóa đơn trùng, ghi log `DUPLICATE_SKIPPED` và gửi `ACK` dọn sạch hàng đợi — nâng kết quả nghiệp vụ từ *At-least-once* lên hiệu quả **Exactly-once** [2], [3].

### 2.4.5. Cơ chế xử lý lỗi (*Timeout*, *Retry*, *DLQ*, Chống *Crash-Loop* và *Broker Failure*)
Một kiến trúc tích hợp hoàn chỉnh phải phân biệt rõ bản chất từng loại lỗi để áp dụng đúng chiến lược xử lý thay vì gộp chung một hướng:

| Loại sự cố / Lỗi | Kênh áp dụng | Chiến lược xử lý chuẩn | Mục tiêu kỹ thuật |
| :--- | :--- | :--- | :--- |
| **Mất kết nối / Chậm phản hồi** | Đồng bộ (REST) | Timeout cố định (`3.0s`) + tùy chọn `sync_retry` (tối đa 2 lần cho lỗi mạng/5xx; không retry 4xx) | Tránh treo luồng vô hạn; đánh giá thực chứng giới hạn của Sync Retry khi downtime kéo dài. |
| **Lỗi dữ liệu hỏng (*Poison Message*)** | Bất đồng bộ (MOM) | Validate thất bại (`amount <= 0`, `credits <= 0`, thiếu `student_id`, JSON hỏng) → `nack(requeue=False)` đẩy thẳng qua `tuition.dlx` → `tuition.dlq` | Cách ly ngay bản tin hỏng, không thử lại vô ích và không làm tắc các học phí hợp lệ phía sau. |
| **Lỗi hạ tầng tạm thời (*Transient Error*)** | Bất đồng bộ (MOM) | Đẩy sang `tuition.retry` (`TTL = 3000ms`), đếm số lần hết hạn qua header `x-death` (`reason=expired`, `queue=tuition.retry`) của RabbitMQ tối đa 3 lần rồi mới chuyển `tuition.dlq` | Cho hệ thống thời gian tự hồi phục sau lỗi DB bận thoáng qua mà không gây vòng lặp vô hạn. |
| **Crash trước ACK khi mô phỏng lặp** | Bất đồng bộ (MOM) | Chỉ kích hoạt thoát tiến trình (`os._exit(1)`) khi cờ bật **VÀ** `message.redelivered == False` | Tạo kịch bản giao lại trung thực nhưng ngăn Consumer rơi vào vòng lặp crash vô tận (*Crash-Loop*). |
| **Chính RabbitMQ gián đoạn (*Broker Failure*)** | Bất đồng bộ (MOM) | Bật `Publisher Confirms` + `mandatory = True` → ghi `PUBLISH_FAILED` & trả `HTTP 503`; kết hợp `connect_robust` | Phát hiện điểm lỗi đơn (*Single Point of Failure*) làm cơ sở thảo luận *Transactional Outbox Pattern* ở Chương 5. |

---

## 2.5. Bảng tổng hợp đối chiếu lý thuyết: Đồng bộ (REST) vs Bất đồng bộ (RabbitMQ)

Bảng 2.3 tổng hợp các điểm khác biệt cốt lõi giữa hai mô hình tích hợp, đóng vai trò giả thuyết lý thuyết sẽ được kiểm chứng định lượng ở Chương 4 và phân tích đánh đổi sâu ở Chương 5:

| Tiêu chí so sánh | Tích hợp Đồng bộ (REST API — Request–Response) | Tích hợp Bất đồng bộ (RabbitMQ — MOM) |
| :--- | :--- | :--- |
| **Mức độ liên kết** | Chặt về thời gian và vị trí (*Tight Coupling*) | Lỏng về thời gian, vị trí và nhịp tải (*Loose Coupling*) |
| **Tính sẵn sàng khi `Finance` sập** | Thấp — yêu cầu thất bại ngay (`CONNECTION_REFUSED` / `TIMEOUT`) | Cao — `Academic` trả `202 QUEUED`, tin nằm bền vững trong hàng đợi |
| **Độ trễ phản hồi cho bên gọi** | Cao hơn — chờ trọn thời gian xử lý của `Finance` + mạng | Rất thấp — chỉ gồm thời gian publish và Broker confirm |
| **Khả năng đệm tải đột biến** | Kém — dễ nghẽn kết nối, tăng tỷ lệ timeout | Tốt — hàng đợi đóng vai trò *Load Leveling* cùng `prefetch` |
| **Xác nhận xử lý** | Ngầm định qua mã phản hồi HTTP (`200/201/4xx/5xx`) | Tường minh 2 tầng: *Publisher Confirms* + *Manual ACK* |
| **Lưu thông điệp bền vững** | Không có tầng lưu đệm trung gian | 3 lớp: *Durable Topology* + `delivery_mode=2` + Volume/Hostname cố định |
| **Tính nhất quán dữ liệu** | Nhất quán mạnh tức thời (*Strong Consistency*) | Nhất quán cuối cùng (*Eventual Consistency*) + *Idempotency* chống lặp |
| **Cơ chế xử lý lỗi & Độ phức tạp** | Đơn giản (*Timeout* + *Sync Retry*), ít hạ tầng vận hành | Phức tạp hơn (*Retry Queue*, *DLQ*, *Idempotency*, *Outbox*) nhưng chịu lỗi vượt trội |

---

## Tài liệu tham khảo (Chương 1 & 2 — Chuẩn IEEE)

- `[1]` G. Hohpe and B. Woolf, *Enterprise Integration Patterns: Designing, Building, and Deploying Messaging Solutions*. Boston, MA, USA: Addison-Wesley Professional, 2003.
- `[2]` M. Kleppmann, *Designing Data-Intensive Applications: The Big Ideas Behind Reliable, Scalable, and Maintainable Systems*. Sebastopol, CA, USA: O'Reilly Media, 2017.
- `[3]` C. Richardson, *Microservices Patterns: With examples in Java*. Shelter Island, NY, USA: Manning Publications, 2018.
- `[4]` RabbitMQ Official Documentation, *AMQP 0-9-1 Model Explained & Reliability Guide (Confirms, Acknowledgements, Persistence)*. [Online]. Available: https://www.rabbitmq.com/docs
- `[5]` R. T. Fielding, *Architectural Styles and the Design of Network-based Software Architectures*, Ph.D. dissertation, Dept. Inf. Comput. Sci., Univ. of California, Irvine, CA, USA, 2000.
- `[6]` P. A. Bernstein and E. Newcomer, *Principles of Transaction Processing*, 2nd ed. Burlington, MA, USA: Morgan Kaufmann, 2009.
