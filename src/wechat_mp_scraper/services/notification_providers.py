from __future__ import annotations

from collections.abc import Callable
from typing import Any

from wechat_mp_scraper.notifier.bark import BarkNotifier
from wechat_mp_scraper.notifier.models import NotificationMessage
from wechat_mp_scraper.notifier.pushplus import PushPlusNotifier
from wechat_mp_scraper.notifier.serverchan import ServerChanNotifier
from wechat_mp_scraper.services.notification_dispatcher import NotificationProviderRegistry


class BarkNotificationProvider:
    def __init__(
        self,
        *,
        notifier_factory: Callable[..., Any] = BarkNotifier,
    ) -> None:
        self._notifier_factory = notifier_factory

    async def send(
        self,
        *,
        message: NotificationMessage,
        channel_config: dict[str, object],
    ) -> None:
        notifier = self._notifier_factory(
            device_key=str(channel_config.get("device_key") or ""),
            base_url=str(channel_config.get("base_url") or "https://api.day.app"),
            default_group=_optional_str(channel_config.get("group")),
            default_sound=_optional_str(channel_config.get("sound")),
            default_level=_optional_str(channel_config.get("level")),
        )
        try:
            await notifier.send(message)
        finally:
            await notifier.close()


class ServerChanNotificationProvider:
    def __init__(
        self,
        *,
        notifier_factory: Callable[..., Any] = ServerChanNotifier,
    ) -> None:
        self._notifier_factory = notifier_factory

    async def send(
        self,
        *,
        message: NotificationMessage,
        channel_config: dict[str, object],
    ) -> None:
        notifier = self._notifier_factory(
            send_key=str(channel_config.get("send_key") or ""),
            base_url=str(channel_config.get("base_url") or "https://sctapi.ftqq.com"),
        )
        try:
            await notifier.send(message)
        finally:
            await notifier.close()


class PushPlusNotificationProvider:
    def __init__(
        self,
        *,
        notifier_factory: Callable[..., Any] = PushPlusNotifier,
    ) -> None:
        self._notifier_factory = notifier_factory

    async def send(
        self,
        *,
        message: NotificationMessage,
        channel_config: dict[str, object],
    ) -> None:
        notifier = self._notifier_factory(
            token=str(channel_config.get("token") or ""),
            topic=_optional_str(channel_config.get("topic")),
            template=str(channel_config.get("template") or "markdown"),
            channel=_optional_str(channel_config.get("channel")),
            webhook=str(channel_config.get("webhook") or "https://www.pushplus.plus/send"),
        )
        try:
            await notifier.send(message)
        finally:
            await notifier.close()


def create_default_provider_registry() -> NotificationProviderRegistry:
    return NotificationProviderRegistry(
        {
            "bark": BarkNotificationProvider(),
            "serverchan": ServerChanNotificationProvider(),
            "pushplus": PushPlusNotificationProvider(),
        }
    )


def _optional_str(value: object) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None
