from __future__ import annotations

import base64
import hashlib
import hmac
import json
import time

from wechat_mp_scraper.config import WebAuthSettings


class ConsoleAuthService:
    cookie_name = "wechat_mp_console"

    def __init__(self, settings: WebAuthSettings) -> None:
        self._settings = settings

    @property
    def enabled(self) -> bool:
        return True

    @property
    def username(self) -> str:
        return self._settings.username

    @property
    def cookie_max_age(self) -> int:
        return self._settings.session_ttl_hours * 3600

    def authenticate(self, username: str, password: str) -> bool:
        return hmac.compare_digest(username, self._settings.username) and hmac.compare_digest(
            password,
            self._settings.password,
        )

    def create_session_value(self) -> str:
        now = int(time.time())
        payload = {
            "sub": self._settings.username,
            "iat": now,
            "exp": now + self.cookie_max_age,
        }
        payload_json = json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")
        payload_b64 = base64.urlsafe_b64encode(payload_json).decode("utf-8").rstrip("=")
        signature = self._sign(payload_b64)
        return f"{payload_b64}.{signature}"

    def get_authenticated_username(self, cookie_value: str | None) -> str | None:
        if not cookie_value or "." not in cookie_value:
            return None
        payload_b64, signature = cookie_value.split(".", 1)
        if not hmac.compare_digest(self._sign(payload_b64), signature):
            return None
        payload = self._decode_payload(payload_b64)
        if payload is None:
            return None
        if int(payload.get("exp", 0)) < int(time.time()):
            return None
        username = str(payload.get("sub", ""))
        if not hmac.compare_digest(username, self._settings.username):
            return None
        return username

    def _sign(self, payload_b64: str) -> str:
        return hmac.new(
            self._settings.secret_key.encode("utf-8"),
            payload_b64.encode("utf-8"),
            hashlib.sha256,
        ).hexdigest()

    @staticmethod
    def _decode_payload(payload_b64: str) -> dict[str, object] | None:
        try:
            padding = "=" * (-len(payload_b64) % 4)
            raw = base64.urlsafe_b64decode(f"{payload_b64}{padding}".encode("utf-8"))
            return json.loads(raw.decode("utf-8"))
        except (ValueError, json.JSONDecodeError):
            return None
