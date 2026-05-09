from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Depends, Query, Response, status

from wechat_mp_scraper.db.repositories.article_repo import ArticleRepository
from wechat_mp_scraper.db.repositories.task_run_repo import TaskRunRepository
from wechat_mp_scraper.services.task_execution_service import TaskExecutionService
from wechat_mp_scraper.services.task_service import TaskService
from wechat_mp_scraper.api.deps import (
    get_article_repo,
    get_task_execution,
    get_task_run_repo,
    get_task_service,
)
from wechat_mp_scraper.api.schemas.articles import ArticleListResponse, ArticleResponse
from wechat_mp_scraper.api.schemas.runs import TaskRunListResponse, TaskRunResponse
from wechat_mp_scraper.api.schemas.tasks import (
    TaskCreateRequest,
    TaskListResponse,
    TaskResponse,
    TaskRunNowResponse,
)

router = APIRouter(prefix="/tasks", tags=["tasks"])


def _serialize_timestamp(value: object | None) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str):
        return str(value)
    return datetime.fromisoformat(value).isoformat()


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


def _to_task_run_response(row: dict[str, object]) -> TaskRunResponse:
    return TaskRunResponse(
        id=int(row["id"]),
        taskId=int(row["task_id"]),
        status=str(row["status"]),
        newCount=int(row["new_count"]),
        errorMsg=row["error_msg"],
        startedAt=_serialize_timestamp(row["started_at"]) or "",
        endedAt=_serialize_timestamp(row["ended_at"]),
    )


def _to_task_response(row: dict[str, object]) -> TaskResponse:
    return TaskResponse(
        id=int(row["id"]),
        wechatAccountId=int(row["wechat_account_id"]) if row.get("wechat_account_id") is not None else None,
        name=str(row["name"]),
        fakeid=str(row["fakeid"]),
        accountName=row["account_name"],
        accountAlias=row["account_alias"],
        cronExpr=str(row["cron_expr"]),
        enabled=bool(row["enabled"]),
        pausedReason=row["paused_reason"],
        lastStatus=row["last_status"],
        lastError=row["last_error"],
        lastRunAt=_serialize_timestamp(row["last_run_at"]),
        nextRunAt=_serialize_timestamp(row.get("next_run_at")),
    )


@router.get("", response_model=TaskListResponse)
async def list_tasks(
    enabled: bool | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100, alias="pageSize"),
    task_service: TaskService = Depends(get_task_service),
) -> TaskListResponse:
    result = await task_service.list_tasks_page(
        enabled=enabled,
        page=page,
        page_size=page_size,
    )
    return TaskListResponse(
        items=[_to_task_response(row) for row in result["items"]],
        page=int(result["page"]),
        pageSize=int(result["page_size"]),
        total=int(result["total"]),
    )


@router.get("/{task_id}", response_model=TaskResponse)
async def get_task(
    task_id: int,
    task_service: TaskService = Depends(get_task_service),
) -> TaskResponse:
    row = await task_service.get_task(task_id)
    return _to_task_response(row)


@router.post("", response_model=TaskResponse, status_code=status.HTTP_201_CREATED)
async def create_task(
    payload: TaskCreateRequest,
    task_service: TaskService = Depends(get_task_service),
) -> TaskResponse:
    task_id = await task_service.create_task(
        wechat_account_id=payload.wechatAccountId,
        name=payload.name,
        fakeid=payload.fakeid,
        account_name=payload.accountName,
        account_alias=payload.accountAlias,
        cron_expr=payload.cronExpr,
    )
    row = await task_service.get_task(task_id)
    return _to_task_response(row)


@router.post("/{task_id}/pause", status_code=status.HTTP_204_NO_CONTENT)
async def pause_task(
    task_id: int,
    task_service: TaskService = Depends(get_task_service),
) -> Response:
    await task_service.pause_task(task_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/{task_id}/resume", status_code=status.HTTP_204_NO_CONTENT)
async def resume_task(
    task_id: int,
    task_service: TaskService = Depends(get_task_service),
) -> Response:
    await task_service.resume_task(task_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete("/{task_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_task(
    task_id: int,
    task_service: TaskService = Depends(get_task_service),
) -> Response:
    await task_service.archive_task(task_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/{task_id}/run", response_model=TaskRunNowResponse)
async def run_now_task(
    task_id: int,
    execution_service: TaskExecutionService = Depends(get_task_execution),
) -> TaskRunNowResponse:
    result = await execution_service.run_task(task_id)
    return TaskRunNowResponse(
        status=str(result["status"]),
        newCount=int(result["new_count"]),
    )


@router.get("/{task_id}/runs", response_model=TaskRunListResponse)
async def list_task_runs(
    task_id: int,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100, alias="pageSize"),
    task_service: TaskService = Depends(get_task_service),
    task_run_repo: TaskRunRepository = Depends(get_task_run_repo),
) -> TaskRunListResponse:
    await task_service.get_task(task_id)
    rows = await task_run_repo.list_by_task_id(
        task_id,
        limit=page_size,
        offset=(page - 1) * page_size,
    )
    total = await task_run_repo.count_by_task_id(task_id)
    return TaskRunListResponse(
        items=[_to_task_run_response(row) for row in rows],
        page=page,
        pageSize=page_size,
        total=total,
    )


@router.get("/{task_id}/articles", response_model=ArticleListResponse)
async def list_task_articles(
    task_id: int,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100, alias="pageSize"),
    task_service: TaskService = Depends(get_task_service),
    article_repo: ArticleRepository = Depends(get_article_repo),
) -> ArticleListResponse:
    task = await task_service.get_task(task_id)
    rows = await article_repo.list_by_fakeid(
        str(task["fakeid"]),
        limit=page_size,
        offset=(page - 1) * page_size,
    )
    total = await article_repo.count_by_fakeid(str(task["fakeid"]))
    return ArticleListResponse(
        items=[_to_article_response(row) for row in rows],
        page=page,
        pageSize=page_size,
        total=total,
    )
