import pytest

from wechat_mp_scraper.scheduler.engine import SchedulerEngine


class FakeTaskService:
    def __init__(self) -> None:
        self.rows: dict[int, dict[str, object]] = {
            7: {"id": 7, "wechat_account_id": 1, "cron_expr": "0 */2 * * *", "enabled": 1},
            8: {"id": 8, "wechat_account_id": 1, "cron_expr": "30 */4 * * *", "enabled": 1},
            9: {"id": 9, "wechat_account_id": 1, "cron_expr": "0 0 * * *", "enabled": 0},
        }

    async def list_tasks(self) -> list[dict[str, object]]:
        return list(self.rows.values())

    async def get_task(self, task_id: int) -> dict[str, object]:
        return self.rows[task_id]


class FakeExecutionService:
    def __init__(self) -> None:
        self.ran: list[int] = []

    async def run_task(self, task_id: int) -> None:
        self.ran.append(task_id)


class FakeNotificationDispatcher:
    def __init__(self) -> None:
        self.calls = 0

    async def dispatch_pending(self) -> dict[str, int]:
        self.calls += 1
        return {"processed": 0, "sent": 0, "failed": 0}


@pytest.mark.asyncio
async def test_scheduler_registers_enabled_tasks() -> None:
    engine = SchedulerEngine(task_service=FakeTaskService(), execution_service=FakeExecutionService())

    await engine.load_jobs()

    jobs = engine.scheduler.get_jobs()
    assert len(jobs) == 2
    assert {job.id for job in jobs} == {"task-7", "task-8"}


@pytest.mark.asyncio
async def test_scheduler_load_jobs_reconciles_existing_jobs() -> None:
    task_service = FakeTaskService()
    engine = SchedulerEngine(task_service=task_service, execution_service=FakeExecutionService())

    await engine.load_jobs()

    task_service.rows[7]["enabled"] = 0
    task_service.rows[10] = {"id": 10, "cron_expr": "*/5 * * * *", "enabled": 1}

    await engine.load_jobs()

    jobs = engine.scheduler.get_jobs()
    assert {job.id for job in jobs} == {"task-8", "task-10"}


@pytest.mark.asyncio
async def test_scheduler_run_task_job_removes_disabled_job_without_running() -> None:
    task_service = FakeTaskService()
    execution_service = FakeExecutionService()
    engine = SchedulerEngine(task_service=task_service, execution_service=execution_service)

    await engine.load_jobs()
    task_service.rows[7]["enabled"] = 0

    await engine._run_task_job(7)

    assert execution_service.ran == []
    assert {job.id for job in engine.scheduler.get_jobs()} == {"task-8"}


@pytest.mark.asyncio
async def test_scheduler_registers_notification_dispatcher_job() -> None:
    engine = SchedulerEngine(
        task_service=FakeTaskService(),
        execution_service=FakeExecutionService(),
        notification_dispatcher=FakeNotificationDispatcher(),
        notification_dispatch_interval_seconds=5,
    )

    await engine.start()
    try:
        assert engine.scheduler.get_job("notification-dispatch") is not None
    finally:
        engine.scheduler.shutdown(wait=False)


@pytest.mark.asyncio
async def test_scheduler_load_jobs_preserves_notification_dispatcher_job() -> None:
    engine = SchedulerEngine(
        task_service=FakeTaskService(),
        execution_service=FakeExecutionService(),
        notification_dispatcher=FakeNotificationDispatcher(),
        notification_dispatch_interval_seconds=5,
    )

    await engine.start()
    try:
        await engine.load_jobs()

        assert engine.scheduler.get_job("notification-dispatch") is not None
    finally:
        engine.scheduler.shutdown(wait=False)


@pytest.mark.asyncio
async def test_scheduler_queues_same_account_tasks_sequentially() -> None:
    class BlockingExecutionService:
        def __init__(self) -> None:
            self.started: list[int] = []
            self.finish_events: dict[int, object] = {}

        async def run_task(self, task_id: int) -> None:
            import asyncio

            self.started.append(task_id)
            event = asyncio.Event()
            self.finish_events[task_id] = event
            await event.wait()

    task_service = FakeTaskService()
    execution_service = BlockingExecutionService()
    engine = SchedulerEngine(task_service=task_service, execution_service=execution_service)

    import asyncio

    first = asyncio.create_task(engine._run_task_job(7))
    await asyncio.sleep(0)
    second = asyncio.create_task(engine._run_task_job(8))
    await asyncio.sleep(0.05)

    assert execution_service.started == [7]
    execution_service.finish_events[7].set()
    await asyncio.sleep(0.05)
    assert execution_service.started == [7, 8]
    execution_service.finish_events[8].set()
    await first
    await second
