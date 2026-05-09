from __future__ import annotations

from wechat_mp_scraper.wechat_mp.client import ApiClient
from wechat_mp_scraper.models.account import AccountSearchItem, AccountSearchResponse


async def search_accounts(
    client: ApiClient,
    *,
    keyword: str,
    limit: int = 5,
) -> AccountSearchResponse:
    cleaned = keyword.strip()
    if not cleaned:
        raise ValueError("keyword must not be empty")
    if limit < 1 or limit > 100:
        raise ValueError("limit must be between 1 and 100")

    payload = await client.get_json(
        "/cgi-bin/searchbiz",
        params={
            "action": "search_biz",
            "begin": "0",
            "count": str(limit),
            "query": cleaned,
        },
        include_fingerprint=True,
    )
    items = [AccountSearchItem.from_payload(item) for item in payload.get("list", [])]
    return AccountSearchResponse(total=int(payload.get("total", len(items))), items=items)
