from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


def _empty_to_none(value: str | None) -> str | None:
    if value is None:
        return None
    cleaned = value.strip()
    return cleaned or None


class ArticleListItem(BaseModel):
    aid: str
    title: str
    url: str
    digest: str | None = None
    cover: str | None = None
    publish_time: int
    appmsgid: int
    itemidx: int
    author_name: str | None = None
    raw: dict[str, Any] = Field(default_factory=dict)

    @classmethod
    def from_payload(cls, payload: dict[str, Any]) -> "ArticleListItem":
        return cls(
            aid=str(payload["aid"]),
            title=str(payload["title"]),
            url=str(payload["link"]),
            digest=_empty_to_none(payload.get("digest")),
            cover=_empty_to_none(payload.get("cover")),
            publish_time=int(payload["update_time"]),
            appmsgid=int(payload["appmsgid"]),
            itemidx=int(payload["itemidx"]),
            author_name=_empty_to_none(payload.get("author_name")),
            raw=payload,
        )


class ArticleListResponse(BaseModel):
    total_count: int
    publish_count: int
    masssend_count: int
    items: list[ArticleListItem]
