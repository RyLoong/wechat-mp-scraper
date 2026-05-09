import pytest
from aiosqlite import IntegrityError

from wechat_mp_scraper.db.database import Database
from wechat_mp_scraper.db.repositories.article_content_repo import ArticleContentRepository
from wechat_mp_scraper.db.repositories.article_repo import ArticleRepository
from wechat_mp_scraper.db.repositories.task_repo import TaskRepository
from wechat_mp_scraper.db.repositories.wechat_account_repo import WechatAccountRepository


CRON_EXPR = "0 */2 * * *"
FAKEID = "MzA3NzQxNjM0Mw=="


async def _create_task(conn, *, name="reqable-daily") -> int:
    account_id = await WechatAccountRepository(conn).create(
        name="测试账号",
        session_file="sessions/account-1.json",
    )
    cursor = await conn.execute(
        """
        INSERT INTO scheduled_tasks(wechat_account_id, name, fakeid, account_name, account_alias, cron_expr)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (account_id, name, FAKEID, "Reqable", "reqable", CRON_EXPR),
    )
    return int(cursor.lastrowid)


def _build_article(url: str, *, title: str = "Reqable 更新说明") -> dict[str, object]:
    return {
        "title": title,
        "url": url,
        "publish_time": 1775641485,
        "raw_json": f'{{"url":"{url}"}}',
    }


@pytest.mark.asyncio
async def test_database_initializes_article_content_schema(tmp_path) -> None:
    db = Database(tmp_path / "wechat.db")
    await db.initialize()

    async with db.connect() as conn:
        cursor = await conn.execute(
            """
            SELECT name
            FROM sqlite_master
            WHERE type = 'table'
              AND name IN (?,?,?,?)
            """,
            ("scheduled_tasks", "articles", "task_runs", "article_contents"),
        )
        tables = {row["name"] for row in await cursor.fetchall()}

        cursor = await conn.execute(
            """
            SELECT name
            FROM sqlite_master
            WHERE type = 'index'
              AND name IN (?,?)
            """,
            ("idx_articles_fakeid_publish_time", "idx_article_contents_fetch_status"),
        )
        indexes = {row["name"] for row in await cursor.fetchall()}

    assert tables == {"scheduled_tasks", "articles", "task_runs", "article_contents"}
    assert "idx_article_contents_fetch_status" in indexes


@pytest.mark.asyncio
async def test_database_connect_enables_wal_and_busy_timeout(tmp_path) -> None:
    db = Database(tmp_path / "wechat.db")
    await db.initialize()

    async with db.connect() as conn:
        journal_cursor = await conn.execute("PRAGMA journal_mode")
        timeout_cursor = await conn.execute("PRAGMA busy_timeout")
        journal_mode = (await journal_cursor.fetchone())[0]
        busy_timeout = (await timeout_cursor.fetchone())[0]

    assert journal_mode == "wal"
    assert busy_timeout >= 5000


@pytest.mark.asyncio
async def test_database_writes_do_not_hold_lock_until_context_exit(tmp_path) -> None:
    db = Database(tmp_path / "wechat.db")
    await db.initialize()

    async with db.connect() as first_conn:
        task_id = await _create_task(first_conn)

        async with db.connect() as second_conn:
            await TaskRepository(second_conn).pause(task_id, reason="concurrent")

    async with db.connect() as conn:
        task = await TaskRepository(conn).get(task_id)

    assert task["enabled"] == 0
    assert task["paused_reason"] == "concurrent"


@pytest.mark.asyncio
async def test_database_migrates_legacy_scheduled_tasks_table(tmp_path) -> None:
    db_path = tmp_path / "legacy.db"

    async with Database(db_path).connect() as conn:
        await conn.executescript(
            """
            CREATE TABLE scheduled_tasks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                fakeid TEXT NOT NULL,
                cron_expr TEXT NOT NULL,
                enabled INTEGER NOT NULL DEFAULT 1
            );
            """
        )

    db = Database(db_path)
    await db.initialize()

    async with db.connect() as conn:
        cursor = await conn.execute("PRAGMA table_info(scheduled_tasks)")
        columns = {row["name"] for row in await cursor.fetchall()}

    assert "account_name" in columns
    assert "account_alias" in columns
    assert "archived_at" in columns


@pytest.mark.asyncio
async def test_article_repository_returns_inserted_metadata(tmp_path) -> None:
    db = Database(tmp_path / "wechat.db")
    await db.initialize()

    async with db.connect() as conn:
        task_id = await _create_task(conn)
        repo = ArticleRepository(conn)
        inserted = await repo.insert_many(
            task_id=task_id,
            fakeid=FAKEID,
            articles=[_build_article("https://mp.weixin.qq.com/s/abc")],
        )

    assert len(inserted) == 1
    assert inserted[0]["id"] == 1
    assert inserted[0]["url"] == "https://mp.weixin.qq.com/s/abc"
    assert inserted[0]["title"] == "Reqable 更新说明"


@pytest.mark.asyncio
async def test_article_repository_ignores_duplicate_urls(tmp_path) -> None:
    db = Database(tmp_path / "wechat.db")
    await db.initialize()

    async with db.connect() as conn:
        task_id = await _create_task(conn)
        repo = ArticleRepository(conn)
        first = await repo.insert_many(
            task_id=task_id,
            fakeid=FAKEID,
            articles=[_build_article("https://mp.weixin.qq.com/s/abc", title="first")],
        )
        second = await repo.insert_many(
            task_id=task_id,
            fakeid=FAKEID,
            articles=[_build_article("https://mp.weixin.qq.com/s/abc", title="later")],
        )

    assert len(first) == 1
    assert len(second) == 0


@pytest.mark.asyncio
async def test_article_content_repository_tracks_status(tmp_path) -> None:
    db = Database(tmp_path / "wechat.db")
    await db.initialize()

    async with db.connect() as conn:
        task_id = await _create_task(conn)
        repo = ArticleRepository(conn)
        inserted = await repo.insert_many(
            task_id=task_id,
            fakeid=FAKEID,
            articles=[_build_article("https://mp.weixin.qq.com/s/abc")],
        )
        article = inserted[0]
        content_repo = ArticleContentRepository(conn)
        pending_id = await content_repo.create_pending(
            article_id=article["id"],
            source_url=article["url"],
        )
        row = await content_repo.get_by_article_id(article["id"])

        await content_repo.mark_success(
            article_id=article["id"],
            content_html="<div>ok</div>",
            content_hash="hash-1",
            markdown_path="articles/1/content.md",
            text_path="articles/1/content.txt",
        )
        success_row = await content_repo.get_by_article_id(article["id"])

        await content_repo.mark_failed(article_id=article["id"], error_msg="oops")
        failed_row = await content_repo.get_by_article_id(article["id"])

    assert pending_id == 1
    assert row["fetch_status"] == ArticleContentRepository.STATUS_PENDING
    assert row["source_url"] == "https://mp.weixin.qq.com/s/abc"
    assert success_row["fetch_status"] == ArticleContentRepository.STATUS_SUCCESS
    assert success_row["content_hash"] == "hash-1"
    assert failed_row["fetch_status"] == ArticleContentRepository.STATUS_FAILED
    assert failed_row["fetch_error"] == "oops"
    assert failed_row["content_html"] is None
    assert failed_row["content_hash"] is None
    assert failed_row["markdown_path"] is None
    assert failed_row["text_path"] is None


@pytest.mark.asyncio
async def test_article_content_repository_filters_by_task(tmp_path) -> None:
    db = Database(tmp_path / "wechat.db")
    await db.initialize()

    async with db.connect() as conn:
        await WechatAccountRepository(conn).create(
            name="测试账号",
            session_file="sessions/account-1.json",
        )
        task_a = await TaskRepository(conn).create(
            wechat_account_id=1,
            name="task-a",
            fakeid=FAKEID,
            cron_expr=CRON_EXPR,
            account_name="Reqable",
            account_alias="reqable",
        )
        task_b = await TaskRepository(conn).create(
            wechat_account_id=1,
            name="task-b",
            fakeid=FAKEID,
            cron_expr=CRON_EXPR,
            account_name="Reqable",
            account_alias="reqable",
        )
        repo = ArticleRepository(conn)
        first = await repo.insert_many(
            task_id=task_a,
            fakeid=FAKEID,
            articles=[_build_article("https://mp.weixin.qq.com/s/a")],
        )
        second = await repo.insert_many(
            task_id=task_b,
            fakeid=FAKEID,
            articles=[_build_article("https://mp.weixin.qq.com/s/b")],
        )
        content_repo = ArticleContentRepository(conn)
        await content_repo.create_pending(article_id=first[0]["id"], source_url=first[0]["url"])
        await content_repo.create_pending(article_id=second[0]["id"], source_url=second[0]["url"])
        await content_repo.mark_failed(article_id=second[0]["id"], error_msg="boom")
        pending = await content_repo.list_pending_by_task_id(task_a)
        failed = await content_repo.list_failed_by_task_id(task_b)

    assert len(pending) == 1
    assert pending[0]["article_id"] == first[0]["id"]
    assert pending[0]["fetch_status"] == ArticleContentRepository.STATUS_PENDING
    assert len(failed) == 1
    assert failed[0]["article_id"] == second[0]["id"]
    assert failed[0]["fetch_status"] == ArticleContentRepository.STATUS_FAILED


@pytest.mark.asyncio
async def test_article_content_repository_requires_existing_row(tmp_path) -> None:
    db = Database(tmp_path / "wechat.db")
    await db.initialize()

    async with db.connect() as conn:
        content_repo = ArticleContentRepository(conn)
        with pytest.raises(LookupError):
            await content_repo.mark_success(
                article_id=1,
                content_html="irrelevant",
                content_hash="hash",
                markdown_path="articles/1/content.md",
                text_path="articles/1/content.txt",
            )
        with pytest.raises(LookupError):
            await content_repo.mark_failed(article_id=1, error_msg="missing")


@pytest.mark.asyncio
async def test_article_content_repository_enforces_article_foreign_key(tmp_path) -> None:
    db = Database(tmp_path / "wechat.db")
    await db.initialize()

    async with db.connect() as conn:
        content_repo = ArticleContentRepository(conn)
        with pytest.raises(IntegrityError):
            await content_repo.create_pending(
                article_id=999,
                source_url="https://mp.weixin.qq.com/s/missing",
            )
