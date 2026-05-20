from collections.abc import Callable
from datetime import datetime
from zoneinfo import ZoneInfo

from apscheduler.triggers.cron import CronTrigger

from wechat_mp_scraper.db.repositories.task_repo import TaskRepository
from wechat_mp_scraper.db.repositories.wechat_account_repo import WechatAccountRepository


class InvalidTaskInputError(ValueError):
    """Raised when task input fails service-layer validation."""


class InvalidTaskCronError(InvalidTaskInputError):
    """Raised when a task cron expression cannot be parsed."""


def _default_now(timezone: str) -> datetime:
    return datetime.now(ZoneInfo(timezone))


def _with_timezone(value: datetime, timezone: str) -> datetime:
    target_tz = ZoneInfo(timezone)
    if value.tzinfo is None:
        return value.replace(tzinfo=target_tz)
    return value.astimezone(target_tz)


class TaskService:
    def __init__(
        self,
        task_repo: TaskRepository,
        account_repo: WechatAccountRepository | None = None,
        *,
        timezone: str = "Asia/Shanghai",
        now_provider: Callable[[str], datetime] | None = None,
    ) -> None:
        self._task_repo = task_repo
        self._account_repo = account_repo
        self._timezone = timezone
        self._now_provider = now_provider or _default_now

    async def create_task(
        self,
        *,
        wechat_account_id: int,
        name: str,
        fakeid: str,
        cron_expr: str,
        account_name: str | None = None,
        account_alias: str | None = None,
    ) -> int:
        normalized_name = name.strip()
        normalized_fakeid = fakeid.strip()
        normalized_cron_expr = cron_expr.strip()
        normalized_account_name = account_name.strip() if account_name is not None else None
        normalized_account_alias = account_alias.strip() if account_alias is not None else None

        if wechat_account_id <= 0:
            raise InvalidTaskInputError("wechat account is required")
        if not normalized_name:
            raise InvalidTaskInputError("task name is required")
        if not normalized_fakeid:
            raise InvalidTaskInputError("task fakeid is required")

        try:
            CronTrigger.from_crontab(normalized_cron_expr)
        except ValueError as exc:
            raise InvalidTaskCronError("invalid cron expression") from exc
        if self._account_repo is not None:
            await self._account_repo.get(wechat_account_id)
        return await self._task_repo.create(
            wechat_account_id=wechat_account_id,
            name=normalized_name,
            fakeid=normalized_fakeid,
            cron_expr=normalized_cron_expr,
            account_name=normalized_account_name or None,
            account_alias=normalized_account_alias or None,
        )

    async def get_task(self, task_id: int) -> dict[str, object]:
        row = await self._task_repo.get(task_id)
        return self._with_schedule_metadata(row)

    async def list_tasks(self, *, enabled: bool | None = None) -> list[dict[str, object]]:
        rows = await self._task_repo.list_tasks(enabled=enabled)
        return [self._with_schedule_metadata(row) for row in rows]

    async def list_tasks_page(
        self,
        *,
        enabled: bool | None = None,
        page: int,
        page_size: int,
    ) -> dict[str, object]:
        offset = (page - 1) * page_size
        items = await self._task_repo.list_tasks(
            enabled=enabled,
            limit=page_size,
            offset=offset,
        )
        total = await self._task_repo.count_tasks(enabled=enabled)
        return {
            "items": [self._with_schedule_metadata(row) for row in items],
            "page": page,
            "page_size": page_size,
            "total": total,
        }

    async def pause_task(self, task_id: int, reason: str = "manual") -> None:
        await self._task_repo.pause(task_id, reason)

    async def resume_task(self, task_id: int) -> None:
        await self._task_repo.resume(task_id)

    async def archive_task(self, task_id: int) -> None:
        await self._task_repo.archive(task_id)

    def _with_schedule_metadata(self, row: dict[str, object]) -> dict[str, object]:
        decorated = dict(row)
        decorated["next_run_at"] = self._compute_next_run_at(row)
        return decorated

    def _compute_next_run_at(self, row: dict[str, object]) -> str | None:
        if not row.get("enabled"):
            return None

        cron_expr = str(row.get("cron_expr") or "").strip()
        if not cron_expr:
            return None

        try:
            trigger = CronTrigger.from_crontab(cron_expr, timezone=self._timezone)
        except ValueError:
            return None

        next_run = trigger.get_next_fire_time(None, _with_timezone(self._now_provider(self._timezone), self._timezone))
        if next_run is None:
            return None
        return next_run.isoformat()
