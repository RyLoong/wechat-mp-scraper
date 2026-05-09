import pytest

from wechat_mp_scraper.notifier.models import NotificationMessage
from wechat_mp_scraper.services.notification_providers import (
    BarkNotificationProvider,
    PushPlusNotificationProvider,
    ServerChanNotificationProvider,
    create_default_provider_registry,
)


class FakeBarkNotifier:
    def __init__(self, **kwargs) -> None:
        self.kwargs = kwargs
        self.messages: list[NotificationMessage] = []
        self.closed = False

    async def send(self, message: NotificationMessage) -> None:
        self.messages.append(message)

    async def close(self) -> None:
        self.closed = True


class FakeServerChanNotifier(FakeBarkNotifier):
    pass


class FakePushPlusNotifier(FakeBarkNotifier):
    pass


@pytest.mark.asyncio
async def test_bark_provider_builds_notifier_from_channel_config() -> None:
    created: list[FakeBarkNotifier] = []

    def factory(**kwargs) -> FakeBarkNotifier:
        notifier = FakeBarkNotifier(**kwargs)
        created.append(notifier)
        return notifier

    provider = BarkNotificationProvider(notifier_factory=factory)
    message = NotificationMessage(title="Hello", body="World")

    await provider.send(
        message=message,
        channel_config={
            "device_key": "demo-key",
            "base_url": "https://bark.example.com",
            "group": "wechat",
            "sound": "alarm",
            "level": "timeSensitive",
        },
    )

    assert len(created) == 1
    assert created[0].kwargs == {
        "device_key": "demo-key",
        "base_url": "https://bark.example.com",
        "default_group": "wechat",
        "default_sound": "alarm",
        "default_level": "timeSensitive",
    }
    assert created[0].messages == [message]
    assert created[0].closed is True


@pytest.mark.asyncio
async def test_serverchan_provider_builds_notifier_from_channel_config() -> None:
    created: list[FakeServerChanNotifier] = []

    def factory(**kwargs) -> FakeServerChanNotifier:
        notifier = FakeServerChanNotifier(**kwargs)
        created.append(notifier)
        return notifier

    provider = ServerChanNotificationProvider(notifier_factory=factory)

    await provider.send(
        message=NotificationMessage(body="World"),
        channel_config={
            "send_key": "send-key",
            "base_url": "https://sct.example.com",
        },
    )

    assert created[0].kwargs == {
        "send_key": "send-key",
        "base_url": "https://sct.example.com",
    }
    assert created[0].closed is True


@pytest.mark.asyncio
async def test_pushplus_provider_builds_notifier_from_channel_config() -> None:
    created: list[FakePushPlusNotifier] = []

    def factory(**kwargs) -> FakePushPlusNotifier:
        notifier = FakePushPlusNotifier(**kwargs)
        created.append(notifier)
        return notifier

    provider = PushPlusNotificationProvider(notifier_factory=factory)
    message = NotificationMessage(title="Hello", body="World", markdown=True)

    await provider.send(
        message=message,
        channel_config={
            "token": "push-token",
            "topic": "ops",
            "template": "markdown",
            "channel": "wechat",
            "webhook": "https://www.pushplus.plus/send",
        },
    )

    assert created[0].kwargs == {
        "token": "push-token",
        "topic": "ops",
        "template": "markdown",
        "channel": "wechat",
        "webhook": "https://www.pushplus.plus/send",
    }
    assert created[0].messages == [message]
    assert created[0].closed is True


def test_default_registry_contains_existing_backends() -> None:
    registry = create_default_provider_registry()

    assert isinstance(registry.get("bark"), BarkNotificationProvider)
    assert isinstance(registry.get("serverchan"), ServerChanNotificationProvider)
    assert isinstance(registry.get("pushplus"), PushPlusNotificationProvider)
