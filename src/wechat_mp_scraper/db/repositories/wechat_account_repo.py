"""WeChat account persistence helpers."""


class WechatAccountNotFoundError(Exception):
    def __init__(self, account_id: int) -> None:
        super().__init__(f"wechat account not found: {account_id}")
        self.account_id = account_id


class WechatAccountRepository:
    STATUS_AVAILABLE = "available"
    STATUS_EXPIRED = "expired"
    STATUS_DISABLED = "disabled"

    def __init__(self, conn) -> None:
        self._conn = conn

    async def create(
        self,
        *,
        name: str,
        session_file: str,
        bizuin: str | None = None,
        slave_user: str | None = None,
        status: str = STATUS_AVAILABLE,
    ) -> int:
        cursor = await self._conn.execute(
            """
            INSERT INTO wechat_accounts(
                name, bizuin, slave_user, session_file, status, last_login_at
            ) VALUES (?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
            """,
            (name, bizuin, slave_user, session_file, status),
        )
        return int(cursor.lastrowid)

    async def get(self, account_id: int) -> dict[str, object]:
        cursor = await self._conn.execute(
            """
            SELECT id, name, bizuin, slave_user, session_file, status,
                   last_login_at, last_checked_at, created_at, updated_at
            FROM wechat_accounts
            WHERE id = ?
              AND archived_at IS NULL
            """,
            (account_id,),
        )
        row = await cursor.fetchone()
        if row is None:
            raise WechatAccountNotFoundError(account_id)
        return dict(row)

    async def list_accounts(
        self,
        *,
        limit: int | None = None,
        offset: int = 0,
    ) -> list[dict[str, object]]:
        query = """
            SELECT id, name, bizuin, slave_user, session_file, status,
                   last_login_at, last_checked_at, created_at, updated_at
            FROM wechat_accounts
            WHERE archived_at IS NULL
            ORDER BY id
        """
        params: list[object] = []
        if limit is not None:
            query += " LIMIT ? OFFSET ?"
            params.extend([limit, offset])
        cursor = await self._conn.execute(query, tuple(params))
        rows = await cursor.fetchall()
        return [dict(row) for row in rows]

    async def count_accounts(self) -> int:
        cursor = await self._conn.execute(
            "SELECT COUNT(*) AS total FROM wechat_accounts WHERE archived_at IS NULL"
        )
        row = await cursor.fetchone()
        return int(row["total"]) if row is not None else 0

    async def update_status(self, account_id: int, *, status: str) -> None:
        cursor = await self._conn.execute(
            """
            UPDATE wechat_accounts
            SET status = ?,
                last_checked_at = CURRENT_TIMESTAMP,
                updated_at = CURRENT_TIMESTAMP
            WHERE id = ?
              AND archived_at IS NULL
            """,
            (status, account_id),
        )
        if cursor.rowcount == 0:
            raise WechatAccountNotFoundError(account_id)

    async def update(
        self,
        account_id: int,
        *,
        name: str | None = None,
        status: str | None = None,
    ) -> dict[str, object]:
        if name is None and status is None:
            return await self.get(account_id)

        assignments = ["updated_at = CURRENT_TIMESTAMP"]
        params: list[object] = []
        if name is not None:
            assignments.append("name = ?")
            params.append(name)
        if status is not None:
            assignments.append("status = ?")
            params.append(status)
        params.append(account_id)

        cursor = await self._conn.execute(
            f"""
            UPDATE wechat_accounts
            SET {", ".join(assignments)}
            WHERE id = ?
              AND archived_at IS NULL
            """,
            tuple(params),
        )
        if cursor.rowcount == 0:
            raise WechatAccountNotFoundError(account_id)
        return await self.get(account_id)

    async def update_session(
        self,
        account_id: int,
        *,
        name: str | None,
        session_file: str,
        bizuin: str | None,
        slave_user: str | None,
        status: str = STATUS_AVAILABLE,
    ) -> dict[str, object]:
        assignments = [
            "bizuin = ?",
            "slave_user = ?",
            "session_file = ?",
            "status = ?",
            "last_login_at = CURRENT_TIMESTAMP",
            "updated_at = CURRENT_TIMESTAMP",
        ]
        params: list[object] = [bizuin, slave_user, session_file, status]
        if name is not None:
            assignments.insert(0, "name = ?")
            params.insert(0, name)
        params.append(account_id)

        cursor = await self._conn.execute(
            f"""
            UPDATE wechat_accounts
            SET {", ".join(assignments)}
            WHERE id = ?
              AND archived_at IS NULL
            """,
            tuple(params),
        )
        if cursor.rowcount == 0:
            raise WechatAccountNotFoundError(account_id)
        return await self.get(account_id)

    async def archive(self, account_id: int) -> None:
        cursor = await self._conn.execute(
            """
            UPDATE wechat_accounts
            SET status = ?,
                archived_at = CURRENT_TIMESTAMP,
                updated_at = CURRENT_TIMESTAMP
            WHERE id = ?
              AND archived_at IS NULL
            """,
            (self.STATUS_DISABLED, account_id),
        )
        if cursor.rowcount == 0:
            raise WechatAccountNotFoundError(account_id)
