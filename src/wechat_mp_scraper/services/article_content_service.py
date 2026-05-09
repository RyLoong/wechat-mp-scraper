from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Awaitable, Callable, Protocol

from wechat_mp_scraper.utils.content_transform import html_to_markdown, markdown_to_text


class _FetchedContent(Protocol):
    content_html: str


class ArticleContentService:
    def __init__(
        self,
        *,
        data_dir: Path,
        article_output_dir: Path,
        article_content_repo,
        fetch_article_content: Callable[[str], Awaitable[_FetchedContent]],
    ) -> None:
        self._data_dir = Path(data_dir)
        self._article_output_dir = Path(article_output_dir)
        self._article_content_repo = article_content_repo
        self._fetch_article_content = fetch_article_content

    async def fetch_one(self, *, article_id: int, source_url: str) -> dict[str, object]:
        await self._article_content_repo.create_pending(
            article_id=article_id,
            source_url=source_url,
        )

        try:
            fetched = await self._fetch_article_content(source_url)
            html = fetched.content_html
            content_hash = hashlib.sha256(html.encode("utf-8")).hexdigest()
            markdown = html_to_markdown(html)
            text = markdown_to_text(markdown)
            output_dir = self._article_output_dir / str(article_id)
            output_dir.mkdir(parents=True, exist_ok=True)
            markdown_path = output_dir / "content.md"
            text_path = output_dir / "content.txt"
            markdown_path.write_text(markdown, encoding="utf-8")
            text_path.write_text(text, encoding="utf-8")
            markdown_rel = str(markdown_path.relative_to(self._data_dir))
            text_rel = str(text_path.relative_to(self._data_dir))
            await self._article_content_repo.mark_success(
                article_id=article_id,
                content_html=html,
                content_hash=content_hash,
                markdown_path=markdown_rel,
                text_path=text_rel,
            )
            return {
                "status": "success",
                "article_id": article_id,
                "markdown_path": markdown_rel,
                "text_path": text_rel,
            }
        except Exception as exc:
            error_msg = str(exc)
            await self._article_content_repo.mark_failed(
                article_id=article_id,
                error_msg=error_msg,
            )
            return {
                "status": "failed",
                "article_id": article_id,
                "source_url": source_url,
                "error": error_msg,
            }
