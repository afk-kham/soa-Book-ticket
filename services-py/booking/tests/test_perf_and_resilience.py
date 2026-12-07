"""Test hồi quy hiệu năng & chịu lỗi Booking (P1, P2, P3, R1, R2)."""
import asyncio
import time

import httpx

from app.api.deps import get_upstream
from app.main import app
from app.services import UpstreamClient


def test_p1_create_booking_checks_upstreams_in_parallel(client, upstreams):
    """P1: User/Movie/Showtime được kiểm tra song song bằng asyncio.gather."""
    delay = 0.08

    async def slow_handler(request: httpx.Request) -> httpx.Response:
        await asyncio.sleep(delay)
        return upstreams(request)

    app.dependency_overrides[get_upstream] = lambda: UpstreamClient(httpx.MockTransport(slow_handler))
    t0 = time.monotonic()
    r = client.post(
        "/api/booking",
        json={"username": "user1", "movieId": 1, "showtimeId": 1, "seats": ["A1"], "payNow": False},
    )
    elapsed = time.monotonic() - t0
    assert r.status_code == 201, r.text
    # Nếu chạy tuần tự sẽ tốn >= 3 * 0.08 = 0.24s; song song chỉ ~0.08s
    assert elapsed < delay * 2.4, f"Expected parallel upstream calls, took {elapsed:.3f}s"


def test_p1_error_precedence_preserved_user_before_movie(client, upstreams):
    """P1: Khi cả User và Movie cùng lỗi, vẫn ưu tiên mã lỗi User -> Movie -> Showtime."""
    r = client.post(
        "/api/booking",
        json={"username": "no_such_user", "movieId": 9999, "showtimeId": 9999, "seats": ["A2"], "payNow": False},
    )
    assert r.status_code == 404
    assert r.json()["code"] == "USER_NOT_FOUND"
