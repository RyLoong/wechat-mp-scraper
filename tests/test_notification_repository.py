import pytest

from wechat_mp_scraper.db.database import Database
from wechat_mp_scraper.db.repositories.notification_repo import NotificationRepository


@pytest.mark.asyncio
async def test_database_initializes_notification_schema(tmp_path) -> None:
    db = Database(tmp_path / "wechat.db")
    await db.initialize()

    async with db.connect() as conn:
        cursor = await conn.execute(
            """
            SELECT name
            FROM sqlite_master
            WHERE type = 'table'
              AND name IN (?, ?, ?, ?, ?)
            """,
            (
                "notification_channels",
                "notification_rules",
                "notification_subscriptions",
                "notification_events",
                "notification_deliveries",
            ),
        )
        tables = {row["name"] for row in await cursor.fetchall()}

        cursor = await conn.execute(
            """
            SELECT name
            FROM sqlite_master
            WHERE type = 'index'
              AND name IN (?, ?, ?, ?)
            """,
            (
                "idx_notification_channels_enabled",
                "idx_notification_subscriptions_category_enabled",
                "idx_notification_events_status_created_at",
                "idx_notification_deliveries_event_id",
            ),
        )
        indexes = {row["name"] for row in await cursor.fetchall()}

    assert tables == {
        "notification_channels",
        "notification_rules",
        "notification_subscriptions",
        "notification_events",
        "notification_deliveries",
    }
    assert indexes == {
        "idx_notification_channels_enabled",
        "idx_notification_subscriptions_category_enabled",
        "idx_notification_events_status_created_at",
        "idx_notification_deliveries_event_id",
    }

    async with db.connect() as conn:
        cursor = await conn.execute("PRAGMA table_info(notification_deliveries)")
        delivery_columns = {row["name"] for row in await cursor.fetchall()}
    assert "subscription_id" in delivery_columns


@pytest.mark.asyncio
async def test_notification_repository_creates_channels_and_rules(tmp_path) -> None:
    db = Database(tmp_path / "wechat.db")
    await db.initialize()

    async with db.connect() as conn:
        repo = NotificationRepository(conn)
        channel_id = await repo.create_channel(
            name="ops-bark",
            provider="bark",
            config_json='{"device_key":"masked"}',
        )
        rule_id = await repo.create_rule(
            channel_id=channel_id,
            event_type="article_content_fetched",
            enabled=True,
            filters_json='{"fakeid":"MzA"}',
        )

        channel = await repo.get_channel(channel_id)
        rule = await repo.get_rule(rule_id)

    assert channel["name"] == "ops-bark"
    assert channel["provider"] == "bark"
    assert channel["enabled"] == 1
    assert channel["config_json"] == '{"device_key":"masked"}'
    assert rule["channel_id"] == channel_id
    assert rule["event_type"] == "article_content_fetched"
    assert rule["enabled"] == 1
    assert rule["filters_json"] == '{"fakeid":"MzA"}'


@pytest.mark.asyncio
async def test_notification_repository_creates_updates_and_deletes_subscriptions(tmp_path) -> None:
    db = Database(tmp_path / "wechat.db")
    await db.initialize()

    async with db.connect() as conn:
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
            task_id=7,
            enabled=True,
            level="active",
            content_format="markdown",
            options_json='{"auto_push_latest":true}',
        )

        created = await repo.get_subscription(subscription_id)
        await repo.update_subscription(
            subscription_id,
            name="系统通知",
            category="system",
            task_id=None,
            clear_task_id=True,
            enabled=False,
            level="timeSensitive",
            content_format="txt",
            options_json='{"system_events":["task_failed","session_expired"]}',
        )
        updated = await repo.get_subscription(subscription_id)
        listed = await repo.list_subscriptions_page(limit=10, offset=0)
        total = await repo.count_subscriptions()
        await repo.delete_subscription(subscription_id)
        deleted = await repo.get_subscription(subscription_id)

    assert created["name"] == "文章通知"
    assert created["category"] == "article"
    assert created["channel_id"] == channel_id
    assert created["task_id"] == 7
    assert created["enabled"] == 1
    assert created["options_json"] == '{"auto_push_latest":true}'

    assert updated["name"] == "系统通知"
    assert updated["category"] == "system"
    assert updated["task_id"] is None
    assert updated["enabled"] == 0
    assert updated["level"] == "timeSensitive"
    assert updated["content_format"] == "txt"
    assert updated["options_json"] == '{"system_events":["task_failed","session_expired"]}'

    assert total == 1
    assert [row["id"] for row in listed] == [subscription_id]
    assert deleted is None


@pytest.mark.asyncio
async def test_notification_repository_rejects_duplicate_subscription_scope(tmp_path) -> None:
    db = Database(tmp_path / "wechat.db")
    await db.initialize()

    async with db.connect() as conn:
        repo = NotificationRepository(conn)
        channel_id = await repo.create_channel(
            name="ops-bark",
            provider="bark",
            config_json='{"device_key":"masked"}',
        )
        await repo.create_subscription(
            name="系统通知",
            category="system",
            channel_id=channel_id,
            task_id=None,
        )

        with pytest.raises(ValueError, match="notification subscription already exists"):
            await repo.create_subscription(
                name="系统通知",
                category="system",
                channel_id=channel_id,
                task_id=None,
            )


@pytest.mark.asyncio
async def test_notification_repository_matches_article_and_system_subscriptions(tmp_path) -> None:
    db = Database(tmp_path / "wechat.db")
    await db.initialize()

    async with db.connect() as conn:
        repo = NotificationRepository(conn)
        channel_id = await repo.create_channel(
            name="ops-bark",
            provider="bark",
            config_json='{"device_key":"masked"}',
        )
        all_article_id = await repo.create_subscription(
            name="全部文章",
            category="article",
            channel_id=channel_id,
        )
        task_article_id = await repo.create_subscription(
            name="指定任务文章",
            category="article",
            channel_id=channel_id,
            task_id=7,
        )
        await repo.create_subscription(
            name="其他任务文章",
            category="article",
            channel_id=channel_id,
            task_id=8,
        )
        system_id = await repo.create_subscription(
            name="系统通知",
            category="system",
            channel_id=channel_id,
            options_json='{"system_events":["task_failed"]}',
        )
        await repo.create_subscription(
            name="已停用系统通知",
            category="system",
            channel_id=channel_id,
            task_id=9,
            enabled=False,
            options_json='{"system_events":["task_failed","session_expired"]}',
        )

        article_matches = await repo.list_matching_subscriptions(
            event_type="new_articles",
            scope_type="task",
            scope_id=7,
        )
        system_matches = await repo.list_matching_subscriptions(
            event_type="task_failed",
            scope_type="task",
            scope_id=7,
        )
        session_matches = await repo.list_matching_subscriptions(
            event_type="session_expired",
            scope_type="system",
            scope_id=None,
        )

    assert [row["id"] for row in article_matches] == [all_article_id, task_article_id]
    assert [row["id"] for row in system_matches] == [system_id]
    assert session_matches == []


@pytest.mark.asyncio
async def test_notification_rule_migration_is_marked_when_subscription_exists(tmp_path) -> None:
    db = Database(tmp_path / "wechat.db")
    await db.initialize()

    async with db.connect() as conn:
        repo = NotificationRepository(conn)
        channel_id = await repo.create_channel(
            name="ops-bark",
            provider="bark",
            config_json='{"device_key":"masked"}',
        )
        await repo.create_rule(
            channel_id=channel_id,
            event_type="new_articles",
            scope_type="task",
            level="active",
            content_format="markdown",
            auto_push_latest=True,
        )
        await repo.create_subscription(
            name="文章通知",
            category="article",
            channel_id=channel_id,
            level="active",
            content_format="markdown",
            options_json='{"auto_push_latest":true}',
        )

    await db.initialize()
    await db.initialize()

    async with db.connect() as conn:
        repo = NotificationRepository(conn)
        subscriptions = await repo.list_subscriptions()
        cursor = await conn.execute(
            "SELECT key FROM schema_migrations WHERE key = ?",
            ("notification_rules_to_subscriptions_v1",),
        )
        marker = await cursor.fetchone()

    assert len(subscriptions) == 1
    assert subscriptions[0]["name"] == "文章通知"
    assert marker is not None


@pytest.mark.asyncio
async def test_database_deduplicates_notification_subscriptions_before_unique_index(tmp_path) -> None:
    db = Database(tmp_path / "wechat.db")
    await db.initialize()

    async with db.connect() as conn:
        repo = NotificationRepository(conn)
        channel_id = await repo.create_channel(
            name="ops-bark",
            provider="bark",
            config_json='{"device_key":"masked"}',
        )
        first_id = await repo.create_subscription(
            name="系统通知",
            category="system",
            channel_id=channel_id,
            task_id=None,
        )
        await conn.execute("DROP INDEX IF EXISTS uq_notification_subscriptions_scope")
        cursor = await conn.execute(
            """
            INSERT INTO notification_subscriptions(name, category, channel_id, task_id, enabled)
            VALUES (?, ?, ?, ?, ?)
            """,
            ("系统通知", "system", channel_id, None, 1),
        )
        duplicate_id = int(cursor.lastrowid)
        event_id = await repo.create_event(
            event_type="task_failed",
            aggregate_type="task",
            aggregate_id="7",
            payload_json='{"task_id":7}',
        )
        await repo.create_delivery(
            event_id=event_id,
            subscription_id=duplicate_id,
            channel_id=channel_id,
            title="Task failed",
        )

    await db.initialize()

    async with db.connect() as conn:
        repo = NotificationRepository(conn)
        subscriptions = await repo.list_subscriptions()
        deliveries = await repo.list_deliveries_page(limit=10, offset=0)
        cursor = await conn.execute(
            """
            SELECT name
            FROM sqlite_master
            WHERE type = 'index'
              AND name = 'uq_notification_subscriptions_scope'
            """
        )
        unique_index = await cursor.fetchone()

    assert [row["id"] for row in subscriptions] == [first_id]
    assert deliveries[0]["subscription_id"] is None
    assert unique_index is not None


@pytest.mark.asyncio
async def test_notification_repository_tracks_event_status_flow(tmp_path) -> None:
    db = Database(tmp_path / "wechat.db")
    await db.initialize()

    async with db.connect() as conn:
        repo = NotificationRepository(conn)
        event_id = await repo.create_event(
            event_type="article_content_fetched",
            aggregate_type="article",
            aggregate_id="42",
            payload_json='{"article_id":42}',
        )

        pending = await repo.get_event(event_id)
        await repo.mark_event_processing(event_id)
        processing = await repo.get_event(event_id)
        await repo.mark_event_failed(event_id, error_msg="timeout")
        failed = await repo.get_event(event_id)
        await repo.mark_event_done(event_id)
        done = await repo.get_event(event_id)

    assert pending["status"] == NotificationRepository.EVENT_STATUS_PENDING
    assert pending["attempts"] == 0
    assert processing["status"] == NotificationRepository.EVENT_STATUS_PROCESSING
    assert processing["attempts"] == 1
    assert failed["status"] == NotificationRepository.EVENT_STATUS_FAILED
    assert failed["last_error"] == "timeout"
    assert done["status"] == NotificationRepository.EVENT_STATUS_DONE
    assert done["last_error"] is None


@pytest.mark.asyncio
async def test_notification_repository_lists_pending_events_in_fifo_order(tmp_path) -> None:
    db = Database(tmp_path / "wechat.db")
    await db.initialize()

    async with db.connect() as conn:
        repo = NotificationRepository(conn)
        first_id = await repo.create_event(
            event_type="article_content_fetched",
            aggregate_type="article",
            aggregate_id="1",
            payload_json='{"article_id":1}',
        )
        second_id = await repo.create_event(
            event_type="article_content_fetched",
            aggregate_type="article",
            aggregate_id="2",
            payload_json='{"article_id":2}',
        )
        failed_id = await repo.create_event(
            event_type="article_content_fetched",
            aggregate_type="article",
            aggregate_id="3",
            payload_json='{"article_id":3}',
        )
        await repo.mark_event_failed(failed_id, error_msg="boom")

        pending = await repo.list_pending_events(limit=10)
        limited = await repo.list_pending_events(limit=1)

    assert [event["id"] for event in pending] == [first_id, second_id]
    assert [event["id"] for event in limited] == [first_id]


@pytest.mark.asyncio
async def test_notification_repository_requeues_failed_event_for_retry(tmp_path) -> None:
    db = Database(tmp_path / "wechat.db")
    await db.initialize()

    async with db.connect() as conn:
        repo = NotificationRepository(conn)
        event_id = await repo.create_event(
            event_type="task_failed",
            aggregate_type="task",
            aggregate_id="7",
            payload_json='{"task_id":7}',
        )
        await repo.mark_event_processing(event_id)
        await repo.mark_event_failed(event_id, error_msg="provider down", retry=True)

        event = await repo.get_event(event_id)
        pending = await repo.list_pending_events(limit=10)

    assert event["status"] == NotificationRepository.EVENT_STATUS_PENDING
    assert event["last_error"] == "provider down"
    assert [row["id"] for row in pending] == [event_id]


@pytest.mark.asyncio
async def test_notification_repository_tracks_delivery_status_flow(tmp_path) -> None:
    db = Database(tmp_path / "wechat.db")
    await db.initialize()

    async with db.connect() as conn:
        repo = NotificationRepository(conn)
        channel_id = await repo.create_channel(
            name="serverchan",
            provider="serverchan",
            config_json='{"send_key":"masked"}',
        )
        event_id = await repo.create_event(
            event_type="article_content_fetched",
            aggregate_type="article",
            aggregate_id="42",
            payload_json='{"article_id":42}',
        )

        delivery_id = await repo.create_delivery(
            event_id=event_id,
            channel_id=channel_id,
            request_json='{"title":"hello"}',
            subscription_id=None,
        )
        pending = await repo.get_delivery(delivery_id)
        await repo.mark_delivery_success(
            delivery_id,
            response_json='{"code":0}',
            provider_message_id="msg-1",
        )
        success = await repo.get_delivery(delivery_id)

        failed_delivery_id = await repo.create_delivery(
            event_id=event_id,
            channel_id=channel_id,
            request_json='{"title":"retry"}',
        )
        await repo.mark_delivery_failed(
            failed_delivery_id,
            error_msg="provider error",
            response_json='{"code":500}',
        )
        failed = await repo.get_delivery(failed_delivery_id)

    assert pending["status"] == NotificationRepository.DELIVERY_STATUS_PENDING
    assert pending["attempts"] == 0
    assert success["status"] == NotificationRepository.DELIVERY_STATUS_SUCCESS
    assert success["attempts"] == 1
    assert success["response_json"] == '{"code":0}'
    assert success["provider_message_id"] == "msg-1"
    assert failed["status"] == NotificationRepository.DELIVERY_STATUS_FAILED
    assert failed["attempts"] == 1
    assert failed["last_error"] == "provider error"
    assert failed["response_json"] == '{"code":500}'
