import anyio
import httpx
import logging
from datetime import datetime, timezone
from contextlib import asynccontextmanager
from typing import AsyncIterator, Awaitable, Callable, TypeVar

import typer
from apscheduler.schedulers.base import SchedulerNotRunningError

from wechat_mp_scraper.wechat_mp.article_content import fetch_article_content
from wechat_mp_scraper.wechat_mp.account import search_accounts
from wechat_mp_scraper.wechat_mp.articles import list_articles
from wechat_mp_scraper.wechat_mp.client import ApiClient, MissingSessionError, SessionExpiredError
from wechat_mp_scraper.auth.login import WechatMpLoginClient
from wechat_mp_scraper.auth.session import SessionStore
from wechat_mp_scraper.config import NotificationBackend, Settings
from wechat_mp_scraper.db.database import Database
from wechat_mp_scraper.db.repositories.article_content_repo import ArticleContentRepository
from wechat_mp_scraper.db.repositories.article_repo import ArticleRepository
from wechat_mp_scraper.db.repositories.notification_repo import NotificationRepository
from wechat_mp_scraper.db.repositories.task_repo import TaskNotFoundError, TaskRepository
from wechat_mp_scraper.db.repositories.task_run_repo import TaskRunRepository
from wechat_mp_scraper.db.repositories.wechat_account_repo import WechatAccountRepository
from wechat_mp_scraper.models.account import AccountSearchResponse
from wechat_mp_scraper.models.article import ArticleListResponse
from wechat_mp_scraper.notifier.models import NotificationMessage
from wechat_mp_scraper.scheduler.engine import SchedulerEngine
from wechat_mp_scraper.services.article_content_service import ArticleContentService
from wechat_mp_scraper.services.notification_bootstrap import bootstrap_default_notification_rules
from wechat_mp_scraper.services.notification_dispatcher import NotificationDispatcher
from wechat_mp_scraper.services.notification_providers import create_default_provider_registry
from wechat_mp_scraper.services.notifier_factory import create_notifier
from wechat_mp_scraper.services.task_execution_service import TaskExecutionService
from wechat_mp_scraper.services.task_service import TaskService
from wechat_mp_scraper.utils.qrcode import render_qrcode_ascii

app = typer.Typer(help="WeChat MP scraper CLI", no_args_is_help=True)
account_app = typer.Typer(help="Account operations")
article_app = typer.Typer(help="Article operations")
content_app = typer.Typer(help="Article content operations")
task_app = typer.Typer(help="Task operations")
scheduler_app = typer.Typer(help="Scheduler operations")
app.add_typer(account_app, name="account")
app.add_typer(article_app, name="article")
app.add_typer(content_app, name="content")
app.add_typer(task_app, name="task")
app.add_typer(scheduler_app, name="scheduler")


@task_app.command("add")
def task_add(
    fakeid: str = typer.Option(..., "--fakeid"),
    name: str = typer.Option(..., "--name"),
    cron: str = typer.Option(..., "--cron"),
    wechat_account_id: int = typer.Option(..., "--wechat-account-id"),
) -> None:
    try:
        task_id = anyio.run(_create_task, name, fakeid, cron, wechat_account_id)
    except ValueError:
        typer.echo("invalid cron expression")
        raise typer.Exit(code=1)

    typer.echo(f"created task: {task_id}")


@task_app.command("list")
def task_list() -> None:
    rows = anyio.run(_list_tasks)
    if not rows:
        typer.echo("no tasks found")
        return
    for row in rows:
        typer.echo(f"id: {row['id']}")
        typer.echo(f"name: {row['name']}")
        typer.echo(f"fakeid: {row['fakeid']}")
        typer.echo(f"wechat_account_id: {row['wechat_account_id']}")
        typer.echo(f"cron: {row['cron_expr']}")
        typer.echo(f"enabled: {row['enabled']}")
        typer.echo(f"paused_reason: {row['paused_reason'] or '-'}")
        typer.echo(f"status: {row['last_status'] or '-'}")
        typer.echo("")


@task_app.command("pause")
def task_pause(task_id: int) -> None:
    try:
        anyio.run(_pause_task, task_id)
    except TaskNotFoundError:
        typer.echo(f"task not found: {task_id}")
        raise typer.Exit(code=1)

    typer.echo(f"paused task: {task_id}")


@task_app.command("resume")
def task_resume(task_id: int) -> None:
    try:
        anyio.run(_resume_task, task_id)
    except TaskNotFoundError:
        typer.echo(f"task not found: {task_id}")
        raise typer.Exit(code=1)

    typer.echo(f"resumed task: {task_id}")


@task_app.command("run")
def task_run(task_id: int) -> None:
    result = anyio.run(_run_task_now, task_id)
    typer.echo(f"status: {result['status']}")
    typer.echo(f"new_count: {result['new_count']}")


@scheduler_app.command("start")
def scheduler_start() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        force=True,
    )
    anyio.run(_start_scheduler)

DEFAULT_USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/146.0.0.0 Safari/537.36"
)


@app.command("login")
def login() -> None:
    anyio.run(_run_login)


@account_app.command("search")
def account_search(keyword: str) -> None:
    try:
        response = anyio.run(_search_accounts, keyword)
    except MissingSessionError:
        typer.echo("login session not found, run `uv run scraper login` first")
        raise typer.Exit(code=1)

    if response.total == 0 or not response.items:
        typer.echo("no accounts found")
        return

    for item in response.items:
        typer.echo(f"fakeid: {item.fakeid}")
        typer.echo(f"nickname: {item.nickname}")
        typer.echo(f"alias: {item.alias or '未设置'}")
        typer.echo(f"service_type: {item.service_type}")
        typer.echo(f"verify_status: {item.verify_status}")
        if item.signature:
            typer.echo(f"signature: {item.signature}")
        typer.echo("")


@article_app.command("list")
def article_list(
    fakeid: str,
    begin: int = typer.Option(0, "--begin"),
    count: int = typer.Option(5, "--count"),
) -> None:
    try:
        response = anyio.run(_list_articles, fakeid, begin, count)
    except MissingSessionError:
        typer.echo("login session not found, run `uv run scraper login` first")
        raise typer.Exit(code=1)

    typer.echo(f"total_count: {response.total_count}")
    typer.echo(f"publish_count: {response.publish_count}")
    typer.echo(f"masssend_count: {response.masssend_count}")
    typer.echo("")

    if not response.items:
        typer.echo("no articles found")
        return

    for item in response.items:
        typer.echo(f"title: {item.title}")
        typer.echo(f"url: {item.url}")
        typer.echo(f"aid: {item.aid}")
        typer.echo(f"appmsgid: {item.appmsgid}")
        typer.echo(f"published_at: {_format_timestamp(item.publish_time)}")
        if item.author_name:
            typer.echo(f"author_name: {item.author_name}")
        if item.digest:
            typer.echo(f"digest: {item.digest}")
        typer.echo("")


@content_app.command("fetch")
def content_fetch(
    article_id: int = typer.Option(..., "--article-id"),
) -> None:
    try:
        result = anyio.run(_fetch_article_content_once, article_id)
    except SessionExpiredError:
        typer.echo("login session expired, run `uv run scraper login` first")
        raise typer.Exit(code=1)
    except MissingSessionError:
        typer.echo("login session not found, run `uv run scraper login` first")
        raise typer.Exit(code=1)
    except LookupError as exc:
        typer.echo(str(exc))
        raise typer.Exit(code=1)

    _print_content_fetch_result(result)


@content_app.command("fetch-pending")
def content_fetch_pending(
    task_id: int = typer.Option(..., "--task-id"),
) -> None:
    try:
        result = anyio.run(_fetch_pending_article_contents, task_id)
    except SessionExpiredError:
        typer.echo("login session expired, run `uv run scraper login` first")
        raise typer.Exit(code=1)
    except MissingSessionError:
        typer.echo("login session not found, run `uv run scraper login` first")
        raise typer.Exit(code=1)

    _print_content_fetch_summary(result)


@content_app.command("fetch-failed")
def content_fetch_failed(
    task_id: int = typer.Option(..., "--task-id"),
) -> None:
    try:
        result = anyio.run(_fetch_failed_article_contents, task_id)
    except SessionExpiredError:
        typer.echo("login session expired, run `uv run scraper login` first")
        raise typer.Exit(code=1)
    except MissingSessionError:
        typer.echo("login session not found, run `uv run scraper login` first")
        raise typer.Exit(code=1)

    _print_content_fetch_summary(result)


@content_app.command("notify")
def content_notify(
    article_id: int = typer.Option(..., "--article-id"),
    body_format: str = typer.Option(..., "--format"),
) -> None:
    try:
        result = anyio.run(_push_article_content_notification, article_id, body_format)
    except SessionExpiredError:
        typer.echo("login session expired, run `uv run scraper login` first")
        raise typer.Exit(code=1)
    except MissingSessionError:
        typer.echo("login session not found, run `uv run scraper login` first")
        raise typer.Exit(code=1)
    except (LookupError, RuntimeError, ValueError) as exc:
        typer.echo(str(exc))
        raise typer.Exit(code=1)

    typer.echo(f"status: {result['status']}")
    typer.echo(f"title: {result['title']}")
    typer.echo(f"format: {result['format']}")


@app.callback()
def main() -> None:
    """CLI entrypoint."""


async def _run_login() -> None:
    settings = Settings()
    store = SessionStore(settings.session_file)
    client = WechatMpLoginClient(user_agent=DEFAULT_USER_AGENT)

    try:
        context = await client.prepare_qrcode_login()
        image_bytes = await client.fetch_qrcode_image(context)
        typer.echo("Scan this QR code with WeChat and confirm the login:")
        typer.echo(render_qrcode_ascii(image_bytes))
        typer.echo(f"QR URL: {context.qrcode_url}")

        state = await client.wait_for_confirmation(context)
        store.save(state)
        typer.echo(f"Session saved to {settings.session_file}")
    finally:
        await client.close()


async def _search_accounts(keyword: str) -> AccountSearchResponse:
    settings = Settings()
    client = ApiClient.from_session_file(store_path=settings.session_file)
    try:
        return await search_accounts(client, keyword=keyword)
    finally:
        await client.close()


async def _list_articles(fakeid: str, begin: int, count: int) -> ArticleListResponse:
    settings = Settings()
    client = ApiClient.from_session_file(store_path=settings.session_file)
    try:
        return await list_articles(client, fakeid=fakeid, begin=begin, count=count)
    finally:
        await client.close()


def _format_timestamp(value: int) -> str:
    return datetime.fromtimestamp(value, tz=timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


T = TypeVar("T")


async def _with_task_service(action: Callable[[TaskService], Awaitable[T]]) -> T:
    settings = Settings()
    database = Database(settings.database_path)
    await database.initialize()
    async with database.connect() as conn:
        task_service = TaskService(TaskRepository(conn), WechatAccountRepository(conn))
        return await action(task_service)


async def _create_task(name: str, fakeid: str, cron_expr: str, wechat_account_id: int) -> int:
    return await _with_task_service(
        lambda service: service.create_task(
            wechat_account_id=wechat_account_id,
            name=name,
            fakeid=fakeid,
            cron_expr=cron_expr,
            account_name=None,
            account_alias=None,
        )
    )


async def _list_tasks() -> list[dict[str, object]]:
    return await _with_task_service(lambda service: service.list_tasks())


async def _pause_task(task_id: int) -> None:
    await _with_task_service(lambda service: service.pause_task(task_id))


async def _resume_task(task_id: int) -> None:
    await _with_task_service(lambda service: service.resume_task(task_id))


def _print_content_fetch_result(result: dict[str, object]) -> None:
    typer.echo(f"status: {result['status']}")
    if result["status"] == "success":
        typer.echo(f"markdown_path: {result['markdown_path']}")
        typer.echo(f"text_path: {result['text_path']}")
        return

    typer.echo(f"error: {result['error']}")


def _print_content_fetch_summary(result: dict[str, int]) -> None:
    typer.echo(f"success: {result['success']}")
    typer.echo(f"failed: {result['failed']}")
    typer.echo(f"skipped: {result['skipped']}")


class _SchedulerExecutionProxy:
    async def run_task(self, task_id: int) -> dict[str, int | str]:
        return await _run_task_now(task_id)


class _SchedulerTaskServiceProxy:
    def __init__(self, *, settings: Settings) -> None:
        self._settings = settings

    async def list_tasks(self) -> list[dict[str, object]]:
        database = Database(self._settings.database_path)
        await database.initialize()
        async with database.connect() as conn:
            task_service = TaskService(TaskRepository(conn), WechatAccountRepository(conn))
            return await task_service.list_tasks()

    async def get_task(self, task_id: int) -> dict[str, object]:
        database = Database(self._settings.database_path)
        await database.initialize()
        async with database.connect() as conn:
            task_service = TaskService(TaskRepository(conn), WechatAccountRepository(conn))
            return await task_service.get_task(task_id)


class _SchedulerNotificationDispatcherProxy:
    def __init__(self, *, settings: Settings) -> None:
        self._settings = settings

    async def dispatch_pending(self) -> dict[str, int]:
        database = Database(self._settings.database_path)
        await database.initialize()
        async with database.connect() as conn:
            notification_repo = NotificationRepository(conn)
            dispatcher = NotificationDispatcher(
                repo=notification_repo,
                provider_registry=create_default_provider_registry(),
            )
            return await dispatcher.dispatch_pending()


@asynccontextmanager
async def _build_scheduler_engine():
    settings = Settings()
    database = Database(settings.database_path)
    await database.initialize()
    async with database.connect() as conn:
        notification_repo = NotificationRepository(conn)
        await bootstrap_default_notification_rules(repo=notification_repo, settings=settings)
    engine = SchedulerEngine(
        task_service=_SchedulerTaskServiceProxy(settings=settings),
        execution_service=_SchedulerExecutionProxy(),
        notification_dispatcher=_SchedulerNotificationDispatcherProxy(settings=settings),
    )
    yield engine


async def _start_scheduler() -> None:
    async with _build_scheduler_engine() as engine:
        started = False
        await engine.start()
        started = True
        typer.echo("scheduler started")
        try:
            await anyio.sleep_forever()
        finally:
            if started and engine.scheduler.running:
                try:
                    engine.scheduler.shutdown(wait=False)
                except SchedulerNotRunningError:
                    pass


async def _run_task_now(task_id: int) -> dict[str, int | str]:
    settings = Settings()
    database = Database(settings.database_path)
    await database.initialize()
    async with database.connect() as conn:
        task_repo = TaskRepository(conn)
        article_repo = ArticleRepository(conn)
        article_content_repo = ArticleContentRepository(conn)
        notification_repo = NotificationRepository(conn)
        task_run_repo = TaskRunRepository(conn)
        account_repo = WechatAccountRepository(conn)
        async with _build_article_content_service(
            settings=settings,
            article_content_repo=article_content_repo,
        ) as article_content_service:
            notification_format = "txt"
            if settings.notifications.backend == NotificationBackend.BARK:
                bark_format = settings.notifications.bark.format
                if bark_format is not None:
                    notification_format = bark_format.value
            elif settings.notifications.backend == NotificationBackend.SERVERCHAN:
                serverchan_format = settings.notifications.serverchan.format
                if serverchan_format is not None:
                    notification_format = serverchan_format.value
            execution_service = TaskExecutionService(
                task_repo=task_repo,
                article_repo=article_repo,
                task_run_repo=task_run_repo,
                notification_event_sink=notification_repo,
                fetch_articles=lambda *, fakeid, wechat_account_id: _fetch_articles_for_task(
                    fakeid,
                    wechat_account_id=wechat_account_id,
                    account_repo=account_repo,
                    settings=settings,
                ),
                article_content_service=article_content_service,
                data_dir=settings.data_dir,
                auto_push_latest=settings.notifications.auto_push_latest,
                notification_format=notification_format,
            )
            return await execution_service.run_task(task_id)


async def _fetch_articles_for_task(
    fakeid: str,
    *,
    wechat_account_id: int,
    account_repo: WechatAccountRepository | None = None,
    settings: Settings | None = None,
) -> list[dict[str, object]]:
    settings = settings or Settings()
    if account_repo is None:
        database = Database(settings.database_path)
        await database.initialize()
        async with database.connect() as conn:
            account = await WechatAccountRepository(conn).get(wechat_account_id)
    else:
        account = await account_repo.get(wechat_account_id)
    client = ApiClient.from_session_file(store_path=settings.data_dir / str(account["session_file"]))
    try:
        count = 20
        articles: list[dict[str, object]] = []
        response = await list_articles(client, fakeid=fakeid, begin=0, count=count)
        for item in response.items:
            articles.append(
                {
                    "title": item.title,
                    "url": item.url,
                    "digest": item.digest,
                    "cover": item.cover,
                    "publish_time": item.publish_time,
                    "author_name": item.author_name,
                    "appmsgid": item.appmsgid,
                    "aid": item.aid,
                    "itemidx": item.itemidx,
                    "raw": item.raw,
                }
            )
    finally:
        await client.close()

    return articles


async def _fetch_article_content_once(article_id: int) -> dict[str, object]:
    settings = Settings()
    database = Database(settings.database_path)
    await database.initialize()
    async with database.connect() as conn:
        cursor = await conn.execute(
            "SELECT id, url FROM articles WHERE id = ?",
            (article_id,),
        )
        article = await cursor.fetchone()
        if article is None:
            raise LookupError(f"article not found: {article_id}")

        article_content_repo = ArticleContentRepository(conn)
        async with _build_article_content_service(
            settings=settings,
            article_content_repo=article_content_repo,
        ) as service:
            return await _fetch_article_content_with_session_guard(
                service=service,
                article_id=int(article["id"]),
                source_url=str(article["url"]),
            )


async def _fetch_pending_article_contents(task_id: int) -> dict[str, int]:
    return await _fetch_article_contents_by_task(task_id, fetch_failed=False)


async def _fetch_failed_article_contents(task_id: int) -> dict[str, int]:
    return await _fetch_article_contents_by_task(task_id, fetch_failed=True)


async def _fetch_article_contents_by_task(task_id: int, *, fetch_failed: bool) -> dict[str, int]:
    settings = Settings()
    database = Database(settings.database_path)
    await database.initialize()
    async with database.connect() as conn:
        article_content_repo = ArticleContentRepository(conn)
        async with _build_article_content_service(
            settings=settings,
            article_content_repo=article_content_repo,
        ) as service:
            rows = (
                await article_content_repo.list_failed_by_task_id(task_id)
                if fetch_failed
                else await article_content_repo.list_pending_by_task_id(task_id)
            )

            summary = {"success": 0, "failed": 0, "skipped": 0}
            for row in rows:
                source_url = row.get("source_url")
                article_id = row.get("article_id")
                if not source_url or article_id is None:
                    summary["skipped"] += 1
                    continue

                result = await _fetch_article_content_with_session_guard(
                    service=service,
                    article_id=int(article_id),
                    source_url=str(source_url),
                )
                if result["status"] == "success":
                    summary["success"] += 1
                elif result["status"] == "failed":
                    summary["failed"] += 1
                else:
                    summary["skipped"] += 1

            return summary


async def _push_article_content_notification(article_id: int, body_format: str) -> dict[str, object]:
    normalized_format = body_format.strip().lower()
    if normalized_format not in {"txt", "markdown"}:
        raise ValueError("format must be one of: txt, markdown")

    settings = Settings()
    database = Database(settings.database_path)
    await database.initialize()
    notifier = create_notifier(settings)
    if notifier is None:
        raise RuntimeError("notifier backend is not configured")

    try:
        async with database.connect() as conn:
            cursor = await conn.execute(
                "SELECT id, title, url FROM articles WHERE id = ?",
                (article_id,),
            )
            article = await cursor.fetchone()
            if article is None:
                raise LookupError(f"article not found: {article_id}")

            article_content_repo = ArticleContentRepository(conn)
            content_row = await article_content_repo.get_by_article_id(article_id)
            if content_row is None or content_row.get("fetch_status") != ArticleContentRepository.STATUS_SUCCESS:
                fetch_result = await _fetch_article_content_once(article_id)
                if fetch_result.get("status") != "success":
                    raise RuntimeError(f"content fetch failed for article: {article_id}")
                content_row = await article_content_repo.get_by_article_id(article_id)

            if content_row is None:
                raise RuntimeError(f"article content missing after fetch: {article_id}")

            path_field = "markdown_path" if normalized_format == "markdown" else "text_path"
            relative_path = content_row.get(path_field)
            if not relative_path:
                raise RuntimeError(f"{path_field} is missing for article: {article_id}")

            content_path = settings.data_dir / str(relative_path)
            if not content_path.exists():
                raise RuntimeError(f"content file not found: {content_path}")

            await notifier.send(
                NotificationMessage(
                    title=str(article["title"]),
                    body=content_path.read_text(encoding="utf-8"),
                    url=str(article["url"]),
                    markdown=normalized_format == "markdown",
                )
            )
            return {
                "status": "success",
                "title": str(article["title"]),
                "format": normalized_format,
            }
    finally:
        await _close_notifier(notifier)


async def _fetch_article_content_with_session_guard(
    *,
    service: ArticleContentService,
    article_id: int,
    source_url: str,
) -> dict[str, object]:
    return await service.fetch_one(
        article_id=article_id,
        source_url=source_url,
    )


@asynccontextmanager
async def _build_article_content_service(
    *,
    settings: Settings,
    article_content_repo: ArticleContentRepository,
) -> AsyncIterator[ArticleContentService]:
    client = httpx.AsyncClient(
        headers={"User-Agent": DEFAULT_USER_AGENT},
        timeout=httpx.Timeout(10.0, connect=3.0),
    )

    async def _fetch(url: str):
        return await fetch_article_content(client=client, url=url)

    try:
        yield ArticleContentService(
            data_dir=settings.data_dir,
            article_output_dir=settings.article_output_dir,
            article_content_repo=article_content_repo,
            fetch_article_content=_fetch,
        )
    finally:
        await client.aclose()


async def _close_notifier(notifier: object | None) -> None:
    if notifier is None:
        return
    close = getattr(notifier, "close", None)
    if close is None:
        return
    await close()
