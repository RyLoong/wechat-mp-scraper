from fastapi import APIRouter, Depends

from wechat_mp_scraper.api.services.web_login_manager import WebLoginManager
from wechat_mp_scraper.auth.session import SessionStore
from wechat_mp_scraper.config import Settings
from wechat_mp_scraper.api.deps import get_settings, get_web_login_manager
from wechat_mp_scraper.api.schemas.session import (
    CurrentWebLoginResponse,
    SessionStatus,
    SessionStatusResponse,
    WebLoginResponse,
    WebLoginStartRequest,
)

router = APIRouter(prefix="/session", tags=["session"])


@router.get("/status", response_model=SessionStatusResponse)
async def get_session_status(
    settings: Settings = Depends(get_settings),
) -> SessionStatusResponse:
    state = SessionStore(settings.session_file).load()
    if state is None:
        return SessionStatusResponse(
            exists=False,
            hasToken=False,
            status=SessionStatus.MISSING,
        )

    has_token = bool(state.token.strip())
    return SessionStatusResponse(
        exists=True,
        hasToken=has_token,
        status=SessionStatus.AVAILABLE if has_token else SessionStatus.INVALID,
    )


@router.post("/login", response_model=WebLoginResponse)
async def start_login(
    payload: WebLoginStartRequest | None = None,
    manager: WebLoginManager = Depends(get_web_login_manager),
) -> WebLoginResponse:
    return await manager.start_or_get_login(
        account_name=payload.accountName if payload is not None else None,
        wechat_account_id=payload.wechatAccountId if payload is not None else None,
    )


@router.get("/login/current", response_model=CurrentWebLoginResponse)
async def get_current_login(
    manager: WebLoginManager = Depends(get_web_login_manager),
) -> CurrentWebLoginResponse:
    return CurrentWebLoginResponse(login=await manager.get_current_login())


@router.get("/login/{login_id}", response_model=WebLoginResponse)
async def get_login(
    login_id: str,
    manager: WebLoginManager = Depends(get_web_login_manager),
) -> WebLoginResponse:
    return await manager.get_login(login_id)


@router.delete("/login/{login_id}", response_model=WebLoginResponse)
async def cancel_login(
    login_id: str,
    manager: WebLoginManager = Depends(get_web_login_manager),
) -> WebLoginResponse:
    return await manager.cancel_login(login_id)
