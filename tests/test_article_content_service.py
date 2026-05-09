import asyncio
import hashlib
from pathlib import Path
from tempfile import TemporaryDirectory

from wechat_mp_scraper.services.article_content_service import ArticleContentService


class FakeArticleContentRepo:
    def __init__(self) -> None:
        self.pending_calls: list[dict[str, object]] = []
        self.success_calls: list[dict[str, object]] = []
        self.failed_calls: list[dict[str, object]] = []

    async def create_pending(self, *, article_id: int, source_url: str) -> int:
        self.pending_calls.append({"article_id": article_id, "source_url": source_url})
        return len(self.pending_calls)

    async def mark_success(
        self,
        *,
        article_id: int,
        content_html: str,
        content_hash: str,
        markdown_path: str,
        text_path: str,
    ) -> None:
        self.success_calls.append(
            {
                "article_id": article_id,
                "content_html": content_html,
                "content_hash": content_hash,
                "markdown_path": markdown_path,
                "text_path": text_path,
            }
        )

    async def mark_failed(self, *, article_id: int, error_msg: str) -> None:
        self.failed_calls.append({"article_id": article_id, "error_msg": error_msg})


class FakeFetchedContent:
    def __init__(self, html: str) -> None:
        self.content_html = html


def test_fetch_one_success_creates_files_and_records_status() -> None:
    with TemporaryDirectory() as tmpdir:
        data_dir = Path(tmpdir)
        repo = FakeArticleContentRepo()

        async def fake_fetch(url: str) -> FakeFetchedContent:
            return FakeFetchedContent("<p>Hello <strong>World</strong></p>")

        service = ArticleContentService(
            data_dir=data_dir,
            article_output_dir=data_dir / "articles",
            article_content_repo=repo,
            fetch_article_content=fake_fetch,
        )

        result = asyncio.run(
            service.fetch_one(
                article_id=7,
                source_url="https://mp.weixin.qq.com/s/abc",
            )
        )

        assert result["status"] == "success"
        assert result["article_id"] == 7
        assert result["markdown_path"] == "articles/7/content.md"
        assert result["text_path"] == "articles/7/content.txt"

        markdown_file = data_dir / result["markdown_path"]
        text_file = data_dir / result["text_path"]
        assert markdown_file.exists()
        assert text_file.exists()
        assert "Hello **World**" in markdown_file.read_text(encoding="utf-8")
        assert "Hello World" in text_file.read_text(encoding="utf-8")

        assert repo.success_calls
        success = repo.success_calls[-1]
        expected_hash = hashlib.sha256("<p>Hello <strong>World</strong></p>".encode("utf-8")).hexdigest()
        assert success["content_hash"] == expected_hash
        assert success["markdown_path"] == "articles/7/content.md"
        assert success["text_path"] == "articles/7/content.txt"


def test_fetch_one_failure_marks_failed_and_returns_error() -> None:
    with TemporaryDirectory() as tmpdir:
        data_dir = Path(tmpdir)
        repo = FakeArticleContentRepo()

        async def failing_fetch(url: str) -> FakeFetchedContent:
            raise RuntimeError("boom failed")

        service = ArticleContentService(
            data_dir=data_dir,
            article_output_dir=data_dir / "articles",
            article_content_repo=repo,
            fetch_article_content=failing_fetch,
        )

        result = asyncio.run(
            service.fetch_one(
                article_id=13,
                source_url="https://mp.weixin.qq.com/s/fail",
            )
        )

        assert result["status"] == "failed"
        assert result["article_id"] == 13
        assert "boom failed" in result["error"]

        assert repo.failed_calls
        failure = repo.failed_calls[-1]
        assert failure["article_id"] == 13
        assert failure["error_msg"] == "boom failed"

        assert not (data_dir / "articles" / "13" / "content.md").exists()
