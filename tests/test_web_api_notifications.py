from pathlib import Path
import sys

import anyio

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from web_api_helpers import authenticated_client, create_test_app, make_test_settings
from wechat_mp_scraper.config import Settings
from wechat_mp_scraper.db.database import Database
from wechat_mp_scraper.db.repositories.notification_repo import NotificationRepository


async def _seed_notification_deliveries(settings: Settings) -> None:
    database = Database(settings.database_path)
    await database.initialize()
    async with database.connect() as conn:
        repo = NotificationRepository(conn)
        channel_id = await repo.create_channel(
            name="ops-bark",
            provider="bark",
            config_json='{"device_key":"masked"}',
        )
        rule_id = await repo.create_rule(
            channel_id=channel_id,
            event_type="new_articles",
            filters_json='{"fakeid":"MzA"}',
            level="active",
            content_format="markdown",
            auto_push_latest=True,
        )
        first_event_id = await repo.create_event(
            event_type="new_articles",
            aggregate_type="task",
            aggregate_id="7",
            payload_json='{"task_id":7}',
        )
        second_event_id = await repo.create_event(
            event_type="task_failed",
            aggregate_type="task",
            aggregate_id="8",
            payload_json='{"task_id":8}',
        )
        first_delivery_id = await repo.create_delivery(
            event_id=first_event_id,
            rule_id=rule_id,
            channel_id=channel_id,
            request_json='{"title":"New articles"}',
            title="New articles",
            body_preview="2 new articles",
        )
        await repo.mark_delivery_success(
            first_delivery_id,
            response_json='{"code":0}',
            provider_message_id="msg-1",
        )
        await repo.create_delivery(
            event_id=second_event_id,
            channel_id=channel_id,
            request_json='{"title":"Task failed"}',
            title="Task failed",
            body_preview="session expired",
        )


async def _seed_subscription_delete_target(settings: Settings) -> None:
    database = Database(settings.database_path)
    await database.initialize()
    async with database.connect() as conn:
        repo = NotificationRepository(conn)
        channel_id = await repo.create_channel(
            name="ops-bark",
            provider="bark",
            config_json='{"device_key":"masked"}',
        )
        subscription_id = await repo.create_subscription(
            name="文章通知",
            category="article",
            channel_id=channel_id,
            level="active",
            content_format="markdown",
            options_json='{"auto_push_latest":true}',
        )
        event_id = await repo.create_event(
            event_type="new_articles",
            aggregate_type="task",
            aggregate_id="7",
            payload_json='{"task_id":7}',
        )
        await repo.create_delivery(
            event_id=event_id,
            subscription_id=subscription_id,
            channel_id=channel_id,
            title="New articles",
        )


async def _seed_rule_delete_target(settings: Settings) -> None:
    database = Database(settings.database_path)
    await database.initialize()
    async with database.connect() as conn:
        repo = NotificationRepository(conn)
        channel_id = await repo.create_channel(
            name="ops-bark",
            provider="bark",
            config_json='{"device_key":"masked"}',
        )
        rule_id = await repo.create_rule(
            channel_id=channel_id,
            event_type="new_articles",
            level="active",
        )
        event_id = await repo.create_event(
            event_type="new_articles",
            aggregate_type="task",
            aggregate_id="7",
            payload_json='{"task_id":7}',
        )
        await repo.create_delivery(
            event_id=event_id,
            rule_id=rule_id,
            channel_id=channel_id,
            title="New articles",
        )


async def _seed_channel_delete_target(settings: Settings) -> None:
    database = Database(settings.database_path)
    await database.initialize()
    async with database.connect() as conn:
        repo = NotificationRepository(conn)
        channel_id = await repo.create_channel(
            name="ops-bark",
            provider="bark",
            config_json='{"device_key":"masked"}',
        )
        rule_id = await repo.create_rule(
            channel_id=channel_id,
            event_type="new_articles",
            level="active",
        )
        event_id = await repo.create_event(
            event_type="new_articles",
            aggregate_type="task",
            aggregate_id="7",
            payload_json='{"task_id":7}',
        )
        await repo.create_delivery(
            event_id=event_id,
            rule_id=rule_id,
            channel_id=channel_id,
            title="New articles",
        )


def test_create_patch_and_list_notification_channels(tmp_path, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)
    client = authenticated_client()

    create = client.post(
        "/api/v1/notifications/channels",
        json={
            "name": "ops-bark",
            "provider": "bark",
            "configJson": {"device_key": "masked", "group": "ops"},
            "enabled": True,
        },
    )
    patch = client.patch(
        f"/api/v1/notifications/channels/{create.json()['id']}",
        json={"enabled": False},
    )
    listed = client.get("/api/v1/notifications/channels?page=1&pageSize=1")

    assert create.status_code == 201
    assert create.json()["name"] == "ops-bark"
    assert create.json()["provider"] == "bark"
    assert create.json()["configJson"] == {"device_key": "masked", "group": "ops"}
    assert create.json()["enabled"] is True

    assert patch.status_code == 200
    assert patch.json()["name"] == "ops-bark"
    assert patch.json()["configJson"] == {"device_key": "masked", "group": "ops"}
    assert patch.json()["enabled"] is False

    assert listed.status_code == 200
    assert listed.json()["page"] == 1
    assert listed.json()["pageSize"] == 1
    assert listed.json()["total"] == 1
    assert [item["id"] for item in listed.json()["items"]] == [create.json()["id"]]


def test_list_notification_providers_exposes_dynamic_channel_schema(tmp_path, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)
    client = authenticated_client()

    response = client.get("/api/v1/notifications/providers")

    assert response.status_code == 200
    providers = {item["provider"]: item for item in response.json()["items"]}
    assert set(providers) == {"bark", "serverchan", "pushplus"}

    bark_fields = {field["key"]: field for field in providers["bark"]["fields"]}
    assert bark_fields["base_url"]["default"] == "https://api.day.app"
    assert bark_fields["device_key"]["type"] == "password"
    assert bark_fields["device_key"]["required"] is True
    assert bark_fields["sound"]["required"] is False
    assert bark_fields["group"]["required"] is False
    assert bark_fields["level"]["options"] == ["active", "timeSensitive", "passive", "critical"]

    pushplus_fields = {field["key"]: field for field in providers["pushplus"]["fields"]}
    assert pushplus_fields["webhook"]["default"] == "https://www.pushplus.plus/send"
    assert pushplus_fields["token"]["type"] == "password"
    assert pushplus_fields["token"]["required"] is True
    assert pushplus_fields["template"]["options"] == ["html", "markdown", "txt", "json"]


def test_create_patch_and_list_notification_rules(tmp_path, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)
    client = authenticated_client()

    channel = client.post(
        "/api/v1/notifications/channels",
        json={
            "name": "serverchan",
            "provider": "serverchan",
            "configJson": {"send_key": "masked"},
        },
    )
    create = client.post(
        "/api/v1/notifications/rules",
        json={
            "channelId": channel.json()["id"],
            "eventType": "new_articles",
            "scopeType": "task",
            "scopeId": 7,
            "enabled": True,
            "filtersJson": {"fakeid": "MzA"},
            "level": "timeSensitive",
            "contentFormat": "markdown",
            "autoPushLatest": True,
        },
    )
    patch = client.patch(
        f"/api/v1/notifications/rules/{create.json()['id']}",
        json={"filtersJson": {"fakeid": "MzB"}, "enabled": False},
    )
    listed = client.get("/api/v1/notifications/rules?page=1&pageSize=10")

    assert channel.status_code == 201
    assert create.status_code == 201
    assert create.json()["channelId"] == channel.json()["id"]
    assert create.json()["filtersJson"] == {"fakeid": "MzA"}
    assert create.json()["autoPushLatest"] is True

    assert patch.status_code == 200
    assert patch.json()["eventType"] == "new_articles"
    assert patch.json()["filtersJson"] == {"fakeid": "MzB"}
    assert patch.json()["enabled"] is False

    assert listed.status_code == 200
    assert listed.json()["total"] == 1
    assert [item["id"] for item in listed.json()["items"]] == [create.json()["id"]]


def test_create_patch_and_list_notification_subscriptions(tmp_path, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)
    client = authenticated_client()

    channel = client.post(
        "/api/v1/notifications/channels",
        json={
            "name": "serverchan",
            "provider": "serverchan",
            "configJson": {"send_key": "masked"},
        },
    )
    create = client.post(
        "/api/v1/notifications/subscriptions",
        json={
            "name": "文章通知",
            "category": "article",
            "channelId": channel.json()["id"],
            "taskId": 7,
            "enabled": True,
            "level": "active",
            "contentFormat": "markdown",
            "optionsJson": {"auto_push_latest": True},
        },
    )
    patch = client.patch(
        f"/api/v1/notifications/subscriptions/{create.json()['id']}",
        json={
            "name": "系统通知",
            "category": "system",
            "taskId": None,
            "enabled": False,
            "level": "timeSensitive",
            "contentFormat": "txt",
            "optionsJson": {"system_events": ["task_failed", "session_expired"]},
        },
    )
    listed = client.get("/api/v1/notifications/subscriptions?page=1&pageSize=10")

    assert channel.status_code == 201
    assert create.status_code == 201
    assert create.json()["channelId"] == channel.json()["id"]
    assert create.json()["category"] == "article"
    assert create.json()["taskId"] == 7
    assert create.json()["optionsJson"] == {"auto_push_latest": True}

    assert patch.status_code == 200
    assert patch.json()["name"] == "系统通知"
    assert patch.json()["category"] == "system"
    assert patch.json()["taskId"] is None
    assert patch.json()["enabled"] is False
    assert patch.json()["level"] == "timeSensitive"
    assert patch.json()["optionsJson"] == {"system_events": ["task_failed", "session_expired"]}

    assert listed.status_code == 200
    assert listed.json()["total"] == 1
    assert [item["id"] for item in listed.json()["items"]] == [create.json()["id"]]


def test_create_notification_subscription_rejects_duplicate_scope(tmp_path, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)
    client = authenticated_client()

    channel = client.post(
        "/api/v1/notifications/channels",
        json={
            "name": "serverchan",
            "provider": "serverchan",
            "configJson": {"send_key": "masked"},
        },
    )
    first = client.post(
        "/api/v1/notifications/subscriptions",
        json={
            "name": "系统通知",
            "category": "system",
            "channelId": channel.json()["id"],
            "taskId": None,
        },
    )
    duplicate = client.post(
        "/api/v1/notifications/subscriptions",
        headers={"X-Trace-Id": "trace-duplicate-subscription"},
        json={
            "name": "系统通知",
            "category": "system",
            "channelId": channel.json()["id"],
            "taskId": None,
        },
    )

    assert first.status_code == 201
    assert duplicate.status_code == 409
    assert duplicate.json() == {
        "code": "notification_subscription_conflict",
        "message": "同一类型、通道和任务范围的通知订阅已存在。",
        "traceId": "trace-duplicate-subscription",
    }


def test_delete_notification_subscription_preserves_delivery_history(tmp_path, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)
    settings = make_test_settings(tmp_path)
    anyio.run(_seed_subscription_delete_target, settings)
    client = authenticated_client()

    deleted = client.delete("/api/v1/notifications/subscriptions/1")
    listed_subscriptions = client.get("/api/v1/notifications/subscriptions?page=1&pageSize=10")
    listed_deliveries = client.get("/api/v1/notifications/deliveries?page=1&pageSize=10")
    missing = client.delete(
        "/api/v1/notifications/subscriptions/999",
        headers={"X-Trace-Id": "trace-missing-subscription"},
    )

    assert deleted.status_code == 204
    assert deleted.content == b""

    assert listed_subscriptions.status_code == 200
    assert listed_subscriptions.json()["total"] == 0
    assert listed_subscriptions.json()["items"] == []

    assert listed_deliveries.status_code == 200
    assert listed_deliveries.json()["total"] == 1
    assert listed_deliveries.json()["items"][0]["subscriptionId"] is None
    assert listed_deliveries.json()["items"][0]["channelId"] == 1

    assert missing.status_code == 404
    assert missing.json()["code"] == "notification_subscription_not_found"
    assert missing.json()["traceId"] == "trace-missing-subscription"


def test_delete_notification_rule_preserves_delivery_history(tmp_path, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)
    settings = make_test_settings(tmp_path)
    anyio.run(_seed_rule_delete_target, settings)
    client = authenticated_client()

    deleted = client.delete("/api/v1/notifications/rules/1")
    listed_rules = client.get("/api/v1/notifications/rules?page=1&pageSize=10")
    listed_deliveries = client.get("/api/v1/notifications/deliveries?page=1&pageSize=10")
    missing = client.delete(
        "/api/v1/notifications/rules/999",
        headers={"X-Trace-Id": "trace-missing-rule"},
    )

    assert deleted.status_code == 204
    assert deleted.content == b""

    assert listed_rules.status_code == 200
    assert listed_rules.json()["total"] == 0
    assert listed_rules.json()["items"] == []

    assert listed_deliveries.status_code == 200
    assert listed_deliveries.json()["total"] == 1
    assert listed_deliveries.json()["items"][0]["ruleId"] is None
    assert listed_deliveries.json()["items"][0]["channelId"] == 1

    assert missing.status_code == 404
    assert missing.json()["code"] == "notification_rule_not_found"
    assert missing.json()["traceId"] == "trace-missing-rule"


def test_delete_notification_channel_removes_rules_and_deliveries(tmp_path, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)
    settings = make_test_settings(tmp_path)
    anyio.run(_seed_channel_delete_target, settings)
    client = authenticated_client()

    deleted = client.delete("/api/v1/notifications/channels/1")
    listed_channels = client.get("/api/v1/notifications/channels?page=1&pageSize=10")
    listed_rules = client.get("/api/v1/notifications/rules?page=1&pageSize=10")
    listed_deliveries = client.get("/api/v1/notifications/deliveries?page=1&pageSize=10")
    missing = client.delete(
        "/api/v1/notifications/channels/999",
        headers={"X-Trace-Id": "trace-missing-channel"},
    )

    assert deleted.status_code == 204
    assert deleted.content == b""

    assert listed_channels.status_code == 200
    assert listed_channels.json()["total"] == 0
    assert listed_channels.json()["items"] == []

    assert listed_rules.status_code == 200
    assert listed_rules.json()["total"] == 0
    assert listed_rules.json()["items"] == []

    assert listed_deliveries.status_code == 200
    assert listed_deliveries.json()["total"] == 0
    assert listed_deliveries.json()["items"] == []

    assert missing.status_code == 404
    assert missing.json()["code"] == "notification_channel_not_found"
    assert missing.json()["traceId"] == "trace-missing-channel"


def test_notification_deliveries_are_read_only_and_paginated(tmp_path, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)
    settings = make_test_settings(tmp_path)
    anyio.run(_seed_notification_deliveries, settings)
    client = authenticated_client()

    page = client.get("/api/v1/notifications/deliveries?page=2&pageSize=1")
    post = client.post("/api/v1/notifications/deliveries", json={})
    patch = client.patch("/api/v1/notifications/deliveries/1", json={"status": "success"})

    assert page.status_code == 200
    assert page.json()["page"] == 2
    assert page.json()["pageSize"] == 1
    assert page.json()["total"] == 2
    assert page.json()["items"][0]["title"] == "Task failed"
    assert page.json()["items"][0]["status"] == "pending"
    assert page.json()["items"][0]["requestJson"] == {"title": "Task failed"}

    assert post.status_code == 405
    assert patch.status_code in {404, 405}


def test_notification_list_rejects_page_size_over_max(tmp_path, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)
    client = authenticated_client()

    response = client.get(
        "/api/v1/notifications/channels?page=1&pageSize=101",
        headers={"X-Trace-Id": "trace-page-size"},
    )

    assert response.status_code == 400
    assert response.headers["X-Trace-Id"] == "trace-page-size"
    assert response.json() == {
        "code": "invalid_input",
        "message": "invalid input",
        "traceId": "trace-page-size",
    }
