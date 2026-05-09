import asyncio
import logging
from pathlib import Path

import anyio
import pytest
from typer.testing import CliRunner

import wechat_mp_scraper.cli as cli_module
from wechat_mp_scraper.auth.login import LoginSessionContext
from wechat_mp_scraper.auth.session import SessionState, SessionStore
from wechat_mp_scraper.wechat_mp.client import MissingSessionError, SessionExpiredError
from wechat_mp_scraper.config import Settings
from wechat_mp_scraper.db.database import Database
from wechat_mp_scraper.db.repositories.article_content_repo import ArticleContentRepository
from wechat_mp_scraper.db.repositories.article_repo import ArticleRepository
from wechat_mp_scraper.db.repositories.task_repo import TaskRepository
from wechat_mp_scraper.db.repositories.wechat_account_repo import WechatAccountRepository
from wechat_mp_scraper.models.account import AccountSearchItem, AccountSearchResponse
from wechat_mp_scraper.models.article import ArticleListItem, ArticleListResponse


def _make_settings(tmp_path: Path) -> Settings:
    return Settings(data_dir=tmp_path, notifications={"backend": None})


async def _async_create_wechat_account(settings: Settings) -> int:
    database = Database(settings.database_path)
    await database.initialize()
    async with database.connect() as conn:
        return await WechatAccountRepository(conn).create(
            name="测试账号",
            session_file="sessions/account-1.json",
        )


async def _async_insert_task(settings: Settings, name: str, fakeid: str, cron_expr: str) -> int:
    database = Database(settings.database_path)
    await database.initialize()
    async with database.connect() as conn:
        account_id = await WechatAccountRepository(conn).create(
            name="测试账号",
            session_file="sessions/account-1.json",
        )
        repo = TaskRepository(conn)
        return await repo.create(wechat_account_id=account_id, name=name, fakeid=fakeid, cron_expr=cron_expr)


def _insert_task(
    settings: Settings, *, name: str, fakeid: str, cron_expr: str
) -> int:
    return anyio.run(_async_insert_task, settings, name, fakeid, cron_expr)


async def _async_list_tasks(settings: Settings) -> list[dict[str, object]]:
    database = Database(settings.database_path)
    await database.initialize()
    async with database.connect() as conn:
        repo = TaskRepository(conn)
        return await repo.list_tasks()


def _list_tasks_from_db(settings: Settings) -> list[dict[str, object]]:
    return anyio.run(_async_list_tasks, settings)


async def _async_pause_task(settings: Settings, task_id: int, reason: str | None = None) -> None:
    database = Database(settings.database_path)
    await database.initialize()
    async with database.connect() as conn:
        repo = TaskRepository(conn)
        await repo.pause(task_id, reason)


def _pause_task_in_db(settings: Settings, task_id: int, reason: str | None = None) -> None:
    return anyio.run(_async_pause_task, settings, task_id, reason)


async def _async_insert_article(
    settings: Settings,
    task_id: int,
    fakeid: str,
    url: str,
) -> dict[str, object]:
    database = Database(settings.database_path)
    await database.initialize()
    async with database.connect() as conn:
        repo = ArticleRepository(conn)
        inserted = await repo.insert_many(
            task_id=task_id,
            fakeid=fakeid,
            articles=[
                {
                    "title": f"article-{url.rsplit('/', 1)[-1]}",
                    "url": url,
                    "publish_time": 1775641485,
                    "raw_json": f'{{"url":"{url}"}}',
                }
            ],
        )
        return inserted[0]


def _insert_article(
    settings: Settings,
    *,
    task_id: int,
    fakeid: str,
    url: str,
) -> dict[str, object]:
    return anyio.run(_async_insert_article, settings, task_id, fakeid, url)


async def _async_create_article_content(
    settings: Settings,
    article_id: int,
    source_url: str,
    mark_failed: bool = False,
) -> None:
    database = Database(settings.database_path)
    await database.initialize()
    async with database.connect() as conn:
        repo = ArticleContentRepository(conn)
        await repo.create_pending(article_id=article_id, source_url=source_url)
        if mark_failed:
            await repo.mark_failed(article_id=article_id, error_msg="boom")


def _create_article_content(
    settings: Settings,
    *,
    article_id: int,
    source_url: str,
    mark_failed: bool = False,
) -> None:
    anyio.run(_async_create_article_content, settings, article_id, source_url, mark_failed)


def test_settings_default_to_local_data_dir(tmp_path: Path) -> None:
    settings = _make_settings(tmp_path)

    assert settings.data_dir == tmp_path
    assert settings.session_file == tmp_path / "session.json"
    assert settings.database_path == tmp_path / "wechat_mp.db"


def test_login_command_saves_session(monkeypatch, tmp_path: Path) -> None:
    settings = _make_settings(tmp_path)
    rendered_payloads: list[bytes] = []

    class FakeLoginClient:
        def __init__(self, *, user_agent: str) -> None:
            self.user_agent = user_agent

        async def prepare_qrcode_login(self) -> LoginSessionContext:
            return LoginSessionContext(
                session_id="sid-1",
                fingerprint="fp-1",
                qrcode_url="https://example.com/qr",
                cookies={"uuid": "uuid-1"},
            )

        async def fetch_qrcode_image(self, context: LoginSessionContext) -> bytes:
            assert context.qrcode_url == "https://example.com/qr"
            return b"fake-image-bytes"

        async def wait_for_confirmation(
            self,
            context: LoginSessionContext,
            *,
            timeout_seconds: float = 180.0,
            poll_interval_seconds: float = 1.5,
        ) -> SessionState:
            return SessionState(
                token="960761407",
                cookies={"bizuin": "1", "slave_user": "gh_demo"},
                user_agent=self.user_agent,
            )

        async def close(self) -> None:
            return None

    monkeypatch.setattr(cli_module, "Settings", lambda: settings)
    monkeypatch.setattr(cli_module, "WechatMpLoginClient", FakeLoginClient)
    monkeypatch.setattr(
        cli_module,
        "render_qrcode_ascii",
        lambda data: rendered_payloads.append(data) or "QR-CODE",
    )

    result = CliRunner().invoke(cli_module.app, ["login"])

    assert result.exit_code == 0
    assert "QR-CODE" in result.stdout
    assert "Session saved to" in result.stdout
    assert rendered_payloads == [b"fake-image-bytes"]

    saved = SessionStore(tmp_path / "session.json").load()
    assert saved is not None
    assert saved.token == "960761407"


def test_account_search_command_prints_results(monkeypatch, tmp_path: Path) -> None:
    settings = _make_settings(tmp_path)
    SessionStore(settings.session_file).save(
        SessionState(
            token="960761407",
            cookies={"bizuin": "1", "slave_user": "gh_demo"},
            user_agent="ua",
        )
    )

    async def fake_search(keyword: str) -> AccountSearchResponse:
        assert keyword == "reqable"
        return AccountSearchResponse(
            total=1,
            items=[
                AccountSearchItem(
                    fakeid="Mzk0ODcxODM2Mg==",
                    nickname="Reqable",
                    alias=None,
                    round_head_img="http://mmbiz.qpic.cn/example.png",
                    service_type=1,
                    signature="Reqable signature",
                    username=None,
                    verify_status=2,
                    raw={"fakeid": "Mzk0ODcxODM2Mg=="},
                )
            ],
        )

    monkeypatch.setattr(cli_module, "Settings", lambda: settings)
    monkeypatch.setattr(cli_module, "_search_accounts", fake_search)

    result = CliRunner().invoke(cli_module.app, ["account", "search", "reqable"])

    assert result.exit_code == 0
    assert "fakeid: Mzk0ODcxODM2Mg==" in result.stdout
    assert "nickname: Reqable" in result.stdout
    assert "alias: 未设置" in result.stdout
    assert "signature: Reqable signature" in result.stdout


def test_account_search_command_requires_login(monkeypatch, tmp_path: Path) -> None:
    settings = _make_settings(tmp_path)
    monkeypatch.setattr(cli_module, "Settings", lambda: settings)

    result = CliRunner().invoke(cli_module.app, ["account", "search", "reqable"])

    assert result.exit_code == 1
    assert "run `uv run scraper login` first" in result.stdout


def test_article_list_command_prints_results(monkeypatch, tmp_path: Path) -> None:
    settings = _make_settings(tmp_path)
    SessionStore(settings.session_file).save(
        SessionState(
            token="960761407",
            cookies={"bizuin": "1", "slave_user": "gh_demo"},
            user_agent="ua",
        )
    )

    async def fake_list(fakeid: str, begin: int, count: int) -> ArticleListResponse:
        assert fakeid == "Mzk0ODcxODM2Mg=="
        assert begin == 0
        assert count == 5
        return ArticleListResponse(
            total_count=58,
            publish_count=1,
            masssend_count=57,
            items=[
                ArticleListItem(
                    aid="2247484361_1",
                    title="Reqable v3.1 新功能预览 - 接口文档",
                    url="https://mp.weixin.qq.com/s/nMlPM1og_KEW0HiI5yQ2_Q",
                    digest="大家好，我们近期完成了3.1版本一个主要功能：接口文档。",
                    cover="https://mmbiz.qpic.cn/example.jpeg",
                    publish_time=1775641485,
                    appmsgid=2247484361,
                    itemidx=1,
                    author_name="MegatronKing",
                    raw={"aid": "2247484361_1"},
                )
            ],
        )

    monkeypatch.setattr(cli_module, "Settings", lambda: settings)
    monkeypatch.setattr(cli_module, "_list_articles", fake_list)

    result = CliRunner().invoke(
        cli_module.app,
        ["article", "list", "Mzk0ODcxODM2Mg=="],
    )

    assert result.exit_code == 0
    assert "total_count: 58" in result.stdout
    assert "title: Reqable v3.1 新功能预览 - 接口文档" in result.stdout
    assert "url: https://mp.weixin.qq.com/s/nMlPM1og_KEW0HiI5yQ2_Q" in result.stdout
    assert "aid: 2247484361_1" in result.stdout


def test_article_list_command_requires_login(monkeypatch, tmp_path: Path) -> None:
    settings = _make_settings(tmp_path)
    monkeypatch.setattr(cli_module, "Settings", lambda: settings)

    result = CliRunner().invoke(
        cli_module.app,
        ["article", "list", "Mzk0ODcxODM2Mg=="],
    )

    assert result.exit_code == 1
    assert "run `uv run scraper login` first" in result.stdout


def test_task_add_command_creates_task(monkeypatch, tmp_path: Path) -> None:
    settings = _make_settings(tmp_path)
    monkeypatch.setattr(cli_module, "Settings", lambda: settings)
    anyio.run(_async_create_wechat_account, settings)

    result = CliRunner().invoke(
        cli_module.app,
        [
            "task",
            "add",
            "--fakeid",
            "MzA3NzQxODM2Mg==",
            "--name",
            "reqable-daily",
            "--cron",
            "0 */2 * * *",
            "--wechat-account-id",
            "1",
        ],
    )

    assert result.exit_code == 0
    assert "created task: 1" in result.stdout

    rows = _list_tasks_from_db(settings)
    assert len(rows) == 1
    assert rows[0]["name"] == "reqable-daily"


def test_task_add_invalid_cron(monkeypatch, tmp_path: Path) -> None:
    settings = _make_settings(tmp_path)
    monkeypatch.setattr(cli_module, "Settings", lambda: settings)
    anyio.run(_async_create_wechat_account, settings)

    result = CliRunner().invoke(
        cli_module.app,
        [
            "task",
            "add",
            "--fakeid",
            "MzA3NzQxODM2Mg==",
            "--name",
            "invalid",
            "--cron",
            "invalid",
            "--wechat-account-id",
            "1",
        ],
    )

    assert result.exit_code == 1
    assert "invalid cron expression" in result.stdout


def test_task_list_command_prints_rows(monkeypatch, tmp_path: Path) -> None:
    settings = _make_settings(tmp_path)
    first_id = _insert_task(
        settings,
        name="reqable-daily",
        fakeid="MzA3NzQxODM2Mg==",
        cron_expr="0 */2 * * *",
    )
    second_id = _insert_task(
        settings,
        name="reqable-weekly",
        fakeid="MzA3NzQxODM2Mg==",
        cron_expr="0 0 * * 0",
    )

    monkeypatch.setattr(cli_module, "Settings", lambda: settings)
    result = CliRunner().invoke(cli_module.app, ["task", "list"])

    assert result.exit_code == 0
    assert f"id: {first_id}" in result.stdout
    assert f"id: {second_id}" in result.stdout
    assert "name: reqable-daily" in result.stdout
    assert "name: reqable-weekly" in result.stdout
    assert "status: -" in result.stdout


def test_task_pause_command_updates_task(monkeypatch, tmp_path: Path) -> None:
    settings = _make_settings(tmp_path)
    task_id = _insert_task(
        settings,
        name="reqable-daily",
        fakeid="MzA3NzQxODM2Mg==",
        cron_expr="0 */2 * * *",
    )

    monkeypatch.setattr(cli_module, "Settings", lambda: settings)
    result = CliRunner().invoke(cli_module.app, ["task", "pause", str(task_id)])

    assert result.exit_code == 0
    assert f"paused task: {task_id}" in result.stdout

    rows = _list_tasks_from_db(settings)
    assert rows[0]["enabled"] == 0
    assert rows[0]["paused_reason"] == "manual"


def test_task_pause_not_found(monkeypatch, tmp_path: Path) -> None:
    settings = _make_settings(tmp_path)
    monkeypatch.setattr(cli_module, "Settings", lambda: settings)

    result = CliRunner().invoke(cli_module.app, ["task", "pause", "99"])

    assert result.exit_code == 1
    assert "task not found: 99" in result.stdout


def test_task_resume_command_updates_task(monkeypatch, tmp_path: Path) -> None:
    settings = _make_settings(tmp_path)
    task_id = _insert_task(
        settings,
        name="reqable-daily",
        fakeid="MzA3NzQxODM2Mg==",
        cron_expr="0 */2 * * *",
    )
    _pause_task_in_db(settings, task_id, reason="setup")

    monkeypatch.setattr(cli_module, "Settings", lambda: settings)
    result = CliRunner().invoke(cli_module.app, ["task", "resume", str(task_id)])

    assert result.exit_code == 0
    assert f"resumed task: {task_id}" in result.stdout

    rows = _list_tasks_from_db(settings)
    assert rows[0]["enabled"] == 1
    assert rows[0]["paused_reason"] is None


def test_task_resume_not_found(monkeypatch, tmp_path: Path) -> None:
    settings = _make_settings(tmp_path)
    monkeypatch.setattr(cli_module, "Settings", lambda: settings)

    result = CliRunner().invoke(cli_module.app, ["task", "resume", "42"])

    assert result.exit_code == 1
    assert "task not found: 42" in result.stdout


def test_scheduler_start_command_runs(monkeypatch) -> None:
    called = False

    async def fake_start() -> None:
        nonlocal called
        called = True
        return None

    monkeypatch.setattr(cli_module, "_start_scheduler", fake_start)
    result = CliRunner().invoke(cli_module.app, ["scheduler", "start"])

    assert result.exit_code == 0
    assert called


def test_scheduler_start_command_configures_logging(monkeypatch) -> None:
    calls: list[dict[str, object]] = []

    async def fake_start() -> None:
        return None

    def fake_basic_config(**kwargs) -> None:
        calls.append(kwargs)

    monkeypatch.setattr(cli_module, "_start_scheduler", fake_start)
    monkeypatch.setattr(cli_module.logging, "basicConfig", fake_basic_config)

    result = CliRunner().invoke(cli_module.app, ["scheduler", "start"])

    assert result.exit_code == 0
    assert calls == [
        {
            "level": logging.INFO,
            "format": "%(asctime)s %(levelname)s %(name)s: %(message)s",
            "force": True,
        }
    ]


@pytest.mark.asyncio
async def test_start_scheduler_blocks_until_cancel(monkeypatch) -> None:
    start_called = False
    shutdown_called = False
    context_closed = False
    messages: list[str] = []

    class FakeScheduler:
        def __init__(self) -> None:
            self.running = True

        def shutdown(self, *, wait: bool) -> None:
            nonlocal shutdown_called
            shutdown_called = True
            self.running = False

    class FakeEngine:
        def __init__(self) -> None:
            self.scheduler = FakeScheduler()

        async def start(self) -> None:
            nonlocal start_called
            start_called = True

    class FakeContext:
        async def __aenter__(self):
            return FakeEngine()

        async def __aexit__(self, exc_type, exc_value, traceback) -> None:
            nonlocal context_closed
            context_closed = True

    monkeypatch.setattr(cli_module, "_build_scheduler_engine", lambda: FakeContext())
    monkeypatch.setattr(cli_module.typer, "echo", messages.append)
    task = asyncio.create_task(cli_module._start_scheduler())
    await asyncio.sleep(0.01)
    assert start_called
    assert not task.done()
    assert messages == ["scheduler started"]
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert shutdown_called
    assert context_closed


@pytest.mark.asyncio
async def test_start_scheduler_preserves_start_error(monkeypatch) -> None:
    context_closed = False

    class FakeScheduler:
        def __init__(self) -> None:
            self.running = False

        def shutdown(self, *, wait: bool) -> None:
            raise AssertionError("shutdown should not run when start fails")

    class FakeEngine:
        def __init__(self) -> None:
            self.scheduler = FakeScheduler()

        async def start(self) -> None:
            raise RuntimeError("boom")

    class FakeContext:
        async def __aenter__(self):
            return FakeEngine()

        async def __aexit__(self, exc_type, exc_value, traceback) -> None:
            nonlocal context_closed
            context_closed = True

    monkeypatch.setattr(cli_module, "_build_scheduler_engine", lambda: FakeContext())

    with pytest.raises(RuntimeError, match="boom"):
        await cli_module._start_scheduler()

    assert context_closed


@pytest.mark.asyncio
async def test_build_scheduler_engine_reads_tasks_created_after_engine_start(
    monkeypatch,
    tmp_path: Path,
) -> None:
    settings = _make_settings(tmp_path)
    monkeypatch.setattr(cli_module, "Settings", lambda: settings)

    async with cli_module._build_scheduler_engine() as engine:
        task_id = await _async_insert_task(
            settings,
            name="ikanxue",
            fakeid="MjM5NTc2MDYxMw==",
            cron_expr="*/2 * * * *",
        )

        await engine.load_jobs()

        assert engine.scheduler.get_job(f"task-{task_id}") is not None


@pytest.mark.asyncio
async def test_build_scheduler_engine_does_not_keep_database_connection_open(
    monkeypatch,
    tmp_path: Path,
) -> None:
    settings = _make_settings(tmp_path)
    open_connections = 0

    class FakeDatabase:
        def __init__(self, database_path: Path) -> None:
            self.database_path = database_path

        async def initialize(self) -> None:
            return None

        def connect(self):
            class FakeConnectionContext:
                async def __aenter__(self_inner):
                    nonlocal open_connections
                    open_connections += 1
                    return object()

                async def __aexit__(self_inner, exc_type, exc_value, traceback) -> None:
                    nonlocal open_connections
                    open_connections -= 1

            return FakeConnectionContext()

    async def fake_bootstrap_default_notification_rules(**kwargs) -> None:
        del kwargs

    class FakeNotificationDispatcher:
        def __init__(self, **kwargs) -> None:
            del kwargs

    monkeypatch.setattr(cli_module, "Settings", lambda: settings)
    monkeypatch.setattr(cli_module, "Database", FakeDatabase)
    monkeypatch.setattr(
        cli_module,
        "bootstrap_default_notification_rules",
        fake_bootstrap_default_notification_rules,
    )
    monkeypatch.setattr(cli_module, "NotificationDispatcher", FakeNotificationDispatcher)

    async with cli_module._build_scheduler_engine():
        assert open_connections == 0


def test_task_run_command_executes_once(monkeypatch) -> None:
    async def fake_run_task(task_id: int) -> dict[str, int | str]:
        assert task_id == 7
        return {"status": "success", "new_count": 2}

    monkeypatch.setattr(cli_module, "_run_task_now", fake_run_task)
    result = CliRunner().invoke(cli_module.app, ["task", "run", "7"])

    assert result.exit_code == 0
    assert "status: success" in result.stdout
    assert "new_count: 2" in result.stdout


def test_content_fetch_command_prints_success(monkeypatch) -> None:
    async def fake_fetch(article_id: int) -> dict[str, object]:
        assert article_id == 7
        return {
            "status": "success",
            "article_id": 7,
            "markdown_path": "articles/7/content.md",
            "text_path": "articles/7/content.txt",
        }

    monkeypatch.setattr(cli_module, "_fetch_article_content_once", fake_fetch)

    result = CliRunner().invoke(
        cli_module.app,
        ["content", "fetch", "--article-id", "7"],
    )

    assert result.exit_code == 0
    assert "status: success" in result.stdout
    assert "markdown_path: articles/7/content.md" in result.stdout
    assert "text_path: articles/7/content.txt" in result.stdout


def test_content_fetch_command_requires_login(monkeypatch) -> None:
    async def fake_fetch(article_id: int) -> dict[str, object]:
        raise MissingSessionError("login session not found")

    monkeypatch.setattr(cli_module, "_fetch_article_content_once", fake_fetch)

    result = CliRunner().invoke(
        cli_module.app,
        ["content", "fetch", "--article-id", "7"],
    )

    assert result.exit_code == 1
    assert "run `uv run scraper login` first" in result.stdout


def test_content_fetch_command_prints_failed_result(monkeypatch) -> None:
    async def fake_fetch(article_id: int) -> dict[str, object]:
        return {
            "status": "failed",
            "article_id": article_id,
            "error": "boom failed",
        }

    monkeypatch.setattr(cli_module, "_fetch_article_content_once", fake_fetch)

    result = CliRunner().invoke(
        cli_module.app,
        ["content", "fetch", "--article-id", "8"],
    )

    assert result.exit_code == 0
    assert "status: failed" in result.stdout
    assert "error: boom failed" in result.stdout


def test_content_notify_command_prints_success(monkeypatch) -> None:
    async def fake_notify(article_id: int, body_format: str) -> dict[str, object]:
        assert article_id == 20
        assert body_format == "markdown"
        return {"status": "success", "title": "Reqable", "format": "markdown"}

    monkeypatch.setattr(cli_module, "_push_article_content_notification", fake_notify)

    result = CliRunner().invoke(
        cli_module.app,
        ["content", "notify", "--article-id", "20", "--format", "markdown"],
    )

    assert result.exit_code == 0
    assert "status: success" in result.stdout
    assert "format: markdown" in result.stdout


def test_content_fetch_pending_command_prints_summary(monkeypatch) -> None:
    async def fake_fetch_pending(task_id: int) -> dict[str, int]:
        assert task_id == 11
        return {"success": 2, "failed": 1, "skipped": 3}

    monkeypatch.setattr(cli_module, "_fetch_pending_article_contents", fake_fetch_pending)

    result = CliRunner().invoke(
        cli_module.app,
        ["content", "fetch-pending", "--task-id", "11"],
    )

    assert result.exit_code == 0
    assert "success: 2" in result.stdout
    assert "failed: 1" in result.stdout
    assert "skipped: 3" in result.stdout


def test_content_fetch_failed_command_reports_session_expired(monkeypatch) -> None:
    async def fake_fetch_failed(task_id: int) -> dict[str, int]:
        raise SessionExpiredError("session expired")

    monkeypatch.setattr(cli_module, "_fetch_failed_article_contents", fake_fetch_failed)

    result = CliRunner().invoke(
        cli_module.app,
        ["content", "fetch-failed", "--task-id", "9"],
    )

    assert result.exit_code == 1
    assert "login session expired, run `uv run scraper login` first" in result.stdout


@pytest.mark.asyncio
async def test_fetch_article_content_once_reads_article_and_calls_service(
    monkeypatch, tmp_path: Path
) -> None:
    settings = _make_settings(tmp_path)
    task_id = await _async_insert_task(
        settings,
        name="reqable-daily",
        fakeid="MzA3NzQxODM2Mg==",
        cron_expr="0 */2 * * *",
    )
    article = await _async_insert_article(
        settings,
        task_id=task_id,
        fakeid="MzA3NzQxODM2Mg==",
        url="https://mp.weixin.qq.com/s/abc",
    )
    calls: list[tuple[int, str]] = []

    class FakeService:
        async def fetch_one(self, *, article_id: int, source_url: str) -> dict[str, object]:
            calls.append((article_id, source_url))
            return {
                "status": "success",
                "article_id": article_id,
                "markdown_path": f"articles/{article_id}/content.md",
                "text_path": f"articles/{article_id}/content.txt",
            }

    class FakeContext:
        async def __aenter__(self):
            return FakeService()

        async def __aexit__(self, exc_type, exc_value, traceback) -> None:
            return None

    monkeypatch.setattr(cli_module, "Settings", lambda: settings)
    monkeypatch.setattr(cli_module, "_build_article_content_service", lambda **kwargs: FakeContext())

    result = await cli_module._fetch_article_content_once(int(article["id"]))

    assert result["status"] == "success"
    assert calls == [(int(article["id"]), "https://mp.weixin.qq.com/s/abc")]


@pytest.mark.asyncio
async def test_fetch_pending_article_contents_filters_by_task_and_summarizes(
    monkeypatch, tmp_path: Path
) -> None:
    settings = _make_settings(tmp_path)
    task_a = await _async_insert_task(
        settings,
        name="task-a",
        fakeid="MzA3NzQxODM2Mg==",
        cron_expr="0 */2 * * *",
    )
    task_b = await _async_insert_task(
        settings,
        name="task-b",
        fakeid="MzA3NzQxODM2Mg==",
        cron_expr="0 */2 * * *",
    )
    article_a1 = await _async_insert_article(
        settings,
        task_id=task_a,
        fakeid="MzA3NzQxODM2Mg==",
        url="https://mp.weixin.qq.com/s/a1",
    )
    article_a2 = await _async_insert_article(
        settings,
        task_id=task_a,
        fakeid="MzA3NzQxODM2Mg==",
        url="https://mp.weixin.qq.com/s/a2",
    )
    article_b1 = await _async_insert_article(
        settings,
        task_id=task_b,
        fakeid="MzA3NzQxODM2Mg==",
        url="https://mp.weixin.qq.com/s/b1",
    )
    await _async_create_article_content(
        settings,
        article_id=int(article_a1["id"]),
        source_url=article_a1["url"],
    )
    await _async_create_article_content(
        settings,
        article_id=int(article_a2["id"]),
        source_url=article_a2["url"],
    )
    await _async_create_article_content(
        settings,
        article_id=int(article_b1["id"]),
        source_url=article_b1["url"],
        mark_failed=True,
    )
    calls: list[tuple[int, str]] = []

    class FakeService:
        async def fetch_one(self, *, article_id: int, source_url: str) -> dict[str, object]:
            calls.append((article_id, source_url))
            if source_url.endswith("/a2"):
                return {
                    "status": "failed",
                    "article_id": article_id,
                    "error": "boom failed",
                }
            return {
                "status": "success",
                "article_id": article_id,
                "markdown_path": f"articles/{article_id}/content.md",
                "text_path": f"articles/{article_id}/content.txt",
            }

    class FakeContext:
        async def __aenter__(self):
            return FakeService()

        async def __aexit__(self, exc_type, exc_value, traceback) -> None:
            return None

    monkeypatch.setattr(cli_module, "Settings", lambda: settings)
    monkeypatch.setattr(cli_module, "_build_article_content_service", lambda **kwargs: FakeContext())

    result = await cli_module._fetch_pending_article_contents(task_a)

    assert result == {"success": 1, "failed": 1, "skipped": 0}
    assert calls == [
        (int(article_a1["id"]), "https://mp.weixin.qq.com/s/a1"),
        (int(article_a2["id"]), "https://mp.weixin.qq.com/s/a2"),
    ]


@pytest.mark.asyncio
async def test_push_article_content_notification_reads_markdown_file_and_sends(
    monkeypatch, tmp_path: Path
) -> None:
    settings = _make_settings(tmp_path)
    task_id = await _async_insert_task(
        settings,
        name="reqable-daily",
        fakeid="Mzk0ODcxODM2Mg==",
        cron_expr="0 */2 * * *",
    )
    article = await _async_insert_article(
        settings,
        task_id=task_id,
        fakeid="Mzk0ODcxODM2Mg==",
        url="https://mp.weixin.qq.com/s/abc",
    )
    article_id = int(article["id"])
    article_dir = settings.article_output_dir / str(article_id)
    article_dir.mkdir(parents=True, exist_ok=True)
    (article_dir / "content.md").write_text("# Hello", encoding="utf-8")
    (article_dir / "content.txt").write_text("Hello", encoding="utf-8")

    database = Database(settings.database_path)
    await database.initialize()
    async with database.connect() as conn:
        repo = ArticleContentRepository(conn)
        await repo.create_pending(article_id=article_id, source_url=article["url"])
        await repo.mark_success(
            article_id=article_id,
            content_html="<div id='js_content'><p>Hello</p></div>",
            content_hash="hash",
            markdown_path=f"articles/{article_id}/content.md",
            text_path=f"articles/{article_id}/content.txt",
        )

    sent_messages = []

    class FakeNotifier:
        async def send(self, message) -> None:
            sent_messages.append(message)

        async def close(self) -> None:
            return None

    monkeypatch.setattr(cli_module, "Settings", lambda: settings)
    monkeypatch.setattr(cli_module, "create_notifier", lambda settings: FakeNotifier())

    result = await cli_module._push_article_content_notification(article_id, "markdown")

    assert result == {"status": "success", "title": article["title"], "format": "markdown"}
    assert len(sent_messages) == 1
    assert sent_messages[0].body == "# Hello"
    assert sent_messages[0].markdown is True


@pytest.mark.asyncio
async def test_push_article_content_notification_fetches_when_content_missing(
    monkeypatch, tmp_path: Path
) -> None:
    settings = _make_settings(tmp_path)
    task_id = await _async_insert_task(
        settings,
        name="reqable-daily",
        fakeid="Mzk0ODcxODM2Mg==",
        cron_expr="0 */2 * * *",
    )
    article = await _async_insert_article(
        settings,
        task_id=task_id,
        fakeid="Mzk0ODcxODM2Mg==",
        url="https://mp.weixin.qq.com/s/def",
    )
    article_id = int(article["id"])
    fetch_calls = []

    async def fake_fetch_once(target_article_id: int) -> dict[str, object]:
        fetch_calls.append(target_article_id)
        article_dir = settings.article_output_dir / str(target_article_id)
        article_dir.mkdir(parents=True, exist_ok=True)
        (article_dir / "content.md").write_text("# Auto", encoding="utf-8")
        (article_dir / "content.txt").write_text("Auto", encoding="utf-8")
        database = Database(settings.database_path)
        await database.initialize()
        async with database.connect() as conn:
            repo = ArticleContentRepository(conn)
            await repo.create_pending(article_id=target_article_id, source_url=article["url"])
            await repo.mark_success(
                article_id=target_article_id,
                content_html="<div id='js_content'><p>Auto</p></div>",
                content_hash="hash",
                markdown_path=f"articles/{target_article_id}/content.md",
                text_path=f"articles/{target_article_id}/content.txt",
            )
        return {"status": "success"}

    sent_messages = []

    class FakeNotifier:
        async def send(self, message) -> None:
            sent_messages.append(message)

        async def close(self) -> None:
            return None

    monkeypatch.setattr(cli_module, "Settings", lambda: settings)
    monkeypatch.setattr(cli_module, "_fetch_article_content_once", fake_fetch_once)
    monkeypatch.setattr(cli_module, "create_notifier", lambda settings: FakeNotifier())

    result = await cli_module._push_article_content_notification(article_id, "txt")

    assert result == {"status": "success", "title": article["title"], "format": "txt"}
    assert fetch_calls == [article_id]
    assert len(sent_messages) == 1
    assert sent_messages[0].body == "Auto"
    assert sent_messages[0].markdown is False


@pytest.mark.asyncio
async def test_run_task_now_injects_notification_repository(monkeypatch, tmp_path: Path) -> None:
    settings = _make_settings(tmp_path)
    captured_kwargs: dict[str, object] = {}

    class FakeExecutionService:
        def __init__(self, **kwargs) -> None:
            captured_kwargs.update(kwargs)
            self.kwargs = kwargs
            assert kwargs["article_content_service"] == "content-service"

        async def run_task(self, task_id: int) -> dict[str, int | str]:
            assert task_id == 7
            return {"status": "success", "new_count": 0}

    class FakeContentServiceContext:
        async def __aenter__(self):
            return "content-service"

        async def __aexit__(self, exc_type, exc_value, traceback) -> None:
            return None

    monkeypatch.setattr(cli_module, "Settings", lambda: settings)
    monkeypatch.setattr(cli_module, "TaskExecutionService", FakeExecutionService)
    monkeypatch.setattr(
        cli_module,
        "_build_article_content_service",
        lambda **kwargs: FakeContentServiceContext(),
    )

    result = await cli_module._run_task_now(7)

    assert result == {"status": "success", "new_count": 0}
    assert captured_kwargs["notification_event_sink"].__class__.__name__ == "NotificationRepository"


@pytest.mark.asyncio
async def test_fetch_articles_for_task_fetches_first_page_only(monkeypatch, tmp_path: Path) -> None:
    settings = _make_settings(tmp_path)
    calls: list[tuple[str, int, int]] = []
    closed = False

    class FakeClient:
        async def close(self) -> None:
            nonlocal closed
            closed = True

    async def fake_list_articles(client, *, fakeid: str, begin: int, count: int):
        calls.append((fakeid, begin, count))
        return ArticleListResponse(
            total_count=3,
            publish_count=3,
            masssend_count=0,
            items=[
                ArticleListItem(
                    aid="10001_1",
                    title="A",
                    url="https://mp.weixin.qq.com/s/a",
                    digest="digest-a",
                    cover="https://mmbiz.qpic.cn/a.jpg",
                    publish_time=1775641485,
                    appmsgid=10001,
                    itemidx=1,
                    author_name="Reqable",
                    raw={"aid": "10001_1"},
                )
            ],
        )

    monkeypatch.setattr(cli_module, "Settings", lambda: settings)
    monkeypatch.setattr(
        cli_module.ApiClient,
        "from_session_file",
        classmethod(lambda cls, *, store_path: FakeClient()),
    )
    monkeypatch.setattr(cli_module, "list_articles", fake_list_articles)

    class FakeAccountRepo:
        async def get(self, account_id: int) -> dict[str, object]:
            assert account_id == 1
            return {"session_file": "sessions/account-1.json"}

    result = await cli_module._fetch_articles_for_task(
        "MzA3NzQxODM2Mg==",
        wechat_account_id=1,
        account_repo=FakeAccountRepo(),
        settings=settings,
    )

    assert [item["url"] for item in result] == ["https://mp.weixin.qq.com/s/a"]
    assert calls == [("MzA3NzQxODM2Mg==", 0, 20)]
    assert closed
