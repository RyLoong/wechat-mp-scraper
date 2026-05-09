"""Task run persistence helpers."""


class TaskRunRepository:
    def __init__(self, conn) -> None:
        self._conn = conn

    async def create(self, *, task_id: int, status: str) -> int:
        cursor = await self._conn.execute(
            "INSERT INTO task_runs(task_id, status) VALUES (?, ?)",
            (task_id, status),
        )
        return int(cursor.lastrowid)

    async def finish(
        self,
        run_id: int,
        *,
        status: str,
        new_count: int,
        error_msg: str | None,
    ) -> None:
        await self._conn.execute(
            """
            UPDATE task_runs
            SET status = ?, new_count = ?, error_msg = ?, ended_at = CURRENT_TIMESTAMP
            WHERE id = ?
            """,
            (status, new_count, error_msg, run_id),
        )

    async def list_by_task_id(
        self,
        task_id: int,
        *,
        limit: int,
        offset: int,
    ) -> list[dict[str, object]]:
        cursor = await self._conn.execute(
            """
            SELECT id, task_id, status, new_count, error_msg, started_at, ended_at
            FROM task_runs
            WHERE task_id = ?
            ORDER BY started_at DESC, id DESC
            LIMIT ? OFFSET ?
            """,
            (task_id, limit, offset),
        )
        rows = await cursor.fetchall()
        return [dict(row) for row in rows]

    async def count_by_task_id(self, task_id: int) -> int:
        cursor = await self._conn.execute(
            "SELECT COUNT(*) AS total FROM task_runs WHERE task_id = ?",
            (task_id,),
        )
        row = await cursor.fetchone()
        if row is None:
            return 0
        return int(row["total"])
