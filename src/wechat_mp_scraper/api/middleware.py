from __future__ import annotations

from fastapi.responses import JSONResponse
from uuid import uuid4

from starlette.datastructures import Headers, MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from wechat_mp_scraper.api.services.console_auth import ConsoleAuthService

TRACE_ID_HEADER = "X-Trace-Id"


class TraceIdMiddleware:
    def __init__(self, app: ASGIApp, header_name: str = TRACE_ID_HEADER) -> None:
        self.app = app
        self.header_name = header_name

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        trace_id = Headers(scope=scope).get(self.header_name) or uuid4().hex
        scope.setdefault("state", {})
        scope["state"]["trace_id"] = trace_id

        async def send_with_trace_id(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                headers.setdefault(self.header_name, trace_id)
            await send(message)

        await self.app(scope, receive, send_with_trace_id)


class ConsoleAuthMiddleware:
    def __init__(self, app: ASGIApp, auth_service: ConsoleAuthService) -> None:
        self.app = app
        self.auth_service = auth_service
        self.public_prefixes = ("/api/v1/auth/",)
        self.public_paths = {"/api/v1/health", "/api/v1/auth/session", "/api/v1/auth/login", "/api/v1/auth/logout"}

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        path = scope.get("path", "")
        if (
            not path.startswith("/api/")
            or path in self.public_paths
            or path.startswith(self.public_prefixes)
        ):
            await self.app(scope, receive, send)
            return

        headers = Headers(scope=scope)
        cookies = self._parse_cookie_header(headers.get("cookie", ""))
        username = self.auth_service.get_authenticated_username(
            cookies.get(self.auth_service.cookie_name),
        )
        if username is not None:
            scope.setdefault("state", {})
            scope["state"]["console_username"] = username
            await self.app(scope, receive, send)
            return

        trace_id = scope.get("state", {}).get("trace_id") or headers.get(TRACE_ID_HEADER) or uuid4().hex
        response = JSONResponse(
            status_code=401,
            content={
                "code": "unauthorized",
                "message": "authentication required",
                "traceId": trace_id,
            },
        )
        response.headers[TRACE_ID_HEADER] = trace_id
        await response(scope, receive, send)

    @staticmethod
    def _parse_cookie_header(cookie_header: str) -> dict[str, str]:
        cookies: dict[str, str] = {}
        for part in cookie_header.split(";"):
            if "=" not in part:
                continue
            key, value = part.split("=", 1)
            cookies[key.strip()] = value.strip()
        return cookies
