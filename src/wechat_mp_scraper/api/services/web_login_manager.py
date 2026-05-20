from __future__ import annotations

import asyncio
import base64
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Protocol
from uuid import uuid4

import anyio

from wechat_mp_scraper.api.schemas.common import format_shanghai_time
from wechat_mp_scraper.api.schemas.session import WebLoginResponse, WebLoginStatus
from wechat_mp_scraper.auth.login import (
    LoginSessionContext,
    LoginStatus,
    ScanStatus,
    WechatMpLoginClient,
)
from wechat_mp_scraper.auth.session import SessionStore
from wechat_mp_scraper.db.database import Database
from wechat_mp_scraper.db.repositories.wechat_account_repo import WechatAccountRepository


ACTIVE_LOGIN_STATUSES = frozenset(
    {
        WebLoginStatus.PENDING,
        WebLoginStatus.SCANNED,
        WebLoginStatus.CONFIRMED,
    }
)


class LoginClientProtocol(Protocol):
    async def prepare_qrcode_login(self) -> LoginSessionContext: ...

    async def fetch_qrcode_image(self, context: LoginSessionContext) -> bytes: ...

    async def poll_scan_status(self, context: LoginSessionContext) -> ScanStatus: ...

    async def complete_login(self, context: LoginSessionContext): ...

    async def close(self) -> None: ...


class LoginNotFoundError(LookupError):
    """Raised when a web login record cannot be found by id."""


@dataclass(slots=True)
class ManagedLoginState:
    login_id: str
    status: WebLoginStatus
    qrcode_url: str | None
    qrcode_image_base64: str | None
    created_at: datetime
    expires_at: datetime | None
    error_message: str | None = None
    session_saved: bool = False
    account_name: str | None = None
    wechat_account_id: int | None = None
    cancelled: bool = False
    context: LoginSessionContext | None = None
    retain_until: datetime | None = None


class WebLoginManager:
    def __init__(
        self,
        *,
        session_store: SessionStore,
        database_path: Path | None = None,
        sessions_dir: Path | None = None,
        login_client_factory: Callable[[], WechatMpLoginClient] | Callable[[], LoginClientProtocol],
        retention_seconds: float = 180.0,
        poll_interval_seconds: float = 1.5,
    ) -> None:
        self._session_store = session_store
        self._database_path = Path(database_path) if database_path is not None else None
        self._sessions_dir = Path(sessions_dir) if sessions_dir is not None else None
        self._login_client_factory = login_client_factory
        self._retention_seconds = retention_seconds
        self._poll_interval_seconds = poll_interval_seconds
        self._lock = anyio.Lock()
        self._active: ManagedLoginState | None = None
        self._background_task: asyncio.Task[None] | None = None
        self._recent: dict[str, ManagedLoginState] = {}

    async def start_or_get_login(
        self,
        *,
        account_name: str | None = None,
        wechat_account_id: int | None = None,
    ) -> WebLoginResponse:
        normalized_account_name = account_name.strip() if account_name is not None else None
        async with self._lock:
            self._prune_recent_locked()
            if self._active is not None and self._active.status in ACTIVE_LOGIN_STATUSES:
                if normalized_account_name:
                    self._active.account_name = normalized_account_name
                if wechat_account_id is not None:
                    self._active.wechat_account_id = wechat_account_id
                return self._to_response(self._active)

        state, client = await self._create_login_state()
        state.account_name = normalized_account_name
        state.wechat_account_id = wechat_account_id
        if state.status not in ACTIVE_LOGIN_STATUSES:
            async with self._lock:
                self._retain_login_locked(state)
                return self._to_response(state)

        async with self._lock:
            self._prune_recent_locked()
            if self._active is not None and self._active.status in ACTIVE_LOGIN_STATUSES:
                await client.close()
                return self._to_response(self._active)
            self._active = state
            self._background_task = asyncio.create_task(self._run_login_flow(state, client))
            return self._to_response(state)

    async def get_current_login(self) -> WebLoginResponse | None:
        async with self._lock:
            self._prune_recent_locked()
            if self._active is None or self._active.status not in ACTIVE_LOGIN_STATUSES:
                return None
            return self._to_response(self._active)

    async def get_login(self, login_id: str) -> WebLoginResponse:
        async with self._lock:
            self._prune_recent_locked()
            if self._active is not None and self._active.login_id == login_id:
                return self._to_response(self._active)

            state = self._recent.get(login_id)
            if state is None:
                raise LoginNotFoundError(login_id)
            return self._to_response(state)

    async def cancel_login(self, login_id: str) -> WebLoginResponse:
        async with self._lock:
            self._prune_recent_locked()
            if (
                self._active is None
                or self._active.login_id != login_id
                or self._active.status not in ACTIVE_LOGIN_STATUSES
            ):
                raise LoginNotFoundError(login_id)
            self._active.cancelled = True
            self._active.status = WebLoginStatus.CANCELLED
            self._retain_login_locked(self._active)
            response = self._to_response(self._active)
            self._active = None
            return response

    async def _create_login_state(self) -> tuple[ManagedLoginState, LoginClientProtocol]:
        client = self._login_client_factory()
        created_at = self._utcnow()
        state = ManagedLoginState(
            login_id=uuid4().hex,
            status=WebLoginStatus.PENDING,
            qrcode_url=None,
            qrcode_image_base64=None,
            created_at=created_at,
            expires_at=created_at + timedelta(seconds=self._retention_seconds),
        )
        try:
            context = await client.prepare_qrcode_login()
            qrcode_image = await client.fetch_qrcode_image(context)
        except Exception as exc:
            await client.close()
            state.status = WebLoginStatus.FAILED
            state.error_message = str(exc)
            return state, client

        state.context = context
        state.qrcode_url = context.qrcode_url
        state.qrcode_image_base64 = base64.b64encode(qrcode_image).decode("ascii")
        return state, client

    async def _run_login_flow(
        self,
        state: ManagedLoginState,
        client: LoginClientProtocol,
    ) -> None:
        try:
            if state.status is WebLoginStatus.FAILED or state.context is None:
                return

            while True:
                async with self._lock:
                    self._prune_recent_locked()
                    if self._active is not state:
                        return
                    if state.cancelled:
                        state.status = WebLoginStatus.CANCELLED
                        self._retain_login_locked(state)
                        self._active = None
                        return

                scan_status = await client.poll_scan_status(state.context)

                async with self._lock:
                    self._prune_recent_locked()
                    if self._active is not state:
                        return
                    if state.cancelled:
                        state.status = WebLoginStatus.CANCELLED
                        self._retain_login_locked(state)
                        self._active = None
                        return

                    mapped_status = self._map_scan_status(scan_status.status)
                    state.status = mapped_status
                    if mapped_status in {
                        WebLoginStatus.EXPIRED,
                        WebLoginStatus.CANCELLED,
                    }:
                        self._retain_login_locked(state)
                        self._active = None
                        return

                if scan_status.status is LoginStatus.CONFIRMED:
                    session = await client.complete_login(state.context)
                    async with self._lock:
                        self._prune_recent_locked()
                        if self._active is not state:
                            return
                        if state.cancelled:
                            state.status = WebLoginStatus.CANCELLED
                            self._retain_login_locked(state)
                            self._active = None
                            return
                        await self._save_session(
                            session,
                            account_name=state.account_name,
                            wechat_account_id=state.wechat_account_id,
                        )
                        state.session_saved = True
                        state.status = WebLoginStatus.SUCCESS
                        self._retain_login_locked(state)
                        self._active = None
                    return

                await anyio.sleep(self._poll_interval_seconds)
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            async with self._lock:
                self._prune_recent_locked()
                if self._active is state:
                    state.status = WebLoginStatus.FAILED
                    state.error_message = str(exc)
                    self._retain_login_locked(state)
                    self._active = None
        finally:
            await client.close()

    def _retain_login_locked(self, state: ManagedLoginState) -> None:
        state.retain_until = self._utcnow() + timedelta(seconds=self._retention_seconds)
        self._recent[state.login_id] = state
        self._prune_recent_locked()

    def _prune_recent_locked(self) -> None:
        now = self._utcnow()
        expired = [
            login_id
            for login_id, state in self._recent.items()
            if state.retain_until is None or state.retain_until <= now
        ]
        for login_id in expired:
            self._recent.pop(login_id, None)

    @staticmethod
    def _map_scan_status(status: LoginStatus) -> WebLoginStatus:
        if status is LoginStatus.WAITING_FOR_SCAN:
            return WebLoginStatus.PENDING
        if status is LoginStatus.SCANNED:
            return WebLoginStatus.SCANNED
        if status is LoginStatus.CONFIRMED:
            return WebLoginStatus.CONFIRMED
        if status is LoginStatus.EXPIRED:
            return WebLoginStatus.EXPIRED
        if status is LoginStatus.CANCELLED:
            return WebLoginStatus.CANCELLED
        raise ValueError(f"unexpected login status: {status}")

    @staticmethod
    def _to_response(state: ManagedLoginState) -> WebLoginResponse:
        return WebLoginResponse(
            loginId=state.login_id,
            status=state.status,
            qrcodeUrl=state.qrcode_url,
            qrcodeImageBase64=state.qrcode_image_base64,
            createdAt=format_shanghai_time(state.created_at) or "",
            expiresAt=format_shanghai_time(state.expires_at),
            errorMessage=state.error_message,
            sessionSaved=state.session_saved,
        )

    async def _save_session(
        self,
        session,
        *,
        account_name: str | None = None,
        wechat_account_id: int | None = None,
    ) -> None:
        if self._database_path is None or self._sessions_dir is None:
            self._session_store.save(session)
            return

        database = Database(self._database_path)
        await database.initialize()
        async with database.connect() as conn:
            repo = WechatAccountRepository(conn)
            if wechat_account_id is None:
                account_id = await repo.create(
                    name=account_name or _resolve_account_name(session.cookies),
                    bizuin=session.cookies.get("bizuin"),
                    slave_user=session.cookies.get("slave_user"),
                    session_file="pending.json",
                )
            else:
                account_id = wechat_account_id
            session_path = self._sessions_dir / f"account-{account_id}.json"
            session_file = str(session_path.relative_to(self._sessions_dir.parent))
            if wechat_account_id is None:
                await repo.update_session(
                    account_id,
                    name=None,
                    bizuin=session.cookies.get("bizuin"),
                    slave_user=session.cookies.get("slave_user"),
                    session_file=session_file,
                )
            else:
                await repo.update_session(
                    account_id,
                    name=account_name,
                    bizuin=session.cookies.get("bizuin"),
                    slave_user=session.cookies.get("slave_user"),
                    session_file=session_file,
                )
            SessionStore(session_path).save(session)

    @staticmethod
    def _utcnow() -> datetime:
        return datetime.now(UTC)


def _resolve_account_name(cookies: dict[str, str]) -> str:
    slave_user = (cookies.get("slave_user") or "").strip()
    if slave_user:
        return slave_user
    bizuin = (cookies.get("bizuin") or "").strip()
    if bizuin:
        return f"微信账号 {bizuin}"
    return "微信账号"
