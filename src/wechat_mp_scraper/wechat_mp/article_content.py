from __future__ import annotations

import re
from html.parser import HTMLParser

from httpx import AsyncClient
from pydantic import BaseModel


class ArticleContentParseError(ValueError):
    """Raised when required article elements cannot be extracted."""


class ArticleContent(BaseModel):
    source_url: str
    title: str | None
    account_name: str | None
    author_name: str | None
    publish_time_text: str | None
    content_html: str


class _MetadataParser(HTMLParser):
    TARGET_IDS = {"activity-name", "js_name", "js_author", "publish_time"}

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._values: dict[str, list[str]] = {target: [] for target in self.TARGET_IDS}
        self._stack: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        del tag
        attr_map = dict(attrs)
        target = attr_map.get("id")
        if target in self.TARGET_IDS:
            self._stack.append(target)

    def handle_endtag(self, tag: str) -> None:
        del tag
        if self._stack:
            self._stack.pop()

    def handle_data(self, data: str) -> None:
        if not self._stack:
            return
        text = data.strip()
        if text:
            self._values[self._stack[-1]].append(text)

    def get(self, target_id: str) -> str | None:
        text = "".join(self._values[target_id]).strip()
        return text or None


_CONTENT_OPEN_TAG_RE = re.compile(
    r"""<(?P<tag>[a-zA-Z][a-zA-Z0-9:_-]*)\b(?P<attrs>[^>]*)\bid\s*=\s*(?P<quote>["']?)js_content(?P=quote)(?P<tail>[^>]*)>""",
    re.IGNORECASE,
)
_GENERIC_TAG_RE = re.compile(r"<(/?)([a-zA-Z][a-zA-Z0-9:_-]*)\b[^>]*>", re.IGNORECASE)
_VOID_TAGS = {
    "area",
    "base",
    "br",
    "col",
    "embed",
    "hr",
    "img",
    "input",
    "link",
    "meta",
    "param",
    "source",
    "track",
    "wbr",
}


def _extract_content_html(document: str) -> str:
    match = _CONTENT_OPEN_TAG_RE.search(document)
    if match is None:
        raise ArticleContentParseError("#js_content not found on page")

    tag_name = match.group("tag").lower()
    start = match.start()
    depth = 1

    for tag_match in _GENERIC_TAG_RE.finditer(document, match.end()):
        current_tag = tag_match.group(2).lower()
        if current_tag != tag_name:
            continue

        is_closing = tag_match.group(1) == "/"
        raw_tag = tag_match.group(0).rstrip()
        is_self_closing = raw_tag.endswith("/>")

        if is_closing:
            depth -= 1
            if depth == 0:
                return document[start:tag_match.end()].strip()
            continue

        if current_tag in _VOID_TAGS or is_self_closing:
            continue
        depth += 1

    raise ArticleContentParseError("#js_content container is not properly closed")


async def fetch_article_content(*, client: AsyncClient, url: str) -> ArticleContent:
    response = await client.get(url)
    response.raise_for_status()

    parser = _MetadataParser()
    parser.feed(response.text)

    return ArticleContent(
        source_url=url,
        title=parser.get("activity-name"),
        account_name=parser.get("js_name"),
        author_name=parser.get("js_author"),
        publish_time_text=parser.get("publish_time"),
        content_html=_extract_content_html(response.text),
    )
