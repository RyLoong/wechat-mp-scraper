from __future__ import annotations

from fastapi import APIRouter, Depends
from fastapi import Query, Response, status

from wechat_mp_scraper.api.deps import (
    AccountSearchCallable,
    get_account_search,
    get_task_repo,
    get_wechat_account_repo,
)
from wechat_mp_scraper.api.schemas.accounts import (
    AccountItemResponse,
    AccountSearchRequest,
    AccountSearchResponse,
    WechatAccountListResponse,
    WechatAccountResponse,
    WechatAccountUpdateRequest,
)
from wechat_mp_scraper.api.schemas.common import format_shanghai_time
from wechat_mp_scraper.db.repositories.task_repo import TaskRepository
from wechat_mp_scraper.db.repositories.wechat_account_repo import WechatAccountRepository

router = APIRouter(prefix="/accounts", tags=["accounts"])


class WechatAccountInUseError(Exception):
    def __init__(self, task_count: int) -> None:
        super().__init__(f"该微信账号仍被 {task_count} 个采集任务使用，请先删除或迁移相关任务。")
        self.task_count = task_count


def _serialize_timestamp(value: object | None) -> str | None:
    return format_shanghai_time(value)


def _to_wechat_account_response(row: dict[str, object]) -> WechatAccountResponse:
    return WechatAccountResponse(
        id=int(row["id"]),
        name=str(row["name"]),
        bizuin=row["bizuin"],
        slaveUser=row["slave_user"],
        status=str(row["status"]),
        lastLoginAt=_serialize_timestamp(row["last_login_at"]),
        lastCheckedAt=_serialize_timestamp(row["last_checked_at"]),
        updatedAt=_serialize_timestamp(row["updated_at"]) or "",
    )


@router.get("", response_model=WechatAccountListResponse)
async def list_wechat_accounts(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100, alias="pageSize"),
    repo: WechatAccountRepository = Depends(get_wechat_account_repo),
) -> WechatAccountListResponse:
    rows = await repo.list_accounts(limit=page_size, offset=(page - 1) * page_size)
    total = await repo.count_accounts()
    return WechatAccountListResponse(
        items=[_to_wechat_account_response(row) for row in rows],
        page=page,
        pageSize=page_size,
        total=total,
    )


@router.delete("/{account_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_wechat_account(
    account_id: int,
    repo: WechatAccountRepository = Depends(get_wechat_account_repo),
    task_repo: TaskRepository = Depends(get_task_repo),
) -> Response:
    await repo.get(account_id)
    task_count = await task_repo.count_by_wechat_account(account_id)
    if task_count > 0:
        raise WechatAccountInUseError(task_count)
    await repo.archive(account_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.patch("/{account_id}", response_model=WechatAccountResponse)
async def update_wechat_account(
    account_id: int,
    payload: WechatAccountUpdateRequest,
    repo: WechatAccountRepository = Depends(get_wechat_account_repo),
) -> WechatAccountResponse:
    row = await repo.update(account_id, name=payload.name, status=payload.status)
    return _to_wechat_account_response(row)


@router.post("/search", response_model=AccountSearchResponse)
async def search_accounts_route(
    payload: AccountSearchRequest,
    account_search: AccountSearchCallable = Depends(get_account_search),
) -> AccountSearchResponse:
    response = await account_search(payload.keyword, payload.wechatAccountId)
    return AccountSearchResponse(
        items=[
            AccountItemResponse(
                fakeid=item.fakeid,
                nickname=item.nickname,
                alias=item.alias,
                serviceType=item.service_type,
                verifyStatus=item.verify_status,
                signature=item.signature,
            )
            for item in response.items
        ],
    )
