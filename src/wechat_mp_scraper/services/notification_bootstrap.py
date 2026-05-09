from __future__ import annotations

from wechat_mp_scraper.config import Settings
from wechat_mp_scraper.db.repositories.notification_repo import NotificationRepository


async def bootstrap_default_notification_rules(
    *,
    repo: NotificationRepository,
    settings: Settings,
) -> None:
    del repo, settings
    return None
