from __future__ import annotations

from enum import StrEnum

from pydantic import BaseModel, HttpUrl


class NotificationLevel(StrEnum):
    ACTIVE = "active"
    TIME_SENSITIVE = "timeSensitive"
    PASSIVE = "passive"
    CRITICAL = "critical"


class NotificationMessage(BaseModel):
    body: str
    title: str | None = None
    subtitle: str | None = None
    url: HttpUrl | None = None
    group: str | None = None
    icon: HttpUrl | None = None
    sound: str | None = None
    call: bool = False
    markdown: bool = False
    level: NotificationLevel = NotificationLevel.ACTIVE
