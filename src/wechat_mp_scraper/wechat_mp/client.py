from __future__ import annotations

import uuid
from pathlib import Path
from typing import Any

import httpx

from wechat_mp_scraper.auth.session import SessionState, SessionStore


class MissingSessionError(RuntimeError):
    """Raised when the saved login session is unavailable."""


class ApiError(RuntimeError):
    """Raised when the WeChat API returns a non-zero base response."""


class SessionExpiredError(ApiError, MissingSessionError):
    """Raised when the saved login session is no longer valid."""


class ApiClient:
    def __init__(
        self,
        *,
        session: SessionState,
        base_url: str = "https://mp.weixin.qq.com",
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self._session = session
        self._base_url = base_url
        self._fingerprint = uuid.uuid4().hex
        self._client = client or httpx.AsyncClient(
            base_url=base_url,
            headers={
                "User-Agent": session.user_agent,
                "Referer": self._build_editor_referer(base_url, session.token),
                "X-Requested-With": "XMLHttpRequest",
            },
            cookies=session.cookies,
            timeout=httpx.Timeout(10.0, connect=3.0),
        )

    @classmethod
    def from_session_file(cls, *, store_path: Path) -> "ApiClient":
        session = SessionStore(store_path).load()
        if session is None:
            raise MissingSessionError("login session not found")
        return cls(session=session)

    @property
    def fingerprint(self) -> str:
        return self._fingerprint

    async def close(self) -> None:
        await self._client.aclose()

    async def get_json(
        self,
        path: str,
        *,
        params: dict[str, str],
        include_fingerprint: bool = False,
    ) -> dict[str, Any]:
        merged = {
            **params,
            "token": self._session.token,
            "lang": "zh_CN",
            "f": "json",
            "ajax": "1",
        }
        if include_fingerprint:
            merged["fingerprint"] = self._fingerprint

        response = await self._client.get(path, params=merged)
        self._raise_if_session_expired(response)
        response.raise_for_status()
        payload = response.json()
        base_resp = payload.get("base_resp", {})
        if int(base_resp.get("ret", 0)) != 0:
            err_msg = str(base_resp.get("err_msg", "unknown error"))
            if self._is_session_error(base_resp, err_msg):
                raise SessionExpiredError(err_msg)
            raise ApiError(err_msg)
        return payload

    @staticmethod
    def _raise_if_session_expired(response: httpx.Response) -> None:
        if response.is_redirect:
            location = response.headers.get("location", "")
            if "loginpage" in location:
                raise SessionExpiredError("session expired")

        content_type = response.headers.get("content-type", "").lower()
        if "json" in content_type:
            return

        body = response.text
        if "loginpage" in body or "wx-login" in body:
            raise SessionExpiredError("session expired")

    @staticmethod
    def _is_session_error(base_resp: dict[str, Any], err_msg: str) -> bool:
        ret = int(base_resp.get("ret", 0))
        lowered = err_msg.lower()
        if "freq control" in lowered:
            return False
        return ret in {200013, -3} or "invalid session" in lowered or "invalid csrf" in lowered

    @staticmethod
    def _build_editor_referer(base_url: str, token: str) -> str:
        return (
            f"{base_url}/cgi-bin/appmsg"
            f"?t=media/appmsg_edit_v2&action=edit&isNew=1&type=10&token={token}&lang=zh_CN"
        )
