from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field
from enum import IntEnum
from urllib.parse import parse_qs, urljoin, urlparse
from typing import Any

import anyio
import httpx

from wechat_mp_scraper.auth.session import SessionState


class LoginStatus(IntEnum):
    WAITING_FOR_SCAN = 0
    CONFIRMED = 1
    CANCELLED = 2
    EXPIRED = 3
    SCANNED = 4


@dataclass(slots=True)
class ScanStatus:
    status: LoginStatus
    acct_size: int = 0
    binduin: int = 0
    raw: dict[str, Any] = field(default_factory=dict)


@dataclass(slots=True)
class LoginSessionContext:
    session_id: str
    fingerprint: str
    qrcode_url: str
    cookies: dict[str, str]


class LoginFlowError(RuntimeError):
    """Raised when the WeChat MP login flow returns an unexpected response."""


def parse_token_from_redirect(redirect_url: str) -> str:
    query = parse_qs(urlparse(redirect_url).query)
    token = query.get("token", [None])[0]
    if not token:
        raise ValueError("missing token in redirect url")
    return token


def parse_cookie_header(cookie_header: str) -> dict[str, str]:
    cookies: dict[str, str] = {}
    for part in cookie_header.split(";"):
        item = part.strip()
        if not item or "=" not in item:
            continue
        key, value = item.split("=", 1)
        cookies[key] = value
    return cookies


def parse_set_cookie_headers(set_cookie_headers: list[str]) -> dict[str, str]:
    cookies: dict[str, str] = {}
    for header in set_cookie_headers:
        item = header.split(";", 1)[0].strip()
        if not item or "=" not in item:
            continue
        key, value = item.split("=", 1)
        if value == "EXPIRED":
            cookies.pop(key, None)
            continue
        cookies[key] = value
    return cookies


def parse_scan_status(payload: dict[str, Any]) -> ScanStatus:
    return ScanStatus(
        status=LoginStatus(payload["status"]),
        acct_size=int(payload.get("acct_size", 0)),
        binduin=int(payload.get("binduin", 0)),
        raw=payload,
    )


def build_session_state_from_browser_context(
    cookie_header: str,
    redirect_url: str,
    user_agent: str,
) -> SessionState:
    return SessionState(
        token=parse_token_from_redirect(redirect_url),
        cookies=parse_cookie_header(cookie_header),
        user_agent=user_agent,
    )


class WechatMpLoginClient:
    def __init__(
        self,
        *,
        base_url: str = "https://mp.weixin.qq.com",
        user_agent: str,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self._base_url = base_url
        self._user_agent = user_agent
        self._client = client or httpx.AsyncClient(
            base_url=base_url,
            headers={
                "User-Agent": user_agent,
                "Referer": f"{base_url}/",
                "X-Requested-With": "XMLHttpRequest",
            },
            timeout=httpx.Timeout(10.0, connect=3.0),
        )

    async def close(self) -> None:
        await self._client.aclose()

    async def prepare_qrcode_login(self) -> LoginSessionContext:
        fingerprint = uuid.uuid4().hex
        session_id = self._build_session_id()

        response = await self._client.get("/", headers={"X-Requested-With": ""})
        response.raise_for_status()
        await self._client.get(
            "/webpoc/cgi/chat/checkChatPermission",
            params={
                "type": "15",
                "grayType": "random",
                "token": "",
                "lang": "zh_CN",
                "f": "json",
                "ajax": "1",
                "fingerprint": fingerprint,
            },
        )

        await self._post_json(
            "/cgi-bin/bizlogin",
            data=self._base_form(action="prelogin", fingerprint=fingerprint),
        )

        response = await self._post_json(
            "/cgi-bin/bizlogin?action=startlogin",
            data={
                **self._base_form(fingerprint=fingerprint),
                "userlang": "zh_CN",
                "redirect_url": "",
                "login_type": "3",
                "sessionid": session_id,
            },
        )

        cookies = self._current_cookies()
        random_value = int(time.time() * 1000)
        qrcode_url = (
            f"{self._base_url}/cgi-bin/scanloginqrcode"
            f"?action=getqrcode&random={random_value}&login_appid="
        )
        return LoginSessionContext(
            session_id=session_id,
            fingerprint=fingerprint,
            qrcode_url=qrcode_url,
            cookies=cookies,
        )

    async def fetch_qrcode_image(self, context: LoginSessionContext) -> bytes:
        response = await self._client.get(
            context.qrcode_url,
            headers={"Cookie": self._cookie_header(context.cookies)},
        )
        response.raise_for_status()
        return response.content

    async def poll_scan_status(self, context: LoginSessionContext) -> ScanStatus:
        response = await self._client.get(
            "/cgi-bin/scanloginqrcode",
            params={
                "action": "ask",
                "fingerprint": context.fingerprint,
                "token": "",
                "lang": "zh_CN",
                "f": "json",
                "ajax": "1",
            },
            headers={"Cookie": self._cookie_header(context.cookies)},
        )
        response.raise_for_status()
        payload = response.json()
        self._ensure_ok(payload)
        context.cookies = self._current_cookies()
        return parse_scan_status(payload)

    async def complete_login(self, context: LoginSessionContext) -> SessionState:
        response = await self._post_json(
            "/cgi-bin/bizlogin?action=login",
            data={
                **self._base_form(fingerprint=context.fingerprint),
                "userlang": "zh_CN",
                "redirect_url": "",
                "login_type": "3",
                "sessionid": context.session_id,
                "cookie_forbidden": "0",
                "cookie_cleaned": "0",
                "plugin_used": "0",
            },
            cookies=context.cookies,
        )
        payload = response.json()
        redirect_url = payload.get("redirect_url")
        if not redirect_url:
            raise LoginFlowError("missing redirect_url in login response")

        absolute_redirect = urljoin(self._base_url, redirect_url)
        return SessionState(
            token=parse_token_from_redirect(absolute_redirect),
            cookies=self._current_cookies(),
            user_agent=self._user_agent,
        )

    async def wait_for_confirmation(
        self,
        context: LoginSessionContext,
        *,
        timeout_seconds: float = 180.0,
        poll_interval_seconds: float = 1.5,
    ) -> SessionState:
        deadline = time.monotonic() + timeout_seconds

        while time.monotonic() < deadline:
            status = await self.poll_scan_status(context)
            if status.status in {LoginStatus.WAITING_FOR_SCAN, LoginStatus.SCANNED}:
                await anyio.sleep(poll_interval_seconds)
                continue
            if status.status is LoginStatus.CONFIRMED:
                return await self.complete_login(context)
            if status.status is LoginStatus.EXPIRED:
                raise LoginFlowError("qrcode expired")
            if status.status is LoginStatus.CANCELLED:
                raise LoginFlowError("login cancelled in wechat")
            raise LoginFlowError(f"unexpected login status: {status.status}")

        raise TimeoutError("login timed out while waiting for confirmation")

    async def login_with_qrcode(
        self,
        *,
        timeout_seconds: float = 180.0,
        poll_interval_seconds: float = 1.5,
    ) -> SessionState:
        context = await self.prepare_qrcode_login()
        return await self.wait_for_confirmation(
            context,
            timeout_seconds=timeout_seconds,
            poll_interval_seconds=poll_interval_seconds,
        )

    def _base_form(self, *, fingerprint: str, action: str | None = None) -> dict[str, str]:
        payload = {
            "fingerprint": fingerprint,
            "token": "",
            "lang": "zh_CN",
            "f": "json",
            "ajax": "1",
        }
        if action is not None:
            payload["action"] = action
        return payload

    async def _post_json(
        self,
        path: str,
        *,
        data: dict[str, str],
        cookies: dict[str, str] | None = None,
    ) -> httpx.Response:
        headers: dict[str, str] = {}
        if cookies:
            headers["Cookie"] = self._cookie_header(cookies)
        response = await self._client.post(path, data=data, headers=headers)
        response.raise_for_status()
        payload = response.json()
        self._ensure_ok(payload)
        return response

    @staticmethod
    def _cookie_header(cookies: dict[str, str]) -> str:
        return "; ".join(f"{key}={value}" for key, value in cookies.items())

    def _current_cookies(self) -> dict[str, str]:
        return {key: value for key, value in self._client.cookies.items()}

    @staticmethod
    def _build_session_id() -> str:
        return f"{int(time.time() * 1000)}{uuid.uuid4().int % 1000:03d}"

    @staticmethod
    def _ensure_ok(payload: dict[str, Any]) -> None:
        base_resp = payload.get("base_resp", {})
        if int(base_resp.get("ret", 0)) != 0:
            err_msg = base_resp.get("err_msg", "unknown error")
            raise LoginFlowError(err_msg)
