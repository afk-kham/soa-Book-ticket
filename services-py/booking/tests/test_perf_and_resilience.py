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


def test_p2_hot_get_seats_and_availability_do_not_call_payment(client, upstreams):
    """P2: GET /api/booking/seats và /availability không gọi Payment reconcile dù có đơn PENDING hết hạn."""
    import sqlite3
    from datetime import timedelta
    from app.core import clock, config

    r = client.post(
        "/api/booking",
        json={"username": "user1", "movieId": 1, "showtimeId": 1, "seats": ["D1"], "payNow": False},
    )
    assert r.status_code == 201
    bid = r.json()["data"]["id"]
    old_ts = clock.format_time(clock.now() - timedelta(minutes=15))
    with sqlite3.connect(config.DB_PATH) as conn:
        conn.execute("UPDATE bookings SET created_at = ? WHERE id = ?", (old_ts, bid))
        conn.commit()

    upstreams.calls.clear()
    r_seats = client.get("/api/booking/seats?showtimeId=1")
    r_avail = client.get("/api/booking/availability?showtimeIds=1")
    assert r_seats.status_code == 200 and r_seats.json()["data"]["seats"] == []
    assert r_avail.status_code == 200 and r_avail.json()["data"][0]["taken"] == 0
    # Không phát sinh lời gọi HTTP sang Payment trên đường GET nóng
    payment_calls = [req for req in upstreams.calls if req.url.port == 5005]
    assert payment_calls == []


def test_r1_retry_transient_get_and_circuit_breaker_opens(client, upstreams):
    """R1: GET idempotent tự retry khi gặp lỗi mạng thoáng qua; circuit breaker ngắt sau ngưỡng lỗi."""
    # 1) Transient failure trên GET Movie -> retry lần 2 thành công
    movie_attempts = {"n": 0}

    def flaky_movie(request: httpx.Request) -> httpx.Response:
        if request.url.port == 5001:
            movie_attempts["n"] += 1
            if movie_attempts["n"] == 1:
                raise httpx.ConnectError("transient", request=request)
        return upstreams(request)

    app.dependency_overrides[get_upstream] = lambda: UpstreamClient(
        httpx.MockTransport(flaky_movie), max_get_retries=1, retry_base_delay=0.005
    )
    r_ok = client.post(
        "/api/booking",
        json={"username": "user1", "movieId": 1, "showtimeId": 1, "seats": ["E1"], "payNow": False},
    )
    assert r_ok.status_code == 201 and movie_attempts["n"] == 2

    # 2) Circuit breaker ngắt sau 2 lỗi liên tiếp, lần 3 không gọi transport nữa
    hits = {"n": 0}

    def always_down(request: httpx.Request) -> httpx.Response:
        if request.url.port == 5001:
            hits["n"] += 1
            raise httpx.ConnectError("down", request=request)
        return upstreams(request)

    cb_client = UpstreamClient(
        httpx.MockTransport(always_down), cb_threshold=2, cb_cooldown=30.0, max_get_retries=0
    )
    app.dependency_overrides[get_upstream] = lambda: cb_client
    for _ in range(2):
        r_fail = client.post(
            "/api/booking",
            json={"username": "user1", "movieId": 1, "showtimeId": 1, "seats": ["E2"], "payNow": False},
        )
        assert r_fail.status_code == 503
    assert hits["n"] == 2
    r_short = client.post(
        "/api/booking",
        json={"username": "user1", "movieId": 1, "showtimeId": 1, "seats": ["E2"], "payNow": False},
    )
    assert r_short.status_code == 503
    assert hits["n"] == 2  # mạch đang mở -> short-circuit không đụng upstream


def test_r2_booking_idempotency_key_replays_and_detects_reuse(client):
    """R2: Gửi 2 lần POST /api/booking với cùng Idempotency-Key -> trả đúng 1 đơn; đổi ghế cùng key -> 409."""
    body = {"username": "user1", "movieId": 1, "showtimeId": 1, "seats": ["F1"], "payNow": False}
    hdr = {"Idempotency-Key": "bk-idem-test-001"}
    r1 = client.post("/api/booking", json=body, headers=hdr)
    assert r1.status_code == 201
    r2 = client.post("/api/booking", json=body, headers=hdr)
    assert r2.status_code == 201
    assert r2.headers.get("Idempotency-Replayed") == "true"
    assert r2.json()["data"]["id"] == r1.json()["data"]["id"]

    # Cùng key nhưng đổi ghế -> 409 IDEMPOTENCY_KEY_REUSED
    body2 = {**body, "seats": ["F2"]}
    r3 = client.post("/api/booking", json=body2, headers=hdr)
    assert r3.status_code == 409 and r3.json()["code"] == "IDEMPOTENCY_KEY_REUSED"


def test_r6_orphan_payment_recorded_and_exposed_to_admin(client, upstreams, monkeypatch):
    """R6: Khi đơn đã CANCELLED nhưng Payment có giao dịch PAID -> ghi bảng orphan_payments và ADMIN đọc được."""
    from app.core import config
    import jwt

    created = client.post(
        "/api/booking",
        json={"username": "user1", "movieId": 1, "showtimeId": 1, "seats": ["F3"], "payNow": False},
    )
    assert created.status_code == 201
    bid = created.json()["data"]["id"]
    total = created.json()["data"]["totalPrice"]

    # Hủy đơn
    canc = client.post(f"/api/booking/{bid}/cancel", json={"username": "user1"})
    assert canc.status_code == 200

    # Giả lập sau khi hủy, Payment lại có giao dịch PAID cho đơn này
    upstreams.transactions.append({"id": "TX-ORPHAN-99", "bookingId": bid, "amount": total, "status": "PAID"})

    # Gọi pay trên đơn CANCELLED -> kích hoạt _log_orphan_if_paid
    pay_res = client.post(f"/api/booking/{bid}/pay", json={"username": "user1", "method": "BANK_TRANSFER"})
    assert pay_res.status_code == 409

    # Bật JWT_REQUIRED: user thường bị 403, admin xem được audit row
    monkeypatch.setattr(config, "JWT_REQUIRED", True)
    monkeypatch.setattr(config, "JWT_SECRET", "test-secret-for-r6-orphan-check-32b")
    now = int(time.time())
    user_tok = jwt.encode({"sub": "user1", "userId": 2, "role": "USER", "iat": now, "exp": now + 3600}, config.JWT_SECRET, algorithm="HS256")
    admin_tok = jwt.encode({"sub": "admin", "userId": 1, "role": "ADMIN", "iat": now, "exp": now + 3600}, config.JWT_SECRET, algorithm="HS256")

    r_user = client.get("/api/booking/orphans", headers={"Authorization": f"Bearer {user_tok}"})
    assert r_user.status_code == 403

    r_admin = client.get("/api/booking/orphans", headers={"Authorization": f"Bearer {admin_tok}"})
    assert r_admin.status_code == 200
    rows = r_admin.json()["data"]
    assert any(row["bookingId"] == bid and row["transactionId"] == "TX-ORPHAN-99" and row["paidAmount"] == total for row in rows)
