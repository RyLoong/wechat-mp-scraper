from __future__ import annotations

from collections.abc import AsyncIterator, Awaitable, Callable

from fastapi import Depends
import httpx

from wechat_mp_scraper.api.services.console_auth import ConsoleAuthService
from wechat_mp_scraper.api.services.web_login_manager import WebLoginManager
from wechat_mp_scraper.auth.login import WechatMpLoginClient
from wechat_mp_scraper.auth.session import SessionStore
from wechat_mp_scraper.wechat_mp.account import search_accounts
from wechat_mp_scraper.wechat_mp.article_content import fetch_article_content
from wechat_mp_scraper.wechat_mp.articles import list_articles
from wechat_mp_scraper.wechat_mp.client import ApiClient
from wechat_mp_scraper.config import NotificationBackend, Settings
from wechat_mp_scraper.db.database import Database
from wechat_mp_scraper.db.repositories.article_content_repo import ArticleContentRepository
from wechat_mp_scraper.db.repositories.article_repo import ArticleRepository
from wechat_mp_scraper.db.repositories.notification_repo import NotificationRepository
from wechat_mp_scraper.db.repositories.task_repo import TaskRepository
from wechat_mp_scraper.db.repositories.wechat_account_repo import WechatAccountRepository
from wechat_mp_scraper.db.repositories.task_run_repo import TaskRunRepository
from wechat_mp_scraper.models.account import AccountSearchResponse
from wechat_mp_scraper.services.article_content_service import ArticleContentService
from wechat_mp_scraper.services.task_execution_service import TaskExecutionService
from wechat_mp_scraper.services.task_service import TaskService

AccountSearchCallable = Callable[[str, int], Awaitable[AccountSearchResponse]]
ARTICLE_FETCH_USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/146.0.0.0 Safari/537.36"
)
WEB_LOGIN_USER_AGENT = ARTICLE_FETCH_USER_AGENT
_WEB_LOGIN_MANAGERS: dict[str, WebLoginManager] = {}


def get_settings() -> Settings:
    return Settings()


def get_web_login_manager(
    settings: Settings = Depends(get_settings),
) -> WebLoginManager:
    session_file = str(settings.session_file.resolve())
    manager = _WEB_LOGIN_MANAGERS.get(session_file)
    if manager is None:
        manager = WebLoginManager(
            session_store=SessionStore(settings.session_file),
            database_path=settings.database_path,
            sessions_dir=settings.session_dir,
            login_client_factory=lambda: WechatMpLoginClient(user_agent=WEB_LOGIN_USER_AGENT),
        )
        _WEB_LOGIN_MANAGERS[session_file] = manager
    return manager


def get_console_auth_service(
    settings: Settings = Depends(get_settings),
) -> ConsoleAuthService:
    return ConsoleAuthService(settings.web_auth)


def get_database(
    settings: Settings = Depends(get_settings),
) -> Database:
    return Database(settings.database_path)


async def get_db_conn(
    database: Database = Depends(get_database),
) -> AsyncIterator[object]:
    await database.initialize()
    async with database.connect() as conn:
        yield conn


def get_task_service(
    conn=Depends(get_db_conn),
) -> TaskService:
    return TaskService(TaskRepository(conn), WechatAccountRepository(conn))


def get_task_repo(
    conn=Depends(get_db_conn),
) -> TaskRepository:
    return TaskRepository(conn)


def get_wechat_account_repo(
    conn=Depends(get_db_conn),
) -> WechatAccountRepository:
    return WechatAccountRepository(conn)


def get_account_search(
    settings: Settings = Depends(get_settings),
    account_repo: WechatAccountRepository = Depends(get_wechat_account_repo),
) -> AccountSearchCallable:
    async def _search(keyword: str, wechat_account_id: int) -> AccountSearchResponse:
        account = await account_repo.get(wechat_account_id)
        client = ApiClient.from_session_file(store_path=settings.data_dir / str(account["session_file"]))
        try:
            return await search_accounts(client, keyword=keyword)
        finally:
            await client.close()

    return _search


def get_article_repo(
    conn=Depends(get_db_conn),
) -> ArticleRepository:
    return ArticleRepository(conn)


def get_task_run_repo(
    conn=Depends(get_db_conn),
) -> TaskRunRepository:
    return TaskRunRepository(conn)


def get_article_content_repo(
    conn=Depends(get_db_conn),
) -> ArticleContentRepository:
    return ArticleContentRepository(conn)


def get_notification_repo(
    conn=Depends(get_db_conn),
) -> NotificationRepository:
    return NotificationRepository(conn)


def _resolve_notification_format(settings: Settings) -> str:
    notification_format = "txt"
    if settings.notifications.backend == NotificationBackend.BARK:
        bark_format = settings.notifications.bark.format
        if bark_format is not None:
            notification_format = bark_format.value
    elif settings.notifications.backend == NotificationBackend.SERVERCHAN:
        serverchan_format = settings.notifications.serverchan.format
        if serverchan_format is not None:
            notification_format = serverchan_format.value
    return notification_format


async def _fetch_articles_for_task(
    settings: Settings,
    account_repo: WechatAccountRepository,
    *,
    fakeid: str,
    wechat_account_id: int,
) -> list[dict[str, object]]:
    account = await account_repo.get(wechat_account_id)
    client = ApiClient.from_session_file(store_path=settings.data_dir / str(account["session_file"]))
    try:
        count = 20
        items: list[dict[str, object]] = []
        response = await list_articles(client, fakeid=fakeid, begin=0, count=count)
        for article in response.items:
            items.append(
                {
                    "title": article.title,
                    "url": article.url,
                    "digest": article.digest,
                    "cover": article.cover,
                    "publish_time": article.publish_time,
                    "author_name": article.author_name,
                    "appmsgid": article.appmsgid,
                    "aid": article.aid,
                    "itemidx": article.itemidx,
                    "raw": article.raw,
                }
            )
    finally:
        await client.close()

    return items


async def get_article_content_service(
    settings: Settings = Depends(get_settings),
    article_content_repo: ArticleContentRepository = Depends(get_article_content_repo),
) -> AsyncIterator[ArticleContentService]:
    client = httpx.AsyncClient(
        headers={"User-Agent": ARTICLE_FETCH_USER_AGENT},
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


async def get_task_execution(
    task_repo: TaskRepository = Depends(get_task_repo),
    article_repo: ArticleRepository = Depends(get_article_repo),
    task_run_repo: TaskRunRepository = Depends(get_task_run_repo),
    notification_repo: NotificationRepository = Depends(get_notification_repo),
    account_repo: WechatAccountRepository = Depends(get_wechat_account_repo),
    settings: Settings = Depends(get_settings),
    article_content_service: ArticleContentService = Depends(get_article_content_service),
) -> AsyncIterator[TaskExecutionService]:
    notification_format = _resolve_notification_format(settings)

    async def _fetch_articles(fakeid: str, wechat_account_id: int) -> list[dict[str, object]]:
        return await _fetch_articles_for_task(
            settings,
            account_repo,
            fakeid=fakeid,
            wechat_account_id=wechat_account_id,
        )

    execution_service = TaskExecutionService(
        task_repo=task_repo,
        article_repo=article_repo,
        task_run_repo=task_run_repo,
        notification_event_sink=notification_repo,
        fetch_articles=_fetch_articles,
        article_content_service=article_content_service,
        data_dir=settings.data_dir,
        auto_push_latest=settings.notifications.auto_push_latest,
        notification_format=notification_format,
    )
    yield execution_service
