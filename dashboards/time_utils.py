"""Utilidades de data/hora padronizadas para o fuso de Recife."""

from __future__ import annotations

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

RECIFE_TZ = ZoneInfo("America/Recife")


def now_recife() -> datetime:
    return datetime.now(RECIFE_TZ)


def format_datetime_recife(value: datetime | None) -> str | None:
    if value is None:
        return None
    return value.astimezone(RECIFE_TZ).strftime("%d/%m/%Y %H:%M")


def is_within_refresh_window(value: datetime | None = None) -> bool:
    current = value or now_recife()
    return 6 <= current.hour <= 19


def next_hourly_refresh_in_window(value: datetime | None = None) -> datetime:
    current = value or now_recife()
    candidate = current.replace(minute=0, second=0, microsecond=0)
    if candidate <= current:
        candidate += timedelta(hours=1)

    while candidate.hour < 6 or candidate.hour > 19:
        if candidate.hour > 19:
            candidate = (candidate + timedelta(days=1)).replace(
                hour=6, minute=0, second=0, microsecond=0
            )
        else:
            candidate = candidate.replace(hour=6, minute=0, second=0, microsecond=0)

    return candidate
