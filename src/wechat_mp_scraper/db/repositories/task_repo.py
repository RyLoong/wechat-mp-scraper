"""Scheduled task persistence helpers."""


class TaskNotFoundError(Exception):
    def __init__(self, task_id: int) -> None:
        super().__init__(f"task not found: {task_id}")
        self.task_id = task_id


class TaskRepository:
    def __init__(self, conn) -> None:
        self._conn = conn

    async def create(
        self,
        *,
        wechat_account_id: int,
        name: str,
        fakeid: str,
        cron_expr: str,
        account_name: str | None = None,
        account_alias: str | None = None,
    ) -> int:
        cursor = await self._conn.execute(
            """
            INSERT INTO scheduled_tasks(
                wechat_account_id, name, fakeid, account_name, account_alias, cron_expr
            ) VALUES (?, ?, ?, ?, ?, ?)
            """,
            (wechat_account_id, name, fakeid, account_name, account_alias, cron_expr),
        )
        return int(cursor.lastrowid)

    async def get(self, task_id: int) -> dict[str, object]:
        cursor = await self._conn.execute(
            """
            SELECT id, wechat_account_id, name, fakeid, account_name, account_alias, cron_expr,
                   enabled, paused_reason, last_run_at, last_status, last_error
            FROM scheduled_tasks
            WHERE id = ?
              AND archived_at IS NULL
            """,
            (task_id,),
        )
        row = await cursor.fetchone()
        if row is None:
            raise TaskNotFoundError(task_id)
        return dict(row)

    async def list_tasks(
        self,
        *,
        enabled: bool | None = None,
        limit: int | None = None,
        offset: int = 0,
    ) -> list[dict[str, object]]:
        query = """
            SELECT id, wechat_account_id, name, fakeid, account_name, account_alias, cron_expr,
                   enabled, paused_reason, last_run_at, last_status, last_error
            FROM scheduled_tasks
            WHERE archived_at IS NULL
        """
        params: list[object] = []
        if enabled is not None:
            query += " AND enabled = ?"
            params.append(1 if enabled else 0)
        query += " ORDER BY id"
        if limit is not None:
            query += " LIMIT ? OFFSET ?"
            params.extend([limit, offset])
        cursor = await self._conn.execute(query, tuple(params))
        rows = await cursor.fetchall()
        return [dict(row) for row in rows]

    async def count_tasks(self, *, enabled: bool | None = None) -> int:
        query = "SELECT COUNT(*) AS total FROM scheduled_tasks WHERE archived_at IS NULL"
        params: list[object] = []
        if enabled is not None:
            query += " AND enabled = ?"
            params.append(1 if enabled else 0)
        cursor = await self._conn.execute(query, tuple(params))
        row = await cursor.fetchone()
        if row is None:
            return 0
        return int(row["total"])

    async def count_by_wechat_account(self, wechat_account_id: int) -> int:
        cursor = await self._conn.execute(
            """
            SELECT COUNT(*) AS total
            FROM scheduled_tasks
            WHERE wechat_account_id = ?
              AND archived_at IS NULL
            """,
            (wechat_account_id,),
        )
        row = await cursor.fetchone()
        if row is None:
            return 0
        return int(row["total"])

    async def pause(self, task_id: int, reason: str | None = None) -> None:
        cursor = await self._conn.execute(
            """
            UPDATE scheduled_tasks
            SET enabled = 0, paused_reason = ?, updated_at = CURRENT_TIMESTAMP
            WHERE id = ?
              AND archived_at IS NULL
            """,
            (reason, task_id),
        )
        if cursor.rowcount == 0:
            raise TaskNotFoundError(task_id)

    async def resume(self, task_id: int) -> None:
        cursor = await self._conn.execute(
            """
            UPDATE scheduled_tasks
            SET enabled = 1, paused_reason = NULL, updated_at = CURRENT_TIMESTAMP
            WHERE id = ?
              AND archived_at IS NULL
            """,
            (task_id,),
        )
        if cursor.rowcount == 0:
            raise TaskNotFoundError(task_id)

    async def archive(self, task_id: int) -> None:
        cursor = await self._conn.execute(
            """
            UPDATE scheduled_tasks
            SET enabled = 0,
                paused_reason = 'archived',
                archived_at = CURRENT_TIMESTAMP,
                updated_at = CURRENT_TIMESTAMP
            WHERE id = ?
              AND archived_at IS NULL
            """,
            (task_id,),
        )
        if cursor.rowcount == 0:
            raise TaskNotFoundError(task_id)

    async def mark_finished(
        self,
        task_id: int,
        *,
        status: str,
        error_msg: str | None,
    ) -> None:
        cursor = await self._conn.execute(
            """
            UPDATE scheduled_tasks
            SET last_run_at = CURRENT_TIMESTAMP,
                last_status = ?,
                last_error = ?,
                updated_at = CURRENT_TIMESTAMP
            WHERE id = ?
              AND archived_at IS NULL
            """,
            (status, error_msg, task_id),
        )
        if cursor.rowcount == 0:
            raise TaskNotFoundError(task_id)
