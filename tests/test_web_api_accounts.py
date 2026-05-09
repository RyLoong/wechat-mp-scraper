from pathlib import Path
import sys

import anyio
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from wechat_mp_scraper.wechat_mp.client import ApiError, SessionExpiredError
from wechat_mp_scraper.models.account import AccountSearchItem, AccountSearchResponse
from web_api_helpers import authenticated_client, create_test_app, login_client
from wechat_mp_scraper.api.deps import get_account_search
from wechat_mp_scraper.db.database import Database
from wechat_mp_scraper.db.repositories.task_repo import TaskRepository
from wechat_mp_scraper.db.repositories.wechat_account_repo import WechatAccountRepository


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


def test_list_wechat_accounts_returns_persisted_accounts(tmp_path, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)
    account_id = _create_wechat_account(tmp_path)
    client = authenticated_client()

    response = client.get("/api/v1/accounts?page=1&pageSize=20")

    assert response.status_code == 200
    payload = response.json()
    assert payload["page"] == 1
    assert payload["pageSize"] == 20
    assert payload["total"] == 1
    assert payload["items"] == [
        {
            "id": account_id,
            "name": "测试账号",
            "bizuin": "1",
            "slaveUser": "gh_test",
            "status": "available",
            "lastLoginAt": payload["items"][0]["lastLoginAt"],
            "lastCheckedAt": None,
            "updatedAt": payload["items"][0]["updatedAt"],
        }
    ]


def test_delete_wechat_account_archives_it(tmp_path, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)
    account_id = _create_wechat_account(tmp_path)
    client = authenticated_client()

    delete_response = client.delete(f"/api/v1/accounts/{account_id}")
    list_response = client.get("/api/v1/accounts?page=1&pageSize=20")

    assert delete_response.status_code == 204
    assert list_response.status_code == 200
    assert list_response.json() == {
        "items": [],
        "page": 1,
        "pageSize": 20,
        "total": 0,
    }


def test_delete_wechat_account_used_by_task_returns_conflict(tmp_path, monkeypatch) -> None:
    async def arrange() -> int:
        database = Database(tmp_path / "data" / "wechat_mp.db")
        await database.initialize()
        async with database.connect() as conn:
            account_id = await WechatAccountRepository(conn).create(
                name="测试账号",
                session_file="sessions/account-1.json",
                bizuin="1",
                slave_user="gh_test",
            )
            await TaskRepository(conn).create(
                wechat_account_id=account_id,
                name="reqable",
                fakeid="Mzk0ODcxODM2Mg==",
                cron_expr="*/30 * * * *",
                account_name="Reqable",
                account_alias="reqable",
            )
            return account_id

    monkeypatch.chdir(tmp_path)
    account_id = anyio.run(arrange)
    client = authenticated_client()

    response = client.delete(
        f"/api/v1/accounts/{account_id}",
        headers={"X-Trace-Id": "trace-account-in-use"},
    )

    assert response.status_code == 409
    assert response.headers["X-Trace-Id"] == "trace-account-in-use"
    assert response.json() == {
        "code": "wechat_account_in_use",
        "message": "该微信账号仍被 1 个采集任务使用，请先删除或迁移相关任务。",
        "traceId": "trace-account-in-use",
    }


def test_update_wechat_account_name(tmp_path, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)
    account_id = _create_wechat_account(tmp_path)
    client = authenticated_client()

    response = client.patch(
        f"/api/v1/accounts/{account_id}",
        json={"name": "主采集账号"},
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["id"] == account_id
    assert payload["name"] == "主采集账号"
    assert payload["status"] == "available"


def test_delete_wechat_account_not_found_returns_stable_error(tmp_path, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)
    client = authenticated_client()

    response = client.delete(
        "/api/v1/accounts/404",
        headers={"X-Trace-Id": "trace-account-not-found"},
    )

    assert response.status_code == 404
    assert response.headers["X-Trace-Id"] == "trace-account-not-found"
    assert response.json() == {
        "code": "wechat_account_not_found",
        "message": "wechat account not found: 404",
        "traceId": "trace-account-not-found",
    }


def test_account_search_returns_validated_items() -> None:
    item = AccountSearchItem.from_payload(
        {
            "fakeid": "Mzk0ODcxODM2Mg==",
            "nickname": "Reqable",
            "alias": "reqable",
            "round_head_img": "",
            "service_type": 2,
            "signature": "hello",
            "username": "",
            "verify_status": 1,
        }
    )

    async def fake_search(keyword: str, wechat_account_id: int) -> AccountSearchResponse:
        assert keyword == "reqable"
        assert wechat_account_id == 7
        return AccountSearchResponse(total=1, items=[item])

    app = create_test_app()
    app.dependency_overrides[get_account_search] = lambda: fake_search
    client = authenticated_client(app)

    response = client.post("/api/v1/accounts/search", json={"keyword": "reqable", "wechatAccountId": 7})

    assert response.status_code == 200
    assert response.json() == {
        "items": [
            {
                "fakeid": "Mzk0ODcxODM2Mg==",
                "nickname": "Reqable",
                "alias": "reqable",
                "serviceType": 2,
                "verifyStatus": 1,
                "signature": "hello",
            }
        ],
    }


def test_account_search_returns_invalid_input_error_with_trace_id() -> None:
    client = authenticated_client()

    response = client.post(
        "/api/v1/accounts/search",
        json={"keyword": "   ", "wechatAccountId": 1},
        headers={"X-Trace-Id": "trace-invalid-input"},
    )

    assert response.status_code == 400
    assert response.headers["X-Trace-Id"] == "trace-invalid-input"
    assert response.json() == {
        "code": "invalid_input",
        "message": "invalid input",
        "traceId": "trace-invalid-input",
    }


def test_account_search_returns_session_missing_error(tmp_path, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)
    account_id = _create_wechat_account(tmp_path)
    client = authenticated_client()

    response = client.post(
        "/api/v1/accounts/search",
        json={"keyword": "reqable", "wechatAccountId": account_id},
        headers={"X-Trace-Id": "trace-missing-session"},
    )

    assert response.status_code == 401
    assert response.headers["X-Trace-Id"] == "trace-missing-session"
    assert response.json() == {
        "code": "session_missing",
        "message": "login session not found",
        "traceId": "trace-missing-session",
    }


def test_account_search_returns_account_not_found_error(tmp_path, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)
    client = authenticated_client()

    response = client.post(
        "/api/v1/accounts/search",
        json={"keyword": "reqable", "wechatAccountId": 404},
        headers={"X-Trace-Id": "trace-search-account-not-found"},
    )

    assert response.status_code == 404
    assert response.headers["X-Trace-Id"] == "trace-search-account-not-found"
    assert response.json() == {
        "code": "wechat_account_not_found",
        "message": "wechat account not found: 404",
        "traceId": "trace-search-account-not-found",
    }


def test_account_search_returns_session_expired_error() -> None:
    async def fake_search(_keyword: str, _wechat_account_id: int) -> AccountSearchResponse:
        raise SessionExpiredError("session expired")

    app = create_test_app()
    app.dependency_overrides[get_account_search] = lambda: fake_search
    client = authenticated_client(app)

    response = client.post(
        "/api/v1/accounts/search",
        json={"keyword": "reqable", "wechatAccountId": 1},
        headers={"X-Trace-Id": "trace-session-expired"},
    )

    assert response.status_code == 403
    assert response.headers["X-Trace-Id"] == "trace-session-expired"
    assert response.json() == {
        "code": "session_expired",
        "message": "session expired",
        "traceId": "trace-session-expired",
    }


def test_account_search_returns_wechat_api_error() -> None:
    async def fake_search(_keyword: str, _wechat_account_id: int) -> AccountSearchResponse:
        raise ApiError("invalid args")

    app = create_test_app()
    app.dependency_overrides[get_account_search] = lambda: fake_search
    client = authenticated_client(app)

    response = client.post(
        "/api/v1/accounts/search",
        json={"keyword": "reqable", "wechatAccountId": 1},
        headers={"X-Trace-Id": "trace-wechat-api-error"},
    )

    assert response.status_code == 502
    assert response.headers["X-Trace-Id"] == "trace-wechat-api-error"
    assert response.json() == {
        "code": "wechat_api_error",
        "message": "invalid args",
        "traceId": "trace-wechat-api-error",
    }


def test_account_search_does_not_reclassify_value_error_to_invalid_input() -> None:
    async def fake_search(_keyword: str, _wechat_account_id: int) -> AccountSearchResponse:
        raise ValueError("server-side value error")

    app = create_test_app()
    app.dependency_overrides[get_account_search] = lambda: fake_search
    client = login_client(TestClient(app, raise_server_exceptions=False))

    response = client.post(
        "/api/v1/accounts/search",
        json={"keyword": "reqable", "wechatAccountId": 1},
        headers={"X-Trace-Id": "trace-value-error"},
    )

    assert response.status_code == 500
    assert response.headers["X-Trace-Id"] == "trace-value-error"
    assert response.json() == {
        "code": "internal_error",
        "message": "Internal Server Error",
        "traceId": "trace-value-error",
    }
