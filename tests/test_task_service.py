from datetime import datetime

import pytest
import respx
from httpx import Response

from wechat_mp_scraper.config import NotificationBackend, Settings
from wechat_mp_scraper.notifier.bark import BarkNotifier
from wechat_mp_scraper.notifier.models import NotificationMessage
from wechat_mp_scraper.notifier.serverchan import (
    ServerChanNotificationError,
    ServerChanNotifier,
)
from wechat_mp_scraper.db.repositories.task_repo import TaskNotFoundError
from wechat_mp_scraper.services.notifier_factory import create_notifier
from wechat_mp_scraper.services import task_service as task_service_module
from wechat_mp_scraper.services.task_service import InvalidTaskInputError, TaskService


def test_create_notifier_returns_bark_when_backend_is_bark(tmp_path) -> None:
    settings = Settings(
        data_dir=tmp_path,
        notifications={
            "backend": NotificationBackend.BARK,
            "bark": {
                "device_key": "demo-key",
                "base_url": "https://api.day.app",
                "group": "wechat-mp-scraper",
                "sound": "alarm",
                "level": "timeSensitive",
            },
        },
    )

    notifier = create_notifier(settings)

    assert isinstance(notifier, BarkNotifier)
    assert notifier._default_group == "wechat-mp-scraper"
    assert notifier._default_sound == "alarm"
    assert notifier._default_level == "timeSensitive"


def test_create_notifier_returns_serverchan_when_backend_is_serverchan(tmp_path) -> None:
    settings = Settings(
        data_dir=tmp_path,
        notifications={
            "backend": NotificationBackend.SERVERCHAN,
            "serverchan": {"send_key": "demo-send-key", "base_url": "https://sctapi.ftqq.com"},
        },
    )

    notifier = create_notifier(settings)

    assert isinstance(notifier, ServerChanNotifier)


def test_create_notifier_returns_none_when_backend_is_disabled(tmp_path) -> None:
    settings = Settings(data_dir=tmp_path, notifications={"backend": None})

    assert create_notifier(settings) is None


@respx.mock
@pytest.mark.asyncio
async def test_serverchan_notifier_raises_on_http_error() -> None:
    route = respx.post("https://sctapi.ftqq.com/demo-key.send").mock(
        return_value=Response(500, text="server-error")
    )

    notifier = ServerChanNotifier(send_key="demo-key")
    try:
        with pytest.raises(ServerChanNotificationError):
            await notifier.send(NotificationMessage(body="failure"))
    finally:
        await notifier.close()

    assert route.called


class FakeTaskRepo:
    def __init__(self) -> None:
        self.created: list[tuple[int, str, str, str, str | None, str | None]] = []
        self.rows: list[dict[str, object]] = [
            {
                "id": 7,
                "wechat_account_id": 1,
                "name": "reqable-daily",
                "fakeid": "MzA3NzQxODM2Mg==",
                "account_name": "Reqable",
                "account_alias": "reqable",
                "cron_expr": "0 */2 * * *",
                "enabled": 1,
                "paused_reason": None,
                "last_status": "success",
            }
        ]
        self.paused: list[tuple[int, str | None]] = []
        self.resumed: list[int] = []
        self.archived: list[int] = []

    async def create(
        self,
         *,
        wechat_account_id: int,
        name: str,
        fakeid: str,
        cron_expr: str,
        account_name: str | None,
        account_alias: str | None,
    ) -> int:
        self.created.append((wechat_account_id, name, fakeid, cron_expr, account_name, account_alias))
        return 13

    async def list_tasks(
        self,
        *,
        enabled: bool | None = None,
        limit: int | None = None,
        offset: int = 0,
    ) -> list[dict[str, object]]:
        del enabled
        rows = list(self.rows)
        if limit is None:
            return rows
        return rows[offset : offset + limit]

    async def count_tasks(self, *, enabled: bool | None = None) -> int:
        del enabled
        return len(self.rows)

    async def pause(self, task_id: int, reason: str | None = None) -> None:
        self.paused.append((task_id, reason))

    async def resume(self, task_id: int) -> None:
        self.resumed.append(task_id)

    async def archive(self, task_id: int) -> None:
        self.archived.append(task_id)


class MissingTaskRepo:
    async def create(
        self,
         *,
        wechat_account_id: int,
        name: str,
        fakeid: str,
        cron_expr: str,
        account_name: str | None,
        account_alias: str | None,
    ) -> int:
        del wechat_account_id, name, fakeid, cron_expr, account_name, account_alias
        return 1

    async def list_tasks(self) -> list[dict[str, object]]:
        return []

    async def pause(self, task_id: int, reason: str | None = None) -> None:
        raise TaskNotFoundError(task_id)

    async def resume(self, task_id: int) -> None:
        raise TaskNotFoundError(task_id)

    async def archive(self, task_id: int) -> None:
        raise TaskNotFoundError(task_id)


@pytest.mark.asyncio
async def test_task_service_validates_cron_and_delegates() -> None:
    repo = FakeTaskRepo()
    service = TaskService(repo)

    task_id = await service.create_task(
            wechat_account_id=1,
        name="reqable-daily",
        fakeid="MzA3NzQxODM2Mg==",
        cron_expr="0 */2 * * *",
        account_name="Reqable",
        account_alias="reqable",
    )

    assert task_id == 13
    assert repo.created == [
        (
            1,
            "reqable-daily",
            "MzA3NzQxODM2Mg==",
            "0 */2 * * *",
            "Reqable",
            "reqable",
        )
    ]


@pytest.mark.asyncio
async def test_task_service_rejects_invalid_cron() -> None:
    repo = FakeTaskRepo()
    service = TaskService(repo)

    with pytest.raises(ValueError):
        await service.create_task(
            wechat_account_id=1,
            name="reqable-daily",
            fakeid="MzA3NzQxODM2Mg==",
            cron_expr="invalid",
            account_name="Reqable",
            account_alias="reqable",
        )


@pytest.mark.asyncio
async def test_task_service_lists_tasks() -> None:
    fixed_now = datetime.fromisoformat("2026-04-16T10:15:00+08:00")
    original_default_now = task_service_module._default_now
    task_service_module._default_now = lambda timezone: fixed_now
    repo = FakeTaskRepo()
    service = TaskService(repo)

    try:
        assert await service.list_tasks() == [
            {
                **repo.rows[0],
                "next_run_at": "2026-04-16T12:00:00+08:00",
            }
        ]
    finally:
        task_service_module._default_now = original_default_now


@pytest.mark.asyncio
async def test_task_service_lists_tasks_with_pagination() -> None:
    fixed_now = datetime.fromisoformat("2026-04-16T10:15:00+08:00")
    original_default_now = task_service_module._default_now
    task_service_module._default_now = lambda timezone: fixed_now
    repo = FakeTaskRepo()
    repo.rows.append(
        {
            "id": 8,
                "wechat_account_id": 1,
            "name": "reqable-hourly",
            "fakeid": "MzA3NzQxODM2Mw==",
            "account_name": "Reqable Hourly",
            "account_alias": "reqable-hourly",
            "cron_expr": "0 * * * *",
            "enabled": 1,
            "paused_reason": None,
            "last_status": None,
        }
    )
    service = TaskService(repo)

    try:
        result = await service.list_tasks_page(page=2, page_size=1)

        assert result == {
            "items": [
                {
                    **repo.rows[1],
                    "next_run_at": "2026-04-16T11:00:00+08:00",
                }
            ],
            "page": 2,
            "page_size": 1,
            "total": 2,
        }
    finally:
        task_service_module._default_now = original_default_now


@pytest.mark.asyncio
async def test_task_service_rejects_blank_name() -> None:
    service = TaskService(FakeTaskRepo())

    with pytest.raises(InvalidTaskInputError, match="task name is required"):
        await service.create_task(
            wechat_account_id=1,
            name="   ",
            fakeid="MzA3NzQxODM2Mg==",
            cron_expr="0 */2 * * *",
            account_name="Reqable",
            account_alias="reqable",
        )


@pytest.mark.asyncio
async def test_task_service_rejects_blank_fakeid() -> None:
    service = TaskService(FakeTaskRepo())

    with pytest.raises(InvalidTaskInputError, match="task fakeid is required"):
        await service.create_task(
            wechat_account_id=1,
            name="reqable-daily",
            fakeid="   ",
            cron_expr="0 */2 * * *",
            account_name="Reqable",
            account_alias="reqable",
        )


@pytest.mark.asyncio
async def test_task_service_pause_and_resume_delegate() -> None:
    repo = FakeTaskRepo()
    service = TaskService(repo)

    await service.pause_task(7)
    assert repo.paused == [(7, "manual")]

    await service.resume_task(7)
    assert repo.resumed == [7]

    await service.archive_task(7)
    assert repo.archived == [7]


@pytest.mark.asyncio
async def test_task_service_pause_resume_not_found() -> None:
    service = TaskService(MissingTaskRepo())

    with pytest.raises(TaskNotFoundError):
        await service.pause_task(5)

    with pytest.raises(TaskNotFoundError):
        await service.resume_task(6)

    with pytest.raises(TaskNotFoundError):
        await service.archive_task(7)
