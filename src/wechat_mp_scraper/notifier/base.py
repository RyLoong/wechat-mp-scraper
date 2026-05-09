from __future__ import annotations

from typing import Protocol

from wechat_mp_scraper.notifier.models import NotificationMessage


class Notifier(Protocol):
    async def send(self, message: NotificationMessage) -> None: ...
