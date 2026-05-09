from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


def _empty_to_none(value: str | None) -> str | None:
    if value is None:
        return None
    cleaned = value.strip()
    return cleaned or None


class AccountSearchItem(BaseModel):
    fakeid: str
    nickname: str
    alias: str | None = None
    round_head_img: str | None = None
    service_type: int
    signature: str | None = None
    username: str | None = None
    verify_status: int | None = None
    raw: dict[str, Any] = Field(default_factory=dict)

    @classmethod
    def from_payload(cls, payload: dict[str, Any]) -> "AccountSearchItem":
        return cls(
            fakeid=str(payload["fakeid"]),
            nickname=str(payload["nickname"]),
            alias=_empty_to_none(payload.get("alias")),
            round_head_img=_empty_to_none(payload.get("round_head_img")),
            service_type=int(payload["service_type"]),
            signature=_empty_to_none(payload.get("signature")),
            username=_empty_to_none(payload.get("username")),
            verify_status=(
                int(payload["verify_status"])
                if payload.get("verify_status") is not None
                else None
            ),
            raw=payload,
        )


class AccountSearchResponse(BaseModel):
    total: int
    items: list[AccountSearchItem]
