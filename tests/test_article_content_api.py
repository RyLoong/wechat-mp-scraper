import asyncio
import pytest
from httpx import AsyncClient, MockTransport, Request, Response

from wechat_mp_scraper.wechat_mp.article_content import (
    ArticleContentParseError,
    fetch_article_content,
)


def test_fetch_article_content_parses_expected_fields() -> None:
    url = "https://mp.weixin.qq.com/s/sample"
    success_html = """
    <div id="activity-name">示例文章标题</div>
    <div id="js_name">示例公众号</div>
    <span id="js_author">示例作者</span>
    <span id="publish_time">2026年04月09日 12:00:00</span>
    <div id="js_content" class="rich_media_content">
      <p>段落一</p>
      <p>段落二<br><img src="https://example.com/cover.png" alt="封面"></p>
    </div>
    """

    async def handler(request: Request) -> Response:
        return Response(200, text=success_html, request=request)

    client = AsyncClient(transport=MockTransport(handler))
    try:
        content = asyncio.run(fetch_article_content(client=client, url=url))
    finally:
        asyncio.run(client.aclose())

    assert content.source_url == url
    assert content.title == "示例文章标题"
    assert content.account_name == "示例公众号"
    assert content.author_name == "示例作者"
    assert content.publish_time_text == "2026年04月09日 12:00:00"
    assert content.content_html.startswith('<div id="js_content" class="rich_media_content">')
    assert "<br>" in content.content_html
    assert '<img src="https://example.com/cover.png" alt="封面">' in content.content_html
    assert "段落一" in content.content_html


def test_fetch_article_content_errors_when_container_missing() -> None:
    url = "https://mp.weixin.qq.com/s/missing"

    async def handler(request: Request) -> Response:
        return Response(200, text="<html><body></body></html>", request=request)

    client = AsyncClient(transport=MockTransport(handler))
    try:
        with pytest.raises(ArticleContentParseError, match="#js_content"):
            asyncio.run(fetch_article_content(client=client, url=url))
    finally:
        asyncio.run(client.aclose())


def test_fetch_article_content_preserves_nested_container_html() -> None:
    url = "https://mp.weixin.qq.com/s/nested"
    success_html = """
    <div id="js_content">
      <div class="wrapper">
        <div>内部块</div>
      </div>
    </div>
    """

    async def handler(request: Request) -> Response:
        return Response(200, text=success_html, request=request)

    client = AsyncClient(transport=MockTransport(handler))
    try:
        content = asyncio.run(fetch_article_content(client=client, url=url))
    finally:
        asyncio.run(client.aclose())

    assert content.content_html == (
        '<div id="js_content">\n'
        '      <div class="wrapper">\n'
        '        <div>内部块</div>\n'
        '      </div>\n'
        '    </div>'
    )
