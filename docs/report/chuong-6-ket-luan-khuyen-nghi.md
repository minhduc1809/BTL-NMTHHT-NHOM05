# CHƯƠNG 6 — BÁO CÁO HỌC THUẬT CHỦ ĐỀ 06

> **Mã công việc:** `G5-05`  
> **Người phụ trách:** Linh | **Hỗ trợ / Review:** Đức  
> **Nguồn kế thừa:** Tổng hợp từ Chương 1–2 (`G5-01`), Chương 3 (`G5-02`), Chương 4 (`G5-03`) và Chương 5 (`G5-04`)  
> **Đề tài:** *So sánh tích hợp đồng bộ và bất đồng bộ thông qua Middleware — Bài toán truyền yêu cầu tạo khoản học phí từ Academic sang Finance*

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
| :--- | :---: | :--- |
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

## Danh mục Tài liệu tham khảo Toàn Báo cáo (Chuẩn IEEE)

- `[1]` G. Hohpe and B. Woolf, *Enterprise Integration Patterns: Designing, Building, and Deploying Messaging Solutions*. Boston, MA, USA: Addison-Wesley Professional, 2003.
- `[2]` M. Kleppmann, *Designing Data-Intensive Applications: The Big Ideas Behind Reliable, Scalable, and Maintainable Systems*. Sebastopol, CA, USA: O'Reilly Media, 2017.
- `[3]` C. Richardson, *Microservices Patterns: With examples in Java*. Shelter Island, NY, USA: Manning Publications, 2018.
- `[4]` RabbitMQ Official Documentation, *AMQP 0-9-1 Model Explained & Reliability Guide (Publisher Confirms, Consumer Acknowledgements, Persistence & Dead Letter Exchanges)*. [Online]. Available: https://www.rabbitmq.com/docs/reliability
- `[5]` R. T. Fielding, *Architectural Styles and the Design of Network-based Software Architectures*, Ph.D. dissertation, Dept. Inf. Comput. Sci., Univ. of California, Irvine, CA, USA, 2000.
- `[6]` P. A. Bernstein and E. Newcomer, *Principles of Transaction Processing*, 2nd ed. Burlington, MA, USA: Morgan Kaufmann, 2009.
- `[7]` P. Helland, "Idempotence Is Not a Medical Condition," *ACM Queue*, vol. 10, no. 4, pp. 30–46, Apr. 2012.
- `[8]` RabbitMQ Official Documentation, *Quorum Queues: Raft-based Replication and Delivery Guarantees*. [Online]. Available: https://www.rabbitmq.com/docs/quorum-queues
- `[9]` PostgreSQL Global Development Group, *PostgreSQL 16 Documentation: Concurrency Control (MVCC), Date/Time Types & INSERT ON CONFLICT*. [Online]. Available: https://www.postgresql.org/docs/16/
- `[10]` Cloud Native Computing Foundation (CNCF), *OpenTelemetry Specification: Context Propagation & Distributed Tracing for Messaging Systems*. [Online]. Available: https://opentelemetry.io/docs/specs/otel/
- `[11]` Redis Ltd., *Redis Documentation: SET with NX/EX options and Distributed Locks*. [Online]. Available: https://redis.io/docs/latest/commands/set/
- `[12]` S. Ramírez, *FastAPI Documentation: Async SQL Databases, Lifespan Events & OpenAPI Generation*. [Online]. Available: https://fastapi.tiangolo.com/
