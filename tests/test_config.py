from pathlib import Path

import pytest
from pydantic import ValidationError

from wechat_mp_scraper.config import (
    NotificationBackend,
    NotificationContentFormat,
    NotificationLevel,
    Settings,
)


def _web_auth_lines() -> list[str]:
    return [
        "web_auth:",
        "  username: admin",
        '  password: "secret-pass"',
        '  secret_key: "console-secret"',
    ]


def test_settings_load_values_from_config_yaml(tmp_path: Path, monkeypatch) -> None:
    (tmp_path / "config.yaml").write_text(
        "\n".join(
            [
                "data_dir: runtime-data",
                "request_interval_seconds: 2.25",
                *_web_auth_lines(),
                "notifications:",
                "  backend: bark",
                "  bark:",
                "    base_url: https://api.day.app",
                "    device_key: bark-key",
                "    sound: alarm",
                "    group: wechat-mp-scraper",
                "    level: timeSensitive",
                "    format: markdown",
                "  serverchan:",
                "    base_url: https://sctapi.ftqq.com",
                "    send_key: server-key",
                "    format: txt",
            ]
        ),
        encoding="utf-8",
    )
    monkeypatch.chdir(tmp_path)

    settings = Settings()

    assert settings.data_dir == Path("runtime-data")
    assert settings.request_interval_seconds == 2.25
    assert settings.notifications.backend == NotificationBackend.BARK
    assert settings.notifications.auto_push_latest is True
    assert settings.notifications.bark.base_url == "https://api.day.app"
    assert settings.notifications.bark.device_key == "bark-key"
    assert settings.notifications.bark.sound == "alarm"
    assert settings.notifications.bark.group == "wechat-mp-scraper"
    assert settings.notifications.bark.level == NotificationLevel.TIME_SENSITIVE
    assert settings.notifications.bark.format == NotificationContentFormat.MARKDOWN
    assert settings.notifications.serverchan.base_url == "https://sctapi.ftqq.com"
    assert settings.notifications.serverchan.send_key == "server-key"
    assert settings.notifications.serverchan.format == NotificationContentFormat.TXT


def test_settings_require_bark_device_key_for_bark_backend(
    tmp_path: Path,
    monkeypatch,
) -> None:
    (tmp_path / "config.yaml").write_text(
        "\n".join(
            [
                *_web_auth_lines(),
                "notifications:",
                "  backend: bark",
                "  bark:",
                "    base_url: https://api.day.app",
            ]
        ),
        encoding="utf-8",
    )
    monkeypatch.chdir(tmp_path)

    with pytest.raises(ValidationError, match="device_key"):
        Settings()


def test_settings_require_serverchan_send_key_for_serverchan_backend(
    tmp_path: Path,
    monkeypatch,
) -> None:
    (tmp_path / "config.yaml").write_text(
        "\n".join(
            [
                *_web_auth_lines(),
                "notifications:",
                "  backend: serverchan",
                "  serverchan:",
                "    base_url: https://sctapi.ftqq.com",
            ]
        ),
        encoding="utf-8",
    )
    monkeypatch.chdir(tmp_path)

    with pytest.raises(ValidationError, match="send_key"):
        Settings()


def test_init_values_override_config_yaml(tmp_path: Path, monkeypatch) -> None:
    (tmp_path / "config.yaml").write_text(
        "\n".join(
            [
                "data_dir: from-config",
                "request_interval_seconds: 2.0",
                *_web_auth_lines(),
            ]
        ),
        encoding="utf-8",
    )
    monkeypatch.chdir(tmp_path)

    settings = Settings(data_dir=tmp_path / "override-data")

    assert settings.data_dir == tmp_path / "override-data"
    assert settings.request_interval_seconds == 2.0


def test_notifications_auto_push_latest_defaults_to_true(tmp_path: Path, monkeypatch) -> None:
    (tmp_path / "config.yaml").write_text(
        "\n".join(
            [
                *_web_auth_lines(),
                "notifications:",
                "  backend: bark",
                "  bark:",
                "    base_url: https://api.day.app",
                "    device_key: bark-key",
            ]
        ),
        encoding="utf-8",
    )
    monkeypatch.chdir(tmp_path)

    settings = Settings()

    assert settings.notifications.auto_push_latest is True


def test_settings_require_web_auth_secret_key(tmp_path: Path, monkeypatch) -> None:
    (tmp_path / "config.yaml").write_text(
        "\n".join(
            [
                "data_dir: data",
                "web_auth:",
                "  username: admin",
                '  password: "secret-pass"',
                '  secret_key: ""',
            ]
        ),
        encoding="utf-8",
    )
    monkeypatch.chdir(tmp_path)

    with pytest.raises(ValidationError, match="secret_key"):
        Settings()
