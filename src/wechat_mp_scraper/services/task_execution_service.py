from __future__ import annotations

import json
from pathlib import Path

from wechat_mp_scraper.db.repositories.task_repo import TaskNotFoundError
from wechat_mp_scraper.wechat_mp.client import ApiError, MissingSessionError


def _format_exception_message(exc: Exception) -> str:
    message = str(exc).strip()
    if message:
        return message
    return type(exc).__name__


class TaskExecutionService:
    def __init__(
        self,
        *,
        task_repo,
        article_repo,
        task_run_repo,
        notification_event_sink=None,
        notifier=None,
        fetch_articles,
        article_content_service=None,
        data_dir: Path | None = None,
        auto_push_latest: bool = False,
        notification_format: str = "txt",
    ) -> None:
        self._task_repo = task_repo
        self._article_repo = article_repo
        self._task_run_repo = task_run_repo
        del notifier
        self._notification_event_sink = notification_event_sink
        self._fetch_articles = fetch_articles
        self._article_content_service = article_content_service
        self._data_dir = Path(data_dir) if data_dir is not None else None
        self._auto_push_latest = auto_push_latest
        self._notification_format = notification_format.lower()

    async def run_task(self, task_id: int) -> dict[str, int | str]:
        task = await self._task_repo.get(task_id)
        run_id = await self._task_run_repo.create(task_id=task_id, status="running")
        try:
            articles = await self._fetch_articles(
                fakeid=task["fakeid"],
                wechat_account_id=int(task["wechat_account_id"]),
            )
            prepared_articles: list[dict[str, object]] = []
            for article in articles:
                payload = {k: v for k, v in article.items() if k != "raw_json"}
                prepared_articles.append(
                    {**article, "raw_json": json.dumps(payload, ensure_ascii=False, separators=(",", ":"))}
                )

            inserted_articles = await self._article_repo.insert_many(
                task_id=task_id,
                fakeid=task["fakeid"],
                articles=prepared_articles,
            )
            content_results = await self._fetch_content_for_new_articles(inserted_articles)
            new_count = len(inserted_articles)
            await self._mark_task_finished_if_present(task_id, status="success", error_msg=None)
            await self._task_run_repo.finish(run_id, status="success", new_count=new_count, error_msg=None)
            if new_count > 0:
                await self._enqueue_new_articles_event(task, inserted_articles, content_results)
            return {"status": "success", "new_count": new_count}
        except MissingSessionError as exc:
            error_msg = _format_exception_message(exc)
            await self._pause_task_if_present(task_id, reason="session_expired")
            await self._mark_task_finished_if_present(task_id, status="failed", error_msg=error_msg)
            await self._task_run_repo.finish(
                run_id,
                status="failed",
                new_count=0,
                error_msg=error_msg,
            )
            await self._enqueue_session_expired_event(task, error_msg)
            return {"status": "failed", "new_count": 0}
        except ApiError as exc:
            error_msg = _format_exception_message(exc)
            await self._mark_task_finished_if_present(task_id, status="failed", error_msg=error_msg)
            await self._task_run_repo.finish(
                run_id,
                status="failed",
                new_count=0,
                error_msg=error_msg,
            )
            await self._enqueue_task_failed_event(task, error_msg)
            return {"status": "failed", "new_count": 0}
        except Exception as exc:
            error_msg = _format_exception_message(exc)
            await self._mark_task_finished_if_present(task_id, status="failed", error_msg=error_msg)
            await self._task_run_repo.finish(
                run_id,
                status="failed",
                new_count=0,
                error_msg=error_msg,
            )
            await self._enqueue_task_failed_event(task, error_msg)
            raise

    async def _pause_task_if_present(self, task_id: int, *, reason: str) -> None:
        try:
            await self._task_repo.pause(task_id, reason=reason)
        except TaskNotFoundError:
            return

    async def _mark_task_finished_if_present(
        self,
        task_id: int,
        *,
        status: str,
        error_msg: str | None,
    ) -> None:
        try:
            await self._task_repo.mark_finished(task_id, status=status, error_msg=error_msg)
        except TaskNotFoundError:
            return

    async def _fetch_content_for_new_articles(
        self,
        articles: list[dict[str, object]],
    ) -> dict[int, dict[str, object]]:
        if not self._article_content_service or not articles:
            return {}
        results: dict[int, dict[str, object]] = {}
        for article in articles:
            article_id = article.get("id")
            source_url = article.get("url")
            if article_id is None or source_url is None:
                continue
            try:
                result = await self._article_content_service.fetch_one(
                    article_id=article_id,
                    source_url=source_url,
                )
                results[int(article_id)] = result
            except Exception:
                pass
        return results

    async def _enqueue_new_articles_event(
        self,
        task: dict[str, object],
        articles: list[dict[str, object]],
        content_results: dict[int, dict[str, object]],
    ) -> None:
        if self._notification_event_sink is None or not articles:
            return
        payload: dict[str, object] = {
            "task_id": int(task["id"]),
            "task_name": str(task["name"]),
            "fakeid": str(task["fakeid"]),
            "new_count": len(articles),
            "articles": [
                {
                    "id": int(article["id"]),
                    "title": str(article["title"]),
                    "url": str(article["url"]),
                    "publish_time": int(article.get("publish_time", 0)),
                }
                for article in articles
            ],
        }
        if self._auto_push_latest:
            latest_article = self._resolve_latest_article_content(articles, content_results)
            if latest_article is not None:
                payload["latest_article"] = latest_article

        await self._create_notification_event(
            event_type="new_articles",
            aggregate_type="task",
            aggregate_id=str(task["id"]),
            scope_type="task",
            scope_id=int(task["id"]),
            payload=payload,
        )

    def _resolve_latest_article_content(
        self,
        articles: list[dict[str, object]],
        content_results: dict[int, dict[str, object]],
    ) -> dict[str, object] | None:
        if self._data_dir is None:
            return None
        latest_article = max(
            articles,
            key=lambda item: int(item.get("publish_time", 0)),
        )
        article_id = latest_article.get("id")
        if article_id is None:
            return

        result = content_results.get(int(article_id))
        if not result or result.get("status") != "success":
            return None

        path_key = "markdown_path" if self._notification_format == "markdown" else "text_path"
        relative_path = result.get(path_key)
        if not isinstance(relative_path, str) or not relative_path:
            return None

        content_path = self._data_dir / relative_path
        if not content_path.exists():
            return None

        return {
            "id": int(latest_article["id"]),
            "title": str(latest_article["title"]),
            "url": str(latest_article["url"]),
            "body": content_path.read_text(encoding="utf-8"),
            "markdown": self._notification_format == "markdown",
        }

    async def _enqueue_session_expired_event(
        self,
        task: dict[str, object],
        message: str,
    ) -> None:
        if self._notification_event_sink is None:
            return
        await self._create_notification_event(
            event_type="session_expired",
            aggregate_type="task",
            aggregate_id=str(task["id"]),
            scope_type="task",
            scope_id=int(task["id"]),
            payload={
                "task_id": int(task["id"]),
                "task_name": str(task["name"]),
                "fakeid": str(task["fakeid"]),
                "message": message,
            },
        )

    async def _enqueue_task_failed_event(
        self,
        task: dict[str, object],
        error_msg: str,
    ) -> None:
        if self._notification_event_sink is None:
            return
        await self._create_notification_event(
            event_type="task_failed",
            aggregate_type="task",
            aggregate_id=str(task["id"]),
            scope_type="task",
            scope_id=int(task["id"]),
            payload={
                "task_id": int(task["id"]),
                "task_name": str(task["name"]),
                "fakeid": str(task["fakeid"]),
                "error_msg": error_msg,
            },
        )

    async def _create_notification_event(
        self,
        *,
        event_type: str,
        aggregate_type: str,
        aggregate_id: str,
        scope_type: str,
        scope_id: int,
        payload: dict[str, object],
    ) -> None:
        try:
            await self._notification_event_sink.create_event(
                event_type=event_type,
                aggregate_type=aggregate_type,
                aggregate_id=aggregate_id,
                payload_json=json.dumps(payload, ensure_ascii=False, separators=(",", ":")),
                scope_type=scope_type,
                scope_id=scope_id,
            )
        except Exception:
            pass
