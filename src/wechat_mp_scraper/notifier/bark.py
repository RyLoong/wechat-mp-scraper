from __future__ import annotations

import httpx

from wechat_mp_scraper.notifier.base import Notifier
from wechat_mp_scraper.notifier.models import NotificationMessage


class BarkNotificationError(RuntimeError):
    """Raised when Bark notification delivery fails."""


class BarkNotifier(Notifier):
    def __init__(
        self,
        *,
        device_key: str,
        base_url: str = "https://api.day.app",
        default_group: str | None = None,
        default_sound: str | None = None,
        default_level: str | None = None,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self._device_key = device_key.strip()
        self._base_url = base_url.rstrip("/")
        self._default_group = default_group
        self._default_sound = default_sound
        self._default_level = default_level
        self._client = client or httpx.AsyncClient(timeout=httpx.Timeout(10.0, connect=3.0))

    async def close(self) -> None:
        await self._client.aclose()

    async def send(self, message: NotificationMessage) -> None:
        if not self._device_key:
            raise BarkNotificationError("bark device key is required")

        payload: dict[str, str] = {
            "device_key": self._device_key,
            "level": self._default_level or message.level.value,
        }
        if message.markdown:
            payload["markdown"] = message.body
        else:
            payload["body"] = message.body
        if message.title:
            payload["title"] = message.title
        if message.subtitle:
            payload["subtitle"] = message.subtitle
        if message.url is not None:
            payload["url"] = str(message.url)
        group = message.group or self._default_group
        if group:
            payload["group"] = group
        if message.icon is not None:
            payload["icon"] = str(message.icon)
        sound = message.sound or self._default_sound
        if sound:
            payload["sound"] = sound
        if message.call:
            payload["call"] = "1"

        response = await self._client.post(f"{self._base_url}/push", json=payload)
        if response.status_code >= 400:
            detail = response.text.strip()
            if len(detail) > 200:
                detail = f"{detail[:200]}..."
            suffix = f": {detail}" if detail else ""
            raise BarkNotificationError(
                f"bark request failed with status {response.status_code}{suffix}"
            )

        response_payload = response.json()
        if int(response_payload.get("code", 200)) != 200:
            raise BarkNotificationError(response_payload.get("message", "bark request failed"))
