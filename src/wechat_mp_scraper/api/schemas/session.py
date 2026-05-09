from enum import StrEnum

from pydantic import BaseModel
from typing import Annotated
from pydantic import StringConstraints


class SessionStatus(StrEnum):
    MISSING = "missing"
    AVAILABLE = "available"
    INVALID = "invalid"


class SessionStatusResponse(BaseModel):
    exists: bool
    hasToken: bool
    status: SessionStatus


class WebLoginStatus(StrEnum):
    PENDING = "pending"
    SCANNED = "scanned"
    CONFIRMED = "confirmed"
    SUCCESS = "success"
    EXPIRED = "expired"
    CANCELLED = "cancelled"
    FAILED = "failed"


class WebLoginResponse(BaseModel):
    loginId: str
    status: WebLoginStatus
    qrcodeUrl: str | None = None
    qrcodeImageBase64: str | None = None
    createdAt: str
    expiresAt: str | None = None
    errorMessage: str | None = None
    sessionSaved: bool


class WebLoginStartRequest(BaseModel):
    accountName: Annotated[
        str | None,
        StringConstraints(strip_whitespace=True, min_length=1, max_length=128),
    ] = None
    wechatAccountId: int | None = None


class CurrentWebLoginResponse(BaseModel):
    login: WebLoginResponse | None
