# RabbitMQ Persistence, Healthcheck & Management UI (`G2-03`)

Thư mục này chứa cấu hình RabbitMQ 3.13 và topology hiện thực hóa [G1-06](../../docs/architecture/04-rabbitmq-topology.md), áp dụng `CHK-02`, `CHK-05`, `CHK-09`, `CHK-11`.

## Files

- **`rabbitmq.conf`**: nạp `/etc/rabbitmq/definitions.json` khi broker khởi động, bật AMQP `5672` và Management UI/API `15672`.
- **`definitions.json`**: tự khai báo vhost `/`, user demo `tuition_app`, quyền trên vhost, 2 exchange bền vững, 3 queue bền vững và 3 binding. Khai báo vhost tường minh là bắt buộc: RabbitMQ không tự tạo default vhost/user cho node mới khi definitions được nạp.
- Tài khoản AMQP/Management có tag `monitoring` (đọc số liệu Management API), quyền `configure` chỉ cho resource `tuition.*`, quyền `write` cho exchange `tuition.exchange`, và `read` cho **toàn bộ queue `tuition.*`** (`tuition.queue`, `tuition.retry`, `tuition.dlq`) — cần thiết để `/monitor/overview` đọc được bộ đếm của cả 3 queue và `/monitor/reset` purge được DLQ/Retry Queue (`G3-12`, `G3-13`).

## Compose mount and healthcheck

```yaml
rabbitmq:
  image: rabbitmq:3.13-management-alpine
  hostname: rabbitmq                      # CHK-02: giữ nguyên node name Mnesia
  environment:
    RABBITMQ_NODENAME: rabbit@rabbitmq
    RABBITMQ_DEFAULT_USER: ${RABBITMQ_DEFAULT_USER:-tuition_app}
    RABBITMQ_DEFAULT_PASS: ${RABBITMQ_DEFAULT_PASS:-topic06-demo-only-2026-change-me}
    TZ: UTC
  ports:
    - "127.0.0.1:${RABBITMQ_PORT:-5672}:5672"
    - "127.0.0.1:${RABBITMQ_MANAGEMENT_PORT:-15672}:15672"
  volumes:
    - rabbitmq_data:/var/lib/rabbitmq
    - ./infra/rabbitmq/rabbitmq.conf:/etc/rabbitmq/rabbitmq.conf:ro
    - ./infra/rabbitmq/definitions.json:/etc/rabbitmq/definitions.json:ro
  healthcheck:
    test: ["CMD", "rabbitmq-diagnostics", "-q", "check_port_connectivity"]
    interval: 5s
    timeout: 3s
    retries: 20
```

Compose publishes host ports on loopback only; containers still connect to `rabbitmq:5672` on `btl_net`. This is a local demo account, not a production credential. The committed definitions store a RabbitMQ password hash, not plaintext. `.env.example` credentials must match that hash. If the demo password changes, regenerate `password_hash` using RabbitMQ's supported SHA-256 password hashing format and update the definitions file before starting the stack. Do not copy real secrets into this repository.

## Definitions import and persistent volumes

RabbitMQ imports definitions during broker startup; this is not limited to the first initialization. Imports are additive and do not overwrite existing definitions. Therefore:

- A fresh broker definition file must include the vhost before exchanges, queues, and bindings that reference it.
- Existing resources on a named volume are not automatically replaced if their arguments change. Apply topology changes with an explicit migration or a disposable test volume; do not delete a developer's existing volume as part of routine verification.
- `rabbitmq-diagnostics -q check_port_connectivity` checks that the broker responds. The infrastructure smoke test should additionally verify vhost `/`, the `tuition_app` user/permissions, all durable queues, and an active consumer.
