# CƠ SỞ LÝ THUYẾT: MIDDLEWARE & TÍCH HỢP ĐỒNG BỘ / BẤT ĐỒNG BỘ

> **Mã công việc:** `G1-02`  
> **Người phụ trách:** Đức | **Hỗ trợ / Review:** Linh  
> **Phạm vi tài liệu:** Khái niệm Middleware, Tích hợp Đồng bộ (Request–Response / REST), Tích hợp Bất đồng bộ (Message-Oriented Middleware — MOM), các mẫu *Enterprise Integration Patterns (EIP)* liên quan và lợi ích tách rời hệ thống (*Decoupling*) gắn với bài toán **Academic ↔ Finance** (Chủ đề 06).  
> **Lưu ý ranh giới phạm vi:** Phần phân tích chuyên sâu 5 thuộc tính chất lượng hệ thống (*Tính sẵn sàng, Xác nhận xử lý ACK/Confirms, Lưu thông điệp bền vững, Tính nhất quán Strong vs Eventual, Cơ chế xử lý lỗi Timeout/Retry/DLQ*) thuộc mã công việc **`G1-03` (Phúc phụ trách)** và sẽ được ghép nối trực tiếp vào Chương 2 của Báo cáo học thuật (`G5-01`).

---

## 1. Tổng quan về Tích hợp Hệ thống & Middleware

### 1.1. Bối cảnh bài toán Tích hợp Hệ thống (Enterprise Application Integration)
Trong các tổ chức hiện đại (như hệ thống quản lý đại học), các nghiệp vụ cốt lõi thường được tách thành những ứng dụng hoặc dịch vụ độc lập có vòng đời, cơ sở dữ liệu và nhóm phát triển riêng biệt — tiêu biểu là **Hệ thống Đào tạo (`Academic`)** quản lý đăng ký học phần và **Hệ thống Tài chính (`Finance`)** quản lý công nợ và hóa đơn học phí.

Khi sinh viên hoàn tất đăng ký tín chỉ trên `Academic`, một yêu cầu tạo khoản thu học phí phải được chuyển sang `Finance`. Thách thức cốt lõi của Tích hợp Hệ thống (*System Integration*) không chỉ là "truyền được dữ liệu từ A sang B", mà phải giải quyết 4 bài toán thực tế của hệ thống phân tán:
1. **Không đồng nhất (Heterogeneity):** Các dịch vụ có thể dùng ngôn ngữ, khung làm việc, mô hình dữ liệu khác nhau.
2. **Mạng không tin cậy (Unreliable Network):** Độ trễ biến động, mất gói tin, kết nối gián đoạn đột ngột.
3. **Lỗi cục bộ (Partial Failure):** `Finance` có thể bảo trì, quá tải hoặc sập tạm thời trong khi `Academic` vẫn phải phục vụ hàng trăm sinh viên đăng ký cùng lúc.
4. **Độ liên kết (Coupling):** Nếu thiết kế gắn kết quá chặt, sự cố hoặc thay đổi nhỏ ở một dịch vụ sẽ lan truyền làm sập dây chuyền (*Cascading Failure*).

### 1.2. Khái niệm Middleware
**Middleware** (phần mềm trung gian) là tầng hạ tầng phần mềm nằm giữa hệ điều hành/mạng và các ứng dụng nghiệp vụ phân tán, đóng vai trò trừu tượng hóa giao tiếp liên tiến trình (*Inter-Process Communication — IPC*), cung cấp dịch vụ định tuyến, chuyển đổi định dạng, quản lý hàng đợi, xác thực, giám sát và đảm bảo truyền tin tin cậy giữa các thành phần độc lập.

Theo phân loại kinh điển trong kiến trúc phân tán, Middleware gồm 4 nhóm chính:

| Nhóm Middleware | Cơ chế cốt lõi | Đại diện tiêu biểu | Phù hợp với |
| :--- | :--- | :--- | :--- |
| **RPC / API Middleware** | Gọi thủ tục/API từ xa đồng bộ theo mô hình Request–Response | REST over HTTP/JSON, gRPC, SOAP | Truy vấn tức thời, thao tác cần kết quả ngay để đi tiếp luồng UI |
| **Message-Oriented Middleware (MOM)** | Trao đổi thông điệp bất đồng bộ qua trung gian (*Message Broker / Queue*) | RabbitMQ (AMQP), Apache ActiveMQ, AWS SQS | Xử lý tác vụ hậu cảnh, tách rời dịch vụ, chịu lỗi gián đoạn, đệm tải |
| **Event Streaming Platform** | Nhật ký sự kiện phân tán bất biến (*Append-only Distributed Log*) | Apache Kafka, Redpanda, Apache Pulsar | Luồng dữ liệu lớn thời gian thực, nhiều consumer đọc lại lịch sử sự kiện |
| **Transaction / Database Middleware** | Điều phối giao dịch phân tán hoặc đồng bộ dữ liệu tầng lưu trữ | XA/2PC Coordinators, Debezium (CDC) | Hệ thống yêu cầu giao dịch nguyên tử hoặc đồng bộ dữ liệu tầng DB |

Trong phạm vi **Chủ đề 06**, đồ án tập trung đối chiếu trực tiếp hai mô hình đại diện tiêu biểu nhất trong thực tế công nghiệp: **Tích hợp đồng bộ bằng REST API (Request–Response)** và **Tích hợp bất đồng bộ qua Message-Oriented Middleware (RabbitMQ)**.

---

## 2. Tích hợp Đồng bộ (Synchronous Integration) & Mô hình Request–Response

### 2.1. Bản chất và Cơ chế hoạt động
Trong tích hợp đồng bộ theo mô hình **Request–Response** (cụ thể là REST API qua HTTP/1.1):
1. **Bên gọi (`Academic`)** khởi tạo kết nối TCP/HTTP trực tiếp tới địa chỉ của **bên nhận (`Finance API`)**, gửi payload tạo khoản học phí (`POST /api/tuition`).
2. **Bên gọi bị chặn luồng chờ (*Blocking Wait*):** `Academic` phải giữ kết nối mở và chờ `Finance` thực thi toàn bộ nghiệp vụ (kiểm tra hợp lệ, ghi hóa đơn vào `finance_db`) rồi trả về mã trạng thái HTTP (`200/201` hoặc `4xx/5xx`).
3. **Kết thúc theo thời gian thực:** Phản hồi chỉ hợp lệ trong phạm vi thời gian chờ tối đa (*Timeout*). Nếu `Finance` đang tắt hoặc phản hồi chậm hơn ngưỡng timeout, giao dịch thất bại ngay lập tức tại thời điểm gọi.

```text
[Academic Service] --- (1) HTTP POST /api/tuition ---> [Finance API] ---> [finance_db]
                   <-- (2) HTTP 201 Created / Error -- (chờ chặn luồng trong suốt thời gian xử lý)
```

### 2.2. Đặc trưng trong bài toán Academic ↔ Finance
- **Ưu điểm:**
  - **Đơn giản về kiến trúc & vận hành:** Không cần triển khai và giám sát thêm hạ tầng Broker trung gian.
  - **Phản hồi tức thì (*Immediate Feedback*):** `Academic` biết ngay kết quả cuối cùng (`COMPLETED` hay lỗi dữ liệu `400`) trong cùng một vòng gọi, thuận tiện cho các luồng bắt buộc xác nhận ngay trước khi cho người dùng đi bước tiếp theo.
  - **Dễ truy vết cục bộ:** Luồng thực thi tuyến tính từ request đến response, dễ kiểm thử bằng công cụ HTTP chuẩn (Swagger UI, `curl`, `httpx`).
- **Hạn chế cốt lõi:**
  - **Liên kết chặt theo thời gian (*Temporal Coupling*):** Cả `Academic` và `Finance` buộc phải **cùng sống tại đúng thời điểm gọi**. Chỉ cần `Finance` bảo trì vài phút, toàn bộ yêu cầu tạo học phí từ `Academic` sẽ nhận `CONNECTION_REFUSED` hoặc `TIMEOUT`.
  - **Nhạy cảm với độ trễ và tải đột biến (*Latency & Load Amplification*):** Tổng thời gian phản hồi của `Academic` cộng dồn trực tiếp thời gian xử lý của `Finance`. Khi có tải đột biến (ví dụ 150 sinh viên chốt học phần cùng lúc), luồng chờ bị nghẽn (*thread/connection pool exhaustion*) và gây lỗi dây chuyền.
  - **Giới hạn của Sync Retry:** Thử lại đồng bộ (ví dụ retry 2 lần) chỉ khắc phục được lỗi mạng thoáng qua (*transient glitch*), nhưng hoàn toàn bất lực trước downtime kéo dài, thậm chí còn làm tăng gấp bội áp lực (*Retry Storm*) lên `Finance` khi dịch vụ đang quá tải.

---

## 3. Tích hợp Bất đồng bộ (Asynchronous Integration) & Message-Oriented Middleware (MOM)

### 3.1. Khái niệm Message-Oriented Middleware (MOM)
**Message-Oriented Middleware (MOM)** là hạ tầng phần mềm trung gian cho phép các ứng dụng phân tán giao tiếp với nhau thông qua việc gửi và nhận **thông điệp (*Messages*)** qua các hàng đợi (*Queues*) do **Message Broker** quản lý, thay vì gọi trực tiếp lẫn nhau.

Trong kiến trúc MOM chuẩn **AMQP 0-9-1** (triển khai bằng **RabbitMQ**), luồng giao tiếp gồm 4 thành phần cốt lõi:
1. **Producer / Publisher (`Academic Service`):** Đóng gói yêu cầu tạo học phí thành thông điệp JSON kèm định danh duy nhất (`request_id`) và đẩy vào **Exchange**, sau đó nhận xác nhận đã lưu hàng đợi (`QUEUED`) và trả phản hồi ngay cho người dùng mà **không chờ `Finance` xử lý xong**.
2. **Exchange:** Thành phần định tuyến thông điệp từ Producer vào đúng Queue đích dựa trên loại Exchange (*Direct, Topic, Fanout, Headers*) và *Routing Key*.
3. **Queue:** Bộ đệm lưu trữ thông điệp theo thứ tự FIFO (có thể cấu hình bền vững xuống đĩa) cho đến khi Consumer sẵn sàng nhận và xác nhận xử lý xong.
4. **Consumer (`Finance Consumer`):** Tiến trình độc lập đăng ký lắng nghe Queue, chủ động kéo (*prefetch*) thông điệp theo năng lực xử lý của mình, ghi hóa đơn vào `finance_db` và gửi tín hiệu xác nhận (ACK) về Broker.

```text
[Academic Producer] --(1) Publish--> [Exchange] --(2) Route--> [Main Queue] --(3) Deliver--> [Finance Consumer] --> [finance_db]
       |                                                                                            |
  Trả HTTP 202 (QUEUED) ngay                                                               (4) Manual ACK sau commit DB
```

### 3.2. Các mẫu Enterprise Integration Patterns (EIP) áp dụng trong Chủ đề 06
Theo tài liệu chuẩn *Enterprise Integration Patterns* (Gregor Hohpe & Bobby Woolf), phương án tích hợp bất đồng bộ trong đồ án hiện thực hóa trực tiếp các mẫu thiết kế kinh điển sau:

| Mẫu EIP | Vai trò trong kiến trúc Academic ↔ Finance |
| :--- | :--- |
| **Message Channel** | Tách biệt hoàn toàn kênh truyền thông điệp khỏi logic nghiệp vụ của `Academic` và `Finance`. |
| **Point-to-Point Channel** | Mỗi thông điệp yêu cầu học phí trong Main Queue chỉ được giao và xử lý bởi duy nhất một instance `Finance Consumer` (tránh xử lý trùng giữa các worker). |
| **Command Message** | Thông điệp mang ý nghĩa ra lệnh thực thi nghiệp vụ *"tạo khoản học phí"* kèm đầy đủ dữ liệu (`request_id`, `student_id`, `semester`, `amount`, `sent_at`). |
| **Guaranteed Delivery** | Kết hợp lưu bền vững phía Broker (*durable queue*, *persistent message*) để thông điệp không bị mất khi `Finance` tắt hoặc ngay cả khi Broker khởi động lại. |
| **Dead Letter Channel (DLQ)** | Tách riêng các thông điệp lỗi không thể xử lý (*Poison Messages*, ví dụ `amount <= 0` hoặc JSON hỏng) sang hàng đợi cách ly (`tuition.dlq`) để không làm tắc luồng xử lý các học phí hợp lệ khác. |
| **Idempotent Receiver** | Phía `Finance Consumer` nhận diện được thông điệp gửi lại (*redelivered*) dựa trên `request_id` để đảm bảo dù thông điệp đến nhiều hơn 1 lần (*At-least-once delivery*), nghiệp vụ chỉ tạo đúng 1 hóa đơn duy nhất. |
| **Correlation Identifier** | Gắn `request_id` (UUID) xuyên suốt từ `Academic` → RabbitMQ → `Finance` → Log/DB để đối chiếu chéo thời điểm gửi, tiếp nhận và xử lý hoàn tất. |

---

## 4. Lợi ích Tách rời Hệ thống (Decoupling)

Giá trị kiến trúc quan trọng nhất của MOM so với gọi REST đồng bộ nằm ở **4 chiều tách rời (Decoupling)**:

1. **Tách rời về Thời gian (*Temporal Decoupling*):**
   - Bên gửi (`Academic`) và bên nhận (`Finance`) **không cần cùng hoạt động tại một thời điểm**.
   - Nếu `Finance` tạm ngừng để bảo trì hoặc gặp sự cố, `Academic` vẫn tiếp nhận đăng ký và lưu thông điệp an toàn trong RabbitMQ; ngay khi `Finance` khởi động lại, toàn bộ thông điệp tồn đọng sẽ tự động được tiêu thụ không thất thoát.
2. **Tách rời về Vị trí & Định danh mạng (*Spatial / Location Decoupling*):**
   - `Academic` không cần biết địa chỉ IP, cổng mạng hay số lượng thực thể (*instances*) của `Finance Consumer`. `Academic` chỉ làm việc với hợp đồng Exchange/Routing Key của Broker.
   - Nhờ đó, có thể dễ dàng mở rộng ngang (*Horizontal Scaling*) bằng cách thêm nhiều `Finance Consumer` đọc cùng một Queue (*Competing Consumers*) mà không phải sửa một dòng code nào ở `Academic`.
3. **Tách rời về Nhịp độ & Điều tiết tải (*Flow / Load Leveling Decoupling*):**
   - Queue đóng vai trò **bộ giảm chấn (*Shock Absorber / Buffer*)** hấp thụ các đợt tải đột biến (*Traffic Spike*).
   - Thay vì 150 request đồng thời đánh thẳng vào `finance_db` gây nghẽn kết nối và timeout, `Finance Consumer` sử dụng cơ chế `prefetch` để lấy từng phần vừa sức, biến đỉnh tải đột ngột thành dòng xử lý ổn định, đều đặn (*Load Leveling*).
4. **Tách rời về Trải nghiệm người dùng vs Thời gian xử lý hậu cảnh:**
   - Với người dùng cuối ở `Academic`, thời gian phản hồi API (*API Response Time*) chỉ tương đương thời gian đẩy tin vào RabbitMQ (vài mili-giây), tách rời hoàn toàn khỏi thời gian xử lý thực tế ở `Finance` (*Processing Time*) và độ trễ đầu-cuối (*End-to-End Latency*).

---

## 5. So sánh Tổng quan: Tích hợp Đồng bộ (REST) vs Bất đồng bộ (MOM / RabbitMQ)

| Tiêu chí so sánh | Đồng bộ (REST API — Request–Response) | Bất đồng bộ (RabbitMQ — MOM) |
| :--- | :--- | :--- |
| **Liên kết thời gian** | Chặt (*Tight*) — 2 bên phải cùng online | Lỏng (*Loose*) — hoạt động độc lập về thời gian |
| **Hành vi khi `Finance` sập** | Thất bại ngay (`CONNECTION_REFUSED` / `TIMEOUT`) | Thông điệp tồn tại bền vững trong Queue, tự xử lý khi `Finance` bật lại |
| **Độ trễ phản hồi cho bên gọi** | Bằng tổng thời gian xử lý của `Finance` + mạng | Rất thấp (chỉ gồm thời gian publish + Broker confirm) |
| **Chịu tải đột biến (Spike)** | Dễ nghẽn kết nối, tăng tỷ lệ timeout | Tốt — Queue đệm tải và điều tiết nhịp tiêu thụ (*Load Leveling*) |
| **Độ phức tạp kiến trúc** | Thấp — gọi trực tiếp 2 đầu | Cao hơn — cần vận hành Broker, cấu hình Persistence, ACK, DLQ, Idempotency |
| **Mô hình nhất quán mặc định** | Nhất quán mạnh tức thời (*Immediate/Strong* tại thời điểm trả HTTP 201) | Nhất quán cuối cùng (*Eventual Consistency* — có khoảng trễ giữa `QUEUED` và `COMPLETED`) |
| **Kịch bản áp dụng tối ưu** | Xác thực đăng nhập, kiểm tra số dư tức thời, truy vấn cần kết quả ngay | Tạo hóa đơn học phí, gửi email/thông báo, đồng bộ liên hệ thống chịu lỗi cao |

---

## 6. Điểm ghép nối sang phần tiếp theo (`G1-03` — Phúc phụ trách)

Từ nền tảng Middleware, Request–Response, MOM và Decoupling ở trên, **bước kế tiếp (`G1-03`)** sẽ đi sâu phân tích **5 thuộc tính chất lượng hệ thống** theo đúng yêu cầu Chủ đề 06:
1. Tính sẵn sàng (*Availability*);
2. Xác nhận xử lý (*Acknowledgement & Publisher Confirms*);
3. Lưu thông điệp bền vững (*Durability & Persistence*);
4. Tính nhất quán (*Strong Consistency vs Eventual Consistency*);
5. Cơ chế xử lý lỗi (*Timeout, Sync Retry, Retry Queue, DLX/DLQ và xử lý thông điệp lặp — Idempotency*).

---

## 7. Tài liệu tham khảo

1. G. Hohpe and B. Woolf, *Enterprise Integration Patterns: Designing, Building, and Deploying Messaging Solutions*. Addison-Wesley Professional, 2003.
2. M. Kleppmann, *Designing Data-Intensive Applications: The Big Ideas Behind Reliable, Scalable, and Maintainable Systems*. O'Reilly Media, 2017.
3. C. Richardson, *Microservices Patterns: With examples in Java*. Manning Publications, 2018.
4. RabbitMQ Official Documentation, *AMQP 0-9-1 Model Explained & Reliability Guide*. [Online]. Available: https://www.rabbitmq.com/docs
5. R. T. Fielding, *Architectural Styles and the Design of Network-based Software Architectures*, Ph.D. dissertation, University of California, Irvine, 2000.
