import json

import pytest

from wechat_mp_scraper.notifier.models import NotificationLevel
from wechat_mp_scraper.services.notification_dispatcher import (
    NotificationDispatchError,
    NotificationDispatcher,
    NotificationProviderRegistry,
)


class FakeProvider:
    def __init__(self, *, raise_on_send: bool = False) -> None:
        self.raise_on_send = raise_on_send
        self.sent: list[tuple[object, dict[str, object]]] = []

    async def send(self, *, message, channel_config: dict[str, object]):
        if self.raise_on_send:
            raise RuntimeError("provider failed")
        self.sent.append((message, channel_config))


class FakeNotificationRepo:
    def __init__(self) -> None:
        self.events = [
            {
                "id": 7,
                "event_type": "new_articles",
                "scope_type": "task",
                "scope_id": 3,
                "attempts": 0,
                "payload_json": json.dumps(
                    {
                        "task_name": "Reqable",
                        "articles": [
                            {
                                "title": "New article",
                                "url": "https://mp.weixin.qq.com/s/new",
                            }
                        ],
                    }
                ),
            }
        ]
        self.subscriptions = [
            {
                "id": 11,
                "name": "文章通知",
                "category": "article",
                "task_id": 3,
                "channel_id": 5,
                "enabled": 1,
                "level": "active",
                "content_format": "summary",
                "options_json": json.dumps({"auto_push_latest": False}),
            }
        ]
        self.channels = {
            5: {
                "id": 5,
                "name": "Bark main",
                "backend": "fake",
                "enabled": 1,
                "config_json": json.dumps({"device_key": "demo-key"}),
            }
        }
        self.processing: list[int] = []
        self.done: list[int] = []
        self.failed_events: list[tuple[int, str]] = []
        self.deliveries: list[dict[str, object]] = []
        self.successful_deliveries: list[int] = []
        self.failed_deliveries: list[tuple[int, str]] = []

    async def list_pending_events(self, *, limit: int) -> list[dict[str, object]]:
        del limit
        return list(self.events)

    async def mark_event_processing(self, event_id: int) -> None:
        self.processing.append(event_id)

    async def list_matching_subscriptions(
        self,
        *,
        event_type: str,
        scope_type: str,
        scope_id: int | None,
    ) -> list[dict[str, object]]:
        del scope_type
        category = "article" if event_type == "new_articles" else "system"
        return [
            subscription
            for subscription in self.subscriptions
            if subscription["category"] == category
            and subscription["enabled"]
            and (subscription["task_id"] is None or subscription["task_id"] == scope_id)
        ]

    async def get_channel(self, channel_id: int) -> dict[str, object] | None:
        return self.channels.get(channel_id)

    async def create_delivery(
        self,
        *,
        event_id: int,
        subscription_id: int,
        channel_id: int,
        title: str | None,
        body_preview: str,
    ) -> int:
        delivery_id = len(self.deliveries) + 1
        self.deliveries.append(
            {
                "id": delivery_id,
                "event_id": event_id,
                "subscription_id": subscription_id,
                "channel_id": channel_id,
                "title": title,
                "body_preview": body_preview,
            }
        )
        return delivery_id

    async def mark_delivery_success(self, delivery_id: int) -> None:
        self.successful_deliveries.append(delivery_id)

    async def mark_delivery_failed(self, delivery_id: int, *, error_msg: str) -> None:
        self.failed_deliveries.append((delivery_id, error_msg))

    async def mark_event_done(self, event_id: int) -> None:
        self.done.append(event_id)

    async def mark_event_failed(
        self,
        event_id: int,
        *,
        error_msg: str,
        retry: bool = False,
    ) -> None:
        self.failed_events.append((event_id, error_msg, retry))


@pytest.mark.asyncio
async def test_dispatcher_sends_pending_event_to_matching_subscription_channel() -> None:
    provider = FakeProvider()
    registry = NotificationProviderRegistry({"fake": provider})
    repo = FakeNotificationRepo()
    dispatcher = NotificationDispatcher(repo=repo, provider_registry=registry)

    result = await dispatcher.dispatch_pending(limit=10)

    assert result == {"processed": 1, "sent": 1, "failed": 0}
    assert repo.processing == [7]
    assert repo.done == [7]
    assert repo.failed_events == []
    assert repo.successful_deliveries == [1]
    assert repo.deliveries[0]["subscription_id"] == 11
    assert provider.sent[0][1] == {"device_key": "demo-key"}
    message = provider.sent[0][0]
    assert message.title == "Reqable 新增 1 篇文章"
    assert "New article https://mp.weixin.qq.com/s/new" in message.body
    assert message.level is NotificationLevel.ACTIVE


@pytest.mark.asyncio
async def test_dispatcher_records_delivery_and_event_failure_when_provider_fails() -> None:
    provider = FakeProvider(raise_on_send=True)
    registry = NotificationProviderRegistry({"fake": provider})
    repo = FakeNotificationRepo()
    dispatcher = NotificationDispatcher(repo=repo, provider_registry=registry)

    result = await dispatcher.dispatch_pending(limit=10)

    assert result == {"processed": 1, "sent": 0, "failed": 1}
    assert repo.done == []
    assert repo.failed_deliveries == [(1, "provider failed")]
    assert repo.failed_events == [(7, "provider failed", True)]


@pytest.mark.asyncio
async def test_dispatcher_marks_event_failed_after_max_attempts() -> None:
    provider = FakeProvider(raise_on_send=True)
    registry = NotificationProviderRegistry({"fake": provider})
    repo = FakeNotificationRepo()
    repo.events[0]["attempts"] = 3
    dispatcher = NotificationDispatcher(repo=repo, provider_registry=registry, max_attempts=3)

    result = await dispatcher.dispatch_pending(limit=10)

    assert result == {"processed": 1, "sent": 0, "failed": 1}
    assert repo.failed_events == [(7, "provider failed", False)]


def test_provider_registry_rejects_unknown_backend() -> None:
    registry = NotificationProviderRegistry({})

    with pytest.raises(NotificationDispatchError, match="unsupported notification backend: missing"):
        registry.get("missing")


@pytest.mark.asyncio
async def test_dispatcher_uses_latest_article_body_when_rule_auto_push_latest() -> None:
    provider = FakeProvider()
    registry = NotificationProviderRegistry({"fake": provider})
    repo = FakeNotificationRepo()
    repo.subscriptions[0]["options_json"] = json.dumps({"auto_push_latest": True})
    repo.subscriptions[0]["content_format"] = "markdown"
    repo.events[0]["payload_json"] = json.dumps(
        {
            "task_name": "Reqable",
            "new_count": 1,
            "articles": [
                {
                    "title": "New article",
                    "url": "https://mp.weixin.qq.com/s/new",
                    "publish_time": 1775641485,
                }
            ],
            "latest_article": {
                "title": "New article",
                "url": "https://mp.weixin.qq.com/s/new",
                "body": "# Markdown body",
                "markdown": True,
            },
        }
    )
    dispatcher = NotificationDispatcher(repo=repo, provider_registry=registry)

    await dispatcher.dispatch_pending(limit=10)

    message = provider.sent[0][0]
    assert message.title == "New article"
    assert message.body == "# Markdown body"
    assert message.markdown is True
    assert str(message.url) == "https://mp.weixin.qq.com/s/new"


@pytest.mark.asyncio
async def test_dispatcher_sends_summary_when_multiple_articles_are_new() -> None:
    provider = FakeProvider()
    registry = NotificationProviderRegistry({"fake": provider})
    repo = FakeNotificationRepo()
    repo.subscriptions[0]["options_json"] = json.dumps({"auto_push_latest": True})
    repo.subscriptions[0]["content_format"] = "markdown"
    repo.events[0]["payload_json"] = json.dumps(
        {
            "task_name": "ZS-Hospital",
            "new_count": 2,
            "articles": [
                {
                    "title": "Article A",
                    "url": "https://mp.weixin.qq.com/s/a",
                    "publish_time": 1775641485,
                },
                {
                    "title": "Article B",
                    "url": "https://mp.weixin.qq.com/s/b",
                    "publish_time": 1775641484,
                },
            ],
            "latest_article": {
                "title": "Article A",
                "url": "https://mp.weixin.qq.com/s/a",
                "body": "# Full body should not be sent",
                "markdown": True,
            },
        }
    )
    dispatcher = NotificationDispatcher(repo=repo, provider_registry=registry)

    await dispatcher.dispatch_pending(limit=10)

    message = provider.sent[0][0]
    assert message.title == "ZS-Hospital 新增 2 篇文章"
    assert "Article A https://mp.weixin.qq.com/s/a" in message.body
    assert "Article B https://mp.weixin.qq.com/s/b" in message.body
    assert "# Full body should not be sent" not in message.body


@pytest.mark.asyncio
async def test_dispatcher_sends_system_event_to_system_subscription() -> None:
    provider = FakeProvider()
    registry = NotificationProviderRegistry({"fake": provider})
    repo = FakeNotificationRepo()
    repo.events[0] = {
        "id": 9,
        "event_type": "task_failed",
        "scope_type": "task",
        "scope_id": 3,
        "attempts": 0,
        "payload_json": json.dumps({"task_name": "pojie_52", "error_msg": "invalid article list payload"}),
    }
    repo.subscriptions[0] = {
        "id": 12,
        "name": "系统通知",
        "category": "system",
        "task_id": None,
        "channel_id": 5,
        "enabled": 1,
        "level": "timeSensitive",
        "content_format": "txt",
        "options_json": json.dumps({"system_events": ["task_failed", "session_expired"]}),
    }
    dispatcher = NotificationDispatcher(repo=repo, provider_registry=registry)

    result = await dispatcher.dispatch_pending(limit=10)

    assert result == {"processed": 1, "sent": 1, "failed": 0}
    assert repo.deliveries[0]["subscription_id"] == 12
    message = provider.sent[0][0]
    assert message.title == "pojie_52 执行失败"
    assert message.body == "invalid article list payload"
    assert message.level is NotificationLevel.TIME_SENSITIVE


@pytest.mark.asyncio
async def test_dispatcher_skips_duplicate_matching_channel_targets() -> None:
    provider = FakeProvider()
    registry = NotificationProviderRegistry({"fake": provider})
    repo = FakeNotificationRepo()
    repo.subscriptions.append(
        {
            "id": 12,
            "name": "文章通知副本",
            "category": "article",
            "task_id": None,
            "channel_id": 6,
            "enabled": 1,
            "level": "active",
            "content_format": "summary",
            "options_json": json.dumps({"auto_push_latest": False}),
        }
    )
    repo.channels[6] = {
        "id": 6,
        "name": "Bark duplicate",
        "backend": "fake",
        "enabled": 1,
        "config_json": json.dumps({"device_key": "demo-key"}),
    }
    dispatcher = NotificationDispatcher(repo=repo, provider_registry=registry)

    result = await dispatcher.dispatch_pending(limit=10)

    assert result == {"processed": 1, "sent": 1, "failed": 0}
    assert len(provider.sent) == 1
    assert repo.successful_deliveries == [1]
    assert len(repo.deliveries) == 1


@pytest.mark.asyncio
async def test_dispatcher_prefers_task_subscription_for_duplicate_channel_target() -> None:
    provider = FakeProvider()
    registry = NotificationProviderRegistry({"fake": provider})
    repo = FakeNotificationRepo()
    repo.subscriptions[0]["task_id"] = None
    repo.subscriptions[0]["options_json"] = json.dumps({"auto_push_latest": False})
    repo.subscriptions.append(
        {
            "id": 12,
            "name": "任务文章通知",
            "category": "article",
            "task_id": 3,
            "channel_id": 5,
            "enabled": 1,
            "level": "active",
            "content_format": "markdown",
            "options_json": json.dumps({"auto_push_latest": True}),
        }
    )
    repo.events[0]["payload_json"] = json.dumps(
        {
            "task_name": "Reqable",
            "new_count": 1,
            "articles": [
                {
                    "title": "New article",
                    "url": "https://mp.weixin.qq.com/s/new",
                }
            ],
            "latest_article": {
                "title": "New article",
                "url": "https://mp.weixin.qq.com/s/new",
                "body": "# Full body",
                "markdown": True,
            },
        }
    )
    dispatcher = NotificationDispatcher(repo=repo, provider_registry=registry)

    result = await dispatcher.dispatch_pending(limit=10)

    assert result == {"processed": 1, "sent": 1, "failed": 0}
    assert repo.deliveries[0]["subscription_id"] == 12
    message = provider.sent[0][0]
    assert message.title == "New article"
    assert message.body == "# Full body"
