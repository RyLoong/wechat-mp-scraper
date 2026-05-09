from fastapi import APIRouter, Depends, Request, Response
from fastapi.responses import JSONResponse

from wechat_mp_scraper.api.deps import get_console_auth_service
from wechat_mp_scraper.api.schemas.auth import AuthLoginRequest, AuthLoginResponse, AuthSessionResponse
from wechat_mp_scraper.api.services.console_auth import ConsoleAuthService
from wechat_mp_scraper.api.schemas.common import ErrorResponse

router = APIRouter(prefix="/auth", tags=["auth"])


def _is_secure_request(request: Request) -> bool:
    forwarded_proto = request.headers.get("x-forwarded-proto", "")
    return request.url.scheme == "https" or forwarded_proto.lower() == "https"


@router.get("/session", response_model=AuthSessionResponse)
async def get_auth_session(
    request: Request,
    auth_service: ConsoleAuthService = Depends(get_console_auth_service),
) -> AuthSessionResponse:
    username = auth_service.get_authenticated_username(
        request.cookies.get(auth_service.cookie_name),
    )
    return AuthSessionResponse(
        enabled=True,
        authenticated=username is not None,
        username=username,
    )


@router.post(
    "/login",
    response_model=AuthLoginResponse,
    responses={401: {"model": ErrorResponse}},
)
async def login(
    payload: AuthLoginRequest,
    request: Request,
    response: Response,
    auth_service: ConsoleAuthService = Depends(get_console_auth_service),
) -> AuthLoginResponse | JSONResponse:
    if not auth_service.authenticate(payload.username, payload.password):
        trace_id = getattr(request.state, "trace_id", "")
        return JSONResponse(
            status_code=401,
            content={
                "code": "invalid_credentials",
                "message": "invalid username or password",
                "traceId": trace_id,
            },
        )
    response.set_cookie(
        key=auth_service.cookie_name,
        value=auth_service.create_session_value(),
        httponly=True,
        samesite="lax",
        secure=_is_secure_request(request),
        path="/",
        max_age=auth_service.cookie_max_age,
    )
    return AuthLoginResponse(enabled=True, authenticated=True, username=auth_service.username)


@router.post("/logout", response_model=AuthSessionResponse)
async def logout(
    response: Response,
    auth_service: ConsoleAuthService = Depends(get_console_auth_service),
) -> AuthSessionResponse:
    response.delete_cookie(key=auth_service.cookie_name, path="/")
    return AuthSessionResponse(enabled=auth_service.enabled, authenticated=False, username=None)
