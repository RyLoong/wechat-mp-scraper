from __future__ import annotations

from wechat_mp_scraper.config import NotificationBackend, Settings
from wechat_mp_scraper.notifier.base import Notifier
from wechat_mp_scraper.notifier.bark import BarkNotifier
from wechat_mp_scraper.notifier.serverchan import ServerChanNotifier


def create_notifier(settings: Settings) -> Notifier | None:
    backend = settings.notifications.backend
    if backend is None:
        return None
    if backend == NotificationBackend.BARK:
        bark_settings = settings.notifications.bark
        return BarkNotifier(
            device_key=bark_settings.device_key,
            base_url=bark_settings.base_url,
            default_group=bark_settings.group,
            default_sound=bark_settings.sound,
            default_level=bark_settings.level.value,
        )
    if backend == NotificationBackend.SERVERCHAN:
        serverchan_settings = settings.notifications.serverchan
        return ServerChanNotifier(
            send_key=serverchan_settings.send_key,
            base_url=serverchan_settings.base_url,
        )
    raise RuntimeError(f"unsupported notifier backend: {backend}")
