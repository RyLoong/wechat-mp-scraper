from pathlib import Path
import sys
from datetime import UTC, datetime

import anyio

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from wechat_mp_scraper.db.repositories.task_repo import TaskNotFoundError
from wechat_mp_scraper.db.database import Database
from wechat_mp_scraper.db.repositories.wechat_account_repo import WechatAccountRepository
from web_api_helpers import authenticated_client, create_test_app
from wechat_mp_scraper.api import deps as web_deps
from wechat_mp_scraper.api.deps import get_article_content_service, get_task_execution
from wechat_mp_scraper.api.services.web_login_manager import WebLoginManager
from wechat_mp_scraper.auth.login import LoginSessionContext, LoginStatus, ScanStatus
from wechat_mp_scraper.auth.session import SessionState, SessionStore
from wechat_mp_scraper.models.article import ArticleListItem, ArticleListResponse
from wechat_mp_scraper.services import task_service as task_service_module


def _create_wechat_account(tmp_path: Path) -> int:
    async def insert() -> int:
        database = Database(tmp_path / "data" / "wechat_mp.db")
        await database.initialize()
        async with database.connect() as conn:
            return await WechatAccountRepository(conn).create(
                name="测试账号",
                session_file="sessions/account-1.json",
                bizuin="1",
                slave_user="gh_test",
            )

    return anyio.run(insert)


def _task_payload(*, name: str, fakeid: str, account_name: str, account_alias: str | None, cron_expr: str, wechat_account_id: int = 1) -> dict[str, object]:
    return {
        "wechatAccountId": wechat_account_id,
        "name": name,
        "fakeid": fakeid,
        "accountName": account_name,
        "accountAlias": account_alias,
        "cronExpr": cron_expr,
    }


class FakeWechatMpLoginClient:
    async def prepare_qrcode_login(self) -> LoginSessionContext:
        return LoginSessionContext(
            session_id="session-1",
            fingerprint="fingerprint-1",
            qrcode_url="https://mp.weixin.qq.com/cgi-bin/scanloginqrcode?action=getqrcode",
            cookies={"bizuin": "123"},
        )

    async def fetch_qrcode_image(self, context: LoginSessionContext) -> bytes:
        del context
        return b"fake-qrcode-image"

    async def poll_scan_status(self, context: LoginSessionContext) -> ScanStatus:
        del context
        return ScanStatus(status=LoginStatus.WAITING_FOR_SCAN)

    async def complete_login(self, context: LoginSessionContext) -> SessionState:
        del context
        return SessionState(
            token="saved-token",
            cookies={"bizuin": "123"},
            user_agent="fake-agent",
        )

    async def close(self) -> None:
        return None


class FakeLoginClientFactory:
    def __call__(self) -> FakeWechatMpLoginClient:
        return FakeWechatMpLoginClient()


def test_create_task_and_list_with_enabled_filter(tmp_path, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(
        task_service_module,
        "_default_now",
        lambda timezone: datetime.fromisoformat("2026-04-16T10:15:00+08:00"),
    )
    client = authenticated_client()
    account_id = _create_wechat_account(tmp_path)

    first = client.post(
        "/api/v1/tasks",
        json={
            "wechatAccountId": account_id,
            "name": "reqable-daily",
            "fakeid": "Mzk0ODcxODM2Mg==",
            "accountName": "Reqable",
            "accountAlias": "reqable",
            "cronExpr": "0 */2 * * *",
        },
    )
    second = client.post(
        "/api/v1/tasks",
        json={
            "wechatAccountId": account_id,
            "name": "reqable-hourly",
            "fakeid": "Mzk0ODcxODM2Mw==",
            "accountName": "Reqable Mirror",
            "accountAlias": "reqable-mirror",
            "cronExpr": "0 * * * *",
        },
    )
    pause = client.post(f"/api/v1/tasks/{second.json()['id']}/pause")

    all_tasks = client.get("/api/v1/tasks")
    enabled_tasks = client.get("/api/v1/tasks?enabled=true")
    disabled_tasks = client.get("/api/v1/tasks?enabled=false")

    assert first.status_code == 201
    assert second.status_code == 201
    assert pause.status_code == 204

    assert all_tasks.status_code == 200
    assert all_tasks.json()["total"] == 2
    assert len(all_tasks.json()["items"]) == 2

    assert enabled_tasks.status_code == 200
    assert enabled_tasks.json() == {
        "items": [
            {
                "id": first.json()["id"],
                "wechatAccountId": account_id,
                "name": "reqable-daily",
                "fakeid": "Mzk0ODcxODM2Mg==",
                "accountName": "Reqable",
                "accountAlias": "reqable",
                "cronExpr": "0 */2 * * *",
                "enabled": True,
                "pausedReason": None,
                "lastStatus": None,
                "lastError": None,
                "lastRunAt": None,
                "nextRunAt": "2026-04-16 12:00:00",
            }
        ],
        "page": 1,
        "pageSize": 20,
        "total": 1,
    }

    assert disabled_tasks.status_code == 200
    assert disabled_tasks.json() == {
        "items": [
            {
                "id": second.json()["id"],
                "wechatAccountId": account_id,
                "name": "reqable-hourly",
                "fakeid": "Mzk0ODcxODM2Mw==",
                "accountName": "Reqable Mirror",
                "accountAlias": "reqable-mirror",
                "cronExpr": "0 * * * *",
                "enabled": False,
                "pausedReason": "manual",
                "lastStatus": None,
                "lastError": None,
                "lastRunAt": None,
                "nextRunAt": None,
            }
        ],
        "page": 1,
        "pageSize": 20,
        "total": 1,
    }


def test_list_tasks_applies_pagination_window(tmp_path, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(
        task_service_module,
        "_default_now",
        lambda timezone: datetime.fromisoformat("2026-04-16T10:15:00+08:00"),
    )
    client = authenticated_client()
    account_id = _create_wechat_account(tmp_path)

    for index in range(3):
        response = client.post(
            "/api/v1/tasks",
            json={
                "wechatAccountId": account_id,
                "name": f"task-{index}",
                "fakeid": f"fakeid-{index}",
                "accountName": f"Account {index}",
                "accountAlias": f"account-{index}",
                "cronExpr": "0 */2 * * *",
            },
        )
        assert response.status_code == 201

    response = client.get("/api/v1/tasks?page=2&pageSize=1")

    assert response.status_code == 200
    assert response.json() == {
        "items": [
            {
                "id": 2,
                "wechatAccountId": account_id,
                "name": "task-1",
                "fakeid": "fakeid-1",
                "accountName": "Account 1",
                "accountAlias": "account-1",
                "cronExpr": "0 */2 * * *",
                "enabled": True,
                "pausedReason": None,
                "lastStatus": None,
                "lastError": None,
                "lastRunAt": None,
                "nextRunAt": "2026-04-16 12:00:00",
            }
        ],
        "page": 2,
        "pageSize": 1,
        "total": 3,
    }


def test_list_tasks_returns_shanghai_time_without_iso_separator(tmp_path, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(
        task_service_module,
        "_default_now",
        lambda timezone: datetime.fromisoformat("2026-05-20T15:59:18+08:00"),
    )
    client = authenticated_client()
    account_id = _create_wechat_account(tmp_path)

    create_response = client.post(
        "/api/v1/tasks",
        json={
            "wechatAccountId": account_id,
            "name": "reqable-hourly",
            "fakeid": "Mzk0ODcxODM2Mg==",
            "accountName": "Reqable",
            "accountAlias": "reqable",
            "cronExpr": "0 * * * *",
        },
    )

    assert create_response.status_code == 201
    assert create_response.json()["nextRunAt"] == "2026-05-20 16:00:00"


def test_account_and_login_timestamps_use_shanghai_display_format(tmp_path, monkeypatch) -> None:
    async def insert_with_utc_timestamp() -> int:
        database = Database(tmp_path / "data" / "wechat_mp.db")
        await database.initialize()
        async with database.connect() as conn:
            account_id = await WechatAccountRepository(conn).create(
                name="测试账号",
                session_file="sessions/account-1.json",
                bizuin="1",
                slave_user="gh_test",
            )
            await conn.execute(
                """
                UPDATE wechat_accounts
                SET last_login_at = ?, updated_at = ?
                WHERE id = ?
                """,
                (
                    "2026-05-20T07:58:13.404058+00:00",
                    "2026-05-20T07:58:13.404058+00:00",
                    account_id,
                ),
            )
            return account_id

    monkeypatch.chdir(tmp_path)
    account_id = anyio.run(insert_with_utc_timestamp)
    client = authenticated_client()

    accounts_response = client.get("/api/v1/accounts?page=1&pageSize=20")

    assert accounts_response.status_code == 200
    assert accounts_response.json()["items"][0] == {
        "id": account_id,
        "name": "测试账号",
        "bizuin": "1",
        "slaveUser": "gh_test",
        "status": "available",
        "lastLoginAt": "2026-05-20 15:58:13",
        "lastCheckedAt": None,
        "updatedAt": "2026-05-20 15:58:13",
    }

    manager = WebLoginManager(
        session_store=SessionStore(tmp_path / "session.json"),
        login_client_factory=FakeLoginClientFactory(),
    )
    monkeypatch.setattr(manager, "_utcnow", lambda: datetime(2026, 5, 20, 7, 58, 13, 404058, tzinfo=UTC))
    app = create_test_app(tmp_path)
    app.dependency_overrides[web_deps.get_web_login_manager] = lambda: manager
    login_client = authenticated_client(app)

    login_response = login_client.post("/api/v1/session/login")

    assert login_response.status_code == 200
    login_payload = login_response.json()
    assert login_payload["createdAt"] == "2026-05-20 15:58:13"
    assert login_payload["expiresAt"] == "2026-05-20 16:01:13"


def test_create_task_returns_invalid_input_for_invalid_cron(tmp_path, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)
    client = authenticated_client()
    account_id = _create_wechat_account(tmp_path)

    response = client.post(
        "/api/v1/tasks",
        json={
            "wechatAccountId": account_id,
            "name": "reqable-daily",
            "fakeid": "Mzk0ODcxODM2Mg==",
            "accountName": "Reqable",
            "accountAlias": "reqable",
            "cronExpr": "invalid",
        },
        headers={"X-Trace-Id": "trace-invalid-cron"},
    )

    assert response.status_code == 400
    assert response.headers["X-Trace-Id"] == "trace-invalid-cron"
    assert response.json() == {
        "code": "invalid_input",
        "message": "invalid cron expression",
        "traceId": "trace-invalid-cron",
    }


def test_create_task_uses_validation_error_shape(tmp_path, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)
    client = authenticated_client()

    response = client.post(
        "/api/v1/tasks",
        json={
            "name": "   ",
            "fakeid": "Mzk0ODcxODM2Mg==",
            "accountName": "Reqable",
            "accountAlias": "reqable",
            "cronExpr": "0 */2 * * *",
        },
        headers={"X-Trace-Id": "trace-invalid-task-payload"},
    )

    assert response.status_code == 400
    assert response.headers["X-Trace-Id"] == "trace-invalid-task-payload"
    assert response.json() == {
        "code": "invalid_input",
        "message": "invalid input",
        "traceId": "trace-invalid-task-payload",
    }


def test_create_task_with_missing_wechat_account_returns_not_found(tmp_path, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)
    client = authenticated_client()

    response = client.post(
        "/api/v1/tasks",
        json={
            "wechatAccountId": 404,
            "name": "reqable-daily",
            "fakeid": "Mzk0ODcxODM2Mg==",
            "accountName": "Reqable",
            "accountAlias": "reqable",
            "cronExpr": "0 */2 * * *",
        },
        headers={"X-Trace-Id": "trace-missing-wechat-account"},
    )

    assert response.status_code == 404
    assert response.headers["X-Trace-Id"] == "trace-missing-wechat-account"
    assert response.json() == {
        "code": "wechat_account_not_found",
        "message": "wechat account not found: 404",
        "traceId": "trace-missing-wechat-account",
    }


def test_pause_and_resume_task(tmp_path, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)
    client = authenticated_client()
    account_id = _create_wechat_account(tmp_path)
    create = client.post(
        "/api/v1/tasks",
        json={
            "wechatAccountId": account_id,
            "name": "reqable-daily",
            "fakeid": "Mzk0ODcxODM2Mg==",
            "accountName": "Reqable",
            "accountAlias": "reqable",
            "cronExpr": "0 */2 * * *",
        },
    )
    task_id = create.json()["id"]

    pause = client.post(f"/api/v1/tasks/{task_id}/pause")
    resume = client.post(f"/api/v1/tasks/{task_id}/resume")
    enabled_tasks = client.get("/api/v1/tasks?enabled=true")

    assert pause.status_code == 204
    assert resume.status_code == 204
    assert enabled_tasks.status_code == 200
    assert [item["id"] for item in enabled_tasks.json()["items"]] == [task_id]


def test_delete_task_archives_it_and_hides_it_from_default_list(tmp_path, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)
    client = authenticated_client()
    account_id = _create_wechat_account(tmp_path)
    create = client.post(
        "/api/v1/tasks",
        json={
            "wechatAccountId": account_id,
            "name": "reqable-daily",
            "fakeid": "Mzk0ODcxODM2Mg==",
            "accountName": "Reqable",
            "accountAlias": "reqable",
            "cronExpr": "0 */2 * * *",
        },
    )
    task_id = create.json()["id"]

    delete_response = client.delete(f"/api/v1/tasks/{task_id}")
    list_response = client.get("/api/v1/tasks")
    detail_response = client.get(f"/api/v1/tasks/{task_id}")

    assert delete_response.status_code == 204
    assert list_response.status_code == 200
    assert list_response.json() == {
        "items": [],
        "page": 1,
        "pageSize": 20,
        "total": 0,
    }
    assert detail_response.status_code == 404


def test_pause_not_found_returns_task_not_found_error(tmp_path, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)
    client = authenticated_client()

    response = client.post(
        "/api/v1/tasks/404/pause",
        headers={"X-Trace-Id": "trace-task-not-found"},
    )

    assert response.status_code == 404
    assert response.headers["X-Trace-Id"] == "trace-task-not-found"
    assert response.json() == {
        "code": "task_not_found",
        "message": "task not found: 404",
        "traceId": "trace-task-not-found",
    }


def test_delete_not_found_returns_task_not_found_error(tmp_path, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)
    client = authenticated_client()

    response = client.delete(
        "/api/v1/tasks/404",
        headers={"X-Trace-Id": "trace-task-delete-not-found"},
    )

    assert response.status_code == 404
    assert response.headers["X-Trace-Id"] == "trace-task-delete-not-found"
    assert response.json() == {
        "code": "task_not_found",
        "message": "task not found: 404",
        "traceId": "trace-task-delete-not-found",
    }


def test_run_now_returns_execution_summary(tmp_path: Path) -> None:
    class FakeExecutionService:
        async def run_task(self, task_id: int) -> dict[str, int | str]:
            assert task_id == 7
            return {"status": "success", "new_count": 1}

    app = create_test_app(tmp_path)
    app.dependency_overrides[get_task_execution] = lambda: FakeExecutionService()
    client = authenticated_client(app)

    response = client.post("/api/v1/tasks/7/run")

    assert response.status_code == 200
    assert response.json() == {"status": "success", "newCount": 1}


def test_run_now_uses_article_content_service_dependency(tmp_path, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)
    observed_calls: list[tuple[int, str]] = []

    async def fake_fetch_articles(_settings, _account_repo, *, fakeid: str, wechat_account_id: int) -> list[dict[str, object]]:
        assert fakeid == "Mzk0ODcxODM2Mg=="
        return [
            {
                "title": "Reqable v3.0",
                "url": "https://mp.weixin.qq.com/s/example",
                "digest": "digest",
                "cover": "https://example.com/cover.png",
                "publish_time": 1710000000,
                "author_name": "Reqable",
                "appmsgid": 100,
                "aid": "aid-1",
                "itemidx": 1,
                "raw": {"title": "Reqable v3.0"},
            }
        ]

    class FakeArticleContentService:
        async def fetch_one(self, *, article_id: int, source_url: str) -> dict[str, object]:
            observed_calls.append((article_id, source_url))
            return {
                "status": "success",
                "article_id": article_id,
                "markdown_path": f"articles/{article_id}/content.md",
                "text_path": f"articles/{article_id}/content.txt",
            }

    monkeypatch.setattr(web_deps, "_fetch_articles_for_task", fake_fetch_articles)

    app = create_test_app(tmp_path)
    app.dependency_overrides[get_article_content_service] = lambda: FakeArticleContentService()
    client = authenticated_client(app)
    account_id = _create_wechat_account(tmp_path)

    create_response = client.post(
        "/api/v1/tasks",
        json={
            "wechatAccountId": account_id,
            "name": "reqable-daily",
            "fakeid": "Mzk0ODcxODM2Mg==",
            "accountName": "Reqable",
            "accountAlias": "reqable",
            "cronExpr": "0 */2 * * *",
        },
    )
    task_id = create_response.json()["id"]

    response = client.post(f"/api/v1/tasks/{task_id}/run")

    assert response.status_code == 200
    assert response.json() == {"status": "success", "newCount": 1}
    assert observed_calls == [
        (1, "https://mp.weixin.qq.com/s/example"),
    ]


def test_api_fetch_articles_for_task_fetches_first_page_only(tmp_path, monkeypatch) -> None:
    calls: list[tuple[str, int, int]] = []
    closed = False

    class FakeClient:
        async def close(self) -> None:
            nonlocal closed
            closed = True

    async def fake_list_articles(client, *, fakeid: str, begin: int, count: int):
        del client
        calls.append((fakeid, begin, count))
        return ArticleListResponse(
            total_count=50,
            publish_count=50,
            masssend_count=0,
            items=[
                ArticleListItem(
                    aid="10001_1",
                    title="A",
                    url="https://mp.weixin.qq.com/s/a",
                    digest="digest-a",
                    cover="https://mmbiz.qpic.cn/a.jpg",
                    publish_time=1775641485,
                    appmsgid=10001,
                    itemidx=1,
                    author_name="Reqable",
                    raw={"aid": "10001_1"},
                )
            ],
        )

    settings = web_deps.Settings(data_dir=tmp_path)
    monkeypatch.setattr(
        web_deps.ApiClient,
        "from_session_file",
        classmethod(lambda cls, *, store_path: FakeClient()),
    )
    monkeypatch.setattr(web_deps, "list_articles", fake_list_articles)

    async def run_fetch() -> list[dict[str, object]]:
        class FakeAccountRepo:
            async def get(self, account_id: int) -> dict[str, object]:
                assert account_id == 1
                return {"session_file": "sessions/account-1.json"}

        return await web_deps._fetch_articles_for_task(settings, FakeAccountRepo(), fakeid="MzA3NzQxODM2Mg==", wechat_account_id=1)

    result = anyio.run(run_fetch)

    assert [item["url"] for item in result] == ["https://mp.weixin.qq.com/s/a"]
    assert calls == [("MzA3NzQxODM2Mg==", 0, 20)]
    assert closed


def test_run_now_not_found_returns_task_not_found_error(tmp_path: Path) -> None:
    class MissingExecutionService:
        async def run_task(self, task_id: int) -> dict[str, int | str]:
            raise TaskNotFoundError(task_id)

    app = create_test_app(tmp_path)
    app.dependency_overrides[get_task_execution] = lambda: MissingExecutionService()
    client = authenticated_client(app)

    response = client.post(
        "/api/v1/tasks/9/run",
        headers={"X-Trace-Id": "trace-run-task-not-found"},
    )

    assert response.status_code == 404
    assert response.headers["X-Trace-Id"] == "trace-run-task-not-found"
    assert response.json() == {
        "code": "task_not_found",
        "message": "task not found: 9",
        "traceId": "trace-run-task-not-found",
    }
