from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse

from wechat_mp_scraper.api.services.console_auth import ConsoleAuthService
from wechat_mp_scraper.api.services.web_login_manager import LoginNotFoundError
from wechat_mp_scraper.config import Settings
from wechat_mp_scraper.wechat_mp.client import ApiError, MissingSessionError, SessionExpiredError

from .errors import install_error_handlers
from .deps import get_settings
from .middleware import ConsoleAuthMiddleware, TraceIdMiddleware
from .routers.auth import router as auth_router
from .routers.accounts import WechatAccountInUseError
from .routers.accounts import router as accounts_router
from .routers.articles import router as articles_router
from .routers.health import router as health_router
from .routers.notifications import NotificationNotFoundError, NotificationSubscriptionConflictError
from .routers.notifications import router as notifications_router
from .routers.session import router as session_router
from .routers.tasks import router as tasks_router
from .schemas.common import ErrorResponse


def _build_error_response(
    request: Request,
    *,
    status_code: int,
    code: str,
    message: str,
) -> JSONResponse:
    trace_id = getattr(request.state, "trace_id", "")
    payload = ErrorResponse(code=code, message=message, traceId=trace_id).model_dump()
    return JSONResponse(status_code=status_code, content=payload)


def _install_frontend_routes(app: FastAPI, frontend_dist_dir: Path | None) -> None:
    if frontend_dist_dir is None or not frontend_dist_dir.exists():
        return

    index_file = frontend_dist_dir / "index.html"
    if not index_file.exists():
        return

    reserved_prefixes = ("api/", "docs", "redoc", "openapi.json")

    @app.get("/", include_in_schema=False)
    async def serve_frontend_index() -> FileResponse:
        return FileResponse(index_file)

    @app.get("/{full_path:path}", include_in_schema=False)
    async def serve_frontend_assets(full_path: str) -> FileResponse:
        # Keep API and FastAPI documentation paths owned by the application router layer.
        if full_path == "api" or full_path.startswith(reserved_prefixes):
            raise HTTPException(status_code=404, detail="Not Found")

        asset_path = (frontend_dist_dir / full_path).resolve()
        if asset_path.is_file() and frontend_dist_dir.resolve() in asset_path.parents:
            return FileResponse(asset_path)
        return FileResponse(index_file)


def create_app(
    frontend_dist_dir: Path | None = None,
    *,
    auto_detect_frontend: bool = False,
    settings: Settings | None = None,
) -> FastAPI:
    settings = settings or Settings()
    app = FastAPI(title="wechat-mp-scraper API")
    app.dependency_overrides[get_settings] = lambda: settings
    app.add_middleware(TraceIdMiddleware)
    app.add_middleware(ConsoleAuthMiddleware, auth_service=ConsoleAuthService(settings.web_auth))
    install_error_handlers(app)

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(
        request: Request,
        exc: RequestValidationError,
    ) -> JSONResponse:
        del exc
        return _build_error_response(
            request,
            status_code=400,
            code="invalid_input",
            message="invalid input",
        )

    @app.exception_handler(SessionExpiredError)
    async def handle_session_expired(
        request: Request,
        exc: SessionExpiredError,
    ) -> JSONResponse:
        return _build_error_response(
            request,
            status_code=403,
            code="session_expired",
            message=str(exc) or "session expired",
        )

    @app.exception_handler(MissingSessionError)
    async def handle_missing_session(
        request: Request,
        exc: MissingSessionError,
    ) -> JSONResponse:
        return _build_error_response(
            request,
            status_code=401,
            code="session_missing",
            message=str(exc) or "login session not found",
        )

    @app.exception_handler(ApiError)
    async def handle_wechat_api_error(
        request: Request,
        exc: ApiError,
    ) -> JSONResponse:
        return _build_error_response(
            request,
            status_code=502,
            code="wechat_api_error",
            message=str(exc) or "wechat api error",
        )

    @app.exception_handler(LoginNotFoundError)
    async def handle_login_not_found(
        request: Request,
        exc: LoginNotFoundError,
    ) -> JSONResponse:
        message = str(exc.args[0]) if exc.args else "login not found"
        return _build_error_response(
            request,
            status_code=404,
            code="login_not_found",
            message=message or "login not found",
        )

    @app.exception_handler(NotificationNotFoundError)
    async def handle_notification_not_found(
        request: Request,
        exc: NotificationNotFoundError,
    ) -> JSONResponse:
        entity_code = exc.entity.replace(" ", "_")
        return _build_error_response(
            request,
            status_code=404,
            code=f"{entity_code}_not_found",
            message=str(exc),
        )

    @app.exception_handler(NotificationSubscriptionConflictError)
    async def handle_notification_subscription_conflict(
        request: Request,
        exc: NotificationSubscriptionConflictError,
    ) -> JSONResponse:
        return _build_error_response(
            request,
            status_code=409,
            code="notification_subscription_conflict",
            message=str(exc),
        )

    @app.exception_handler(WechatAccountInUseError)
    async def handle_wechat_account_in_use(
        request: Request,
        exc: WechatAccountInUseError,
    ) -> JSONResponse:
        return _build_error_response(
            request,
            status_code=409,
            code="wechat_account_in_use",
            message=str(exc),
        )

    app.include_router(auth_router, prefix="/api/v1")
    app.include_router(health_router, prefix="/api/v1")
    app.include_router(session_router, prefix="/api/v1")
    app.include_router(accounts_router, prefix="/api/v1")
    app.include_router(tasks_router, prefix="/api/v1")
    app.include_router(articles_router, prefix="/api/v1")
    app.include_router(notifications_router, prefix="/api/v1")
    frontend_root = frontend_dist_dir
    if auto_detect_frontend and frontend_root is None:
        frontend_root = Path(__file__).resolve().parents[3] / "frontend" / "dist"
    _install_frontend_routes(app, frontend_root)
    return app


app = create_app(auto_detect_frontend=True)
