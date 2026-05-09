from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient

from wechat_mp_scraper.api.app import create_app
from wechat_mp_scraper.config import Settings

AUTH_USERNAME = "admin"
AUTH_PASSWORD = "secret-pass"
AUTH_SECRET = "console-secret"


def write_auth_config(tmp_path: Path) -> None:
    (tmp_path / "config.yaml").write_text(
        "\n".join(
            [
                "data_dir: data",
                "web_auth:",
                f"  username: {AUTH_USERNAME}",
                f'  password: "{AUTH_PASSWORD}"',
                f'  secret_key: "{AUTH_SECRET}"',
                "  session_ttl_hours: 24",
            ]
        ),
        encoding="utf-8",
    )


def login_client(client: TestClient) -> TestClient:
    response = client.post(
        "/api/v1/auth/login",
        json={"username": AUTH_USERNAME, "password": AUTH_PASSWORD},
    )
    assert response.status_code == 200, response.text
    return client


def authenticated_client(app: FastAPI | None = None) -> TestClient:
    return login_client(TestClient(app or create_test_app(Path.cwd())))


def create_test_app(tmp_path: Path | None = None, **kwargs) -> FastAPI:
    return create_app(settings=make_test_settings(tmp_path), **kwargs)


def make_test_settings(tmp_path: Path | None = None) -> Settings:
    data_dir = tmp_path / "data" if tmp_path is not None else Path("data")
    return Settings(
        data_dir=data_dir,
        web_auth={
            "username": AUTH_USERNAME,
            "password": AUTH_PASSWORD,
            "secret_key": AUTH_SECRET,
            "session_ttl_hours": 24,
        },
    )
