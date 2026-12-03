"""Synchronous REST HTTP client for calling Finance API (G3-02/G3-03)."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from datetime import datetime

import httpx
from pydantic import ValidationError

from shared.logger import calc_duration_ms, get_logger, utc_now
from shared.schemas import (
    AcademicRequestStatus,
    FinanceSyncResponse,
    TuitionMessagePayload,
)

from .config import load_settings
from .error_catalog import format_sync_error

logger = get_logger("academic-service")

_http_client: httpx.AsyncClient | None = None
_RETRY_BACKOFF_SEC = 0.15


@dataclass(frozen=True)
class SyncCallOutcome:
    status: AcademicRequestStatus
    http_response_code: int
    upstream_status_code: int | None
    response_received_at: datetime
    api_response_time_ms: float
    retry_count: int
    finance_result: FinanceSyncResponse | None = None
    error_code: str | None = None
    error_message: str | None = None


async def init_http_client() -> httpx.AsyncClient:
    global _http_client
    if _http_client is None:
        _http_client = httpx.AsyncClient(
            limits=httpx.Limits(max_connections=200, max_keepalive_connections=50)
        )
    return _http_client


async def close_http_client() -> None:
    global _http_client
    if _http_client is not None:
        await _http_client.aclose()
        _http_client = None


async def get_http_client() -> httpx.AsyncClient:
    return await init_http_client()


async def send_tuition_sync(
    http_client: httpx.AsyncClient,
    message: TuitionMessagePayload,
    *,
    finance_api_url: str | None = None,
    timeout_sec: float = 3.0,
    retry_enabled: bool = False,
    max_retries: int = 2,
) -> SyncCallOutcome:
    base_url = (finance_api_url or load_settings().finance_api_url).rstrip("/")
    target_url = f"{base_url}/api/tuition"
    total_attempts = 1 + (max(0, max_retries) if retry_enabled else 0)
    payload_bytes = message.model_dump_json().encode("utf-8")
    headers = {
        "Content-Type": "application/json",
        "X-Request-ID": str(message.request_id),
    }

    last_status = AcademicRequestStatus.CONNECTION_REFUSED
    last_http_out = 503
    last_upstream_code: int | None = None
    last_error_code = "FINANCE_CONNECTION_REFUSED"
    last_error_msg = "Không thể kết nối tới Finance API"
    retries_used = 0

    for attempt in range(total_attempts):
        retries_used = attempt
        if attempt > 0:
            logger.warning(
                "retrying synchronous tuition call",
                extra={
                    "event": "TUITION_SYNC_RETRYING",
                    "request_id": str(message.request_id),
                    "mode": "SYNC",
                    "retry_count": attempt,
                },
            )
            await asyncio.sleep(_RETRY_BACKOFF_SEC)

        try:
            resp = await http_client.post(
                target_url,
                content=payload_bytes,
                headers=headers,
                timeout=timeout_sec,
            )
            last_upstream_code = resp.status_code

            if resp.status_code in (200, 201):
                try:
                    fin_result = FinanceSyncResponse.model_validate(resp.json())
                except (ValueError, ValidationError) as decode_exc:
                    received_at = utc_now()
                    api_ms = calc_duration_ms(message.sent_at, received_at)
                    err_code, err_msg = format_sync_error(
                        status=AcademicRequestStatus.HTTP_5XX,
                        upstream_code=resp.status_code,
                        detail=f"Phản hồi JSON không hợp lệ từ Finance: {decode_exc}",
                        timeout_sec=timeout_sec,
                        retry_count=retries_used,
                    )
                    return SyncCallOutcome(
                        status=AcademicRequestStatus.HTTP_5XX,
                        http_response_code=502,
                        upstream_status_code=resp.status_code,
                        response_received_at=received_at,
                        api_response_time_ms=api_ms,
                        retry_count=retries_used,
                        error_code=err_code,
                        error_message=err_msg,
                    )

                received_at = utc_now()
                api_ms = calc_duration_ms(message.sent_at, received_at)
                return SyncCallOutcome(
                    status=AcademicRequestStatus.COMPLETED,
                    http_response_code=200,
                    upstream_status_code=resp.status_code,
                    response_received_at=received_at,
                    api_response_time_ms=api_ms,
                    retry_count=retries_used,
                    finance_result=fin_result,
                )

            if 400 <= resp.status_code < 500:
                received_at = utc_now()
                api_ms = calc_duration_ms(message.sent_at, received_at)
                detail = _extract_error_detail(resp)
                err_code, err_msg = format_sync_error(
                    status=AcademicRequestStatus.HTTP_4XX,
                    upstream_code=resp.status_code,
                    detail=detail,
                    timeout_sec=timeout_sec,
                    retry_count=retries_used,
                )
                return SyncCallOutcome(
                    status=AcademicRequestStatus.HTTP_4XX,
                    http_response_code=400,
                    upstream_status_code=resp.status_code,
                    response_received_at=received_at,
                    api_response_time_ms=api_ms,
                    retry_count=retries_used,
                    error_code=err_code,
                    error_message=err_msg,
                )

            if resp.status_code >= 500:
                last_status = AcademicRequestStatus.HTTP_5XX
                last_http_out = 502
                last_error_code, last_error_msg = format_sync_error(
                    status=AcademicRequestStatus.HTTP_5XX,
                    upstream_code=resp.status_code,
                    detail=_extract_error_detail(resp),
                    timeout_sec=timeout_sec,
                    retry_count=retries_used,
                )
                continue

            # Unexpected 2xx/3xx status -> return immediately without retry
            received_at = utc_now()
            api_ms = calc_duration_ms(message.sent_at, received_at)
            err_code, err_msg = format_sync_error(
                status=AcademicRequestStatus.HTTP_5XX,
                upstream_code=resp.status_code,
                detail=f"Unexpected HTTP status {resp.status_code}",
                timeout_sec=timeout_sec,
                retry_count=retries_used,
            )
            return SyncCallOutcome(
                status=AcademicRequestStatus.HTTP_5XX,
                http_response_code=502,
                upstream_status_code=resp.status_code,
                response_received_at=received_at,
                api_response_time_ms=api_ms,
                retry_count=retries_used,
                error_code=err_code,
                error_message=err_msg,
            )

        except httpx.TimeoutException as exc:
            last_status = AcademicRequestStatus.TIMEOUT
            last_http_out = 504
            last_upstream_code = None
            last_error_code, last_error_msg = format_sync_error(
                status=AcademicRequestStatus.TIMEOUT,
                upstream_code=None,
                detail=str(exc) or type(exc).__name__,
                timeout_sec=timeout_sec,
                retry_count=retries_used,
            )
        except httpx.RequestError as exc:
            last_status = AcademicRequestStatus.CONNECTION_REFUSED
            last_http_out = 503
            last_upstream_code = None
            last_error_code, last_error_msg = format_sync_error(
                status=AcademicRequestStatus.CONNECTION_REFUSED,
                upstream_code=None,
                detail=str(exc) or type(exc).__name__,
                timeout_sec=timeout_sec,
                retry_count=retries_used,
            )

    received_at = utc_now()
    api_ms = calc_duration_ms(message.sent_at, received_at)
    return SyncCallOutcome(
        status=last_status,
        http_response_code=last_http_out,
        upstream_status_code=last_upstream_code,
        response_received_at=received_at,
        api_response_time_ms=api_ms,
        retry_count=retries_used,
        error_code=last_error_code,
        error_message=last_error_msg,
    )


def _extract_error_detail(resp: httpx.Response) -> str:
    try:
        data = resp.json()
        if isinstance(data, dict) and "detail" in data:
            return str(data["detail"])
    except ValueError:
        pass
    return resp.text[:300] or f"HTTP {resp.status_code}"
