from pathlib import Path

import pytest
import respx
from httpx import Response

from wechat_mp_scraper.auth.login import (
    LoginSessionContext,
    LoginStatus,
    WechatMpLoginClient,
    build_session_state_from_browser_context,
    parse_cookie_header,
    parse_scan_status,
    parse_token_from_redirect,
)
from wechat_mp_scraper.auth.session import SessionState, SessionStore


def test_session_store_round_trips_state(tmp_path: Path) -> None:
    store = SessionStore(tmp_path / "session.json")
    state = SessionState(
        token="123",
        cookies={"bizuin": "1", "slave_user": "demo"},
        user_agent="ua",
    )

    store.save(state)
    loaded = store.load()

    assert loaded is not None
    assert loaded.token == "123"
    assert loaded.cookies["bizuin"] == "1"


def test_parse_token_from_redirect_extracts_token() -> None:
    token = parse_token_from_redirect(
        "https://mp.weixin.qq.com/cgi-bin/home?t=home/index&lang=zh_CN&token=960761407"
    )

    assert token == "960761407"


def test_parse_token_from_redirect_rejects_missing_token() -> None:
    with pytest.raises(ValueError, match="missing token"):
        parse_token_from_redirect("https://mp.weixin.qq.com/cgi-bin/home?t=home/index")


def test_parse_cookie_header_extracts_expected_pairs() -> None:
    cookies = parse_cookie_header("bizuin=1; slave_user=gh_demo; mm_lang=zh_CN")

    assert cookies == {
        "bizuin": "1",
        "slave_user": "gh_demo",
        "mm_lang": "zh_CN",
    }


def test_parse_scan_status_maps_waiting_payload() -> None:
    status = parse_scan_status(
        {
            "acct_size": 0,
            "base_resp": {"err_msg": "ok", "ret": 0},
            "binduin": 0,
            "status": 0,
            "user_category": 0,
        }
    )

    assert status.status is LoginStatus.WAITING_FOR_SCAN
    assert status.acct_size == 0


def test_build_session_state_from_browser_context_uses_redirect_url() -> None:
    state = build_session_state_from_browser_context(
        cookie_header="bizuin=1; slave_user=gh_demo",
        redirect_url="https://mp.weixin.qq.com/cgi-bin/home?t=home/index&lang=zh_CN&token=960761407",
        user_agent="ua",
    )

    assert state.token == "960761407"
    assert state.cookies["slave_user"] == "gh_demo"


@pytest.mark.asyncio
@respx.mock
async def test_prepare_qrcode_login_returns_session_context() -> None:
    respx.get("https://mp.weixin.qq.com/").mock(
        return_value=Response(
            200,
            headers=[("set-cookie", "ua_id=test-ua; Path=/; Secure; HttpOnly")],
            text="ok",
        )
    )
    respx.get(
        "https://mp.weixin.qq.com/webpoc/cgi/chat/checkChatPermission"
    ).mock(
        return_value=Response(
            200,
            headers=[("set-cookie", "wxuin=test-wxuin; Path=/")],
            json={"ret": 0, "can": False},
        )
    )
    respx.post("https://mp.weixin.qq.com/cgi-bin/bizlogin").mock(
        side_effect=[
            Response(200, json={"base_resp": {"ret": 0, "err_msg": "ok"}}),
            Response(
                200,
                headers=[
                    ("set-cookie", "uuid=test-uuid; Path=/; Secure; HttpOnly"),
                    ("set-cookie", "bizuin=EXPIRED; Path=/; Secure; HttpOnly"),
                ],
                json={"base_resp": {"ret": 0, "err_msg": "ok"}},
            ),
        ]
    )

    client = WechatMpLoginClient(user_agent="ua")

    context = await client.prepare_qrcode_login()

    assert isinstance(context, LoginSessionContext)
    assert context.cookies["uuid"] == "test-uuid"
    assert context.cookies["ua_id"] == "test-ua"
    assert context.cookies["wxuin"] == "test-wxuin"
    assert "scanloginqrcode" in context.qrcode_url


@pytest.mark.asyncio
@respx.mock
async def test_complete_login_returns_session_state() -> None:
    respx.post("https://mp.weixin.qq.com/cgi-bin/bizlogin?action=login").mock(
        return_value=Response(
            200,
            headers=[
                ("set-cookie", "slave_user=gh_demo; Path=/; Secure; HttpOnly"),
                ("set-cookie", "data_ticket=abc123; Path=/; Secure; HttpOnly"),
            ],
            json={
                "base_resp": {"ret": 0, "err_msg": "ok"},
                "redirect_url": "https://mp.weixin.qq.com/cgi-bin/home?t=home/index&lang=zh_CN&token=960761407",
            },
        )
    )

    client = WechatMpLoginClient(user_agent="ua")
    context = LoginSessionContext(
        session_id="sid-1",
        fingerprint="fingerprint-1",
        qrcode_url="https://mp.weixin.qq.com/cgi-bin/scanloginqrcode?action=getqrcode",
        cookies={"uuid": "uuid-1"},
    )

    state = await client.complete_login(context)

    assert state.token == "960761407"
    assert state.cookies["slave_user"] == "gh_demo"
    assert state.user_agent == "ua"


@pytest.mark.asyncio
@respx.mock
async def test_fetch_qrcode_image_returns_binary_bytes() -> None:
    route = respx.get("https://mp.weixin.qq.com/cgi-bin/scanloginqrcode").mock(
        return_value=Response(200, content=b"jpeg-binary")
    )

    client = WechatMpLoginClient(user_agent="ua")
    context = LoginSessionContext(
        session_id="sid-1",
        fingerprint="fingerprint-1",
        qrcode_url="https://mp.weixin.qq.com/cgi-bin/scanloginqrcode?action=getqrcode&random=1&login_appid=",
        cookies={"uuid": "uuid-1", "wxuin": "wx-1"},
    )

    image = await client.fetch_qrcode_image(context)

    assert image == b"jpeg-binary"
    assert route.called
