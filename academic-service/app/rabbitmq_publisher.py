"""Asynchronous RabbitMQ publisher using aio_pika.connect_robust & Publisher Confirms (G3-04/G3-05)."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from datetime import datetime

import aio_pika
from aio_pika import DeliveryMode, ExchangeType
from aio_pika.abc import AbstractRobustChannel, AbstractRobustConnection, AbstractRobustExchange
from aio_pika.exceptions import AMQPException, ChannelClosed, ChannelPreconditionFailed, DeliveryError

from shared.logger import calc_duration_ms, get_logger, utc_now
from shared.schemas import AcademicRequestStatus, TuitionMessagePayload

from .config import load_settings
from .error_catalog import format_broker_error

logger = get_logger("academic-service")


@dataclass(frozen=True)
class PublishOutcome:
    status: AcademicRequestStatus
    http_response_code: int
    broker_confirmed_at: datetime | None
    api_response_time_ms: float
    error_code: str | None = None
    error_message: str | None = None


class RabbitMQPublisher:
    """Resilient AMQP publisher with lazy connect_robust, Publisher Confirms, and mandatory routing."""

    def __init__(
        self,
        *,
        amqp_url: str | None = None,
        exchange_name: str | None = None,
        routing_key: str | None = None,
        queue_name: str | None = None,
        dlx_name: str | None = None,
        dlq_name: str | None = None,
        dlq_routing_key: str | None = None,
        publish_timeout_sec: float = 3.0,
    ) -> None:
        cfg = load_settings()
        self.amqp_url = amqp_url or cfg.rabbitmq_url
        self.exchange_name = exchange_name or cfg.rabbitmq_exchange
        self.routing_key = routing_key or cfg.rabbitmq_routing_key
        self.queue_name = queue_name or cfg.rabbitmq_queue
        self.dlx_name = dlx_name or cfg.rabbitmq_dlx
        self.dlq_name = dlq_name or cfg.rabbitmq_dlq
        self.dlq_routing_key = dlq_routing_key or cfg.rabbitmq_dlq_routing_key
        self.publish_timeout_sec = publish_timeout_sec

        self._lock = asyncio.Lock()
        self._connection: AbstractRobustConnection | None = None
        self._channel: AbstractRobustChannel | None = None
        self._exchange: AbstractRobustExchange | None = None
        self._generation: int = 0

    @property
    def is_connected(self) -> bool:
        return (
            self._connection is not None
            and not self._connection.is_closed
            and self._channel is not None
            and self._exchange is not None
        )

    async def ensure_ready(self) -> AbstractRobustExchange:
        exchange, _ = await self._ensure_ready_with_gen()
        return exchange

    async def _ensure_ready_with_gen(self) -> tuple[AbstractRobustExchange, int]:
        if self.is_connected and self._exchange is not None:
            return self._exchange, self._generation

        async with self._lock:
            if self.is_connected and self._exchange is not None:
                return self._exchange, self._generation

            await self._reset_handles()

            try:
                def _track_conn(*args, **kwargs):
                    conn = aio_pika.RobustConnection(*args, **kwargs)
                    self._connection = conn
                    return conn

                async with asyncio.timeout(self.publish_timeout_sec):
                    self._connection = await aio_pika.connect_robust(
                        self.amqp_url,
                        timeout=self.publish_timeout_sec,
                        reconnect_interval=2.0,
                        connection_class=_track_conn,
                    )
                    self._channel = await self._connection.channel(
                        publisher_confirms=True,
                        on_return_raises=True,
                    )

                    try:
                        dlx = await self._channel.declare_exchange(
                            self.dlx_name, ExchangeType.DIRECT, durable=True
                        )
                        dlq = await self._channel.declare_queue(self.dlq_name, durable=True)
                        await dlq.bind(dlx, routing_key=self.dlq_routing_key)

                        self._exchange = await self._channel.declare_exchange(
                            self.exchange_name, ExchangeType.DIRECT, durable=True
                        )
                        main_queue = await self._channel.declare_queue(
                            self.queue_name,
                            durable=True,
                            arguments={
                                "x-dead-letter-exchange": self.dlx_name,
                                "x-dead-letter-routing-key": self.dlq_routing_key,
                            },
                        )
                        await main_queue.bind(self._exchange, routing_key=self.routing_key)

                        retry_queue = await self._channel.declare_queue(
                            "tuition.retry",
                            durable=True,
                            arguments={
                                "x-message-ttl": 3000,
                                "x-dead-letter-exchange": self.exchange_name,
                                "x-dead-letter-routing-key": self.routing_key,
                            },
                        )
                        await retry_queue.bind(self._exchange, routing_key="tuition.retry")
                    except (ChannelPreconditionFailed, ChannelClosed):
                        # Topology already provisioned via definitions.json (or locked by queue args / least-privilege user); mandatory=True enforces routing.
                        if self._channel is not None and not self._channel.is_closed:
                            try:
                                await self._channel.close()
                            except Exception:
                                pass
                        self._channel = await self._connection.channel(
                            publisher_confirms=True,
                            on_return_raises=True,
                        )
                        self._exchange = await self._channel.declare_exchange(
                            self.exchange_name, ExchangeType.DIRECT, durable=True
                        )
            except Exception:
                await self._reset_handles()
                raise

            self._generation += 1
            logger.info(
                "RabbitMQ publisher connected with confirms enabled",
                extra={
                    "event": "RABBITMQ_PUBLISHER_READY",
                    "generation": self._generation,
                },
            )
            return self._exchange, self._generation

    async def publish_tuition(
        self,
        payload: TuitionMessagePayload,
        *,
        routing_key_override: str | None = None,
    ) -> PublishOutcome:
        target_key = routing_key_override if routing_key_override is not None else self.routing_key
        msg = aio_pika.Message(
            body=payload.model_dump_json().encode("utf-8"),
            delivery_mode=DeliveryMode.PERSISTENT,
            content_type="application/json",
            message_id=str(payload.request_id),
            correlation_id=str(payload.request_id),
            timestamp=payload.sent_at,
        )

        used_gen: int | None = None
        try:
            exchange, used_gen = await self._ensure_ready_with_gen()
            conn_event = getattr(self._connection, "connected", None)
            if isinstance(conn_event, asyncio.Event) and not conn_event.is_set():
                await asyncio.wait_for(conn_event.wait(), timeout=min(self.publish_timeout_sec, 1.0))
            confirmation = await exchange.publish(
                msg,
                routing_key=target_key,
                mandatory=True,
                timeout=self.publish_timeout_sec,
            )

            cls_name = type(confirmation).__name__ if confirmation is not None else ""
            if "Nack" in cls_name or "Return" in cls_name:
                now = utc_now()
                err_code, err_msg = format_broker_error(
                    f"Broker returned {cls_name}",
                    unroutable=("Return" in cls_name),
                )
                return PublishOutcome(
                    status=AcademicRequestStatus.PUBLISH_FAILED,
                    http_response_code=503,
                    broker_confirmed_at=None,
                    api_response_time_ms=calc_duration_ms(payload.sent_at, now),
                    error_code=err_code,
                    error_message=err_msg,
                )

            confirmed_at = utc_now()
            return PublishOutcome(
                status=AcademicRequestStatus.QUEUED,
                http_response_code=202,
                broker_confirmed_at=confirmed_at,
                api_response_time_ms=calc_duration_ms(payload.sent_at, confirmed_at),
            )

        except DeliveryError as exc:
            now = utc_now()
            text = str(exc) or type(exc).__name__
            is_unroutable = (
                "NO_ROUTE" in text.upper()
                or "RETURN" in text.upper()
                or "312" in text
            )
            err_code, err_msg = format_broker_error(text, unroutable=is_unroutable)
            return PublishOutcome(
                status=AcademicRequestStatus.PUBLISH_FAILED,
                http_response_code=503,
                broker_confirmed_at=None,
                api_response_time_ms=calc_duration_ms(payload.sent_at, now),
                error_code=err_code,
                error_message=err_msg,
            )
        except asyncio.TimeoutError as exc:
            now = utc_now()
            if used_gen is not None and not self.is_connected:
                await self._reset_handles_if_generation(used_gen)
            err_code, err_msg = format_broker_error(
                str(exc) or "Publish/confirm timeout", unroutable=False
            )
            return PublishOutcome(
                status=AcademicRequestStatus.PUBLISH_FAILED,
                http_response_code=503,
                broker_confirmed_at=None,
                api_response_time_ms=calc_duration_ms(payload.sent_at, now),
                error_code=err_code,
                error_message=err_msg,
            )
        except (AMQPException, ConnectionError, OSError, RuntimeError) as exc:
            now = utc_now()
            if used_gen is not None:
                await self._reset_handles_if_generation(used_gen)
            err_code, err_msg = format_broker_error(
                str(exc) or type(exc).__name__, unroutable=False
            )
            return PublishOutcome(
                status=AcademicRequestStatus.PUBLISH_FAILED,
                http_response_code=503,
                broker_confirmed_at=None,
                api_response_time_ms=calc_duration_ms(payload.sent_at, now),
                error_code=err_code,
                error_message=err_msg,
            )

    async def close(self) -> None:
        async with self._lock:
            self._generation += 1
            await self._reset_handles()

    async def _reset_handles_if_generation(self, stale_gen: int) -> None:
        async with self._lock:
            if self._generation == stale_gen:
                self._generation += 1
                await self._reset_handles()

    async def _reset_handles(self) -> None:
        self._exchange = None
        if self._channel is not None:
            try:
                if not self._channel.is_closed:
                    await self._channel.close()
            except Exception:
                pass
            self._channel = None
        if self._connection is not None:
            try:
                if not self._connection.is_closed:
                    await self._connection.close()
            except Exception:
                pass
            self._connection = None


_publisher: RabbitMQPublisher | None = None


def get_rabbitmq_publisher() -> RabbitMQPublisher:
    global _publisher
    if _publisher is None:
        _publisher = RabbitMQPublisher()
    return _publisher


async def close_rabbitmq_publisher() -> None:
    global _publisher
    if _publisher is not None:
        await _publisher.close()
        _publisher = None
