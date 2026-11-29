"""Giai đoạn 1: Test tái hiện 8 lỗi ở Booking Service (viết trước khi sửa)."""
import asyncio
import json
from datetime import timedelta

import httpx
import jwt
import pytest

from app.api.deps import get_upstream
from app.core import clock, config
from app.db import init_schema
from app.main import app
from app.services import UpstreamClient
from tests.conftest import PORTS, FakeUpstreams, _err, _ok


class AsyncFakeTransport(httpx.AsyncBaseTransport):
    """Transport bất đồng bộ cho phép chèn độ trễ thật (asyncio.sleep) khi test race condition."""

    def __init__(self, fake: FakeUpstreams, payment_delay: float = 0.0):
        self.fake = fake
        self.payment_delay = payment_delay

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        if PORTS.get(request.url.port) == "payment" and request.method == "POST" and not request.url.path.endswith("/otp"):
            if self.payment_delay > 0:
                await asyncio.sleep(self.payment_delay)
        return self.fake(request)


@pytest.fixture()
def repro_env(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DB_PATH", str(tmp_path / "repro.db"))
    monkeypatch.setattr(config, "JWT_REQUIRED", False)
    monkeypatch.setattr(config, "OTP_REQUIRED", False)
    init_schema()
    fake = FakeUpstreams()
    fake.users.update({"USER1", "admin"})
    return fake


def _make_admin_token(secret: str) -> str:
    now = int(clock.now().timestamp())
    return jwt.encode(
        {"sub": "admin", "userId": 99, "role": "ADMIN", "iat": now, "exp": now + 3600},
        secret,
        algorithm="HS256",
    )


def test_repro_bug1_concurrent_pay_and_put_amount_mismatch(repro_env):
    """Lỗi 1 [TÁI HIỆN]: Đổi ghế (PUT) trong lúc POST /pay đang chờ Payment -> chốt PAID sai số tiền."""
    transport = AsyncFakeTransport(repro_env, payment_delay=0.15)
    app.dependency_overrides[get_upstream] = lambda: UpstreamClient(transport=transport)

    async def scenario():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as ac:
            r = await ac.post("/api/booking", json={
                "username": "user1", "movieId": 1, "showtimeId": 1, "seats": ["A1"], "payNow": False
            })
            assert r.status_code == 201
            bid = r.json()["data"]["id"]

            async def do_pay():
                return await ac.post(f"/api/booking/{bid}/pay", json={"username": "user1", "paymentMethod": "MOMO"})

            async def do_put():
                await asyncio.sleep(0.03)
                return await ac.put(f"/api/booking/{bid}", json={"username": "user1", "seats": ["A1", "A2", "A3"]})

            pay_res, put_res = await asyncio.gather(do_pay(), do_put())
            return bid, pay_res, put_res

    try:
        bid, pay_res, put_res = asyncio.run(scenario())
    finally:
        app.dependency_overrides.clear()

    assert put_res.status_code == 409 and put_res.json()["code"] == "PAYMENT_IN_PROGRESS"
    assert pay_res.status_code == 200 and pay_res.json()["data"]["totalPrice"] == 90000


def test_repro_bug2_cancel_and_expire_must_not_cancel_paid_booking(repro_env, monkeypatch):
    """Lỗi 2 [TÁI HIỆN]: Đã trả tiền ở Payment thì hủy hoặc hết hạn không được hủy đơn."""
    app.dependency_overrides[get_upstream] = lambda: UpstreamClient(transport=httpx.MockTransport(repro_env))
    from fastapi.testclient import TestClient

    try:
        with TestClient(app) as c:
            # 2a) Khách hủy khi Payment đã thu tiền
            b1 = c.post("/api/booking", json={"username": "user1", "movieId": 1, "showtimeId": 1, "seats": ["B1"], "payNow": False}).json()["data"]
            repro_env.transactions.append({"id": "tx-b1", "bookingId": b1["id"], "amount": 90000, "status": "PAID", "method": "VNPAY"})
            cancel_res = c.post(f"/api/booking/{b1['id']}/cancel", json={"username": "user1"})
            assert cancel_res.status_code == 409 and cancel_res.json()["code"] == "PAID_NOT_CANCELLABLE"

            # 2b) Đơn hết hạn khi Payment đã thu tiền -> phải chốt PAID
            b2 = c.post("/api/booking", json={"username": "user1", "movieId": 1, "showtimeId": 1, "seats": ["B2"], "payNow": False}).json()["data"]
            repro_env.transactions.append({"id": "tx-b2", "bookingId": b2["id"], "amount": 90000, "status": "PAID", "method": "VNPAY"})
            future_now = clock.now() + timedelta(minutes=config.HOLD_MINUTES + 1)
            monkeypatch.setattr(clock, "now", lambda: future_now)
            get_res = c.get(f"/api/booking/{b2['id']}")
            assert get_res.status_code == 200 and get_res.json()["data"]["status"] == "PAID"
    finally:
        app.dependency_overrides.clear()


def test_repro_bug3_vnpay_already_paid_with_otp_enabled(repro_env, monkeypatch):
    """Lỗi 3 [TÁI HIỆN]: VNPAY đã ghi nhận giao dịch PAID nhưng /pay vẫn đòi OTP."""
    monkeypatch.setattr(config, "OTP_REQUIRED", True)
    repro_env.otp_required = True
    app.dependency_overrides[get_upstream] = lambda: UpstreamClient(transport=httpx.MockTransport(repro_env))
    from fastapi.testclient import TestClient

    try:
        with TestClient(app) as c:
            b = c.post("/api/booking", json={"username": "user1", "movieId": 1, "showtimeId": 1, "seats": ["C1"], "payNow": False}).json()["data"]
            repro_env.transactions.append({"id": "tx-vnp", "bookingId": b["id"], "amount": 90000, "status": "PAID", "method": "VNPAY"})
            res = c.post(f"/api/booking/{b['id']}/pay", json={"username": "user1", "paymentMethod": "VNPAY"})
            assert res.status_code == 200 and res.json()["data"]["status"] == "PAID"
    finally:
        app.dependency_overrides.clear()


def test_repro_bug4_invalid_and_zero_padded_seat_codes(repro_env):
    """Lỗi 4 [TÁI HIỆN]: Giữ A01 (trùng A1) hoặc Z99 (ngoài sơ đồ A-F x 1-10) phải bị từ chối 400."""
    app.dependency_overrides[get_upstream] = lambda: UpstreamClient(transport=httpx.MockTransport(repro_env))
    from fastapi.testclient import TestClient

    try:
        with TestClient(app) as c:
            r1 = c.post("/api/booking", json={"username": "user1", "movieId": 1, "showtimeId": 1, "seats": ["A1"], "payNow": False})
            assert r1.status_code == 201
            r_pad = c.post("/api/booking", json={"username": "user2", "movieId": 1, "showtimeId": 1, "seats": ["A01"], "payNow": False})
            assert r_pad.status_code == 400 and r_pad.json()["code"] == "VALIDATION_ERROR"
            r_oob = c.post("/api/booking", json={"username": "user2", "movieId": 1, "showtimeId": 1, "seats": ["Z99"], "payNow": False})
            assert r_oob.status_code == 400 and r_oob.json()["code"] == "VALIDATION_ERROR"
    finally:
        app.dependency_overrides.clear()


def test_repro_bug5_owner_cannot_delete_paid_booking(repro_env):
    """Lỗi 5 [TÁI HIỆN]: Chủ đơn không thể DELETE đơn đã PAID."""
    app.dependency_overrides[get_upstream] = lambda: UpstreamClient(transport=httpx.MockTransport(repro_env))
    from fastapi.testclient import TestClient

    try:
        with TestClient(app) as c:
            b = c.post("/api/booking", json={"username": "user1", "movieId": 1, "showtimeId": 1, "seats": ["D1"], "payNow": True}).json()["data"]
            assert b["status"] == "PAID"
            del_res = c.delete(f"/api/booking/{b['id']}?username=user1")
            assert del_res.status_code == 409 and del_res.json()["code"] == "PAID_NOT_DELETABLE"
    finally:
        app.dependency_overrides.clear()


def test_repro_bug6_pos_cash_blocked_by_otp_when_otp_enabled(repro_env, monkeypatch):
    """Ưu tiên PR #39 (bỏ bán vé tại quầy, chỉ bán online): payNow=true + CASH cũng phải bị chặn OTP_REQUIRED."""
    secret = "a" * 32
    monkeypatch.setattr(config, "JWT_REQUIRED", True)
    monkeypatch.setattr(config, "JWT_SECRET", secret)
    monkeypatch.setattr(config, "OTP_REQUIRED", True)
    repro_env.otp_required = True
    app.dependency_overrides[get_upstream] = lambda: UpstreamClient(transport=httpx.MockTransport(repro_env))
    from fastapi.testclient import TestClient

    try:
        with TestClient(app) as c:
            tok = _make_admin_token(secret)
            res = c.post(
                "/api/booking",
                json={"username": "admin", "movieId": 1, "showtimeId": 1, "seats": ["E1"], "paymentMethod": "CASH", "payNow": True},
                headers={"Authorization": f"Bearer {tok}"},
            )
            assert res.status_code == 400 and res.json()["code"] == "OTP_REQUIRED"
    finally:
        app.dependency_overrides.clear()


def test_repro_bug7_case_insensitive_username_ownership(repro_env):
    """Lỗi 7 [TÁI HIỆN]: Giữ ghế bằng 'USER1', hủy bằng 'user1' phải hợp lệ."""
    app.dependency_overrides[get_upstream] = lambda: UpstreamClient(transport=httpx.MockTransport(repro_env))
    from fastapi.testclient import TestClient

    try:
        with TestClient(app) as c:
            b = c.post("/api/booking", json={"username": "USER1", "movieId": 1, "showtimeId": 1, "seats": ["F1"], "payNow": False}).json()["data"]
            cancel_res = c.post(f"/api/booking/{b['id']}/cancel", json={"username": "user1"})
            assert cancel_res.status_code == 200 and cancel_res.json()["data"]["status"] == "CANCELLED"
    finally:
        app.dependency_overrides.clear()


def test_repro_bug8_cannot_pay_after_showtime_started(repro_env, monkeypatch):
    """Lỗi 8 [TÁI HIỆN]: Không cho thanh toán sau khi suất chiếu đã bắt đầu (nếu chưa trả tiền)."""
    app.dependency_overrides[get_upstream] = lambda: UpstreamClient(transport=httpx.MockTransport(repro_env))
    from fastapi.testclient import TestClient

    try:
        with TestClient(app) as c:
            # Suất 1 bắt đầu +1 ngày; giữ ghế lúc chưa chiếu
            b = c.post("/api/booking", json={"username": "user1", "movieId": 1, "showtimeId": 1, "seats": ["F2"], "payNow": False}).json()["data"]
            # Giả lập đồng hồ vượt qua giờ chiếu (nhưng chỉnh created_at mới để chưa hết hạn 10 phút)
            after_start = clock.now() + timedelta(days=1, minutes=5)
            from app.db.connection import get_connection
            with get_connection() as conn:
                conn.execute("UPDATE bookings SET created_at = ? WHERE id = ?", (clock.format_time(after_start), b["id"]))
            monkeypatch.setattr(clock, "now", lambda: after_start)
            pay_res = c.post(f"/api/booking/{b['id']}/pay", json={"username": "user1", "paymentMethod": "MOMO"})
            assert pay_res.status_code == 400 and pay_res.json()["code"] == "SHOWTIME_CLOSED"
    finally:
        app.dependency_overrides.clear()
