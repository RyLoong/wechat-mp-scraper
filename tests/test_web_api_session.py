from pathlib import Path
import sys

import anyio
import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from wechat_mp_scraper.auth.session import SessionState, SessionStore
from wechat_mp_scraper.api import deps as web_deps
from web_api_helpers import authenticated_client, create_test_app, login_client
from wechat_mp_scraper.api.schemas.session import WebLoginStatus
from wechat_mp_scraper.auth.login import (
    LoginSessionContext,
    LoginStatus,
    ScanStatus,
)
from wechat_mp_scraper.api.services.web_login_manager import (
    LoginNotFoundError,
    WebLoginManager,
)


@pytest.fixture
def client(tmp_path: Path) -> TestClient:
    return authenticated_client(create_test_app(tmp_path))


def create_client_with_login_manager(manager: WebLoginManager, tmp_path: Path) -> TestClient:
    app = create_test_app(tmp_path)
    app.dependency_overrides[web_deps.get_web_login_manager] = lambda: manager
    return authenticated_client(app)


def test_health_endpoint_returns_status_ok_with_trace_id() -> None:
    client = authenticated_client()

    response = client.get("/api/v1/health", headers={"X-Trace-Id": "trace-health"})

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
    assert response.headers["X-Trace-Id"] == "trace-health"


def test_health_endpoint_generates_trace_id_when_missing() -> None:
    client = authenticated_client()

    response = client.get("/api/v1/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
    assert response.headers["X-Trace-Id"]


def test_unhandled_error_response_preserves_trace_id() -> None:
    app = create_test_app()

    @app.get("/api/v1/_boom")
    async def boom() -> None:
        raise RuntimeError("boom")

    client = login_client(TestClient(app, raise_server_exceptions=False))
    response = client.get("/api/v1/_boom", headers={"X-Trace-Id": "trace-error"})

    assert response.status_code == 500
    assert response.headers["X-Trace-Id"] == "trace-error"
    assert response.json() == {
        "code": "internal_error",
        "message": "Internal Server Error",
        "traceId": "trace-error",
    }


def test_generic_key_error_is_not_mapped_to_login_not_found() -> None:
    app = create_test_app()

    @app.get("/api/v1/_keyerror")
    async def keyerror() -> None:
        raise KeyError("generic-key-error")

    client = login_client(TestClient(app, raise_server_exceptions=False))
    response = client.get("/api/v1/_keyerror", headers={"X-Trace-Id": "trace-keyerror"})

    assert response.status_code == 500
    assert response.headers["X-Trace-Id"] == "trace-keyerror"
    assert response.json() == {
        "code": "internal_error",
        "message": "Internal Server Error",
        "traceId": "trace-keyerror",
    }


def test_session_status_returns_missing_when_no_session_file(tmp_path, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)
    client = authenticated_client()

    response = client.get("/api/v1/session/status")

    assert response.status_code == 200
    assert response.json() == {
        "exists": False,
        "hasToken": False,
        "status": "missing",
    }


def test_session_status_returns_available_when_session_exists(tmp_path, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)
    SessionStore(tmp_path / "data" / "session.json").save(
        SessionState(
            token="token-1",
            cookies={"bizuin": "1"},
            user_agent="ua",
        )
    )
    client = authenticated_client()

    response = client.get("/api/v1/session/status")

    assert response.status_code == 200
    assert response.json() == {
        "exists": True,
        "hasToken": True,
        "status": "available",
    }


def test_session_status_returns_invalid_when_session_has_empty_token(
    tmp_path,
    monkeypatch,
) -> None:
    monkeypatch.chdir(tmp_path)
    SessionStore(tmp_path / "data" / "session.json").save(
        SessionState(
            token="",
            cookies={"bizuin": "1"},
            user_agent="ua",
        )
    )
    client = authenticated_client()

    response = client.get("/api/v1/session/status")

    assert response.status_code == 200
    assert response.json() == {
        "exists": True,
        "hasToken": False,
        "status": "invalid",
    }


def test_session_login_current_returns_no_active_login(tmp_path, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)
    client = authenticated_client()

    response = client.get("/api/v1/session/login/current")

    assert response.status_code == 200
    assert response.json() == {"login": None}


def test_start_login_returns_qr_payload(tmp_path: Path) -> None:
    manager = WebLoginManager(
        session_store=SessionStore(tmp_path / "session.json"),
        login_client_factory=fake_login_client_factory(),
    )
    client = create_client_with_login_manager(manager, tmp_path)

    response = client.post("/api/v1/session/login")

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "pending"
    assert payload["qrcodeUrl"].startswith("https://mp.weixin.qq.com/")
    assert payload["qrcodeImageBase64"]


def test_start_login_accepts_account_name(tmp_path: Path) -> None:
    manager = WebLoginManager(
        session_store=SessionStore(tmp_path / "session.json"),
        login_client_factory=fake_login_client_factory(),
    )
    client = create_client_with_login_manager(manager, tmp_path)

    response = client.post("/api/v1/session/login", json={"accountName": "主采集账号"})

    assert response.status_code == 200
    assert response.json()["status"] == "pending"


def test_login_current_returns_active_login(tmp_path: Path) -> None:
    manager = WebLoginManager(
        session_store=SessionStore(tmp_path / "session.json"),
        login_client_factory=fake_login_client_factory(),
    )
    client = create_client_with_login_manager(manager, tmp_path)

    created = client.post("/api/v1/session/login").json()
    response = client.get("/api/v1/session/login/current")

    assert response.status_code == 200
    assert response.json() == {"login": created}


def test_get_login_returns_created_login(tmp_path: Path) -> None:
    manager = WebLoginManager(
        session_store=SessionStore(tmp_path / "session.json"),
        login_client_factory=fake_login_client_factory(),
    )
    client = create_client_with_login_manager(manager, tmp_path)

    created = client.post("/api/v1/session/login").json()
    response = client.get(f"/api/v1/session/login/{created['loginId']}")

    assert response.status_code == 200
    assert response.json() == created


def test_cancel_login_returns_cancelled_state(tmp_path: Path) -> None:
    manager = WebLoginManager(
        session_store=SessionStore(tmp_path / "session.json"),
        login_client_factory=fake_login_client_factory(),
    )
    client = create_client_with_login_manager(manager, tmp_path)

    created = client.post("/api/v1/session/login").json()
    response = client.delete(f"/api/v1/session/login/{created['loginId']}")

    assert response.status_code == 200
    assert response.json()["status"] == "cancelled"


@pytest.mark.anyio
async def test_get_login_returns_recent_terminal_login(tmp_path: Path) -> None:
    manager = WebLoginManager(
        session_store=SessionStore(tmp_path / "session.json"),
        login_client_factory=fake_login_client_factory(
            statuses=[
                LoginStatus.WAITING_FOR_SCAN,
                LoginStatus.SCANNED,
                LoginStatus.CONFIRMED,
            ]
        ),
        poll_interval_seconds=0.01,
    )
    created = await manager.start_or_get_login()
    await wait_for_no_current_login(manager)

    client = create_client_with_login_manager(manager, tmp_path)
    response = client.get(f"/api/v1/session/login/{created.loginId}")

    assert response.status_code == 200
    terminal_payload = response.json()
    assert terminal_payload["loginId"] == created.loginId
    assert terminal_payload["status"] == "success"
    assert terminal_payload["sessionSaved"] is True
    assert client.get("/api/v1/session/login/current").json() == {"login": None}


def test_login_not_found_returns_404_error(tmp_path: Path) -> None:
    manager = WebLoginManager(
        session_store=SessionStore(tmp_path / "session.json"),
        login_client_factory=fake_login_client_factory(),
    )
    client = create_client_with_login_manager(manager, tmp_path)

    response = client.get(
        "/api/v1/session/login/missing-login-id",
        headers={"X-Trace-Id": "trace-login-not-found"},
    )

    assert response.status_code == 404
    assert response.headers["X-Trace-Id"] == "trace-login-not-found"
    assert response.json() == {
        "code": "login_not_found",
        "message": "missing-login-id",
        "traceId": "trace-login-not-found",
    }


class FakeWechatMpLoginClient:
    def __init__(
        self,
        *,
        statuses: list[LoginStatus] | None = None,
        session_state: SessionState | None = None,
        qrcode_bytes: bytes = b"fake-qrcode-image",
        prepare_error: Exception | None = None,
        fetch_error: Exception | None = None,
        poll_error: Exception | None = None,
    ) -> None:
        self._statuses = list(statuses or [LoginStatus.WAITING_FOR_SCAN])
        self._session_state = session_state or SessionState(
            token="saved-token",
            cookies={"bizuin": "123"},
            user_agent="fake-agent",
        )
        self._qrcode_bytes = qrcode_bytes
        self._prepare_error = prepare_error
        self._fetch_error = fetch_error
        self._poll_error = poll_error
        self.closed = False

    async def prepare_qrcode_login(self) -> LoginSessionContext:
        if self._prepare_error is not None:
            raise self._prepare_error
        return LoginSessionContext(
            session_id="session-1",
            fingerprint="fingerprint-1",
            qrcode_url="https://mp.weixin.qq.com/cgi-bin/scanloginqrcode?action=getqrcode",
            cookies={"bizuin": "123"},
        )

    async def fetch_qrcode_image(self, context: LoginSessionContext) -> bytes:
        del context
        if self._fetch_error is not None:
            raise self._fetch_error
        return self._qrcode_bytes

    async def poll_scan_status(self, context: LoginSessionContext) -> ScanStatus:
        del context
        if self._poll_error is not None:
            raise self._poll_error
        if len(self._statuses) > 1:
            status = self._statuses.pop(0)
        else:
            status = self._statuses[0]
        return ScanStatus(status=status)

    async def complete_login(self, context: LoginSessionContext) -> SessionState:
        del context
        return self._session_state

    async def close(self) -> None:
        self.closed = True


class FakeLoginClientFactory:
    def __init__(
        self,
        *,
        statuses: list[LoginStatus] | None = None,
        session_state: SessionState | None = None,
        qrcode_bytes: bytes = b"fake-qrcode-image",
        prepare_error: Exception | None = None,
        fetch_error: Exception | None = None,
        poll_error: Exception | None = None,
    ) -> None:
        self._statuses = statuses
        self._session_state = session_state
        self._qrcode_bytes = qrcode_bytes
        self._prepare_error = prepare_error
        self._fetch_error = fetch_error
        self._poll_error = poll_error
        self.created_clients: list[FakeWechatMpLoginClient] = []

    def __call__(self) -> FakeWechatMpLoginClient:
        client = FakeWechatMpLoginClient(
            statuses=list(self._statuses) if self._statuses is not None else None,
            session_state=self._session_state,
            qrcode_bytes=self._qrcode_bytes,
            prepare_error=self._prepare_error,
            fetch_error=self._fetch_error,
            poll_error=self._poll_error,
        )
        self.created_clients.append(client)
        return client


def fake_login_client_factory(
    *,
    statuses: list[LoginStatus] | None = None,
    session_state: SessionState | None = None,
    qrcode_bytes: bytes = b"fake-qrcode-image",
    prepare_error: Exception | None = None,
    fetch_error: Exception | None = None,
    poll_error: Exception | None = None,
) -> FakeLoginClientFactory:
    return FakeLoginClientFactory(
        statuses=statuses,
        session_state=session_state,
        qrcode_bytes=qrcode_bytes,
        prepare_error=prepare_error,
        fetch_error=fetch_error,
        poll_error=poll_error,
    )


async def wait_for_session_state(
    store: SessionStore,
    token: str,
) -> None:
    with anyio.fail_after(1):
        while True:
            current = store.load()
            if current is not None and current.token == token:
                return
            await anyio.sleep(0.01)


async def wait_for_client_closed(factory: FakeLoginClientFactory) -> None:
    with anyio.fail_after(1):
        while True:
            if factory.created_clients and factory.created_clients[0].closed:
                return
            await anyio.sleep(0.01)


async def wait_for_no_current_login(manager: WebLoginManager) -> None:
    with anyio.fail_after(1):
        while True:
            current = await manager.get_current_login()
            if current is None:
                return
            await anyio.sleep(0.01)


@pytest.mark.anyio
async def test_get_current_login_returns_none_when_no_active_login(tmp_path: Path) -> None:
    manager = WebLoginManager(
        session_store=SessionStore(tmp_path / "session.json"),
        login_client_factory=fake_login_client_factory(),
    )

    assert await manager.get_current_login() is None


@pytest.mark.anyio
async def test_start_login_reuses_active_attempt(tmp_path: Path) -> None:
    factory = fake_login_client_factory()
    manager = WebLoginManager(
        session_store=SessionStore(tmp_path / "session.json"),
        login_client_factory=factory,
    )

    first = await manager.start_or_get_login()
    second = await manager.start_or_get_login()

    assert first.loginId == second.loginId
    assert second.status == WebLoginStatus.PENDING
    assert second.qrcodeImageBase64 == "ZmFrZS1xcmNvZGUtaW1hZ2U="
    assert len(factory.created_clients) == 1


@pytest.mark.anyio
async def test_cancel_login_marks_attempt_cancelled(tmp_path: Path) -> None:
    manager = WebLoginManager(
        session_store=SessionStore(tmp_path / "session.json"),
        login_client_factory=fake_login_client_factory(),
    )

    current = await manager.start_or_get_login()
    cancelled = await manager.cancel_login(current.loginId)

    assert cancelled.status == WebLoginStatus.CANCELLED


@pytest.mark.anyio
async def test_cancel_login_raises_login_not_found_for_non_current_id(tmp_path: Path) -> None:
    manager = WebLoginManager(
        session_store=SessionStore(tmp_path / "session.json"),
        login_client_factory=fake_login_client_factory(),
    )

    await manager.start_or_get_login()

    with pytest.raises(LoginNotFoundError):
        await manager.cancel_login("wrong-login-id")


@pytest.mark.anyio
async def test_start_login_persists_session_after_confirmation(tmp_path: Path) -> None:
    store = SessionStore(tmp_path / "session.json")
    saved_session = SessionState(
        token="token-123",
        cookies={"bizuin": "1"},
        user_agent="saved-agent",
    )
    factory = fake_login_client_factory(
        statuses=[
            LoginStatus.WAITING_FOR_SCAN,
            LoginStatus.SCANNED,
            LoginStatus.CONFIRMED,
        ],
        session_state=saved_session,
    )
    manager = WebLoginManager(
        session_store=store,
        login_client_factory=factory,
        poll_interval_seconds=0.01,
    )

    created = await manager.start_or_get_login()

    assert created.status == WebLoginStatus.PENDING

    await wait_for_session_state(store, saved_session.token)
    await wait_for_client_closed(factory)
    assert store.load() == saved_session
    await wait_for_no_current_login(manager)


@pytest.mark.anyio
async def test_start_login_persists_named_wechat_account_after_confirmation(tmp_path: Path) -> None:
    database_path = tmp_path / "data" / "wechat_mp.db"
    sessions_dir = tmp_path / "data" / "sessions"
    saved_session = SessionState(
        token="token-123",
        cookies={"bizuin": "1", "slave_user": "gh_named"},
        user_agent="saved-agent",
    )
    factory = fake_login_client_factory(
        statuses=[
            LoginStatus.WAITING_FOR_SCAN,
            LoginStatus.SCANNED,
            LoginStatus.CONFIRMED,
        ],
        session_state=saved_session,
    )
    manager = WebLoginManager(
        session_store=SessionStore(tmp_path / "data" / "session.json"),
        database_path=database_path,
        sessions_dir=sessions_dir,
        login_client_factory=factory,
        poll_interval_seconds=0.01,
    )

    await manager.start_or_get_login(account_name="主采集账号")
    await wait_for_no_current_login(manager)

    from wechat_mp_scraper.db.database import Database
    from wechat_mp_scraper.db.repositories.wechat_account_repo import WechatAccountRepository

    database = Database(database_path)
    await database.initialize()
    async with database.connect() as conn:
        accounts = await WechatAccountRepository(conn).list_accounts()

    assert len(accounts) == 1
    assert accounts[0]["name"] == "主采集账号"
    assert accounts[0]["slave_user"] == "gh_named"
    assert (tmp_path / "data" / str(accounts[0]["session_file"])).exists()


@pytest.mark.anyio
async def test_start_login_updates_existing_wechat_account_after_confirmation(tmp_path: Path) -> None:
    from wechat_mp_scraper.db.database import Database
    from wechat_mp_scraper.db.repositories.wechat_account_repo import WechatAccountRepository

    database_path = tmp_path / "data" / "wechat_mp.db"
    sessions_dir = tmp_path / "data" / "sessions"
    database = Database(database_path)
    await database.initialize()
    async with database.connect() as conn:
        account_id = await WechatAccountRepository(conn).create(
            name="旧账号",
            session_file="sessions/account-old.json",
            bizuin="old-bizuin",
            slave_user="old_user",
            status=WechatAccountRepository.STATUS_EXPIRED,
        )

    saved_session = SessionState(
        token="token-new",
        cookies={"bizuin": "new-bizuin", "slave_user": "new_user"},
        user_agent="saved-agent",
    )
    factory = fake_login_client_factory(
        statuses=[
            LoginStatus.WAITING_FOR_SCAN,
            LoginStatus.SCANNED,
            LoginStatus.CONFIRMED,
        ],
        session_state=saved_session,
    )
    manager = WebLoginManager(
        session_store=SessionStore(tmp_path / "data" / "session.json"),
        database_path=database_path,
        sessions_dir=sessions_dir,
        login_client_factory=factory,
        poll_interval_seconds=0.01,
    )

    await manager.start_or_get_login(account_name="更新后账号", wechat_account_id=account_id)
    await wait_for_no_current_login(manager)

    async with database.connect() as conn:
        account = await WechatAccountRepository(conn).get(account_id)
        accounts = await WechatAccountRepository(conn).list_accounts()

    assert len(accounts) == 1
    assert account["name"] == "更新后账号"
    assert account["status"] == WechatAccountRepository.STATUS_AVAILABLE
    assert account["bizuin"] == "new-bizuin"
    assert account["slave_user"] == "new_user"
    assert account["session_file"] == f"sessions/account-{account_id}.json"
    assert (tmp_path / "data" / str(account["session_file"])).exists()


@pytest.mark.anyio
async def test_expired_login_clears_current_active_attempt(tmp_path: Path) -> None:
    manager = WebLoginManager(
        session_store=SessionStore(tmp_path / "session.json"),
        login_client_factory=fake_login_client_factory(statuses=[LoginStatus.EXPIRED]),
        poll_interval_seconds=0.01,
    )

    created = await manager.start_or_get_login()

    assert created.status == WebLoginStatus.PENDING

    await wait_for_no_current_login(manager)


@pytest.mark.anyio
async def test_failed_login_returns_error_message_and_clears_current_active_attempt(
    tmp_path: Path,
) -> None:
    manager = WebLoginManager(
        session_store=SessionStore(tmp_path / "session.json"),
        login_client_factory=fake_login_client_factory(
            prepare_error=RuntimeError("prepare failed")
        ),
        poll_interval_seconds=0.01,
    )

    created = await manager.start_or_get_login()

    assert created.status == WebLoginStatus.FAILED
    assert created.errorMessage == "prepare failed"
    assert await manager.get_current_login() is None


@pytest.mark.anyio
async def test_poll_error_clears_current_active_attempt_and_closes_client(
    tmp_path: Path,
) -> None:
    factory = fake_login_client_factory(
        poll_error=RuntimeError("poll failed")
    )
    manager = WebLoginManager(
        session_store=SessionStore(tmp_path / "session.json"),
        login_client_factory=factory,
        poll_interval_seconds=0.01,
    )

    created = await manager.start_or_get_login()

    assert created.status == WebLoginStatus.PENDING
    await wait_for_no_current_login(manager)
    await wait_for_client_closed(factory)
