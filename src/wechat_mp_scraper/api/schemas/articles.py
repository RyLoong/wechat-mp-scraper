from pydantic import BaseModel


class ArticleResponse(BaseModel):
    id: int
    taskId: int
    title: str
    url: str
    publishTime: int
    digest: str | None = None
    cover: str | None = None
    authorName: str | None = None


class ArticleListResponse(BaseModel):
    items: list[ArticleResponse]
    page: int
    pageSize: int
    total: int


class ArticleContentResponse(BaseModel):
    status: str
    markdown: str | None
    text: str | None
    hasMarkdown: bool
    hasText: bool
