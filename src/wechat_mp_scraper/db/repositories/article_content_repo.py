"""Article content persistence helpers."""


class ArticleContentRepository:
    STATUS_PENDING = "pending"
    STATUS_SUCCESS = "success"
    STATUS_FAILED = "failed"

    def __init__(self, conn) -> None:
        self._conn = conn

    async def create_pending(self, *, article_id: int, source_url: str) -> int:
        cursor = await self._conn.execute(
            """
            INSERT OR IGNORE INTO article_contents(article_id, source_url)
            VALUES (?, ?)
            """,
            (article_id, source_url),
        )
        if cursor.lastrowid:
            return int(cursor.lastrowid)

        row = await self.get_by_article_id(article_id)
        if not row:
            raise RuntimeError("unable to ensure article content row exists")
        return int(row["id"])

    async def get_by_article_id(self, article_id: int) -> dict[str, object] | None:
        cursor = await self._conn.execute(
            "SELECT * FROM article_contents WHERE article_id = ?",
            (article_id,),
        )
        row = await cursor.fetchone()
        return dict(row) if row else None

    async def mark_success(
        self,
        *,
        article_id: int,
        content_html: str,
        content_hash: str,
        markdown_path: str,
        text_path: str,
    ) -> None:
        cursor = await self._conn.execute(
            """
            UPDATE article_contents
            SET content_html = ?,
                content_hash = ?,
                markdown_path = ?,
                text_path = ?,
                fetch_status = ?,
                fetch_error = NULL,
                fetched_at = CURRENT_TIMESTAMP,
                updated_at = CURRENT_TIMESTAMP
            WHERE article_id = ?
            """,
            (
                content_html,
                content_hash,
                markdown_path,
                text_path,
                self.STATUS_SUCCESS,
                article_id,
            ),
        )
        self._ensure_article_content_row(cursor.rowcount, article_id)

    async def mark_failed(self, *, article_id: int, error_msg: str) -> None:
        cursor = await self._conn.execute(
            """
            UPDATE article_contents
            SET content_html = NULL,
                content_hash = NULL,
                markdown_path = NULL,
                text_path = NULL,
                fetch_status = ?,
                fetch_error = ?,
                fetched_at = CURRENT_TIMESTAMP,
                updated_at = CURRENT_TIMESTAMP
            WHERE article_id = ?
            """,
            (
                self.STATUS_FAILED,
                error_msg,
                article_id,
            ),
        )
        self._ensure_article_content_row(cursor.rowcount, article_id)

    async def list_pending_by_task_id(self, task_id: int) -> list[dict[str, object]]:
        return await self._list_by_task_and_status(task_id, self.STATUS_PENDING)

    async def list_failed_by_task_id(self, task_id: int) -> list[dict[str, object]]:
        return await self._list_by_task_and_status(task_id, self.STATUS_FAILED)

    async def _list_by_task_and_status(
        self,
        task_id: int,
        status: str,
    ) -> list[dict[str, object]]:
        cursor = await self._conn.execute(
            """
            SELECT ac.*
            FROM article_contents ac
            JOIN articles a ON a.id = ac.article_id
            WHERE a.task_id = ?
              AND ac.fetch_status = ?
            ORDER BY ac.created_at ASC
            """,
            (task_id, status),
        )
        rows = await cursor.fetchall()
        return [dict(row) for row in rows]

    @staticmethod
    def _ensure_article_content_row(rowcount: int, article_id: int) -> None:
        if rowcount == 0:
            raise LookupError(f"article content not found for article_id {article_id}")
