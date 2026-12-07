"""Truy vết request xuyên service: mã X-Request-ID + dòng nhật ký truy cập JSON có cấu trúc.

- Nhận X-Request-ID từ client/API Gateway (chỉ chấp nhận ký tự an toàn, tối đa 64), không có thì tự sinh.
- Trả lại header X-Request-ID cho phía gọi; Booking và User chuyển tiếp mã này khi gọi service khác, nên một lần đặt vé
  có cùng một mã trong log của cả 6 service (lọc log theo rid là thấy toàn bộ hành trình).
- Chỉ ghi method, path, mã HTTP, thời gian xử lý: KHÔNG ghi body, query hay header (tránh lộ OTP/mật khẩu/token).
- Đầu ra handler ở dạng JSON 1 dòng (structured logging) gồm timestamp (+07:00), level, service, rid, method, path, status, latency_ms.
"""
import contextvars
from datetime import datetime, timedelta, timezone
import json
import logging
import re
import time
import uuid

_SAFE_ID = re.compile(r"[A-Za-z0-9._-]{1,64}")
_VN_TZ = timezone(timedelta(hours=7))

request_id_var: contextvars.ContextVar[str] = contextvars.ContextVar("request_id", default="-")


class JsonLogFormatter(logging.Formatter):
    """Định dạng mỗi bản ghi truy cập thành 1 dòng JSON hợp lệ cho log aggregator."""

    def format(self, record: logging.LogRecord) -> str:
        ts = datetime.fromtimestamp(record.created, tz=_VN_TZ).isoformat(timespec="milliseconds")
        payload = {
            "timestamp": ts,
            "level": record.levelname,
            "service": getattr(record, "service", "-"),
            "rid": getattr(record, "rid", request_id_var.get()),
            "method": getattr(record, "method", "-"),
            "path": getattr(record, "path", "-"),
            "status": getattr(record, "status", 0),
            "latency_ms": getattr(record, "latency_ms", 0.0),
            "msg": record.getMessage(),
        }
        return json.dumps(payload, ensure_ascii=False)


trace_log = logging.getLogger("trace")
if not trace_log.handlers:  # logger riêng, không phụ thuộc cấu hình logging của từng service
    _handler = logging.StreamHandler()
    _handler.setFormatter(JsonLogFormatter())
    trace_log.addHandler(_handler)
    trace_log.setLevel(logging.INFO)
    trace_log.propagate = False


class RequestIdMiddleware:
    """ASGI thuần: độc lập với các middleware/exception handler sẵn có của service."""

    def __init__(self, app, service: str = "service"):
        self.app = app
        self.service = service

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        incoming = ""
        for name, value in scope["headers"]:
            if name == b"x-request-id":
                incoming = value.decode("latin-1")
                break
        rid = incoming if _SAFE_ID.fullmatch(incoming) else uuid.uuid4().hex[:16]
        token = request_id_var.set(rid)
        started = time.perf_counter()
        status = 500

        async def send_with_id(message):
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
                message["headers"] = [*message.get("headers", []), (b"x-request-id", rid.encode("ascii"))]
            await send(message)

        try:
            await self.app(scope, receive, send_with_id)
        finally:
            elapsed_ms = round((time.perf_counter() - started) * 1000, 2)
            trace_log.info(
                "rid=%s service=%s %s %s -> %s %.0fms",
                rid,
                self.service,
                scope["method"],
                scope["path"],
                status,
                elapsed_ms,
                extra={
                    "service": self.service,
                    "rid": rid,
                    "method": scope["method"],
                    "path": scope["path"],
                    "status": status,
                    "latency_ms": elapsed_ms,
                },
            )
            request_id_var.reset(token)
