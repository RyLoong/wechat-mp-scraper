from __future__ import annotations

import httpx

from wechat_mp_scraper.notifier.base import Notifier
from wechat_mp_scraper.notifier.models import NotificationMessage


class PushPlusNotificationError(RuntimeError):
    """Raised when PushPlus notification delivery fails."""


class PushPlusNotifier(Notifier):
    def __init__(
        self,
        *,
        token: str,
        topic: str | None = None,
        template: str = "markdown",
        channel: str | None = None,
        webhook: str = "https://www.pushplus.plus/send",
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self._token = token.strip()
        self._topic = topic.strip() if topic else None
        self._template = template.strip() or "markdown"
        self._channel = channel.strip() if channel else None
        self._webhook = webhook
        self._client = client or httpx.AsyncClient(timeout=httpx.Timeout(10.0, connect=3.0))

    async def close(self) -> None:
        await self._client.aclose()

    async def send(self, message: NotificationMessage) -> None:
        if not self._token:
            raise PushPlusNotificationError("pushplus token is required")

        payload: dict[str, str] = {
            "token": self._token,
            "title": message.title or (message.body[:32] if message.body else "通知"),
            "content": message.body,
            "template": self._template,
        }
        if self._topic:
            payload["topic"] = self._topic
        if self._channel:
            payload["channel"] = self._channel

        response = await self._client.post(self._webhook, json=payload)
        if response.status_code >= 400:
            raise PushPlusNotificationError(
                f"pushplus request failed with status {response.status_code}"
            )

        response_payload = response.json()
        if int(response_payload.get("code", 200)) != 200:
            raise PushPlusNotificationError(
                str(response_payload.get("msg") or response_payload.get("message") or "pushplus request failed")
            )
