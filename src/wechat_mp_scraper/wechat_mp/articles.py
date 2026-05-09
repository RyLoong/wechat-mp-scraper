from __future__ import annotations

import json

from wechat_mp_scraper.wechat_mp.client import ApiClient, ApiError
from wechat_mp_scraper.models.article import ArticleListItem, ArticleListResponse


def _loads_payload(value: object) -> dict[str, object]:
    try:
        parsed = json.loads(str(value))
    except (TypeError, json.JSONDecodeError) as exc:
        raise ApiError("invalid article list payload") from exc
    if not isinstance(parsed, dict):
        raise ApiError("invalid article list payload")
    return parsed


async def list_articles(
    client: ApiClient,
    *,
    fakeid: str,
    begin: int = 0,
    count: int = 5,
    query: str = "",
) -> ArticleListResponse:
    cleaned_fakeid = fakeid.strip()
    if not cleaned_fakeid:
        raise ValueError("fakeid must not be empty")
    if begin < 0:
        raise ValueError("begin must be greater than or equal to 0")
    if count < 1 or count > 100:
        raise ValueError("count must be between 1 and 100")

    payload = await client.get_json(
        "/cgi-bin/appmsgpublish",
        params={
            "sub": "list",
            "search_field": "null",
            "begin": str(begin),
            "count": str(count),
            "query": query,
            "fakeid": cleaned_fakeid,
            "type": "101_1",
            "free_publish_type": "1",
            "sub_action": "list_ex",
        },
        include_fingerprint=True,
    )
    publish_page = _loads_payload(payload["publish_page"])
    items: list[ArticleListItem] = []
    for publish_item in publish_page.get("publish_list", []):
        try:
            publish_info = _loads_payload(publish_item["publish_info"])
        except ApiError:
            continue
        for article in publish_info.get("appmsgex", []):
            items.append(ArticleListItem.from_payload(article))

    return ArticleListResponse(
        total_count=int(publish_page.get("total_count", len(items))),
        publish_count=int(publish_page.get("publish_count", 0)),
        masssend_count=int(publish_page.get("masssend_count", 0)),
        items=items,
    )
