from __future__ import annotations

import logging
import asyncio
from typing import Any

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from wechat_mp_scraper.db.repositories.task_repo import TaskNotFoundError

logger = logging.getLogger(__name__)


class SchedulerEngine:
    def __init__(
        self,
        *,
        task_service: Any,
        execution_service: Any,
        notification_dispatcher: Any | None = None,
        timezone: str = "Asia/Shanghai",
        sync_interval_seconds: int = 30,
        notification_dispatch_interval_seconds: int = 10,
    ) -> None:
        self._task_service = task_service
        self._execution_service = execution_service
        self._notification_dispatcher = notification_dispatcher
        self._sync_job_id = "scheduler-sync"
        self._notification_dispatch_job_id = "notification-dispatch"
        self._sync_interval_seconds = sync_interval_seconds
        self._notification_dispatch_interval_seconds = notification_dispatch_interval_seconds
        self._account_locks: dict[int, asyncio.Lock] = {}
        self._queued_or_running_tasks: set[int] = set()
        self.scheduler = AsyncIOScheduler(timezone=timezone)

    async def load_jobs(self) -> None:
        tasks = await self._task_service.list_tasks()
        active_job_ids: set[str] = set()
        loaded = 0
        for task in tasks:
            if not task.get("enabled"):
                continue
            self._upsert_task_job(task)
            active_job_ids.add(self._task_job_id(int(task["id"])))
            loaded += 1

        # Periodic reconciliation keeps the long-lived scheduler aligned with DB changes
        # made by the API process, even though they do not share in-memory state.
        for job in self.scheduler.get_jobs():
            if job.id in self._system_job_ids():
                continue
            if job.id not in active_job_ids:
                self.scheduler.remove_job(job.id)
        logger.info("scheduler loaded %s enabled task job(s)", loaded)

    async def start(self) -> None:
        await self.load_jobs()
        self.scheduler.add_job(
            self.load_jobs,
            "interval",
            seconds=self._sync_interval_seconds,
            id=self._sync_job_id,
            replace_existing=True,
            max_instances=1,
            coalesce=True,
        )
        if self._notification_dispatcher is not None:
            self.scheduler.add_job(
                self._notification_dispatcher.dispatch_pending,
                "interval",
                seconds=self._notification_dispatch_interval_seconds,
                id=self._notification_dispatch_job_id,
                replace_existing=True,
                max_instances=1,
                coalesce=True,
            )
        self.scheduler.start()
        logger.info("scheduler started with %s job(s)", len(self.scheduler.get_jobs()))

    def _task_job_id(self, task_id: int) -> str:
        return f"task-{task_id}"

    def _system_job_ids(self) -> set[str]:
        return {self._sync_job_id, self._notification_dispatch_job_id}

    def _upsert_task_job(self, task: dict[str, object]) -> None:
        task_id = int(task["id"])
        trigger = CronTrigger.from_crontab(str(task["cron_expr"]), timezone=self.scheduler.timezone)
        self.scheduler.add_job(
            self._run_task_job,
            trigger,
            args=[task_id],
            id=self._task_job_id(task_id),
            replace_existing=True,
            max_instances=1,
            coalesce=True,
        )
        logger.info(
            "scheduler registered task %s cron=%s",
            task_id,
            task["cron_expr"],
        )

    async def _run_task_job(self, task_id: int) -> None:
        logger.info("scheduler triggering task %s", task_id)
        try:
            task = await self._task_service.get_task(task_id)
        except (TaskNotFoundError, KeyError):
            self._remove_task_job(task_id)
            return

        if not task.get("enabled"):
            self._remove_task_job(task_id)
            return

        account_id = int(task["wechat_account_id"])
        if task_id in self._queued_or_running_tasks:
            logger.info("scheduler skipped already queued task %s", task_id)
            return
        self._queued_or_running_tasks.add(task_id)
        try:
            lock = self._account_locks.setdefault(account_id, asyncio.Lock())
            async with lock:
                result = await self._execution_service.run_task(task_id)
                logger.info("scheduler finished task %s result=%s", task_id, result)
        finally:
            self._queued_or_running_tasks.discard(task_id)

    def _remove_task_job(self, task_id: int) -> None:
        job_id = self._task_job_id(task_id)
        if self.scheduler.get_job(job_id) is not None:
            self.scheduler.remove_job(job_id)
