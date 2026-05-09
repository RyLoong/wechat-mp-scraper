"""Notification persistence helpers."""

import json

import aiosqlite


class NotificationRepository:
    EVENT_STATUS_PENDING = "pending"
    EVENT_STATUS_PROCESSING = "processing"
    EVENT_STATUS_DONE = "done"
    EVENT_STATUS_FAILED = "failed"

    DELIVERY_STATUS_PENDING = "pending"
    DELIVERY_STATUS_SUCCESS = "success"
    DELIVERY_STATUS_FAILED = "failed"
    SUBSCRIPTION_CONFLICT_MESSAGE = "notification subscription already exists"

    def __init__(self, conn) -> None:
        self._conn = conn

    async def create_channel(
        self,
        *,
        name: str,
        provider: str | None = None,
        backend: str | None = None,
        config_json: str,
        enabled: bool = True,
    ) -> int:
        provider_name = provider if provider is not None else backend
        if provider_name is None:
            raise ValueError("provider is required")

        cursor = await self._conn.execute(
            """
            INSERT INTO notification_channels(name, provider, config_json, enabled)
            VALUES (?, ?, ?, ?)
            """,
            (name, provider_name, config_json, 1 if enabled else 0),
        )
        return int(cursor.lastrowid)

    async def get_channel(self, channel_id: int) -> dict[str, object] | None:
        cursor = await self._conn.execute(
            """
            SELECT id, name, provider, provider AS backend, config_json, enabled,
                   created_at, updated_at
            FROM notification_channels
            WHERE id = ?
            """,
            (channel_id,),
        )
        row = await cursor.fetchone()
        return dict(row) if row else None

    async def list_channels(self) -> list[dict[str, object]]:
        cursor = await self._conn.execute(
            """
            SELECT id, name, provider, provider AS backend, config_json, enabled,
                   created_at, updated_at
            FROM notification_channels
            ORDER BY id
            """
        )
        rows = await cursor.fetchall()
        return [dict(row) for row in rows]

    async def list_channels_page(self, *, limit: int, offset: int) -> list[dict[str, object]]:
        cursor = await self._conn.execute(
            """
            SELECT id, name, provider, provider AS backend, config_json, enabled,
                   created_at, updated_at
            FROM notification_channels
            ORDER BY id
            LIMIT ? OFFSET ?
            """,
            (limit, offset),
        )
        rows = await cursor.fetchall()
        return [dict(row) for row in rows]

    async def count_channels(self) -> int:
        cursor = await self._conn.execute("SELECT COUNT(*) AS total FROM notification_channels")
        row = await cursor.fetchone()
        return int(row["total"])

    async def update_channel(
        self,
        channel_id: int,
        *,
        name: str | None = None,
        provider: str | None = None,
        config_json: str | None = None,
        enabled: bool | None = None,
    ) -> None:
        assignments: list[str] = []
        values: list[object] = []
        if name is not None:
            assignments.append("name = ?")
            values.append(name)
        if provider is not None:
            assignments.append("provider = ?")
            values.append(provider)
        if config_json is not None:
            assignments.append("config_json = ?")
            values.append(config_json)
        if enabled is not None:
            assignments.append("enabled = ?")
            values.append(1 if enabled else 0)

        if not assignments:
            exists = await self.get_channel(channel_id) is not None
            self._ensure_row(1 if exists else 0, "notification channel", channel_id)
            return

        values.append(channel_id)
        cursor = await self._conn.execute(
            f"""
            UPDATE notification_channels
            SET {", ".join(assignments)},
                updated_at = CURRENT_TIMESTAMP
            WHERE id = ?
            """,
            tuple(values),
        )
        self._ensure_row(cursor.rowcount, "notification channel", channel_id)

    async def delete_channel(self, channel_id: int) -> None:
        await self._conn.execute(
            "DELETE FROM notification_deliveries WHERE channel_id = ?",
            (channel_id,),
        )
        await self._conn.execute(
            "DELETE FROM notification_subscriptions WHERE channel_id = ?",
            (channel_id,),
        )
        await self._conn.execute(
            "DELETE FROM notification_rules WHERE channel_id = ?",
            (channel_id,),
        )
        cursor = await self._conn.execute(
            "DELETE FROM notification_channels WHERE id = ?",
            (channel_id,),
        )
        self._ensure_row(cursor.rowcount, "notification channel", channel_id)

    async def create_rule(
        self,
        *,
        channel_id: int,
        event_type: str,
        enabled: bool = True,
        filters_json: str | None = None,
        scope_type: str | None = None,
        scope_id: int | None = None,
        level: str | None = None,
        content_format: str | None = None,
        auto_push_latest: bool = False,
    ) -> int:
        cursor = await self._conn.execute(
            """
            INSERT INTO notification_rules(
                channel_id, event_type, scope_type, scope_id, enabled, filters_json,
                level, content_format, auto_push_latest
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                channel_id,
                event_type,
                scope_type,
                scope_id,
                1 if enabled else 0,
                filters_json,
                level,
                content_format,
                1 if auto_push_latest else 0,
            ),
        )
        return int(cursor.lastrowid)

    async def get_rule(self, rule_id: int) -> dict[str, object] | None:
        cursor = await self._conn.execute(
            "SELECT * FROM notification_rules WHERE id = ?",
            (rule_id,),
        )
        row = await cursor.fetchone()
        return dict(row) if row else None

    async def list_rules(self) -> list[dict[str, object]]:
        cursor = await self._conn.execute(
            """
            SELECT *
            FROM notification_rules
            ORDER BY id
            """
        )
        rows = await cursor.fetchall()
        return [dict(row) for row in rows]

    async def create_subscription(
        self,
        *,
        name: str,
        category: str,
        channel_id: int,
        task_id: int | None = None,
        enabled: bool = True,
        level: str | None = None,
        content_format: str | None = None,
        options_json: str = "{}",
    ) -> int:
        try:
            cursor = await self._conn.execute(
                """
                INSERT INTO notification_subscriptions(
                    name, category, channel_id, task_id, enabled,
                    level, content_format, options_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    name,
                    category,
                    channel_id,
                    task_id,
                    1 if enabled else 0,
                    level,
                    content_format,
                    options_json,
                ),
            )
        except aiosqlite.IntegrityError as exc:
            if "uq_notification_subscriptions_scope" in str(exc):
                raise ValueError(self.SUBSCRIPTION_CONFLICT_MESSAGE) from exc
            raise
        return int(cursor.lastrowid)

    async def get_subscription(self, subscription_id: int) -> dict[str, object] | None:
        cursor = await self._conn.execute(
            "SELECT * FROM notification_subscriptions WHERE id = ?",
            (subscription_id,),
        )
        row = await cursor.fetchone()
        return dict(row) if row else None

    async def list_subscriptions_page(
        self,
        *,
        limit: int,
        offset: int,
    ) -> list[dict[str, object]]:
        cursor = await self._conn.execute(
            """
            SELECT *
            FROM notification_subscriptions
            ORDER BY id
            LIMIT ? OFFSET ?
            """,
            (limit, offset),
        )
        rows = await cursor.fetchall()
        return [dict(row) for row in rows]

    async def list_subscriptions(self) -> list[dict[str, object]]:
        cursor = await self._conn.execute(
            """
            SELECT *
            FROM notification_subscriptions
            ORDER BY id
            """
        )
        rows = await cursor.fetchall()
        return [dict(row) for row in rows]

    async def count_subscriptions(self) -> int:
        cursor = await self._conn.execute(
            "SELECT COUNT(*) AS total FROM notification_subscriptions"
        )
        row = await cursor.fetchone()
        return int(row["total"])

    async def update_subscription(
        self,
        subscription_id: int,
        *,
        name: str | None = None,
        category: str | None = None,
        channel_id: int | None = None,
        task_id: int | None = None,
        enabled: bool | None = None,
        level: str | None = None,
        content_format: str | None = None,
        options_json: str | None = None,
        clear_task_id: bool = False,
        clear_level: bool = False,
        clear_content_format: bool = False,
    ) -> None:
        assignments: list[str] = []
        values: list[object] = []

        def add_value(column: str, value: object) -> None:
            assignments.append(f"{column} = ?")
            values.append(value)

        if name is not None:
            add_value("name", name)
        if category is not None:
            add_value("category", category)
        if channel_id is not None:
            add_value("channel_id", channel_id)
        if task_id is not None or clear_task_id:
            add_value("task_id", task_id)
        if enabled is not None:
            add_value("enabled", 1 if enabled else 0)
        if level is not None or clear_level:
            add_value("level", level)
        if content_format is not None or clear_content_format:
            add_value("content_format", content_format)
        if options_json is not None:
            add_value("options_json", options_json)

        if not assignments:
            exists = await self.get_subscription(subscription_id) is not None
            self._ensure_row(1 if exists else 0, "notification subscription", subscription_id)
            return

        values.append(subscription_id)
        cursor = await self._conn.execute(
            f"""
            UPDATE notification_subscriptions
            SET {", ".join(assignments)},
                updated_at = CURRENT_TIMESTAMP
            WHERE id = ?
            """,
            tuple(values),
        )
        self._ensure_row(cursor.rowcount, "notification subscription", subscription_id)

    async def delete_subscription(self, subscription_id: int) -> None:
        await self._conn.execute(
            "UPDATE notification_deliveries SET subscription_id = NULL WHERE subscription_id = ?",
            (subscription_id,),
        )
        cursor = await self._conn.execute(
            "DELETE FROM notification_subscriptions WHERE id = ?",
            (subscription_id,),
        )
        self._ensure_row(cursor.rowcount, "notification subscription", subscription_id)

    async def list_matching_subscriptions(
        self,
        *,
        event_type: str,
        scope_type: str | None,
        scope_id: int | None,
    ) -> list[dict[str, object]]:
        del scope_type
        if event_type == "new_articles":
            category = "article"
        elif event_type in {"task_failed", "session_expired"}:
            category = "system"
        else:
            return []

        cursor = await self._conn.execute(
            """
            SELECT *
            FROM notification_subscriptions
            WHERE enabled = 1
              AND category = ?
              AND (task_id IS NULL OR task_id = ?)
            ORDER BY id
            """,
            (category, scope_id),
        )
        rows = [dict(row) for row in await cursor.fetchall()]
        if category != "system":
            return rows
        return [
            row
            for row in rows
            if _subscription_allows_system_event(row.get("options_json"), event_type)
        ]

    async def list_rules_page(self, *, limit: int, offset: int) -> list[dict[str, object]]:
        cursor = await self._conn.execute(
            """
            SELECT *
            FROM notification_rules
            ORDER BY id
            LIMIT ? OFFSET ?
            """,
            (limit, offset),
        )
        rows = await cursor.fetchall()
        return [dict(row) for row in rows]

    async def count_rules(self) -> int:
        cursor = await self._conn.execute("SELECT COUNT(*) AS total FROM notification_rules")
        row = await cursor.fetchone()
        return int(row["total"])

    async def update_rule(
        self,
        rule_id: int,
        *,
        channel_id: int | None = None,
        event_type: str | None = None,
        scope_type: str | None = None,
        scope_id: int | None = None,
        enabled: bool | None = None,
        filters_json: str | None = None,
        level: str | None = None,
        content_format: str | None = None,
        auto_push_latest: bool | None = None,
        clear_scope_type: bool = False,
        clear_scope_id: bool = False,
        clear_filters_json: bool = False,
        clear_level: bool = False,
        clear_content_format: bool = False,
    ) -> None:
        assignments: list[str] = []
        values: list[object] = []

        def add_value(column: str, value: object) -> None:
            assignments.append(f"{column} = ?")
            values.append(value)

        if channel_id is not None:
            add_value("channel_id", channel_id)
        if event_type is not None:
            add_value("event_type", event_type)
        if scope_type is not None or clear_scope_type:
            add_value("scope_type", scope_type)
        if scope_id is not None or clear_scope_id:
            add_value("scope_id", scope_id)
        if enabled is not None:
            add_value("enabled", 1 if enabled else 0)
        if filters_json is not None or clear_filters_json:
            add_value("filters_json", filters_json)
        if level is not None or clear_level:
            add_value("level", level)
        if content_format is not None or clear_content_format:
            add_value("content_format", content_format)
        if auto_push_latest is not None:
            add_value("auto_push_latest", 1 if auto_push_latest else 0)

        if not assignments:
            exists = await self.get_rule(rule_id) is not None
            self._ensure_row(1 if exists else 0, "notification rule", rule_id)
            return

        values.append(rule_id)
        cursor = await self._conn.execute(
            f"""
            UPDATE notification_rules
            SET {", ".join(assignments)},
                updated_at = CURRENT_TIMESTAMP
            WHERE id = ?
            """,
            tuple(values),
        )
        self._ensure_row(cursor.rowcount, "notification rule", rule_id)

    async def delete_rule(self, rule_id: int) -> None:
        await self._conn.execute(
            "UPDATE notification_deliveries SET rule_id = NULL WHERE rule_id = ?",
            (rule_id,),
        )
        cursor = await self._conn.execute(
            "DELETE FROM notification_rules WHERE id = ?",
            (rule_id,),
        )
        self._ensure_row(cursor.rowcount, "notification rule", rule_id)

    async def list_matching_rules(
        self,
        *,
        event_type: str,
        scope_type: str | None,
        scope_id: int | None,
    ) -> list[dict[str, object]]:
        cursor = await self._conn.execute(
            """
            SELECT *
            FROM notification_rules
            WHERE enabled = 1
              AND event_type = ?
              AND (scope_type IS NULL OR scope_type = ?)
              AND (scope_id IS NULL OR scope_id = ?)
            ORDER BY id
            """,
            (event_type, scope_type, scope_id),
        )
        rows = await cursor.fetchall()
        return [dict(row) for row in rows]

    async def create_event(
        self,
        *,
        event_type: str,
        aggregate_type: str,
        aggregate_id: str | None,
        payload_json: str,
        scope_type: str | None = None,
        scope_id: int | None = None,
    ) -> int:
        cursor = await self._conn.execute(
            """
            INSERT INTO notification_events(
                event_type, aggregate_type, aggregate_id, scope_type, scope_id, payload_json
            ) VALUES (?, ?, ?, ?, ?, ?)
            """,
            (event_type, aggregate_type, aggregate_id, scope_type, scope_id, payload_json),
        )
        return int(cursor.lastrowid)

    async def get_event(self, event_id: int) -> dict[str, object] | None:
        cursor = await self._conn.execute(
            "SELECT * FROM notification_events WHERE id = ?",
            (event_id,),
        )
        row = await cursor.fetchone()
        return dict(row) if row else None

    async def list_pending_events(self, *, limit: int) -> list[dict[str, object]]:
        cursor = await self._conn.execute(
            """
            SELECT *
            FROM notification_events
            WHERE status = ?
            ORDER BY created_at ASC, id ASC
            LIMIT ?
            """,
            (self.EVENT_STATUS_PENDING, limit),
        )
        rows = await cursor.fetchall()
        return [dict(row) for row in rows]

    async def mark_event_processing(self, event_id: int) -> None:
        cursor = await self._conn.execute(
            """
            UPDATE notification_events
            SET status = ?,
                attempts = attempts + 1,
                last_error = NULL,
                processing_started_at = CURRENT_TIMESTAMP,
                updated_at = CURRENT_TIMESTAMP
            WHERE id = ?
            """,
            (self.EVENT_STATUS_PROCESSING, event_id),
        )
        self._ensure_row(cursor.rowcount, "notification event", event_id)

    async def mark_event_done(self, event_id: int) -> None:
        cursor = await self._conn.execute(
            """
            UPDATE notification_events
            SET status = ?,
                last_error = NULL,
                processed_at = CURRENT_TIMESTAMP,
                updated_at = CURRENT_TIMESTAMP
            WHERE id = ?
            """,
            (self.EVENT_STATUS_DONE, event_id),
        )
        self._ensure_row(cursor.rowcount, "notification event", event_id)

    async def mark_event_failed(
        self,
        event_id: int,
        *,
        error_msg: str,
        retry: bool = False,
    ) -> None:
        cursor = await self._conn.execute(
            """
            UPDATE notification_events
            SET status = ?,
                last_error = ?,
                processed_at = CURRENT_TIMESTAMP,
                updated_at = CURRENT_TIMESTAMP
            WHERE id = ?
            """,
            (
                self.EVENT_STATUS_PENDING if retry else self.EVENT_STATUS_FAILED,
                error_msg,
                event_id,
            ),
        )
        self._ensure_row(cursor.rowcount, "notification event", event_id)

    async def create_delivery(
        self,
        *,
        event_id: int,
        channel_id: int,
        request_json: str | None = None,
        rule_id: int | None = None,
        subscription_id: int | None = None,
        title: str | None = None,
        body_preview: str | None = None,
    ) -> int:
        cursor = await self._conn.execute(
            """
            INSERT INTO notification_deliveries(
                event_id, rule_id, subscription_id, channel_id, request_json, title, body_preview
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (event_id, rule_id, subscription_id, channel_id, request_json, title, body_preview),
        )
        return int(cursor.lastrowid)

    async def get_delivery(self, delivery_id: int) -> dict[str, object] | None:
        cursor = await self._conn.execute(
            "SELECT * FROM notification_deliveries WHERE id = ?",
            (delivery_id,),
        )
        row = await cursor.fetchone()
        return dict(row) if row else None

    async def list_deliveries_page(self, *, limit: int, offset: int) -> list[dict[str, object]]:
        cursor = await self._conn.execute(
            """
            SELECT *
            FROM notification_deliveries
            ORDER BY id
            LIMIT ? OFFSET ?
            """,
            (limit, offset),
        )
        rows = await cursor.fetchall()
        return [dict(row) for row in rows]

    async def count_deliveries(self) -> int:
        cursor = await self._conn.execute("SELECT COUNT(*) AS total FROM notification_deliveries")
        row = await cursor.fetchone()
        return int(row["total"])

    async def mark_delivery_success(
        self,
        delivery_id: int,
        *,
        response_json: str | None = None,
        provider_message_id: str | None = None,
    ) -> None:
        cursor = await self._conn.execute(
            """
            UPDATE notification_deliveries
            SET status = ?,
                attempts = attempts + 1,
                response_json = ?,
                provider_message_id = ?,
                last_error = NULL,
                sent_at = CURRENT_TIMESTAMP,
                updated_at = CURRENT_TIMESTAMP
            WHERE id = ?
            """,
            (
                self.DELIVERY_STATUS_SUCCESS,
                response_json,
                provider_message_id,
                delivery_id,
            ),
        )
        self._ensure_row(cursor.rowcount, "notification delivery", delivery_id)

    async def mark_delivery_failed(
        self,
        delivery_id: int,
        *,
        error_msg: str,
        response_json: str | None = None,
    ) -> None:
        cursor = await self._conn.execute(
            """
            UPDATE notification_deliveries
            SET status = ?,
                attempts = attempts + 1,
                response_json = ?,
                last_error = ?,
                updated_at = CURRENT_TIMESTAMP
            WHERE id = ?
            """,
            (
                self.DELIVERY_STATUS_FAILED,
                response_json,
                error_msg,
                delivery_id,
            ),
        )
        self._ensure_row(cursor.rowcount, "notification delivery", delivery_id)

    @staticmethod
    def _ensure_row(rowcount: int, entity: str, entity_id: int) -> None:
        if rowcount == 0:
            raise LookupError(f"{entity} not found: {entity_id}")


def _subscription_allows_system_event(options_json: object | None, event_type: str) -> bool:
    if options_json is None:
        return True
    try:
        options = json.loads(str(options_json))
    except json.JSONDecodeError:
        return True
    if not isinstance(options, dict):
        return True
    system_events = options.get("system_events")
    if system_events is None:
        return True
    if not isinstance(system_events, list):
        return True
    return event_type in {str(item) for item in system_events}
