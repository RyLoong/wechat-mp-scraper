from __future__ import annotations

import httpx

from wechat_mp_scraper.notifier.base import Notifier
from wechat_mp_scraper.notifier.models import NotificationMessage


class ServerChanNotificationError(RuntimeError):
    """Raised when ServerChan notification delivery fails."""


class ServerChanNotifier(Notifier):
    def __init__(
        self,
        *,
        send_key: str,
        base_url: str = "https://sctapi.ftqq.com",
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self._send_key = send_key.strip()
        self._base_url = base_url.rstrip("/")
        self._client = client or httpx.AsyncClient(timeout=httpx.Timeout(10.0, connect=3.0))

    async def close(self) -> None:
        await self._client.aclose()

    async def send(self, message: NotificationMessage) -> None:
        if not self._send_key:
            raise ServerChanNotificationError("serverchan send_key is required")

        payload = {
            "title": message.title or (message.body[:32] if message.body else ""),
            "desp": message.body,
        }

        response = await self._client.post(
            f"{self._base_url}/{self._send_key}.send",
            data=payload,
        )
        if response.status_code >= 400:
            raise ServerChanNotificationError(
                f"serverchan request failed with status {response.status_code}"
            )
