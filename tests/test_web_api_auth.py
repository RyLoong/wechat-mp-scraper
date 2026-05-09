from pathlib import Path
import sys

from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from wechat_mp_scraper.api.app import create_app


def _write_auth_config(tmp_path: Path) -> None:
    (tmp_path / "config.yaml").write_text(
        "\n".join(
            [
                "data_dir: data",
                "web_auth:",
                "  enabled: true",
                "  username: admin",
                '  password: "secret-pass"',
                '  secret_key: "console-secret"',
            ]
        ),
        encoding="utf-8",
    )


def _write_disabled_auth_config(tmp_path: Path) -> None:
    (tmp_path / "config.yaml").write_text(
        "\n".join(
            [
                "data_dir: data",
                "web_auth:",
                "  enabled: false",
                "  username: admin",
                '  password: "secret-pass"',
                '  secret_key: "console-secret"',
            ]
        ),
        encoding="utf-8",
    )


def test_auth_session_reports_unauthenticated_before_login(tmp_path: Path, monkeypatch) -> None:
    _write_auth_config(tmp_path)
    monkeypatch.chdir(tmp_path)
    client = TestClient(create_app())

    response = client.get("/api/v1/auth/session")

    assert response.status_code == 200
    assert response.json() == {
        "enabled": True,
        "authenticated": False,
        "username": None,
    }


def test_protected_api_requires_console_auth(tmp_path: Path, monkeypatch) -> None:
    _write_auth_config(tmp_path)
    monkeypatch.chdir(tmp_path)
    client = TestClient(create_app())

    response = client.get("/api/v1/session/status")

    assert response.status_code == 401
    assert response.json()["code"] == "unauthorized"


def test_console_auth_cannot_be_disabled_by_config(tmp_path: Path, monkeypatch) -> None:
    _write_disabled_auth_config(tmp_path)
    monkeypatch.chdir(tmp_path)
    client = TestClient(create_app())

    response = client.get("/api/v1/session/status")
    auth_session = client.get("/api/v1/auth/session")

    assert response.status_code == 401
    assert response.json()["code"] == "unauthorized"
    assert auth_session.status_code == 200
    assert auth_session.json() == {
        "enabled": True,
        "authenticated": False,
        "username": None,
    }


def test_console_login_sets_cookie_and_unlocks_api(tmp_path: Path, monkeypatch) -> None:
    _write_auth_config(tmp_path)
    monkeypatch.chdir(tmp_path)
    client = TestClient(create_app())

    login_response = client.post(
        "/api/v1/auth/login",
        json={"username": "admin", "password": "secret-pass"},
    )

    assert login_response.status_code == 200
    assert login_response.json() == {
        "enabled": True,
        "authenticated": True,
        "username": "admin",
    }
    assert login_response.cookies.get("wechat_mp_console")

    protected_response = client.get("/api/v1/session/status")

    assert protected_response.status_code == 200
    assert protected_response.json()["status"] == "missing"


def test_console_login_rejects_invalid_credentials(tmp_path: Path, monkeypatch) -> None:
    _write_auth_config(tmp_path)
    monkeypatch.chdir(tmp_path)
    client = TestClient(create_app())

    response = client.post(
        "/api/v1/auth/login",
        json={"username": "admin", "password": "wrong"},
    )

    assert response.status_code == 401
    assert response.json()["code"] == "invalid_credentials"


def test_logout_clears_cookie(tmp_path: Path, monkeypatch) -> None:
    _write_auth_config(tmp_path)
    monkeypatch.chdir(tmp_path)
    client = TestClient(create_app())
    client.post("/api/v1/auth/login", json={"username": "admin", "password": "secret-pass"})

    logout_response = client.post("/api/v1/auth/logout")
    protected_response = client.get("/api/v1/session/status")

    assert logout_response.status_code == 200
    assert logout_response.json() == {
        "enabled": True,
        "authenticated": False,
        "username": None,
    }
    assert protected_response.status_code == 401
