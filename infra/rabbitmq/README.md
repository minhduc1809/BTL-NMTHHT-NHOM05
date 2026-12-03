# Cấu Hình RabbitMQ Persistence, Healthcheck & Management UI (`G2-03`)

Thư mục này chứa 2 file cấu hình RabbitMQ, hiện thực hóa topology đã chốt ở [G1-06](../../docs/architecture/04-rabbitmq-topology.md) và tuân thủ các checklist `CHK-02`, `CHK-05`, `CHK-09`, `CHK-11`:

1. **`rabbitmq.conf` → mount `/etc/rabbitmq/rabbitmq.conf:ro`**
   - `load_definitions = /etc/rabbitmq/definitions.json` — nạp sẵn exchange/queue/binding ở lần khởi tạo đầu tiên.
   - `listeners.tcp.default = 5672` (AMQP) và `management.tcp.port = 15672` (UI/HTTP API).
   - `loopback_users.guest = false` — cho phép `guest` kết nối từ mạng Docker bridge (demo local).

2. **`definitions.json` → mount `/etc/rabbitmq/definitions.json:ro`**
   - Khai báo 2 exchange (durable, direct): `tuition.exchange` và `tuition.dlx`.
   - Khai báo 3 queue (durable): `tuition.queue`, `tuition.retry`, `tuition.dlq`.
   - `tuition.queue`: `x-dead-letter-exchange=tuition.dlx`, `x-dead-letter-routing-key=tuition.dead`.
   - `tuition.retry`: `x-message-ttl=3000`, dead-letter quay về `tuition.exchange` (routing key `tuition.created`).
   - 3 binding: `tuition.created → tuition.queue`, `tuition.retry → tuition.retry`, `tuition.dead → tuition.dlq`.

## Đường dẫn Mount & Healthcheck chuẩn cho `docker-compose.yml` (`G2-02`)

```yaml
rabbitmq:
  image: rabbitmq:3.13-management-alpine
  hostname: rabbitmq                      # CHK-02: cố định hostname
  environment:
    RABBITMQ_NODENAME: rabbit@rabbitmq    # CHK-02: cố định tên node Mnesia
  ports:
    - "5672:5672"
    - "15672:15672"
  volumes:
    - rabbitmq_data:/var/lib/rabbitmq     # CHK-02: named volume bền vững
    - ./infra/rabbitmq/rabbitmq.conf:/etc/rabbitmq/rabbitmq.conf:ro
    - ./infra/rabbitmq/definitions.json:/etc/rabbitmq/definitions.json:ro
  healthcheck:                            # CHK-09: chống race condition
    test: ["CMD", "rabbitmq-diagnostics", "-q", "ping"]
    interval: 5s
    timeout: 3s
    retries: 20

volumes:
  rabbitmq_data:
```

## Lưu ý Kỹ thuật

- `load_definitions` chỉ áp dụng khi thư mục dữ liệu node **còn trống** (lần khởi tạo volume đầu tiên). Để chạy lại từ đầu, xóa volume bằng `docker compose down -v` rồi `docker compose up -d`.
- Để đặt credential riêng thay cho `guest`, khai báo `RABBITMQ_DEFAULT_USER` / `RABBITMQ_DEFAULT_PASS` trong `docker-compose.yml` (giá trị thật nằm ở `.env` — không commit `.env`).
