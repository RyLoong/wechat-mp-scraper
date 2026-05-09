# Account Search Design

## Goal

Add a CLI flow that searches WeChat public accounts by keyword and prints the candidate results to the terminal.

This phase does not persist any account data. It only reuses the saved login session, calls the validated backend search API, and prints the returned fields so later features can reuse them.

## Validated Browser Findings

The browser flow described by the user was reproduced on the WeChat MP editor page:

1. Open the article editor page.
2. Open the hyperlink dialog.
3. Choose account article search.
4. Enter a keyword such as `reqable`.
5. The page issues a same-origin XHR request and renders the returned account list in the dialog.

The validated search request is:

```text
GET /cgi-bin/searchbiz
```

Query parameters observed from the browser:

```text
action=search_biz
begin=0
count=5
query=<keyword>
fingerprint=<hex string>
token=<session token>
lang=zh_CN
f=json
ajax=1
```

Relevant request headers observed from the browser:

```text
Referer: https://mp.weixin.qq.com/cgi-bin/appmsg?t=media/appmsg_edit_v2&action=edit&isNew=1&type=10&token=<token>&lang=zh_CN
X-Requested-With: XMLHttpRequest
User-Agent: <saved session user agent>
Cookie: <saved session cookies>
```

Observed response shape:

```json
{
  "base_resp": {"ret": 0, "err_msg": "ok"},
  "list": [
    {
      "fakeid": "Mzk0ODcxODM2Mg==",
      "nickname": "Reqable",
      "alias": "",
      "round_head_img": "http://mmbiz.qpic.cn/...",
      "service_type": 1,
      "signature": "Reqable——新一代API调试 + API测试一站化解决方案...",
      "username": "",
      "verify_status": 2
    }
  ],
  "total": 5
}
```

Important confirmed fields:

- `fakeid`: required for later article search
- `nickname`: account display name
- `alias`: WeChat ID when available
- `round_head_img`: avatar URL
- `service_type`: account type integer used by the UI
- `signature`: profile description
- `username`: usually empty in this flow
- `verify_status`: verification state

## Design

### API Client

Create `src/wechat_mp_scraper/api/client.py` as the shared authenticated HTTP layer.

Responsibilities:

- load `SessionState` from `data/session.json`
- fail fast if the session file is missing
- create an `httpx.AsyncClient` with the saved `User-Agent`
- send saved cookies on every request
- inject `token`, `lang=zh_CN`, `f=json`, and `ajax=1` as common query parameters when appropriate
- generate and retain a client-level `fingerprint`
- prime the browser-like permission endpoint before account search so the search flow matches the validated editor page behavior

The client should build a safe default referer from the editor page:

```text
https://mp.weixin.qq.com/cgi-bin/appmsg?t=media/appmsg_edit_v2&action=edit&isNew=1&type=10&token=<token>&lang=zh_CN
```

### Account Search Module

Create `src/wechat_mp_scraper/api/account.py`.

Public API:

```python
async def search_accounts(keyword: str, *, limit: int = 5) -> AccountSearchResponse
```

Behavior:

- validate `keyword` is non-empty after trimming
- validate `limit` is between `1` and `100`
- call `/cgi-bin/searchbiz?action=search_biz`
- pass `begin=0`, `count=limit`, `query=keyword`, and the client fingerprint
- return parsed models, not raw dictionaries
- preserve the raw item payload on each result for downstream use

### Models

Create `src/wechat_mp_scraper/models/account.py`.

Models for this phase:

```python
class AccountSearchItem(BaseModel):
    fakeid: str
    nickname: str
    alias: str | None
    round_head_img: str | None
    service_type: int
    signature: str | None
    username: str | None
    verify_status: int | None
    raw: dict[str, Any]


class AccountSearchResponse(BaseModel):
    total: int
    items: list[AccountSearchItem]
```

Notes:

- keep `raw` so later article-fetch and persistence work can reuse unmodeled fields without re-capturing traffic
- do not collapse `alias` and `username`; the browser payload contains both and they are not always interchangeable
- normalize blank strings to `None`

### CLI

Add a Typer sub-command:

```bash
uv run scraper account search reqable
```

Output format:

- one result block per account
- print `fakeid` first
- print `nickname`
- print `alias` or `未设置`
- print `service_type`
- print `verify_status`
- print `signature` when present

If no results are returned, print:

```text
no accounts found
```

### Error Handling

Expected user-facing failures:

- missing session file: ask user to run `uv run scraper login`
- expired session or invalid token: raise a stable application error that says the login session is no longer valid
- invalid keyword: return CLI usage error before any request
- WeChat API `base_resp.ret != 0`: surface the stable error message without leaking cookies or headers

### Testing

Tests should stay fully offline.

Add fixture-driven tests for:

- parsing a successful `searchbiz` payload
- blank `alias` becoming `None`
- CLI output formatting for one and many search results
- missing session file error path
- API error payload path where `base_resp.ret != 0`

Use `respx` to mock:

- optional fingerprint priming call
- `/cgi-bin/searchbiz`

## Recommendation

Implement the account search flow as a small authenticated HTTP module, not as browser automation.

The browser reproduction already proved the exact protocol. Reusing that protocol in code keeps the CLI stable, testable, and directly reusable for the later `fakeid -> article list` feature.
