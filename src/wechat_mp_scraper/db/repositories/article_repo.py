"""Article persistence helpers."""


class ArticleNotFoundError(Exception):
    def __init__(self, article_id: int) -> None:
        super().__init__(f"article not found: {article_id}")
        self.article_id = article_id


class ArticleRepository:
    def __init__(self, conn) -> None:
        self._conn = conn

    async def insert_many(
        self,
        *,
        task_id: int,
        fakeid: str,
        articles: list[dict],
    ) -> list[dict]:
        inserted_articles: list[dict] = []
        for article in articles:
            cursor = await self._conn.execute(
                """
                INSERT OR IGNORE INTO articles(
                    task_id, fakeid, title, url, cover, digest, publish_time,
                    author_name, appmsgid, aid, itemidx, raw_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    task_id,
                    fakeid,
                    article["title"],
                    article["url"],
                    article.get("cover"),
                    article.get("digest"),
                    article["publish_time"],
                    article.get("author_name"),
                    article.get("appmsgid"),
                    article.get("aid"),
                    article.get("itemidx"),
                    article["raw_json"],
                ),
            )
            if not cursor.rowcount:
                continue

            if cursor.lastrowid:
                select_cursor = await self._conn.execute(
                    "SELECT id, url, title FROM articles WHERE id = ?",
                    (cursor.lastrowid,),
                )
                row = await select_cursor.fetchone()
                if row:
                    inserted_articles.append(dict(row))
        return inserted_articles

    async def list_by_task_id(
        self,
        task_id: int,
        *,
        limit: int,
        offset: int,
    ) -> list[dict[str, object]]:
        cursor = await self._conn.execute(
            """
            SELECT id, task_id, fakeid, title, url, publish_time, digest, cover, author_name
            FROM articles
            WHERE task_id = ?
            ORDER BY publish_time DESC, id DESC
            LIMIT ? OFFSET ?
            """,
            (task_id, limit, offset),
        )
        rows = await cursor.fetchall()
        return [dict(row) for row in rows]

    async def list_by_fakeid(
        self,
        fakeid: str,
        *,
        limit: int,
        offset: int,
    ) -> list[dict[str, object]]:
        cursor = await self._conn.execute(
            """
            SELECT id, task_id, fakeid, title, url, publish_time, digest, cover, author_name
            FROM articles
            WHERE fakeid = ?
            ORDER BY publish_time DESC, id DESC
            LIMIT ? OFFSET ?
            """,
            (fakeid, limit, offset),
        )
        rows = await cursor.fetchall()
        return [dict(row) for row in rows]

    async def count_by_task_id(self, task_id: int) -> int:
        cursor = await self._conn.execute(
            "SELECT COUNT(*) AS total FROM articles WHERE task_id = ?",
            (task_id,),
        )
        row = await cursor.fetchone()
        if row is None:
            return 0
        return int(row["total"])

    async def count_by_fakeid(self, fakeid: str) -> int:
        cursor = await self._conn.execute(
            "SELECT COUNT(*) AS total FROM articles WHERE fakeid = ?",
            (fakeid,),
        )
        row = await cursor.fetchone()
        if row is None:
            return 0
        return int(row["total"])

    async def get(self, article_id: int) -> dict[str, object]:
        cursor = await self._conn.execute(
            """
            SELECT id, task_id, fakeid, title, url, publish_time, digest, cover, author_name
            FROM articles
            WHERE id = ?
            """,
            (article_id,),
        )
        row = await cursor.fetchone()
        if row is None:
            raise ArticleNotFoundError(article_id)
        return dict(row)
