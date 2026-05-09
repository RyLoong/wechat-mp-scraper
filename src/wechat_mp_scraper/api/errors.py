from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from wechat_mp_scraper.db.repositories.article_repo import ArticleNotFoundError
from wechat_mp_scraper.db.repositories.task_repo import TaskNotFoundError
from wechat_mp_scraper.db.repositories.wechat_account_repo import WechatAccountNotFoundError
from wechat_mp_scraper.services.task_service import InvalidTaskInputError

from .middleware import TRACE_ID_HEADER


def install_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(ArticleNotFoundError)
    async def handle_article_not_found(
        request: Request,
        exc: ArticleNotFoundError,
    ) -> JSONResponse:
        trace_id = getattr(request.state, "trace_id", "")
        payload = {
            "code": "article_not_found",
            "message": str(exc),
            "traceId": trace_id,
        }
        response = JSONResponse(status_code=404, content=payload)
        response.headers[TRACE_ID_HEADER] = trace_id
        return response

    @app.exception_handler(TaskNotFoundError)
    async def handle_task_not_found(
        request: Request,
        exc: TaskNotFoundError,
    ) -> JSONResponse:
        trace_id = getattr(request.state, "trace_id", "")
        payload = {
            "code": "task_not_found",
            "message": str(exc),
            "traceId": trace_id,
        }
        response = JSONResponse(status_code=404, content=payload)
        response.headers[TRACE_ID_HEADER] = trace_id
        return response

    @app.exception_handler(WechatAccountNotFoundError)
    async def handle_wechat_account_not_found(
        request: Request,
        exc: WechatAccountNotFoundError,
    ) -> JSONResponse:
        trace_id = getattr(request.state, "trace_id", "")
        payload = {
            "code": "wechat_account_not_found",
            "message": str(exc),
            "traceId": trace_id,
        }
        response = JSONResponse(status_code=404, content=payload)
        response.headers[TRACE_ID_HEADER] = trace_id
        return response

    @app.exception_handler(InvalidTaskInputError)
    async def handle_invalid_task_input(
        request: Request,
        exc: InvalidTaskInputError,
    ) -> JSONResponse:
        trace_id = getattr(request.state, "trace_id", "")
        payload = {
            "code": "invalid_input",
            "message": str(exc),
            "traceId": trace_id,
        }
        response = JSONResponse(status_code=400, content=payload)
        response.headers[TRACE_ID_HEADER] = trace_id
        return response

    @app.exception_handler(Exception)
    async def handle_unexpected_error(
        request: Request,
        exc: Exception,
    ) -> JSONResponse:
        trace_id = getattr(request.state, "trace_id", None)
        payload = {
            "code": "internal_error",
            "message": "Internal Server Error",
        }
        if trace_id is not None:
            payload["traceId"] = trace_id

        response = JSONResponse(status_code=500, content=payload)
        if trace_id is not None:
            response.headers[TRACE_ID_HEADER] = trace_id
        return response
