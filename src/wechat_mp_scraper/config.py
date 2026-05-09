from pathlib import Path

from enum import StrEnum

from pydantic import BaseModel, Field, computed_field, model_validator
from pydantic_settings import BaseSettings, PydanticBaseSettingsSource, SettingsConfigDict
from pydantic_settings.sources import YamlConfigSettingsSource

from wechat_mp_scraper.notifier.models import NotificationLevel


class NotificationBackend(StrEnum):
    BARK = "bark"
    SERVERCHAN = "serverchan"
    PUSHPLUS = "pushplus"


class NotificationContentFormat(StrEnum):
    TXT = "txt"
    MARKDOWN = "markdown"


class BarkSettings(BaseModel):
    base_url: str = "https://api.day.app"
    device_key: str = ""
    sound: str | None = None
    group: str | None = None
    level: NotificationLevel = NotificationLevel.ACTIVE
    format: NotificationContentFormat | None = None


class ServerChanSettings(BaseModel):
    base_url: str = "https://sctapi.ftqq.com"
    send_key: str = ""
    format: NotificationContentFormat | None = None


class PushPlusSettings(BaseModel):
    webhook: str = "https://www.pushplus.plus/send"
    token: str = ""
    topic: str | None = None
    template: str = "markdown"
    channel: str | None = "wechat"


class NotificationSettings(BaseModel):
    backend: NotificationBackend | None = None
    auto_push_latest: bool = True
    bark: BarkSettings = Field(default_factory=BarkSettings)
    serverchan: ServerChanSettings = Field(default_factory=ServerChanSettings)
    pushplus: PushPlusSettings = Field(default_factory=PushPlusSettings)

    @model_validator(mode="after")
    def validate_selected_backend(self) -> "NotificationSettings":
        if self.backend is None:
            return self
        if self.backend == NotificationBackend.BARK and not self.bark.device_key.strip():
            raise ValueError("notifications.bark.device_key is required when backend is bark")
        if (
            self.backend == NotificationBackend.SERVERCHAN
            and not self.serverchan.send_key.strip()
        ):
            raise ValueError(
                "notifications.serverchan.send_key is required when backend is serverchan"
            )
        if self.backend == NotificationBackend.PUSHPLUS and not self.pushplus.token.strip():
            raise ValueError("notifications.pushplus.token is required when backend is pushplus")
        return self


class WebAuthSettings(BaseModel):
    enabled: bool = True
    username: str = "admin"
    password: str = ""
    secret_key: str = ""
    session_ttl_hours: int = 24

    @model_validator(mode="after")
    def validate_auth_settings(self) -> "WebAuthSettings":
        if not self.username.strip():
            raise ValueError("web_auth.username is required")
        if not self.password.strip():
            raise ValueError("web_auth.password is required")
        if not self.secret_key.strip():
            raise ValueError("web_auth.secret_key is required")
        if self.session_ttl_hours <= 0:
            raise ValueError("web_auth.session_ttl_hours must be greater than 0")
        return self


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        extra="ignore",
    )

    data_dir: Path = Path("data")
    request_interval_seconds: float = 1.5
    web_auth: WebAuthSettings = Field(default_factory=WebAuthSettings)
    notifications: NotificationSettings = Field(default_factory=NotificationSettings)

    @classmethod
    def settings_customise_sources(
        cls,
        settings_cls: type[BaseSettings],
        init_settings: PydanticBaseSettingsSource,
        env_settings: PydanticBaseSettingsSource,
        dotenv_settings: PydanticBaseSettingsSource,
        file_secret_settings: PydanticBaseSettingsSource,
    ) -> tuple[PydanticBaseSettingsSource, ...]:
        del env_settings, dotenv_settings
        return (
            init_settings,
            YamlConfigSettingsSource(settings_cls, yaml_file="config.yaml"),
            file_secret_settings,
        )

    @computed_field
    @property
    def session_file(self) -> Path:
        return self.data_dir / "session.json"

    @computed_field
    @property
    def session_dir(self) -> Path:
        return self.data_dir / "sessions"

    @computed_field
    @property
    def database_path(self) -> Path:
        return self.data_dir / "wechat_mp.db"

    @computed_field
    @property
    def article_output_dir(self) -> Path:
        return self.data_dir / "articles"
