"""Runtime settings loaded from environment (see .env.example, G2-05)."""

import os


def _env(name: str, default: str) -> str:
    return os.getenv(name, default)


DATABASE_URL = (
    f"postgresql://{_env('POSTGRES_FINANCE_USER', 'finance_user')}"
    f":{_env('POSTGRES_FINANCE_PASSWORD', 'finance_pass')}"
    f"@{_env('POSTGRES_FINANCE_HOST', 'finance-db')}"
    f":{_env('POSTGRES_FINANCE_PORT', '5432')}"
    f"/{_env('POSTGRES_FINANCE_DB', 'finance_db')}"
)

RABBITMQ_URL = (
    f"amqp://{_env('RABBITMQ_DEFAULT_USER', 'tuition_app')}"
    f":{_env('RABBITMQ_DEFAULT_PASS', 'topic06-demo-only-2026-change-me')}"
    f"@{_env('RABBITMQ_HOST', 'rabbitmq')}"
    f":{_env('RABBITMQ_PORT', '5672')}/"
)
