from typing import Annotated

from pydantic import BaseModel, StringConstraints


class AccountSearchRequest(BaseModel):
    wechatAccountId: int
    keyword: Annotated[
        str,
        StringConstraints(strip_whitespace=True, min_length=1, max_length=64),
    ]


class AccountItemResponse(BaseModel):
    fakeid: str
    nickname: str
    alias: str | None = None
    serviceType: int
    verifyStatus: int | None = None
    signature: str | None = None


class AccountSearchResponse(BaseModel):
    items: list[AccountItemResponse]


class WechatAccountResponse(BaseModel):
    id: int
    name: str
    bizuin: str | None = None
    slaveUser: str | None = None
    status: str
    lastLoginAt: str | None = None
    lastCheckedAt: str | None = None
    updatedAt: str


class WechatAccountUpdateRequest(BaseModel):
    name: Annotated[
        str | None,
        StringConstraints(strip_whitespace=True, min_length=1, max_length=128),
    ] = None
    status: str | None = None


class WechatAccountListResponse(BaseModel):
    items: list[WechatAccountResponse]
    page: int
    pageSize: int
    total: int
