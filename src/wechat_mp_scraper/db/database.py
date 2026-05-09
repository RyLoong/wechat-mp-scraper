"""SQLite database helpers for the scraper backend."""

from __future__ import annotations

import json
from contextlib import asynccontextmanager
from pathlib import Path
from typing import AsyncIterator

import aiosqlite

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS scheduled_tasks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    wechat_account_id INTEGER,
    name TEXT NOT NULL,
    fakeid TEXT NOT NULL,
    account_name TEXT,
    account_alias TEXT,
    cron_expr TEXT NOT NULL,
    enabled INTEGER NOT NULL DEFAULT 1,
    paused_reason TEXT,
    last_run_at DATETIME,
    last_status TEXT,
    last_error TEXT,
    archived_at DATETIME,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (wechat_account_id) REFERENCES wechat_accounts(id)
);

CREATE TABLE IF NOT EXISTS wechat_accounts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    bizuin TEXT,
    slave_user TEXT,
    session_file TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'available',
    last_login_at DATETIME,
    last_checked_at DATETIME,
    archived_at DATETIME,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS articles (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    task_id INTEGER NOT NULL,
    fakeid TEXT NOT NULL,
    title TEXT NOT NULL,
    url TEXT NOT NULL UNIQUE,
    cover TEXT,
    digest TEXT,
    publish_time INTEGER NOT NULL,
    author_name TEXT,
    appmsgid INTEGER,
    aid TEXT,
    itemidx INTEGER,
    raw_json TEXT NOT NULL,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS article_contents (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    article_id INTEGER NOT NULL UNIQUE,
    source_url TEXT NOT NULL,
    content_html TEXT,
    content_hash TEXT,
    fetch_status TEXT NOT NULL DEFAULT 'pending',
    fetch_error TEXT,
    markdown_path TEXT,
    text_path TEXT,
    fetched_at DATETIME,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (article_id) REFERENCES articles(id)
);

CREATE TABLE IF NOT EXISTS task_runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    task_id INTEGER NOT NULL,
    status TEXT NOT NULL,
    new_count INTEGER NOT NULL DEFAULT 0,
    error_msg TEXT,
    started_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    ended_at DATETIME
);

CREATE TABLE IF NOT EXISTS schema_migrations (
    key TEXT PRIMARY KEY,
    applied_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS notification_channels (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    provider TEXT NOT NULL,
    config_json TEXT NOT NULL,
    enabled INTEGER NOT NULL DEFAULT 1,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS notification_rules (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    channel_id INTEGER NOT NULL,
    event_type TEXT NOT NULL,
    scope_type TEXT,
    scope_id INTEGER,
    enabled INTEGER NOT NULL DEFAULT 1,
    filters_json TEXT,
    level TEXT,
    content_format TEXT,
    auto_push_latest INTEGER NOT NULL DEFAULT 0,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (channel_id) REFERENCES notification_channels(id)
);

CREATE TABLE IF NOT EXISTS notification_subscriptions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    category TEXT NOT NULL,
    channel_id INTEGER NOT NULL,
    task_id INTEGER,
    enabled INTEGER NOT NULL DEFAULT 1,
    level TEXT,
    content_format TEXT,
    options_json TEXT NOT NULL DEFAULT '{}',
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (channel_id) REFERENCES notification_channels(id)
);

CREATE TABLE IF NOT EXISTS notification_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    event_type TEXT NOT NULL,
    aggregate_type TEXT NOT NULL,
    aggregate_id TEXT,
    scope_type TEXT,
    scope_id INTEGER,
    payload_json TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending',
    attempts INTEGER NOT NULL DEFAULT 0,
    last_error TEXT,
    processing_started_at DATETIME,
    processed_at DATETIME,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS notification_deliveries (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    event_id INTEGER NOT NULL,
    rule_id INTEGER,
    subscription_id INTEGER,
    channel_id INTEGER NOT NULL,
    request_json TEXT,
    response_json TEXT,
    provider_message_id TEXT,
    title TEXT,
    body_preview TEXT,
    status TEXT NOT NULL DEFAULT 'pending',
    attempts INTEGER NOT NULL DEFAULT 0,
    last_error TEXT,
    sent_at DATETIME,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (event_id) REFERENCES notification_events(id),
    FOREIGN KEY (rule_id) REFERENCES notification_rules(id),
    FOREIGN KEY (subscription_id) REFERENCES notification_subscriptions(id),
    FOREIGN KEY (channel_id) REFERENCES notification_channels(id)
);

CREATE INDEX IF NOT EXISTS idx_scheduled_tasks_enabled ON scheduled_tasks(enabled);
CREATE INDEX IF NOT EXISTS idx_wechat_accounts_status ON wechat_accounts(status, archived_at);
CREATE INDEX IF NOT EXISTS idx_articles_fakeid_publish_time ON articles(fakeid, publish_time);
CREATE INDEX IF NOT EXISTS idx_articles_task_id_created_at ON articles(task_id, created_at);
CREATE INDEX IF NOT EXISTS idx_article_contents_fetch_status ON article_contents(fetch_status);
CREATE INDEX IF NOT EXISTS idx_task_runs_task_id_started_at ON task_runs(task_id, started_at);
CREATE INDEX IF NOT EXISTS idx_notification_channels_enabled ON notification_channels(enabled);
CREATE INDEX IF NOT EXISTS idx_notification_rules_event_scope ON notification_rules(event_type, scope_type, scope_id, enabled);
CREATE INDEX IF NOT EXISTS idx_notification_subscriptions_category_enabled ON notification_subscriptions(category, enabled, task_id);
CREATE INDEX IF NOT EXISTS idx_notification_events_status_created_at ON notification_events(status, created_at, id);
CREATE INDEX IF NOT EXISTS idx_notification_deliveries_event_id ON notification_deliveries(event_id);
"""


class Database:
    def __init__(self, database_path: Path) -> None:
        self._database_path = Path(database_path)

    @asynccontextmanager
    async def connect(self) -> AsyncIterator[aiosqlite.Connection]:
        self._database_path.parent.mkdir(parents=True, exist_ok=True)
        conn = await aiosqlite.connect(self._database_path, timeout=10.0, isolation_level=None)
        conn.row_factory = aiosqlite.Row
        # API 和 scheduler 会并发访问同一个 SQLite 文件；WAL + busy_timeout 可以降低短暂写锁导致的 500。
        await conn.execute("PRAGMA journal_mode = WAL")
        await conn.execute("PRAGMA busy_timeout = 10000")
        await conn.execute("PRAGMA foreign_keys = ON")
        try:
            yield conn
            await conn.commit()
        finally:
            await conn.close()

    async def initialize(self) -> None:
        async with self.connect() as conn:
            await conn.executescript(SCHEMA_SQL)
            await self._migrate_scheduled_tasks(conn)
            await self._migrate_notifications(conn)

    async def _migrate_scheduled_tasks(self, conn: aiosqlite.Connection) -> None:
        cursor = await conn.execute("PRAGMA table_info(scheduled_tasks)")
        columns = {str(row["name"]) for row in await cursor.fetchall()}

        if "wechat_account_id" not in columns:
            await conn.execute("ALTER TABLE scheduled_tasks ADD COLUMN wechat_account_id INTEGER")

        if "account_name" not in columns:
            await conn.execute("ALTER TABLE scheduled_tasks ADD COLUMN account_name TEXT")

        if "account_alias" not in columns:
            await conn.execute("ALTER TABLE scheduled_tasks ADD COLUMN account_alias TEXT")

        if "archived_at" not in columns:
            await conn.execute("ALTER TABLE scheduled_tasks ADD COLUMN archived_at DATETIME")

        await conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_scheduled_tasks_wechat_account_id ON scheduled_tasks(wechat_account_id)"
        )

    async def _migrate_notifications(self, conn: aiosqlite.Connection) -> None:
        cursor = await conn.execute("PRAGMA table_info(notification_deliveries)")
        delivery_columns = {str(row["name"]) for row in await cursor.fetchall()}
        if "subscription_id" not in delivery_columns:
            await conn.execute("ALTER TABLE notification_deliveries ADD COLUMN subscription_id INTEGER")

        await self._migrate_notification_rules_to_subscriptions(conn)
        await self._deduplicate_notification_subscriptions(conn)
        await conn.execute(
            """
            CREATE UNIQUE INDEX IF NOT EXISTS uq_notification_subscriptions_scope
            ON notification_subscriptions(category, channel_id, COALESCE(task_id, -1))
            """
        )

    async def _migrate_notification_rules_to_subscriptions(
        self,
        conn: aiosqlite.Connection,
    ) -> None:
        migration_key = "notification_rules_to_subscriptions_v1"
        cursor = await conn.execute(
            "SELECT key FROM schema_migrations WHERE key = ?",
            (migration_key,),
        )
        if await cursor.fetchone() is not None:
            return

        cursor = await conn.execute(
            "SELECT COUNT(*) AS total FROM notification_subscriptions"
        )
        subscription_count = int((await cursor.fetchone())["total"])
        if subscription_count > 0:
            await conn.execute(
                "INSERT OR IGNORE INTO schema_migrations(key) VALUES (?)",
                (migration_key,),
            )
            return

        cursor = await conn.execute(
            """
            SELECT id, channel_id, event_type, scope_type, scope_id, enabled,
                   level, content_format, auto_push_latest
            FROM notification_rules
            WHERE event_type IN ('new_articles', 'task_failed', 'session_expired')
            ORDER BY id
            """
        )
        rules = [dict(row) for row in await cursor.fetchall()]
        if not rules:
            return

        cursor = await conn.execute(
            """
            SELECT channel_id, category, task_id, level, content_format, options_json
            FROM notification_subscriptions
            """
        )
        existing_keys = {
            (
                row["channel_id"],
                row["category"],
                row["task_id"],
                row["level"],
                row["content_format"],
                row["options_json"],
            )
            for row in await cursor.fetchall()
        }

        system_groups: dict[tuple[object, ...], set[str]] = {}
        system_enabled: dict[tuple[object, ...], bool] = {}
        for rule in rules:
            event_type = str(rule["event_type"])
            task_id = rule["scope_id"] if rule["scope_type"] == "task" else None
            if event_type == "new_articles":
                options_json = json.dumps(
                    {"auto_push_latest": bool(rule["auto_push_latest"])},
                    ensure_ascii=False,
                    separators=(",", ":"),
                )
                key = (
                    rule["channel_id"],
                    "article",
                    task_id,
                    rule["level"],
                    rule["content_format"],
                    options_json,
                )
                if key in existing_keys:
                    continue
                await conn.execute(
                    """
                    INSERT INTO notification_subscriptions(
                        name, category, channel_id, task_id, enabled,
                        level, content_format, options_json
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        "文章通知",
                        "article",
                        rule["channel_id"],
                        task_id,
                        rule["enabled"],
                        rule["level"],
                        rule["content_format"],
                        options_json,
                    ),
                )
                existing_keys.add(key)
                continue

            group_key = (
                rule["channel_id"],
                task_id,
                rule["level"],
                rule["content_format"],
            )
            system_groups.setdefault(group_key, set()).add(event_type)
            system_enabled[group_key] = system_enabled.get(group_key, False) or bool(rule["enabled"])

        for (channel_id, task_id, level, content_format), event_types in system_groups.items():
            options_json = json.dumps(
                {"system_events": sorted(event_types)},
                ensure_ascii=False,
                separators=(",", ":"),
            )
            key = (channel_id, "system", task_id, level, content_format, options_json)
            if key in existing_keys:
                continue
            await conn.execute(
                """
                INSERT INTO notification_subscriptions(
                    name, category, channel_id, task_id, enabled,
                    level, content_format, options_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    "系统通知",
                    "system",
                    channel_id,
                    task_id,
                    1 if system_enabled[(channel_id, task_id, level, content_format)] else 0,
                    level,
                    content_format,
                    options_json,
                ),
            )
            existing_keys.add(key)

        await conn.execute(
            "INSERT OR IGNORE INTO schema_migrations(key) VALUES (?)",
            (migration_key,),
        )

    async def _deduplicate_notification_subscriptions(self, conn: aiosqlite.Connection) -> None:
        cursor = await conn.execute(
            """
            SELECT id, category, channel_id, task_id
            FROM notification_subscriptions
            ORDER BY id
            """
        )
        seen: set[tuple[object, object, object]] = set()
        duplicate_ids: list[int] = []
        for row in await cursor.fetchall():
            key = (row["category"], row["channel_id"], row["task_id"] if row["task_id"] is not None else -1)
            if key in seen:
                duplicate_ids.append(int(row["id"]))
                continue
            seen.add(key)

        for subscription_id in duplicate_ids:
            await conn.execute(
                "UPDATE notification_deliveries SET subscription_id = NULL WHERE subscription_id = ?",
                (subscription_id,),
            )
            await conn.execute(
                "DELETE FROM notification_subscriptions WHERE id = ?",
                (subscription_id,),
            )
