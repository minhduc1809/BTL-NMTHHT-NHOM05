"""Standardized error codes and human-readable Vietnamese UI messages (G3-03/G3-05)."""

from __future__ import annotations

from shared.schemas import AcademicRequestStatus


def format_sync_error(
    *,
    status: AcademicRequestStatus,
    upstream_code: int | None,
    detail: str,
    timeout_sec: float,
    retry_count: int,
) -> tuple[str, str]:
    retry_suffix = f" (đã thử lại {retry_count} lần)" if retry_count > 0 else ""

    if status == AcademicRequestStatus.TIMEOUT:
        return (
            "FINANCE_TIMEOUT",
            f"Finance API phản hồi quá ngưỡng timeout {timeout_sec:.1f}s{retry_suffix}: {detail}",
        )
    if status == AcademicRequestStatus.CONNECTION_REFUSED:
        return (
            "FINANCE_CONNECTION_REFUSED",
            f"Không thể kết nối tới Finance API{retry_suffix}: {detail}",
        )
    if status == AcademicRequestStatus.HTTP_4XX:
        code = upstream_code or 400
        return (
            f"FINANCE_HTTP_{code}",
            f"Dữ liệu học phí bị Finance từ chối (HTTP {code}): {detail}",
        )
    if status == AcademicRequestStatus.HTTP_5XX:
        code = upstream_code or 500
        return (
            f"FINANCE_HTTP_{code}",
            f"Finance API gặp lỗi nội bộ (HTTP {code}){retry_suffix}: {detail}",
        )

    return ("FINANCE_UNKNOWN_ERROR", f"Lỗi tích hợp đồng bộ{retry_suffix}: {detail}")


def format_broker_error(detail: str, *, unroutable: bool = False) -> tuple[str, str]:
    if unroutable:
        return (
            "RABBITMQ_UNROUTABLE",
            f"RabbitMQ từ chối định tuyến thông điệp (mandatory=True, không khớp queue): {detail}",
        )
    return (
        "RABBITMQ_UNAVAILABLE",
        f"RabbitMQ đang gián đoạn hoặc chưa xác nhận Publisher Confirm: {detail}",
    )
