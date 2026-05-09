from pathlib import Path
import sys
from datetime import datetime

import anyio

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from wechat_mp_scraper.config import Settings
from wechat_mp_scraper.db.database import Database
from wechat_mp_scraper.db.repositories.wechat_account_repo import WechatAccountRepository
from web_api_helpers import authenticated_client, make_test_settings
from wechat_mp_scraper.services import task_service as task_service_module


async def _seed_task_article_data(settings: Settings) -> None:
    database = Database(settings.database_path)
    await database.initialize()
    async with database.connect() as conn:
        account_id = await WechatAccountRepository(conn).create(
            name="测试账号",
            session_file="sessions/account-1.json",
        )
        await conn.execute(
            """
            INSERT INTO scheduled_tasks(
                id, wechat_account_id, name, fakeid, account_name, account_alias, cron_expr, enabled, paused_reason, last_run_at, last_status, last_error
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                7,
                account_id,
                "reqable-daily",
                "Mzk0ODcxODM2Mg==",
                "Reqable",
                "reqable",
                "0 */2 * * *",
                1,
                None,
                "2026-04-10 08:00:00",
                "success",
                None,
            ),
        )
        await conn.execute(
            """
            INSERT INTO task_runs(id, task_id, status, new_count, error_msg, started_at, ended_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                11,
                7,
                "success",
                2,
                None,
                "2026-04-10 08:00:00",
                "2026-04-10 08:01:00",
            ),
        )
        await conn.execute(
            """
            INSERT INTO task_runs(id, task_id, status, new_count, error_msg, started_at, ended_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                12,
                7,
                "failed",
                0,
                "session expired",
                "2026-04-09 08:00:00",
                "2026-04-09 08:01:00",
            ),
        )
        await conn.execute(
            """
            INSERT INTO articles(
                id, task_id, fakeid, title, url, cover, digest, publish_time, author_name, appmsgid, aid, itemidx, raw_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                20,
                7,
                "Mzk0ODcxODM2Mg==",
                "Reqable v3.1",
                "https://mp.weixin.qq.com/s/example-1",
                "https://example.com/cover-1.png",
                "first article",
                1712736000,
                "Reqable",
                101,
                "aid-101",
                1,
                '{"title":"Reqable v3.1"}',
            ),
        )
        await conn.execute(
            """
            INSERT INTO articles(
                id, task_id, fakeid, title, url, cover, digest, publish_time, author_name, appmsgid, aid, itemidx, raw_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                21,
                7,
                "Mzk0ODcxODM2Mg==",
                "Reqable v3.0",
                "https://mp.weixin.qq.com/s/example-2",
                "https://example.com/cover-2.png",
                "second article",
                1712649600,
                "Reqable",
                102,
                "aid-102",
                1,
                '{"title":"Reqable v3.0"}',
            ),
        )
        await conn.execute(
            """
            INSERT INTO article_contents(
                article_id, source_url, content_html, content_hash, fetch_status, markdown_path, text_path, fetched_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                20,
                "https://mp.weixin.qq.com/s/example-1",
                "<h1>Reqable v3.1</h1>",
                "hash-20",
                "success",
                "articles/20/content.md",
                "articles/20/content.txt",
                "2026-04-10 08:02:00",
            ),
        )


def _write_article_output_files(settings: Settings) -> None:
    markdown_path = settings.data_dir / "articles" / "20" / "content.md"
    text_path = settings.data_dir / "articles" / "20" / "content.txt"
    markdown_path.parent.mkdir(parents=True, exist_ok=True)
    markdown_path.write_text("# Reqable v3.1\n\nHello markdown.\n", encoding="utf-8")
    text_path.write_text("Reqable v3.1\n\nHello text.\n", encoding="utf-8")


def test_task_detail_endpoint_returns_task_row(tmp_path, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(
        task_service_module,
        "_default_now",
        lambda timezone: datetime.fromisoformat("2026-04-16T10:15:00+08:00"),
    )
    settings = make_test_settings(tmp_path)
    anyio.run(_seed_task_article_data, settings)
    _write_article_output_files(settings)
    client = authenticated_client()

    response = client.get("/api/v1/tasks/7")

    assert response.status_code == 200
    assert response.json() == {
        "id": 7,
        "wechatAccountId": 1,
        "name": "reqable-daily",
        "fakeid": "Mzk0ODcxODM2Mg==",
        "accountName": "Reqable",
        "accountAlias": "reqable",
        "cronExpr": "0 */2 * * *",
        "enabled": True,
        "pausedReason": None,
        "lastStatus": "success",
        "lastError": None,
        "lastRunAt": "2026-04-10T08:00:00",
        "nextRunAt": "2026-04-16T12:00:00+08:00",
    }


def test_task_runs_endpoint_returns_paginated_rows(tmp_path, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)
    settings = make_test_settings(tmp_path)
    anyio.run(_seed_task_article_data, settings)
    client = authenticated_client()

    response = client.get("/api/v1/tasks/7/runs?page=1&pageSize=1")

    assert response.status_code == 200
    assert response.json() == {
        "items": [
            {
                "id": 11,
                "taskId": 7,
                "status": "success",
                "newCount": 2,
                "errorMsg": None,
                "startedAt": "2026-04-10T08:00:00",
                "endedAt": "2026-04-10T08:01:00",
            }
        ],
        "page": 1,
        "pageSize": 1,
        "total": 2,
    }


def test_task_articles_endpoint_returns_paginated_rows(tmp_path, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)
    settings = make_test_settings(tmp_path)
    anyio.run(_seed_task_article_data, settings)
    client = authenticated_client()

    response = client.get("/api/v1/tasks/7/articles?page=1&pageSize=1")

    assert response.status_code == 200
    assert response.json() == {
        "items": [
            {
                "id": 20,
                "taskId": 7,
                "title": "Reqable v3.1",
                "url": "https://mp.weixin.qq.com/s/example-1",
                "publishTime": 1712736000,
                "digest": "first article",
                "cover": "https://example.com/cover-1.png",
                "authorName": "Reqable",
            }
        ],
        "page": 1,
        "pageSize": 1,
        "total": 2,
    }


def test_task_articles_endpoint_uses_fakeid_history_across_task_recreation(tmp_path, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)
    settings = make_test_settings(tmp_path)
    anyio.run(_seed_task_article_data, settings)

    async def _insert_recreated_task() -> None:
        database = Database(settings.database_path)
        async with database.connect() as conn:
            await conn.execute(
                """
                INSERT INTO scheduled_tasks(
                    id, wechat_account_id, name, fakeid, account_name, account_alias, cron_expr, enabled, paused_reason, last_run_at, last_status, last_error
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    8,
                    1,
                    "reqable-recreated",
                    "Mzk0ODcxODM2Mg==",
                    "Reqable",
                    "reqable",
                    "*/1 * * * *",
                    1,
                    None,
                    None,
                    None,
                    None,
                ),
            )

    anyio.run(_insert_recreated_task)
    client = authenticated_client()

    response = client.get("/api/v1/tasks/8/articles?page=1&pageSize=10")

    assert response.status_code == 200
    assert response.json() == {
        "items": [
            {
                "id": 20,
                "taskId": 7,
                "title": "Reqable v3.1",
                "url": "https://mp.weixin.qq.com/s/example-1",
                "publishTime": 1712736000,
                "digest": "first article",
                "cover": "https://example.com/cover-1.png",
                "authorName": "Reqable",
            },
            {
                "id": 21,
                "taskId": 7,
                "title": "Reqable v3.0",
                "url": "https://mp.weixin.qq.com/s/example-2",
                "publishTime": 1712649600,
                "digest": "second article",
                "cover": "https://example.com/cover-2.png",
                "authorName": "Reqable",
            },
        ],
        "page": 1,
        "pageSize": 10,
        "total": 2,
    }


def test_article_detail_endpoint_returns_row(tmp_path, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)
    settings = make_test_settings(tmp_path)
    anyio.run(_seed_task_article_data, settings)
    client = authenticated_client()

    response = client.get("/api/v1/articles/20")

    assert response.status_code == 200
    assert response.json() == {
        "id": 20,
        "taskId": 7,
        "title": "Reqable v3.1",
        "url": "https://mp.weixin.qq.com/s/example-1",
        "publishTime": 1712736000,
        "digest": "first article",
        "cover": "https://example.com/cover-1.png",
        "authorName": "Reqable",
    }


def test_article_content_endpoint_returns_markdown_and_text(tmp_path, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)
    settings = make_test_settings(tmp_path)
    anyio.run(_seed_task_article_data, settings)
    _write_article_output_files(settings)
    client = authenticated_client()

    response = client.get("/api/v1/articles/20/content")

    assert response.status_code == 200
    assert response.json() == {
        "status": "success",
        "markdown": "# Reqable v3.1\n\nHello markdown.\n",
        "text": "Reqable v3.1\n\nHello text.\n",
        "hasMarkdown": True,
        "hasText": True,
    }


def test_task_articles_returns_task_not_found_for_unknown_task(tmp_path, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)
    client = authenticated_client()

    response = client.get(
        "/api/v1/tasks/404/articles?page=1&pageSize=20",
        headers={"X-Trace-Id": "trace-task-404"},
    )

    assert response.status_code == 404
    assert response.json() == {
        "code": "task_not_found",
        "message": "task not found: 404",
        "traceId": "trace-task-404",
    }
