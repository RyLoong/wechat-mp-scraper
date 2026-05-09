from __future__ import annotations

from fastapi import APIRouter, Depends

from wechat_mp_scraper.db.repositories.article_content_repo import ArticleContentRepository
from wechat_mp_scraper.db.repositories.article_repo import ArticleRepository
from wechat_mp_scraper.api.deps import (
    get_article_content_repo,
    get_article_repo,
    get_settings,
)
from wechat_mp_scraper.api.schemas.articles import (
    ArticleContentResponse,
    ArticleResponse,
)

router = APIRouter(prefix="/articles", tags=["articles"])


def _to_article_response(row: dict[str, object]) -> ArticleResponse:
    return ArticleResponse(
        id=int(row["id"]),
        taskId=int(row["task_id"]),
        title=str(row["title"]),
        url=str(row["url"]),
        publishTime=int(row["publish_time"]),
        digest=row["digest"],
        cover=row["cover"],
        authorName=row["author_name"],
    )


@router.get("/{article_id}", response_model=ArticleResponse)
async def get_article(
    article_id: int,
    article_repo: ArticleRepository = Depends(get_article_repo),
) -> ArticleResponse:
    row = await article_repo.get(article_id)
    return _to_article_response(row)


@router.get("/{article_id}/content", response_model=ArticleContentResponse)
async def get_article_content(
    article_id: int,
    settings=Depends(get_settings),
    article_repo: ArticleRepository = Depends(get_article_repo),
    article_content_repo: ArticleContentRepository = Depends(get_article_content_repo),
) -> ArticleContentResponse:
    await article_repo.get(article_id)
    row = await article_content_repo.get_by_article_id(article_id)
    if row is None:
        return ArticleContentResponse(
            status=ArticleContentRepository.STATUS_PENDING,
            markdown=None,
            text=None,
            hasMarkdown=False,
            hasText=False,
        )

    markdown = None
    text = None
    markdown_path = row.get("markdown_path")
    text_path = row.get("text_path")
    if isinstance(markdown_path, str) and markdown_path:
        markdown = (settings.data_dir / markdown_path).read_text(encoding="utf-8")
    if isinstance(text_path, str) and text_path:
        text = (settings.data_dir / text_path).read_text(encoding="utf-8")

    return ArticleContentResponse(
        status=str(row["fetch_status"]),
        markdown=markdown,
        text=text,
        hasMarkdown=markdown is not None,
        hasText=text is not None,
    )
