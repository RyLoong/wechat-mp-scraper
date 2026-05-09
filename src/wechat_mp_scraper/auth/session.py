from pathlib import Path

from pydantic import BaseModel, Field


class SessionState(BaseModel):
    token: str
    cookies: dict[str, str] = Field(default_factory=dict)
    user_agent: str


class SessionStore:
    def __init__(self, path: Path) -> None:
        self._path = path

    def load(self) -> SessionState | None:
        if not self._path.exists():
            return None
        return SessionState.model_validate_json(self._path.read_text(encoding="utf-8"))

    def save(self, state: SessionState) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        self._path.write_text(state.model_dump_json(indent=2), encoding="utf-8")
