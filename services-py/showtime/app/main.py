"""FastAPI application for the Showtime Service."""
from contextlib import asynccontextmanager
import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response
from starlette.exceptions import HTTPException as StarletteHTTPException
from fastapi.middleware.cors import CORSMiddleware

from app.api.router import api_router
from app.core import config
from app.core.jwt_auth import JwtAuthError
from app.core.request_id import RequestIdMiddleware
from app.services import close_http_client


logger = logging.getLogger("showtime-service")


class NoContentPreflightCORSMiddleware(CORSMiddleware):
    def preflight_response(self, request_headers):
        response: Response = super().preflight_response(request_headers)
        if response.status_code == 200:
            response.status_code = 204
            response.body = b""
            response.headers["content-length"] = "0"
        return response


@asynccontextmanager
async def _lifespan(_app: FastAPI):
    config.validate_production_config()
    try:
        yield
    finally:
        await close_http_client()


app = FastAPI(
    title="Showtime Service",
    version="1.0.0",
    lifespan=_lifespan,
)
_cors_origins = ["*"] if config.CORS_ORIGINS == "*" else [o.strip() for o in config.CORS_ORIGINS.split(",") if o.strip()]
app.add_middleware(
    NoContentPreflightCORSMiddleware,
    allow_origins=_cors_origins,
    allow_methods=["*"],
    allow_headers=["Content-Type", "Authorization"],
)
app.add_middleware(RequestIdMiddleware, service=config.SERVICE_NAME)  # X-Request-ID + nhật ký truy cập


@app.middleware("http")
async def _body_limit_middleware(request: Request, call_next):
    if request.method in {"POST", "PUT", "PATCH"}:
        max_bytes = 1024 * 1024
        cl = request.headers.get("content-length")
        if cl and cl.isdigit() and int(cl) > max_bytes:
            return JSONResponse(status_code=413, content={"status": "error", "code": "PAYLOAD_TOO_LARGE", "message": "Nội dung yêu cầu vượt quá 1 MiB"})
        chunks, total = [], 0
        async for chunk in request.stream():
            total += len(chunk)
            if total > max_bytes:
                return JSONResponse(status_code=413, content={"status": "error", "code": "PAYLOAD_TOO_LARGE", "message": "Nội dung yêu cầu vượt quá 1 MiB"})
            chunks.append(chunk)
        request._body = b"".join(chunks)
    return await call_next(request)


app.include_router(api_router)


@app.exception_handler(JwtAuthError)
async def jwt_auth_error_handler(_request: Request, exc: JwtAuthError) -> JSONResponse:
    return JSONResponse(
        status_code=exc.status_code,
        content={"status": "error", "code": exc.code, "message": exc.message},
    )


@app.exception_handler(RequestValidationError)
async def request_validation_error_handler(
    _request: Request, _error: RequestValidationError
) -> JSONResponse:
    return JSONResponse(
        status_code=400,
        content={
            "status": "error",
            "code": "VALIDATION_ERROR",
            "message": "Dữ liệu yêu cầu không hợp lệ",
        },
    )


@app.exception_handler(StarletteHTTPException)
async def http_error_handler(
    request: Request, error: StarletteHTTPException
) -> JSONResponse:
    if error.status_code == 404:
        code, message = "NOT_FOUND", "Endpoint không tồn tại"
    elif error.status_code == 405:
        code, message = (
            "METHOD_NOT_ALLOWED",
            "Phương thức không được hỗ trợ trên endpoint này",
        )
    else:
        code, message = "HTTP_ERROR", "Yêu cầu không thể được xử lý"
    return JSONResponse(
        status_code=error.status_code,
        content={"status": "error", "code": code, "message": message},
        headers=error.headers,
    )


@app.exception_handler(Exception)
async def unexpected_error_handler(
    _request: Request, error: Exception
) -> JSONResponse:
    logger.error(
        "Lỗi máy chủ nội bộ",
        exc_info=(type(error), error, error.__traceback__),
    )
    return JSONResponse(
        status_code=500,
        content={
            "status": "error",
            "code": "INTERNAL_ERROR",
            "message": "Lỗi máy chủ nội bộ",
        },
    )


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("app.main:app", host=config.HOST, port=config.PORT)
