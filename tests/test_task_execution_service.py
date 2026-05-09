import json

import pytest

from wechat_mp_scraper.db.repositories.task_repo import TaskNotFoundError
from wechat_mp_scraper.wechat_mp.client import ApiError, MissingSessionError
from wechat_mp_scraper.services.task_execution_service import TaskExecutionService


class FakeNotificationEventSink:
    def __init__(self) -> None:
        self.events: list[dict[str, object]] = []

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
        self.events.append(
            {
                "event_type": event_type,
                "aggregate_type": aggregate_type,
                "aggregate_id": aggregate_id,
                "payload_json": payload_json,
                "scope_type": scope_type,
                "scope_id": scope_id,
            }
        )
        return len(self.events)


class FakeTaskRepo:
    def __init__(self) -> None:
        self.tasks = {
            7: {
                "id": 7,
                "wechat_account_id": 1,
                "name": "reqable-daily",
                "fakeid": "MzA3NzQxNjM0Mw==",
            }
        }
        self.paused_reason: str | None = None
        self.finished: list[tuple[int, str, str | None]] = []
        self.raise_on_pause = False
        self.raise_on_mark_finished = False

    async def get(self, task_id: int) -> dict[str, object]:
        return self.tasks[task_id]

    async def pause(self, task_id: int, *, reason: str | None = None, paused_reason: str | None = None) -> None:
        if self.raise_on_pause:
            raise TaskNotFoundError(task_id)
        self.paused_reason = paused_reason or reason

    async def mark_finished(
        self,
        task_id: int,
        *,
        status: str,
        error_msg: str | None,
    ) -> None:
        if self.raise_on_mark_finished:
            raise TaskNotFoundError(task_id)
        self.finished.append((task_id, status, error_msg))


class FakeArticleRepo:
    def __init__(self, *, inserted_urls: list[str] | None = None) -> None:
        self.inserted_urls = inserted_urls or []
        self.inserted: list[dict[str, object]] = []
        self._next_article_id = 1

    async def insert_many(
        self,
        *,
        task_id: int,
        fakeid: str,
        articles: list[dict[str, object]],
    ) -> list[dict[str, object]]:
        self.inserted.append({"task_id": task_id, "fakeid": fakeid, "articles": articles})
        inserted_articles: list[dict[str, object]] = []
        for article in articles:
            if article["url"] not in self.inserted_urls:
                continue
            entry = dict(article)
            entry["id"] = self._next_article_id
            self._next_article_id += 1
            inserted_articles.append(entry)
        return inserted_articles


class FakeTaskRunRepo:
    def __init__(self) -> None:
        self.next_id = 1
        self.created: list[tuple[int, str]] = []
        self.finished: list[tuple[int, str, int, str | None]] = []

    async def create(self, *, task_id: int, status: str) -> int:
        self.created.append((task_id, status))
        run_id = self.next_id
        self.next_id += 1
        return run_id

    async def finish(self, run_id: int, *, status: str, new_count: int, error_msg: str | None) -> None:
        self.finished.append((run_id, status, new_count, error_msg))


class FailingNotificationEventSink(FakeNotificationEventSink):
    async def create_event(self, **kwargs) -> int:
        del kwargs
        raise RuntimeError("notify failed")


class FakeContentService:
    def __init__(self, *, raise_on: set[int] | None = None) -> None:
        self.calls: list[tuple[int, str]] = []
        self.raise_on = raise_on or set()

    async def fetch_one(self, *, article_id: int, source_url: str) -> dict[str, object]:
        self.calls.append((article_id, source_url))
        if article_id in self.raise_on:
            raise RuntimeError("content fetch failed")
        return {
            "status": "success",
            "article_id": article_id,
            "markdown_path": f"articles/{article_id}/content.md",
            "text_path": f"articles/{article_id}/content.txt",
        }


@pytest.mark.asyncio
async def test_run_task_inserts_new_articles_and_sends_summary() -> None:
    event_sink = FakeNotificationEventSink()

    async def fake_fetch_articles(*, fakeid: str, wechat_account_id: int) -> list[dict[str, object]]:
        assert fakeid == "MzA3NzQxNjM0Mw=="
        return [
            {
                "title": "Reqable 更新说明",
                "url": "https://mp.weixin.qq.com/s/abc",
                "digest": "digest",
                "cover": "https://mmbiz.qpic.cn/example.jpg",
                "publish_time": 1775641485,
                "author_name": "Reqable",
                "appmsgid": 10001,
                "aid": "10001_1",
                "itemidx": 1,
                "raw_json": '{"url":"https://mp.weixin.qq.com/s/abc"}',
            }
        ]

    article_repo = FakeArticleRepo(inserted_urls=["https://mp.weixin.qq.com/s/abc"])
    task_run_repo = FakeTaskRunRepo()
    service = TaskExecutionService(
        task_repo=FakeTaskRepo(),
        article_repo=article_repo,
        task_run_repo=task_run_repo,
        notification_event_sink=event_sink,
        fetch_articles=fake_fetch_articles,
    )

    result = await service.run_task(7)

    assert result["status"] == "success"
    assert result["new_count"] == 1
    assert event_sink.events[0]["event_type"] == "new_articles"
    assert event_sink.events[0]["aggregate_type"] == "task"
    assert event_sink.events[0]["aggregate_id"] == "7"
    assert event_sink.events[0]["scope_type"] == "task"
    assert event_sink.events[0]["scope_id"] == 7
    notification_payload = json.loads(str(event_sink.events[0]["payload_json"]))
    assert notification_payload["task_name"] == "reqable-daily"
    assert notification_payload["new_count"] == 1
    assert notification_payload["articles"][0]["title"] == "Reqable 更新说明"
    assert article_repo.inserted[0]["task_id"] == 7
    assert article_repo.inserted[0]["fakeid"] == "MzA3NzQxNjM0Mw=="
    assert task_run_repo.finished == [(1, "success", 1, None)]
    assert task_run_repo.created == [(7, "running")]
    assert article_repo.inserted[0]["articles"][0]["raw_json"] == (
        '{"title":"Reqable 更新说明","url":"https://mp.weixin.qq.com/s/abc",'
        '"digest":"digest","cover":"https://mmbiz.qpic.cn/example.jpg",'
        '"publish_time":1775641485,"author_name":"Reqable","appmsgid":10001,'
        '"aid":"10001_1","itemidx":1}'
    )


@pytest.mark.asyncio
async def test_success_notifier_failure_preserves_success_state() -> None:
    event_sink = FailingNotificationEventSink()

    async def fake_fetch_articles(*, fakeid: str, wechat_account_id: int) -> list[dict[str, object]]:
        return [
            {
                "title": "Reqable 更新说明",
                "url": "https://mp.weixin.qq.com/s/abc",
                "digest": "digest",
                "cover": "https://mmbiz.qpic.cn/example.jpg",
                "publish_time": 1775641485,
                "author_name": "Reqable",
                "appmsgid": 10001,
                "aid": "10001_1",
                "itemidx": 1,
                "raw_json": '{"url":"https://mp.weixin.qq.com/s/abc"}',
            }
        ]

    article_repo = FakeArticleRepo(inserted_urls=["https://mp.weixin.qq.com/s/abc"])
    task_run_repo = FakeTaskRunRepo()
    service = TaskExecutionService(
        task_repo=FakeTaskRepo(),
        article_repo=article_repo,
        task_run_repo=task_run_repo,
        notification_event_sink=event_sink,
        fetch_articles=fake_fetch_articles,
    )

    result = await service.run_task(7)

    assert result["status"] == "success"
    assert result["new_count"] == 1
    assert task_run_repo.finished == [(1, "success", 1, None)]


@pytest.mark.asyncio
async def test_run_task_triggers_content_fetch_for_new_articles() -> None:
    content_service = FakeContentService()

    async def fake_fetch_articles(*, fakeid: str, wechat_account_id: int) -> list[dict[str, object]]:
        return [
            {
                "title": "New article",
                "url": "https://mp.weixin.qq.com/s/new",
                "digest": "new",
                "cover": "https://mmbiz.qpic.cn/new.jpg",
                "publish_time": 1775641485,
                "author_name": "Reqable",
                "appmsgid": 10001,
                "aid": "10001_1",
                "itemidx": 1,
                "raw_json": '{"title":"New article","url":"https://mp.weixin.qq.com/s/new"}',
            }
        ]

    article_repo = FakeArticleRepo(inserted_urls=["https://mp.weixin.qq.com/s/new"])
    service = TaskExecutionService(
        task_repo=FakeTaskRepo(),
        article_repo=article_repo,
        task_run_repo=FakeTaskRunRepo(),
        notification_event_sink=FakeNotificationEventSink(),
        fetch_articles=fake_fetch_articles,
        article_content_service=content_service,
    )

    result = await service.run_task(7)
    assert result["status"] == "success"
    assert len(content_service.calls) == 1
    article_id, url = content_service.calls[0]
    assert article_id >= 1
    assert url == "https://mp.weixin.qq.com/s/new"


@pytest.mark.asyncio
async def test_run_task_skips_content_fetch_for_existing_articles() -> None:
    content_service = FakeContentService()

    async def fake_fetch_articles(*, fakeid: str, wechat_account_id: int) -> list[dict[str, object]]:
        return [
            {
                "title": "Old article",
                "url": "https://mp.weixin.qq.com/s/old",
                "digest": "old",
                "cover": "https://mmbiz.qpic.cn/old.jpg",
                "publish_time": 1775641480,
                "author_name": "Reqable",
                "appmsgid": 10000,
                "aid": "10000_1",
                "itemidx": 1,
            }
        ]

    service = TaskExecutionService(
        task_repo=FakeTaskRepo(),
        article_repo=FakeArticleRepo(inserted_urls=[]),
        task_run_repo=FakeTaskRunRepo(),
        notification_event_sink=FakeNotificationEventSink(),
        fetch_articles=fake_fetch_articles,
        article_content_service=content_service,
    )

    result = await service.run_task(7)
    assert result["status"] == "success"
    assert result["new_count"] == 0
    assert content_service.calls == []


@pytest.mark.asyncio
async def test_run_task_finishes_run_when_task_is_archived_before_success_mark() -> None:
    task_repo = FakeTaskRepo()
    task_repo.raise_on_mark_finished = True

    async def fake_fetch_articles(*, fakeid: str, wechat_account_id: int) -> list[dict[str, object]]:
        del fakeid
        return []

    task_run_repo = FakeTaskRunRepo()
    service = TaskExecutionService(
        task_repo=task_repo,
        article_repo=FakeArticleRepo(inserted_urls=[]),
        task_run_repo=task_run_repo,
        notification_event_sink=FakeNotificationEventSink(),
        fetch_articles=fake_fetch_articles,
    )

    result = await service.run_task(7)

    assert result == {"status": "success", "new_count": 0}
    assert task_run_repo.created == [(7, "running")]
    assert task_run_repo.finished == [(1, "success", 0, None)]


@pytest.mark.asyncio
async def test_run_task_finishes_failed_run_when_task_is_archived_mid_failure() -> None:
    task_repo = FakeTaskRepo()
    task_repo.raise_on_mark_finished = True

    async def fake_fetch_articles(*, fakeid: str, wechat_account_id: int) -> list[dict[str, object]]:
        del fakeid
        raise RuntimeError("boom")

    task_run_repo = FakeTaskRunRepo()
    service = TaskExecutionService(
        task_repo=task_repo,
        article_repo=FakeArticleRepo(inserted_urls=[]),
        task_run_repo=task_run_repo,
        notification_event_sink=FakeNotificationEventSink(),
        fetch_articles=fake_fetch_articles,
    )

    with pytest.raises(RuntimeError, match="boom"):
        await service.run_task(7)

    assert task_run_repo.created == [(7, "running")]
    assert task_run_repo.finished == [(1, "failed", 0, "boom")]


@pytest.mark.asyncio
async def test_run_task_finishes_failed_run_when_task_is_archived_before_pause() -> None:
    task_repo = FakeTaskRepo()
    task_repo.raise_on_pause = True
    task_repo.raise_on_mark_finished = True

    async def fake_fetch_articles(*, fakeid: str, wechat_account_id: int) -> list[dict[str, object]]:
        del fakeid
        raise MissingSessionError("session expired")

    task_run_repo = FakeTaskRunRepo()
    service = TaskExecutionService(
        task_repo=task_repo,
        article_repo=FakeArticleRepo(inserted_urls=[]),
        task_run_repo=task_run_repo,
        notification_event_sink=FakeNotificationEventSink(),
        fetch_articles=fake_fetch_articles,
    )

    result = await service.run_task(7)

    assert result == {"status": "failed", "new_count": 0}
    assert task_run_repo.created == [(7, "running")]
    assert task_run_repo.finished == [(1, "failed", 0, "session expired")]


@pytest.mark.asyncio
async def test_run_task_content_fetch_failure_does_not_fail_task() -> None:
    content_service = FakeContentService(raise_on={1})

    async def fake_fetch_articles(*, fakeid: str, wechat_account_id: int) -> list[dict[str, object]]:
        return [
            {
                "title": "New article",
                "url": "https://mp.weixin.qq.com/s/new",
                "digest": "new",
                "cover": "https://mmbiz.qpic.cn/new.jpg",
                "publish_time": 1775641485,
                "author_name": "Reqable",
                "appmsgid": 10001,
                "aid": "10001_1",
                "itemidx": 1,
                "raw_json": '{"title":"New article","url":"https://mp.weixin.qq.com/s/new"}',
            }
        ]

    service = TaskExecutionService(
        task_repo=FakeTaskRepo(),
        article_repo=FakeArticleRepo(inserted_urls=["https://mp.weixin.qq.com/s/new"]),
        task_run_repo=FakeTaskRunRepo(),
        notification_event_sink=FakeNotificationEventSink(),
        fetch_articles=fake_fetch_articles,
        article_content_service=content_service,
    )

    result = await service.run_task(7)
    assert result["status"] == "success"
    assert content_service.calls


@pytest.mark.asyncio
async def test_run_task_notifies_only_new_articles() -> None:
    event_sink = FakeNotificationEventSink()

    async def fake_fetch_articles(*, fakeid: str, wechat_account_id: int) -> list[dict[str, object]]:
        return [
            {
                "title": "旧文章",
                "url": "https://mp.weixin.qq.com/s/old",
                "digest": "old",
                "cover": "https://mmbiz.qpic.cn/old.jpg",
                "publish_time": 1775641480,
                "author_name": "Reqable",
                "appmsgid": 10000,
                "aid": "10000_1",
                "itemidx": 1,
            },
            {
                "title": "新文章",
                "url": "https://mp.weixin.qq.com/s/new",
                "digest": "new",
                "cover": "https://mmbiz.qpic.cn/new.jpg",
                "publish_time": 1775641485,
                "author_name": "Reqable",
                "appmsgid": 10001,
                "aid": "10001_1",
                "itemidx": 1,
            },
        ]

    service = TaskExecutionService(
        task_repo=FakeTaskRepo(),
        article_repo=FakeArticleRepo(inserted_urls=["https://mp.weixin.qq.com/s/new"]),
        task_run_repo=FakeTaskRunRepo(),
        notification_event_sink=event_sink,
        fetch_articles=fake_fetch_articles,
    )

    result = await service.run_task(7)

    assert result["new_count"] == 1
    notification_payload = json.loads(str(event_sink.events[0]["payload_json"]))
    assert notification_payload["articles"] == [
        {
            "id": 1,
            "title": "新文章",
            "url": "https://mp.weixin.qq.com/s/new",
            "publish_time": 1775641485,
        }
    ]


@pytest.mark.asyncio
async def test_run_task_pauses_task_and_notifies_when_session_is_missing() -> None:
    event_sink = FakeNotificationEventSink()

    async def fake_fetch_articles(*, fakeid: str, wechat_account_id: int) -> list[dict[str, object]]:
        raise MissingSessionError("login expired")

    task_repo = FakeTaskRepo()
    task_run_repo = FakeTaskRunRepo()
    service = TaskExecutionService(
        task_repo=task_repo,
        article_repo=FakeArticleRepo(inserted_urls=[]),
        task_run_repo=task_run_repo,
        notification_event_sink=event_sink,
        fetch_articles=fake_fetch_articles,
    )

    result = await service.run_task(7)

    assert result["status"] == "failed"
    assert task_repo.paused_reason == "session_expired"
    assert task_repo.finished == [(7, "failed", "login expired")]
    assert event_sink.events[0]["event_type"] == "session_expired"
    assert event_sink.events[0]["aggregate_type"] == "task"
    notification_payload = json.loads(str(event_sink.events[0]["payload_json"]))
    assert notification_payload["task_name"] == "reqable-daily"
    assert notification_payload["message"] == "login expired"
    assert task_run_repo.finished == [(1, "failed", 0, "login expired")]
    assert task_run_repo.created == [(7, "running")]


@pytest.mark.asyncio
async def test_run_task_finishes_and_reraises_on_unexpected_error() -> None:
    event_sink = FakeNotificationEventSink()

    class FakeError(Exception):
        pass

    async def fake_fetch_articles(*, fakeid: str, wechat_account_id: int) -> list[dict[str, object]]:
        raise FakeError("boom")

    task_run_repo = FakeTaskRunRepo()
    task_repo = FakeTaskRepo()
    service = TaskExecutionService(
        task_repo=task_repo,
        article_repo=FakeArticleRepo(inserted_urls=[]),
        task_run_repo=task_run_repo,
        notification_event_sink=event_sink,
        fetch_articles=fake_fetch_articles,
    )

    with pytest.raises(FakeError, match="boom"):
        await service.run_task(7)

    assert task_repo.finished == [(7, "failed", "boom")]
    assert task_run_repo.finished == [(1, "failed", 0, "boom")]
    assert task_run_repo.created == [(7, "running")]
    assert event_sink.events[0]["event_type"] == "task_failed"
    notification_payload = json.loads(str(event_sink.events[0]["payload_json"]))
    assert notification_payload["task_name"] == "reqable-daily"
    assert notification_payload["error_msg"] == "boom"


@pytest.mark.asyncio
async def test_run_task_records_exception_type_when_message_is_empty() -> None:
    event_sink = FakeNotificationEventSink()

    class EmptyMessageError(Exception):
        def __str__(self) -> str:
            return ""

    async def fake_fetch_articles(*, fakeid: str, wechat_account_id: int) -> list[dict[str, object]]:
        del fakeid
        raise EmptyMessageError()

    task_run_repo = FakeTaskRunRepo()
    task_repo = FakeTaskRepo()
    service = TaskExecutionService(
        task_repo=task_repo,
        article_repo=FakeArticleRepo(inserted_urls=[]),
        task_run_repo=task_run_repo,
        notification_event_sink=event_sink,
        fetch_articles=fake_fetch_articles,
    )

    with pytest.raises(EmptyMessageError):
        await service.run_task(7)

    assert task_repo.finished == [(7, "failed", "EmptyMessageError")]
    assert task_run_repo.finished == [(1, "failed", 0, "EmptyMessageError")]
    notification_payload = json.loads(str(event_sink.events[0]["payload_json"]))
    assert notification_payload["error_msg"] == "EmptyMessageError"


@pytest.mark.asyncio
async def test_run_task_records_api_error_without_pausing_or_reraising() -> None:
    event_sink = FakeNotificationEventSink()

    async def fake_fetch_articles(*, fakeid: str, wechat_account_id: int) -> list[dict[str, object]]:
        raise ApiError("freq control")

    task_repo = FakeTaskRepo()
    task_run_repo = FakeTaskRunRepo()
    service = TaskExecutionService(
        task_repo=task_repo,
        article_repo=FakeArticleRepo(inserted_urls=[]),
        task_run_repo=task_run_repo,
        notification_event_sink=event_sink,
        fetch_articles=fake_fetch_articles,
    )

    result = await service.run_task(7)

    assert result == {"status": "failed", "new_count": 0}
    assert task_repo.paused_reason is None
    assert task_repo.finished == [(7, "failed", "freq control")]
    assert task_run_repo.finished == [(1, "failed", 0, "freq control")]
    assert event_sink.events[0]["event_type"] == "task_failed"


@pytest.mark.asyncio
async def test_run_task_does_not_notify_when_no_new_articles() -> None:
    event_sink = FakeNotificationEventSink()

    async def fake_fetch_articles(*, fakeid: str, wechat_account_id: int) -> list[dict[str, object]]:
        return [
            {
                "title": "Reqable 更新说明",
                "url": "https://mp.weixin.qq.com/s/abc",
                "digest": "digest",
                "cover": "https://mmbiz.qpic.cn/example.jpg",
                "publish_time": 1775641485,
                "author_name": "Reqable",
                "appmsgid": 10001,
                "aid": "10001_1",
                "itemidx": 1,
                "raw_json": '{"url":"https://mp.weixin.qq.com/s/abc"}',
            }
        ]

    service = TaskExecutionService(
        task_repo=FakeTaskRepo(),
        article_repo=FakeArticleRepo(inserted_urls=[]),
        task_run_repo=FakeTaskRunRepo(),
        notification_event_sink=event_sink,
        fetch_articles=fake_fetch_articles,
    )

    result = await service.run_task(7)

    assert result["new_count"] == 0
    assert event_sink.events == []


@pytest.mark.asyncio
async def test_run_task_auto_pushes_latest_article_content_using_platform_format(tmp_path) -> None:
    event_sink = FakeNotificationEventSink()
    content_service = FakeContentService()
    data_dir = tmp_path
    article_newer_dir = data_dir / "articles" / "2"
    article_newer_dir.mkdir(parents=True, exist_ok=True)
    (article_newer_dir / "content.md").write_text("# newest markdown", encoding="utf-8")
    (article_newer_dir / "content.txt").write_text("newest text", encoding="utf-8")

    async def fake_fetch_articles(*, fakeid: str, wechat_account_id: int) -> list[dict[str, object]]:
        return [
            {
                "title": "Older article",
                "url": "https://mp.weixin.qq.com/s/old-new",
                "digest": "old",
                "cover": "https://mmbiz.qpic.cn/old.jpg",
                "publish_time": 1775641400,
                "author_name": "Reqable",
                "appmsgid": 10000,
                "aid": "10000_1",
                "itemidx": 1,
            },
            {
                "title": "Newest article",
                "url": "https://mp.weixin.qq.com/s/newest",
                "digest": "new",
                "cover": "https://mmbiz.qpic.cn/new.jpg",
                "publish_time": 1775641485,
                "author_name": "Reqable",
                "appmsgid": 10001,
                "aid": "10001_1",
                "itemidx": 1,
            },
        ]

    service = TaskExecutionService(
        task_repo=FakeTaskRepo(),
        article_repo=FakeArticleRepo(
            inserted_urls=[
                "https://mp.weixin.qq.com/s/old-new",
                "https://mp.weixin.qq.com/s/newest",
            ]
        ),
        task_run_repo=FakeTaskRunRepo(),
        notification_event_sink=event_sink,
        fetch_articles=fake_fetch_articles,
        article_content_service=content_service,
        data_dir=data_dir,
        auto_push_latest=True,
        notification_format="markdown",
    )

    result = await service.run_task(7)

    assert result["status"] == "success"
    assert result["new_count"] == 2
    assert len(event_sink.events) == 1
    notification_payload = json.loads(str(event_sink.events[0]["payload_json"]))
    assert notification_payload["latest_article"]["title"] == "Newest article"
    assert notification_payload["latest_article"]["body"] == "# newest markdown"
    assert notification_payload["latest_article"]["markdown"] is True


@pytest.mark.asyncio
async def test_run_task_auto_push_latest_falls_back_to_text_format(tmp_path) -> None:
    event_sink = FakeNotificationEventSink()
    content_service = FakeContentService()
    data_dir = tmp_path
    article_dir = data_dir / "articles" / "1"
    article_dir.mkdir(parents=True, exist_ok=True)
    (article_dir / "content.md").write_text("# markdown", encoding="utf-8")
    (article_dir / "content.txt").write_text("plain text", encoding="utf-8")

    async def fake_fetch_articles(*, fakeid: str, wechat_account_id: int) -> list[dict[str, object]]:
        return [
            {
                "title": "Newest article",
                "url": "https://mp.weixin.qq.com/s/newest",
                "digest": "new",
                "cover": "https://mmbiz.qpic.cn/new.jpg",
                "publish_time": 1775641485,
                "author_name": "Reqable",
                "appmsgid": 10001,
                "aid": "10001_1",
                "itemidx": 1,
            }
        ]

    service = TaskExecutionService(
        task_repo=FakeTaskRepo(),
        article_repo=FakeArticleRepo(inserted_urls=["https://mp.weixin.qq.com/s/newest"]),
        task_run_repo=FakeTaskRunRepo(),
        notification_event_sink=event_sink,
        fetch_articles=fake_fetch_articles,
        article_content_service=content_service,
        data_dir=data_dir,
        auto_push_latest=True,
        notification_format="txt",
    )

    await service.run_task(7)

    assert len(event_sink.events) == 1
    notification_payload = json.loads(str(event_sink.events[0]["payload_json"]))
    assert notification_payload["latest_article"]["body"] == "plain text"
    assert notification_payload["latest_article"]["markdown"] is False


@pytest.mark.asyncio
async def test_run_task_marks_task_success() -> None:
    task_repo = FakeTaskRepo()

    async def fake_fetch_articles(*, fakeid: str, wechat_account_id: int) -> list[dict[str, object]]:
        return []

    service = TaskExecutionService(
        task_repo=task_repo,
        article_repo=FakeArticleRepo(inserted_urls=[]),
        task_run_repo=FakeTaskRunRepo(),
        notification_event_sink=FakeNotificationEventSink(),
        fetch_articles=fake_fetch_articles,
    )

    result = await service.run_task(7)

    assert result["status"] == "success"
    assert task_repo.finished == [(7, "success", None)]
