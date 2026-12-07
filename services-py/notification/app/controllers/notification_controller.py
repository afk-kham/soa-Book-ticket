"""Controller: nhận request -> kiểm tra hình dạng body -> gọi service -> dựng envelope."""
import hmac
import json
import re
from typing import TypeVar

from fastapi import BackgroundTasks, Query, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ValidationError

from app.core import config
from app.core.jwt_auth import JwtAuthError, is_internal_request, verify_authorization_header
from app.core.errors import ApiError, success_response
from app.schemas.notification import (CreateLogRequest, NotifyRequest, OtpNotifyRequest, UpdateLogRequest,
                                      log_to_dict, notify_to_dict)
from app.services.notification_service import NotificationService

MAX_BODY = 16 * 1024
_ID = re.compile(r"[0-9]+")
T = TypeVar("T", bound=BaseModel)
service = NotificationService()


async def _read_body(request: Request) -> bytes:
    """Đọc body, dừng ngay khi vượt 16 KiB (413)."""
    chunks, size = [], 0
    async for chunk in request.stream():
        size += len(chunk)
        if size > MAX_BODY:
            raise ApiError(413, "Body vượt quá 16 KiB")
        chunks.append(chunk)
    return b"".join(chunks)


async def _parse(request: Request, model: type[T]) -> T:
    body = await _read_body(request)
    try:
        data = json.loads(body.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        raise ApiError(400, "Body phải là một JSON object")
    if not isinstance(data, dict):
        raise ApiError(400, "Body phải là một JSON object")
    try:
        return model.model_validate(data)
    except ValidationError:
        raise ApiError(400, "JSON không hợp lệ hoặc có trường không được hỗ trợ")


def _parse_id(raw: str) -> int:
    if not _ID.fullmatch(raw) or int(raw) <= 0 or int(raw) > 9223372036854775807:
        raise ApiError(400, "ID phải là số nguyên dương")
    return int(raw)


def _require_internal_key(request: Request) -> None:
    if not config.INTERNAL_KEY:
        return
    given = request.headers.get("X-Internal-Key")
    if not given or not hmac.compare_digest(given, config.INTERNAL_KEY):
        raise ApiError(403, "Không có quyền truy cập dịch vụ thông báo nội bộ")


async def notify(request: Request, background_tasks: BackgroundTasks) -> JSONResponse:
    _require_internal_key(request)
    req = await _parse(request, NotifyRequest)
    if config.NOTIFY_ASYNC and config.SMTP_HOST.strip():
        # R3: khi bật NOTIFY_ASYNC + SMTP thật, ghi log và trả response ngay, gửi email nền không chặn thanh toán
        n, mail_args = await run_in_threadpool(service.prepare_notify, req)
        if mail_args is not None:
            background_tasks.add_task(service.deliver_background, *mail_args)
        return success_response(notify_to_dict(n))
    n = await run_in_threadpool(service.notify, req)
    return success_response(notify_to_dict(n))


async def send_otp(request: Request) -> JSONResponse:
    _require_internal_key(request)
    n = await run_in_threadpool(service.send_otp, await _parse(request, OtpNotifyRequest))
    return success_response(notify_to_dict(n))


def _require_admin(request: Request) -> None:
    if not config.JWT_REQUIRED:
        return
    if is_internal_request(request.headers.get("x-internal-key")):
        return
    try:
        verify_authorization_header(request.headers.get("authorization"), required_role="ADMIN")
    except JwtAuthError as exc:
        raise ApiError(exc.status_code, exc.message, code=exc.code)


async def list_logs(request: Request,
                    bookingId: str | None = Query(None, description="Lọc theo mã đơn"),
                    username: str | None = Query(None, description="Lọc theo tên (không phân biệt hoa thường)"),
                    channel: str | None = Query(None, description="Lọc theo kênh (EMAIL)")) -> JSONResponse:
    _require_admin(request)
    logs = service.list_logs(bookingId, username, channel)
    return success_response([log_to_dict(n) for n in logs])


async def create_log(request: Request) -> JSONResponse:
    _require_admin(request)
    n = service.create_log(await _parse(request, CreateLogRequest))
    return success_response(log_to_dict(n), 201)


async def get_log(log_id: str, request: Request) -> JSONResponse:
    _require_admin(request)
    return success_response(log_to_dict(service.get_log(_parse_id(log_id))))


async def update_log(log_id: str, request: Request) -> JSONResponse:
    _require_admin(request)
    lid = _parse_id(log_id)
    n = service.update_log(lid, await _parse(request, UpdateLogRequest))
    return success_response(log_to_dict(n))


async def delete_log(log_id: str, request: Request) -> JSONResponse:
    _require_admin(request)
    lid = _parse_id(log_id)
    service.delete_log(lid)
    return success_response({"id": lid, "deleted": True, "message": "Đã xóa nhật ký thông báo thành công"})

async def find_key_word(request: Request, keyword: str = Query(..., description="Từ khóa tìm kiếm")) -> JSONResponse:
    _require_admin(request)
    logs = service.find_key_word(keyword)
    return success_response([log_to_dict(n) for n in logs])