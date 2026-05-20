from __future__ import annotations

from datetime import UTC, datetime
from zoneinfo import ZoneInfo

from pydantic import BaseModel

SHANGHAI_TZ = ZoneInfo("Asia/Shanghai")
DISPLAY_TIME_FORMAT = "%Y-%m-%d %H:%M:%S"


class ErrorResponse(BaseModel):
    code: str
    message: str
    traceId: str


def format_shanghai_time(value: object | None) -> str | None:
    """Format a timestamp as Shanghai local time for API display."""
    if value is None:
        return None

    timestamp = value if isinstance(value, datetime) else datetime.fromisoformat(str(value))
    if timestamp.tzinfo is None:
        timestamp = timestamp.replace(tzinfo=UTC)
    return timestamp.astimezone(SHANGHAI_TZ).strftime(DISPLAY_TIME_FORMAT)
