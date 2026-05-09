from pathlib import Path

import pytest
import respx
from httpx import Response

from wechat_mp_scraper.auth.session import SessionState, SessionStore
from wechat_mp_scraper.models.account import AccountSearchItem, AccountSearchResponse


def test_account_search_models_normalize_blank_fields() -> None:
    payload = {
        "fakeid": "Mzk0ODcxODM2Mg==",
        "nickname": "Reqable",
        "alias": "",
        "round_head_img": "http://mmbiz.qpic.cn/example.png",
        "service_type": 1,
        "signature": "",
        "username": "",
        "verify_status": 2,
    }

    item = AccountSearchItem.from_payload(payload)
    response = AccountSearchResponse(total=1, items=[item])

    assert item.fakeid == "Mzk0ODcxODM2Mg=="
    assert item.nickname == "Reqable"
    assert item.alias is None
    assert item.signature is None
    assert item.username is None
    assert item.raw == payload
    assert response.total == 1


@pytest.mark.asyncio
@respx.mock
async def test_api_client_uses_saved_session_for_json_requests(tmp_path: Path) -> None:
    from wechat_mp_scraper.wechat_mp.client import ApiClient

    store = SessionStore(tmp_path / "session.json")
    store.save(
        SessionState(
            token="960761407",
            cookies={"bizuin": "1", "slave_user": "gh_demo"},
            user_agent="ua",
        )
    )
    route = respx.get("https://mp.weixin.qq.com/cgi-bin/searchbiz").mock(
        return_value=Response(
            200,
            json={"base_resp": {"ret": 0, "err_msg": "ok"}, "list": [], "total": 0},
        )
    )

    client = ApiClient.from_session_file(store_path=tmp_path / "session.json")
    try:
        payload = await client.get_json(
            "/cgi-bin/searchbiz",
            params={
                "action": "search_biz",
                "query": "reqable",
                "begin": "0",
                "count": "5",
            },
        )
    finally:
        await client.close()

    assert payload["total"] == 0
    assert route.called
    request = route.calls[0].request
    assert request.headers["user-agent"] == "ua"
    assert request.url.params["token"] == "960761407"
    assert request.url.params["lang"] == "zh_CN"
    assert request.url.params["f"] == "json"
    assert request.url.params["ajax"] == "1"


def test_api_client_requires_session_file(tmp_path: Path) -> None:
    from wechat_mp_scraper.wechat_mp.client import ApiClient, MissingSessionError

    with pytest.raises(MissingSessionError):
        ApiClient.from_session_file(store_path=tmp_path / "missing.json")


@pytest.mark.asyncio
@respx.mock
async def test_api_client_raises_api_error_for_non_zero_base_resp() -> None:
    from wechat_mp_scraper.wechat_mp.client import ApiClient, SessionExpiredError

    respx.get("https://mp.weixin.qq.com/cgi-bin/searchbiz").mock(
        return_value=Response(
            200,
            json={"base_resp": {"ret": 200013, "err_msg": "invalid session"}},
        )
    )
    client = ApiClient(
        session=SessionState(
            token="960761407",
            cookies={"bizuin": "1"},
            user_agent="ua",
        )
    )
    try:
        with pytest.raises(SessionExpiredError, match="invalid session"):
            await client.get_json(
                "/cgi-bin/searchbiz",
                params={
                    "action": "search_biz",
                    "query": "reqable",
                    "begin": "0",
                    "count": "5",
                },
            )
    finally:
        await client.close()


@pytest.mark.asyncio
@respx.mock
async def test_api_client_treats_freq_control_as_api_error_not_session_expired() -> None:
    from wechat_mp_scraper.wechat_mp.client import ApiClient, ApiError

    respx.get("https://mp.weixin.qq.com/cgi-bin/searchbiz").mock(
        return_value=Response(
            200,
            json={"base_resp": {"ret": -3, "err_msg": "freq control"}},
        )
    )
    client = ApiClient(
        session=SessionState(
            token="960761407",
            cookies={"bizuin": "1"},
            user_agent="ua",
        )
    )
    try:
        with pytest.raises(ApiError, match="freq control") as exc_info:
            await client.get_json(
                "/cgi-bin/searchbiz",
                params={
                    "action": "search_biz",
                    "query": "reqable",
                    "begin": "0",
                    "count": "5",
                },
            )
        assert type(exc_info.value) is ApiError
    finally:
        await client.close()


@pytest.mark.asyncio
@respx.mock
async def test_api_client_raises_missing_session_error_when_redirected_to_login() -> None:
    from wechat_mp_scraper.wechat_mp.client import ApiClient, MissingSessionError

    respx.get("https://mp.weixin.qq.com/cgi-bin/searchbiz").mock(
        return_value=Response(
            302,
            headers={"Location": "/cgi-bin/loginpage?t=wxm2-login&lang=zh_CN"},
        )
    )
    client = ApiClient(
        session=SessionState(
            token="960761407",
            cookies={"bizuin": "1"},
            user_agent="ua",
        )
    )
    try:
        with pytest.raises(MissingSessionError, match="session expired"):
            await client.get_json(
                "/cgi-bin/searchbiz",
                params={
                    "action": "search_biz",
                    "query": "reqable",
                    "begin": "0",
                    "count": "5",
                },
            )
    finally:
        await client.close()


@pytest.mark.asyncio
@respx.mock
async def test_search_accounts_parses_validated_payload() -> None:
    from wechat_mp_scraper.wechat_mp.account import search_accounts
    from wechat_mp_scraper.wechat_mp.client import ApiClient

    respx.get("https://mp.weixin.qq.com/cgi-bin/searchbiz").mock(
        return_value=Response(
            200,
            json={
                "base_resp": {"ret": 0, "err_msg": "ok"},
                "list": [
                    {
                        "fakeid": "Mzk0ODcxODM2Mg==",
                        "nickname": "Reqable",
                        "alias": "",
                        "round_head_img": "http://mmbiz.qpic.cn/example.png",
                        "service_type": 1,
                        "signature": "Reqable signature",
                        "username": "",
                        "verify_status": 2,
                    }
                ],
                "total": 1,
            },
        )
    )
    client = ApiClient(
        session=SessionState(
            token="960761407",
            cookies={"bizuin": "1", "slave_user": "gh_demo"},
            user_agent="ua",
        )
    )
    try:
        response = await search_accounts(client, keyword="reqable")
    finally:
        await client.close()

    assert response.total == 1
    assert response.items[0].fakeid == "Mzk0ODcxODM2Mg=="
    assert response.items[0].nickname == "Reqable"
    assert response.items[0].alias is None


@pytest.mark.asyncio
async def test_search_accounts_rejects_blank_keyword() -> None:
    from wechat_mp_scraper.wechat_mp.account import search_accounts
    from wechat_mp_scraper.wechat_mp.client import ApiClient

    client = ApiClient(
        session=SessionState(
            token="960761407",
            cookies={"bizuin": "1"},
            user_agent="ua",
        )
    )
    try:
        with pytest.raises(ValueError, match="keyword must not be empty"):
            await search_accounts(client, keyword="   ")
    finally:
        await client.close()
