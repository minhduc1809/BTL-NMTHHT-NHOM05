"""Runtime settings for Academic Service loaded from environment (.env.example)."""

from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    database_url: str
    finance_api_url: str
    rabbitmq_url: str
    rabbitmq_management_url: str
    rabbitmq_exchange: str
    rabbitmq_routing_key: str
    rabbitmq_queue: str
    rabbitmq_dlx: str
    rabbitmq_dlq: str
    rabbitmq_dlq_routing_key: str


def load_settings() -> Settings:
    db_url = os.getenv("ACADEMIC_DATABASE_URL") or (
        f"postgresql://{os.getenv('POSTGRES_ACADEMIC_USER', 'academic_user')}"
        f":{os.getenv('POSTGRES_ACADEMIC_PASSWORD', 'academic_pass')}"
        f"@{os.getenv('POSTGRES_ACADEMIC_HOST', 'academic-db')}"
        f":{os.getenv('POSTGRES_ACADEMIC_PORT', '5432')}"
        f"/{os.getenv('POSTGRES_ACADEMIC_DB', 'academic_db')}"
    )
    amqp_url = os.getenv("RABBITMQ_URL") or (
        f"amqp://{os.getenv('RABBITMQ_DEFAULT_USER', 'tuition_app')}"
        f":{os.getenv('RABBITMQ_DEFAULT_PASS', 'topic06-demo-only-2026-change-me')}"
        f"@{os.getenv('RABBITMQ_HOST', 'rabbitmq')}"
        f":{os.getenv('RABBITMQ_PORT', '5672')}/"
    )
    mgmt_url = os.getenv("RABBITMQ_MANAGEMENT_URL") or (
        f"http://{os.getenv('RABBITMQ_HOST', 'rabbitmq')}:{os.getenv('RABBITMQ_MANAGEMENT_PORT', '15672')}"
    )
    return Settings(
        database_url=db_url,
        finance_api_url=os.getenv("FINANCE_API_URL", "http://finance-api:8002").rstrip("/"),
        rabbitmq_url=amqp_url,
        rabbitmq_management_url=mgmt_url.rstrip("/"),
        rabbitmq_exchange=os.getenv("RABBITMQ_EXCHANGE", "tuition.exchange"),
        rabbitmq_routing_key=os.getenv("RABBITMQ_ROUTING_KEY", "tuition.created"),
        rabbitmq_queue=os.getenv("RABBITMQ_QUEUE", "tuition.queue"),
        rabbitmq_dlx=os.getenv("RABBITMQ_DLX", "tuition.dlx"),
        rabbitmq_dlq=os.getenv("RABBITMQ_DLQ", "tuition.dlq"),
        rabbitmq_dlq_routing_key=os.getenv("RABBITMQ_DLQ_ROUTING_KEY", "tuition.dead"),
    )
