import pytest

from wechat_mp_scraper.config import NotificationBackend, Settings
from wechat_mp_scraper.db.database import Database
from wechat_mp_scraper.db.repositories.notification_repo import NotificationRepository
from wechat_mp_scraper.services.notification_bootstrap import bootstrap_default_notification_rules


@pytest.mark.asyncio
async def test_bootstrap_does_not_create_default_channel_or_subscriptions(
    tmp_path,
) -> None:
    settings = Settings(
        data_dir=tmp_path,
        notifications={
            "backend": NotificationBackend.BARK,
            "auto_push_latest": True,
            "bark": {
                "device_key": "demo-key",
                "base_url": "https://api.day.app",
                "group": "wechat",
                "sound": "alarm",
                "level": "timeSensitive",
                "format": "markdown",
            },
        },
    )
    db = Database(tmp_path / "wechat.db")
    await db.initialize()

    async with db.connect() as conn:
        repo = NotificationRepository(conn)
        await bootstrap_default_notification_rules(repo=repo, settings=settings)
        await bootstrap_default_notification_rules(repo=repo, settings=settings)

        channels = await repo.list_channels()
        subscriptions = await repo.list_subscriptions()

    assert channels == []
    assert subscriptions == []


@pytest.mark.asyncio
async def test_bootstrap_does_nothing_when_notifications_disabled(tmp_path) -> None:
    settings = Settings(data_dir=tmp_path, notifications={"backend": None})
    db = Database(tmp_path / "wechat.db")
    await db.initialize()

    async with db.connect() as conn:
        repo = NotificationRepository(conn)
        await bootstrap_default_notification_rules(repo=repo, settings=settings)
        channels = await repo.list_channels()

    assert channels == []
