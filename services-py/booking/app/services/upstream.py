"""Gọi service khác bằng HTTP + JSON (thay Upstream.cs).

Đây là CÁCH DUY NHẤT Booking lấy dữ liệu của User/Movie/Showtime/Payment/Notification:
Booking không đọc CSDL của họ, không import code của họ.
Hỗ trợ R1: retry + backoff/jitter cho GET idempotent, circuit breaker theo service, và bulkhead semaphore.
"""
import asyncio
import logging
import random
import time
from collections import deque
from dataclasses import dataclass
from typing import Any

import httpx

from app.core import config
from app.core.errors import BookingError
from app.core.request_id import request_id_var

logger = logging.getLogger("booking-service")


@dataclass(frozen=True)
class Reply:
    """Phản hồi của service khác, đã giải mã envelope {"status","data"|"message"}."""

    status: int
    data: Any = None
    message: str | None = None
    code: str | None = None

    @property
    def ok(self) -> bool:
        return 200 <= self.status < 300


class _CircuitBreaker:
    """Circuit breaker sliding-window đơn giản theo từng upstream service."""

    def __init__(self, threshold: int = 5, window_sec: float = 30.0, cooldown_sec: float = 15.0):
        self.threshold = threshold
        self.window_sec = window_sec
        self.cooldown_sec = cooldown_sec
        self._failures: deque[float] = deque()
        self._open_until: float = 0.0

    def is_open(self) -> bool:
        now = time.monotonic()
        if self._open_until > now:
            return True
        if self._open_until > 0.0:
            self._open_until = 0.0
            self._failures.clear()
        return False

    def record_success(self) -> None:
        self._failures.clear()
        self._open_until = 0.0

    def record_failure(self) -> None:
        now = time.monotonic()
        cutoff = now - self.window_sec
        while self._failures and self._failures[0] < cutoff:
            self._failures.popleft()
        self._failures.append(now)
        if len(self._failures) >= self.threshold:
            self._open_until = now + self.cooldown_sec


# Giữ kết nối rảnh NGẮN HƠN phía server: Uvicorn (các service còn lại) đóng kết nối rảnh sau 5 giây
# (timeout_keep_alive mặc định). Giữ lâu hơn thì có lúc Booking gửi đúng lúc server vừa đóng kết nối
# -> POST /api/payment báo lỗi kết nối giả (POST không tự thử lại để tránh trừ tiền hai lần).
KEEPALIVE_EXPIRY_SECONDS = 4.0


def _default_transport() -> httpx.AsyncHTTPTransport:
    # IPv4: "localhost" trên Windows ra ::1 trước trong khi các service chỉ nghe 0.0.0.0, mỗi lời gọi sẽ
    # trễ vô ích (thay ConnectIPv4FirstAsync).
    # P3: tái sử dụng kết nối TCP nội bộ, nhưng hết hạn trước khi server đóng (KEEPALIVE_EXPIRY_SECONDS).
    return httpx.AsyncHTTPTransport(
        local_address="0.0.0.0",
        limits=httpx.Limits(
            max_connections=50, max_keepalive_connections=20, keepalive_expiry=KEEPALIVE_EXPIRY_SECONDS
        ),
    )


class UpstreamClient:
    def __init__(
        self,
        transport: httpx.AsyncBaseTransport | None = None,
        *,
        cb_threshold: int = 5,
        cb_window: float = 30.0,
        cb_cooldown: float = 15.0,
        max_get_retries: int = 1,
        retry_base_delay: float = 0.05,
        bulkhead_limit: int = 20,
    ):
        self._client = httpx.AsyncClient(transport=transport or _default_transport(), trust_env=False)
        self._cb_cfg = (cb_threshold, cb_window, cb_cooldown)
        self._breakers: dict[str, _CircuitBreaker] = {}
        self._semaphores: dict[str, asyncio.Semaphore] = {}
        self._bulkhead_limit = bulkhead_limit
        self._max_get_retries = max_get_retries
        self._retry_base_delay = retry_base_delay

    def _breaker(self, service_name: str) -> _CircuitBreaker:
        cb = self._breakers.get(service_name)
        if cb is None:
            cb = _CircuitBreaker(*self._cb_cfg)
            self._breakers[service_name] = cb
        return cb

    def _semaphore(self, service_name: str) -> asyncio.Semaphore:
        sem = self._semaphores.get(service_name)
        if sem is None:
            sem = asyncio.Semaphore(self._bulkhead_limit)
            self._semaphores[service_name] = sem
        return sem

    async def send(
        self,
        method: str,
        url: str,
        service_name: str,
        unavailable_code: str,
        *,
        json: dict | None = None,
        params: dict | None = None,
        headers: dict | None = None,
        timeout: float | None = None,
    ) -> Reply:
        """Gửi request. Có circuit breaker, bulkhead và retry+jitter cho GET idempotent."""
        cb = self._breaker(service_name)
        if cb.is_open():
            logger.warning("Circuit breaker OPEN cho %s (%s)", service_name, url)
            raise BookingError(unavailable_code, f"{service_name} đang tạm ngắt mạch bảo vệ, vui lòng thử lại sau")

        rid = request_id_var.get()
        if rid != "-":  # chuyển tiếp mã truy vết: cùng một mã trong log của mọi service tham gia
            headers = {**(headers or {}), "X-Request-ID": rid}

        is_get = method.upper() == "GET"
        attempts = (1 + self._max_get_retries) if is_get else 1
        last_exc: Exception | None = None
        response: httpx.Response | None = None

        async with self._semaphore(service_name):
            for attempt in range(attempts):
                try:
                    response = await self._client.request(
                        method,
                        url,
                        json=json,
                        params=params,
                        headers=headers,
                        timeout=timeout or config.UPSTREAM_TIMEOUT_SECONDS,
                    )
                    if is_get and response.status_code >= 500 and attempt < attempts - 1:
                        delay = self._retry_base_delay * (2 ** attempt) + random.uniform(0, self._retry_base_delay)
                        await asyncio.sleep(delay)
                        continue
                    break
                except httpx.RequestError as exc:
                    last_exc = exc
                    if attempt < attempts - 1:
                        delay = self._retry_base_delay * (2 ** attempt) + random.uniform(0, self._retry_base_delay)
                        await asyncio.sleep(delay)
                        continue
                    cb.record_failure()
                    logger.warning("%s không phản hồi (%s): %s", service_name, url, type(exc).__name__)
                    raise BookingError(
                        unavailable_code, f"{service_name} đang không khả dụng, vui lòng thử lại sau"
                    ) from exc

        assert response is not None
        if response.status_code >= 500:
            cb.record_failure()
        else:
            cb.record_success()

        try:
            body = response.json()
        except ValueError:  # không phải JSON: bỏ qua, chỉ dùng mã HTTP
            body = None
        if not isinstance(body, dict):
            return Reply(response.status_code)
        message = body.get("message")
        code = body.get("code")
        return Reply(
            response.status_code,
            body.get("data"),
            message if isinstance(message, str) else None,
            code if isinstance(code, str) else None,
        )

    async def aclose(self) -> None:
        await self._client.aclose()
