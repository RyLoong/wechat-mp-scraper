from typing import Annotated

from pydantic import BaseModel, StringConstraints


class TaskCreateRequest(BaseModel):
    wechatAccountId: int
    name: Annotated[
        str,
        StringConstraints(strip_whitespace=True, min_length=1, max_length=128),
    ]
    fakeid: Annotated[
        str,
        StringConstraints(strip_whitespace=True, min_length=1, max_length=128),
    ]
    accountName: Annotated[
        str,
        StringConstraints(strip_whitespace=True, min_length=1, max_length=128),
    ]
    accountAlias: Annotated[
        str | None,
        StringConstraints(strip_whitespace=True, min_length=1, max_length=128),
    ] = None
    cronExpr: Annotated[
        str,
        StringConstraints(strip_whitespace=True, min_length=1, max_length=64),
    ]


class TaskResponse(BaseModel):
    id: int
    wechatAccountId: int | None = None
    name: str
    fakeid: str
    accountName: str | None = None
    accountAlias: str | None = None
    cronExpr: str
    enabled: bool
    pausedReason: str | None = None
    lastStatus: str | None = None
    lastError: str | None = None
    lastRunAt: str | None = None
    nextRunAt: str | None = None


class TaskListResponse(BaseModel):
    items: list[TaskResponse]
    page: int
    pageSize: int
    total: int


class TaskRunNowResponse(BaseModel):
    status: str
    newCount: int
