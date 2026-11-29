"""Bộ test kiểm soát toàn diện (Gate Tests) cho 8 lỗi an toàn tiền ở Booking Service."""
import asyncio
import json
import logging
import sqlite3
from datetime import timedelta

import httpx
import jwt
import pytest
from fastapi.testclient import TestClient

from app.api.deps import get_upstream
from app.core import clock, config
from app.db import init_schema
from app.db.connection import get_connection
from app.main import app
from app.services import UpstreamClient
from tests.conftest import PORTS, FakeUpstreams, _err, _ok


class AsyncSlowPaymentTransport(httpx.AsyncBaseTransport):
    def __init__(self, fake: FakeUpstreams, payment_delay: float = 0.0):
        self.fake = fake
        self.payment_delay = payment_delay

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        if PORTS.get(request.url.port) == "payment" and request.method == "POST" and not request.url.path.endswith("/otp"):
            if self.payment_delay > 0:
                await asyncio.sleep(self.payment_delay)
        return self.fake(request)


@pytest.fixture()
def gate_env(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DB_PATH", str(tmp_path / "gate.db"))
    monkeypatch.setattr(config, "JWT_REQUIRED", False)
    monkeypatch.setattr(config, "OTP_REQUIRED", False)
    init_schema()
    fake = FakeUpstreams()
    fake.users.update({"USER1", "user2", "admin"})
    return fake


def _token(secret: str, sub: str, role: str = "USER", uid: int = 1) -> str:
    now = int(clock.now().timestamp())
    return jwt.encode(
        {"sub": sub, "userId": uid, "role": role, "iat": now, "exp": now + 3600},
        secret,
        algorithm="HS256",
    )


def _hold(client: TestClient, username: str = "user1", seats: list[str] | None = None) -> dict:
    r = client.post(
        "/api/booking",
        json={"username": username, "movieId": 1, "showtimeId": 1, "seats": seats or ["A1"], "payNow": False},
    )
    assert r.status_code == 201, r.text
    return r.json()["data"]


# ------------------------------------------------------------------ Lỗi 1
def test_expired_pay_lock_is_recovered(gate_env):
    """pay_lock_until đã hết hạn trong DB không chặn lần POST /pay hoặc PUT mới."""
    app.dependency_overrides[get_upstream] = lambda: UpstreamClient(transport=httpx.MockTransport(gate_env))
    try:
        with TestClient(app) as c:
            b = _hold(c, seats=["A1"])
            past = clock.format_time(clock.now() - timedelta(seconds=10))
            with get_connection() as conn:
                conn.execute("UPDATE bookings SET pay_lock_until = ? WHERE id = ?", (past, b["id"]))
            r_put = c.put(f"/api/booking/{b['id']}", json={"username": "user1", "seats": ["A1", "A2"]})
            assert r_put.status_code == 200
            r_pay = c.post(f"/api/booking/{b['id']}/pay", json={"username": "user1", "paymentMethod": "MOMO"})
            assert r_pay.status_code == 200 and r_pay.json()["data"]["status"] == "PAID"
    finally:
        app.dependency_overrides.clear()


def test_pay_lock_released_when_payment_errors(gate_env):
    """Payment lỗi (502/503) phải nhả pay_lock_until ngay để khách sửa ghế hoặc thử lại."""
    gate_env.down.add("payment")
    app.dependency_overrides[get_upstream] = lambda: UpstreamClient(transport=httpx.MockTransport(gate_env))
    try:
        with TestClient(app) as c:
            b = _hold(c, seats=["A3"])
            r_fail = c.post(f"/api/booking/{b['id']}/pay", json={"username": "user1", "paymentMethod": "MOMO"})
            assert r_fail.status_code == 503
            gate_env.down.discard("payment")
            r_put = c.put(f"/api/booking/{b['id']}", json={"username": "user1", "seats": ["A3", "A4"]})
            assert r_put.status_code == 200
            r_pay = c.post(f"/api/booking/{b['id']}/pay", json={"username": "user1", "paymentMethod": "MOMO"})
            assert r_pay.status_code == 200 and r_pay.json()["data"]["status"] == "PAID"
    finally:
        app.dependency_overrides.clear()


def test_concurrent_pay_only_one_charges_other_gets_conflict(gate_env):
    """Hai POST /pay song song: một thành công, một nhận 409 (PAYMENT_IN_PROGRESS hoặc ALREADY_PAID)."""
    transport = AsyncSlowPaymentTransport(gate_env, payment_delay=0.15)
    app.dependency_overrides[get_upstream] = lambda: UpstreamClient(transport=transport)

    async def scenario():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as ac:
            r = await ac.post("/api/booking", json={"username": "user1", "movieId": 1, "showtimeId": 1, "seats": ["A5"], "payNow": False})
            bid = r.json()["data"]["id"]
            r1, r2 = await asyncio.gather(
                ac.post(f"/api/booking/{bid}/pay", json={"username": "user1", "paymentMethod": "MOMO"}),
                ac.post(f"/api/booking/{bid}/pay", json={"username": "user1", "paymentMethod": "MOMO"}),
            )
            return r1, r2

    try:
        r1, r2 = asyncio.run(scenario())
    finally:
        app.dependency_overrides.clear()

    statuses = sorted([r1.status_code, r2.status_code])
    assert statuses == [200, 409]
    loser = r1 if r1.status_code == 409 else r2
    assert loser.json()["code"] in {"PAYMENT_IN_PROGRESS", "ALREADY_PAID"}
    post_pay_calls = [c for c in gate_env.service_calls("payment") if c.method == "POST" and not c.url.path.endswith("/otp")]
    assert len(post_pay_calls) == 1


def test_payment_amount_mismatch_rejected_and_logged(gate_env, caplog):
    """Defense-in-depth: Payment trả amount < totalPrice -> 409 PAYMENT_AMOUNT_MISMATCH + log PAYMENT_MISMATCH."""
    def underpay_handler(req: httpx.Request) -> httpx.Response:
        if PORTS.get(req.url.port) == "payment" and req.method == "POST":
            return _ok({"id": "tx-under", "bookingId": 1, "amount": 1000, "status": "PAID", "method": "MOMO"}, 201)
        return gate_env(req)

    app.dependency_overrides[get_upstream] = lambda: UpstreamClient(transport=httpx.MockTransport(underpay_handler))
    caplog.set_level(logging.ERROR)
    try:
        with TestClient(app) as c:
            b = _hold(c, seats=["A6"])
            r = c.post(f"/api/booking/{b['id']}/pay", json={"username": "user1", "paymentMethod": "MOMO"})
            assert r.status_code == 409
            assert r.json()["code"] == "PAYMENT_AMOUNT_MISMATCH"
            assert "PAYMENT_MISMATCH" in caplog.text
            assert c.get(f"/api/booking/{b['id']}").json()["data"]["status"] == "PENDING"
    finally:
        app.dependency_overrides.clear()


# ------------------------------------------------------------------ Lỗi 2 & 3
def test_expired_unpaid_cancels_and_frees_seats(gate_env, monkeypatch):
    app.dependency_overrides[get_upstream] = lambda: UpstreamClient(transport=httpx.MockTransport(gate_env))
    try:
        with TestClient(app) as c:
            b = _hold(c, seats=["B1"])
            future = clock.now() + timedelta(minutes=config.HOLD_MINUTES + 1)
            monkeypatch.setattr(clock, "now", lambda: future)
            r = c.get(f"/api/booking/{b['id']}")
            assert r.status_code == 200 and r.json()["data"]["status"] == "CANCELLED"
            # Ghế B1 đã được nhả cho người khác
            r2 = c.post("/api/booking", json={"username": "user2", "movieId": 1, "showtimeId": 1, "seats": ["B1"], "payNow": False})
            assert r2.status_code == 201
    finally:
        app.dependency_overrides.clear()


def test_expired_when_payment_down_postpones_then_settles_on_recovery(gate_env, monkeypatch):
    app.dependency_overrides[get_upstream] = lambda: UpstreamClient(transport=httpx.MockTransport(gate_env))
    try:
        with TestClient(app) as c:
            b = _hold(c, seats=["B2"])
            gate_env.transactions.append({"id": "tx-b2", "bookingId": b["id"], "amount": 90000, "status": "PAID", "method": "VNPAY"})
            gate_env.down.add("payment")
            future = clock.now() + timedelta(minutes=config.HOLD_MINUTES + 1)
            monkeypatch.setattr(clock, "now", lambda: future)
            r_down = c.get(f"/api/booking/{b['id']}")
            assert r_down.status_code == 200 and r_down.json()["data"]["status"] == "PENDING"

            # Payment hồi phục -> lần quét tiếp theo chốt PAID
            gate_env.down.discard("payment")
            r_up = c.get(f"/api/booking/{b['id']}")
            assert r_up.status_code == 200 and r_up.json()["data"]["status"] == "PAID"
    finally:
        app.dependency_overrides.clear()


def test_customer_cancel_when_payment_down_returns_503(gate_env):
    app.dependency_overrides[get_upstream] = lambda: UpstreamClient(transport=httpx.MockTransport(gate_env))
    try:
        with TestClient(app) as c:
            b = _hold(c, seats=["B3"])
            gate_env.down.add("payment")
            r = c.post(f"/api/booking/{b['id']}/cancel", json={"username": "user1"})
            assert r.status_code == 503
            assert r.json()["code"] == "PAYMENT_SERVICE_UNAVAILABLE"
    finally:
        app.dependency_overrides.clear()


def test_vnpay_already_paid_with_otp_makes_zero_post_to_payment(gate_env, monkeypatch):
    monkeypatch.setattr(config, "OTP_REQUIRED", True)
    gate_env.otp_required = True
    app.dependency_overrides[get_upstream] = lambda: UpstreamClient(transport=httpx.MockTransport(gate_env))
    try:
        with TestClient(app) as c:
            b = _hold(c, seats=["B4"])
            gate_env.transactions.append({"id": "tx-b4", "bookingId": b["id"], "amount": 90000, "status": "PAID", "method": "VNPAY"})
            gate_env.calls.clear()
            r = c.post(f"/api/booking/{b['id']}/pay", json={"username": "user1", "paymentMethod": "VNPAY"})
            assert r.status_code == 200 and r.json()["data"]["status"] == "PAID"
            post_calls = [call for call in gate_env.service_calls("payment") if call.method == "POST"]
            assert post_calls == []
    finally:
        app.dependency_overrides.clear()


def test_read_booking_without_expired_pending_makes_zero_payment_calls(gate_env):
    app.dependency_overrides[get_upstream] = lambda: UpstreamClient(transport=httpx.MockTransport(gate_env))
    try:
        with TestClient(app) as c:
            b = _hold(c, seats=["B5"])
            gate_env.calls.clear()
            assert c.get(f"/api/booking/{b['id']}").status_code == 200
            assert c.get("/api/booking").status_code == 200
            assert gate_env.service_calls("payment") == []
    finally:
        app.dependency_overrides.clear()


def test_orphan_payment_logged_once_when_cancelled_booking_has_paid_tx(gate_env, caplog):
    app.dependency_overrides[get_upstream] = lambda: UpstreamClient(transport=httpx.MockTransport(gate_env))
    caplog.set_level(logging.ERROR)
    try:
        with TestClient(app) as c:
            b = _hold(c, seats=["B6"])
            assert c.post(f"/api/booking/{b['id']}/cancel", json={"username": "user1"}).status_code == 200
            gate_env.transactions.append({"id": "tx-orphan", "bookingId": b["id"], "amount": 90000, "status": "PAID", "method": "VNPAY"})
            r = c.post(f"/api/booking/{b['id']}/pay", json={"username": "user1", "paymentMethod": "VNPAY"})
            assert r.status_code == 409
            assert "ORPHAN_PAYMENT" in caplog.text
    finally:
        app.dependency_overrides.clear()


# ------------------------------------------------------------------ Lỗi 4
def test_seat_boundaries_normalization_put_and_legacy_read(gate_env):
    app.dependency_overrides[get_upstream] = lambda: UpstreamClient(transport=httpx.MockTransport(gate_env))
    try:
        with TestClient(app) as c:
            # Hợp lệ biên: A10, F1
            r_ok = c.post("/api/booking", json={"username": "user1", "movieId": 1, "showtimeId": 1, "seats": ["A10", "F1"], "payNow": False})
            assert r_ok.status_code == 201
            bid = r_ok.json()["data"]["id"]

            # Thường thành hoa: a1 -> A1; trùng sau chuẩn hóa ["C1", "c1"] bị từ chối
            r_lower = c.post("/api/booking", json={"username": "user1", "movieId": 1, "showtimeId": 1, "seats": ["a1"], "payNow": False})
            assert r_lower.status_code == 201 and r_lower.json()["data"]["seats"] == ["A1"]
            assert c.post("/api/booking", json={"username": "user1", "movieId": 1, "showtimeId": 1, "seats": ["C1", "c1"], "payNow": False}).status_code == 400

            # Ngoài biên: A11, G1, A01, Z99
            for bad in ("A11", "G1", "A01", "Z99"):
                assert c.post("/api/booking", json={"username": "user1", "movieId": 1, "showtimeId": 1, "seats": [bad], "payNow": False}).status_code == 400
                assert c.put(f"/api/booking/{bid}", json={"username": "user1", "seats": [bad]}).status_code == 400

            # Dữ liệu cũ trong DB có ghế lạ vẫn đọc được
            with get_connection() as conn:
                conn.execute("UPDATE bookings SET seats = ? WHERE id = ?", ("Z99", bid))
            r_legacy = c.get(f"/api/booking/{bid}")
            assert r_legacy.status_code == 200 and r_legacy.json()["data"]["seats"] == ["Z99"]
    finally:
        app.dependency_overrides.clear()


# ------------------------------------------------------------------ Lỗi 5, 6, 7, 8
def test_delete_paid_policy_admin_vs_user_vs_jwt_off(gate_env, monkeypatch):
    app.dependency_overrides[get_upstream] = lambda: UpstreamClient(transport=httpx.MockTransport(gate_env))
    try:
        with TestClient(app) as c:
            b = c.post("/api/booking", json={"username": "user1", "movieId": 1, "showtimeId": 1, "seats": ["C2"], "payNow": True}).json()["data"]
            assert b["status"] == "PAID"
            # JWT tắt -> 409 PAID_NOT_DELETABLE
            assert c.delete(f"/api/booking/{b['id']}?username=user1").status_code == 409

            secret = "b" * 32
            monkeypatch.setattr(config, "JWT_REQUIRED", True)
            monkeypatch.setattr(config, "JWT_SECRET", secret)
            user_tok = _token(secret, "user1", role="USER")
            admin_tok = _token(secret, "admin", role="ADMIN", uid=99)

            assert c.delete(f"/api/booking/{b['id']}", headers={"Authorization": f"Bearer {user_tok}"}).status_code == 409
            assert c.delete(f"/api/booking/{b['id']}", headers={"Authorization": f"Bearer {admin_tok}"}).status_code == 200
    finally:
        app.dependency_overrides.clear()


def test_pay_now_always_requires_otp_when_otp_enabled(gate_env, monkeypatch):
    """Theo PR #39 (chỉ bán vé online): payNow=true luôn trả 400 OTP_REQUIRED kể cả ADMIN + CASH."""
    secret = "c" * 32
    monkeypatch.setattr(config, "OTP_REQUIRED", True)
    gate_env.otp_required = True
    app.dependency_overrides[get_upstream] = lambda: UpstreamClient(transport=httpx.MockTransport(gate_env))
    try:
        with TestClient(app) as c:
            r_nojwt = c.post("/api/booking", json={"username": "admin", "movieId": 1, "showtimeId": 1, "seats": ["C3"], "paymentMethod": "CASH", "payNow": True})
            assert r_nojwt.status_code == 400 and r_nojwt.json()["code"] == "OTP_REQUIRED"

            monkeypatch.setattr(config, "JWT_REQUIRED", True)
            monkeypatch.setattr(config, "JWT_SECRET", secret)
            user_tok = _token(secret, "user1", role="USER")
            admin_tok = _token(secret, "admin", role="ADMIN", uid=99)

            r_admin_cash = c.post("/api/booking", json={"username": "admin", "movieId": 1, "showtimeId": 1, "seats": ["C6"], "paymentMethod": "CASH", "payNow": True}, headers={"Authorization": f"Bearer {admin_tok}"})
            assert r_admin_cash.status_code == 400 and r_admin_cash.json()["code"] == "OTP_REQUIRED"

            r_user = c.post("/api/booking", json={"username": "user1", "movieId": 1, "showtimeId": 1, "seats": ["C4"], "paymentMethod": "CASH", "payNow": True}, headers={"Authorization": f"Bearer {user_tok}"})
            assert r_user.status_code == 400 and r_user.json()["code"] == "OTP_REQUIRED"

            r_momo = c.post("/api/booking", json={"username": "admin", "movieId": 1, "showtimeId": 1, "seats": ["C5"], "paymentMethod": "MOMO", "payNow": True}, headers={"Authorization": f"Bearer {admin_tok}"})
            assert r_momo.status_code == 400 and r_momo.json()["code"] == "OTP_REQUIRED"
    finally:
        app.dependency_overrides.clear()


def test_case_insensitive_list_filter(gate_env):
    app.dependency_overrides[get_upstream] = lambda: UpstreamClient(transport=httpx.MockTransport(gate_env))
    try:
        with TestClient(app) as c:
            _hold(c, username="USER1", seats=["D2"])
            r = c.get("/api/booking?username=user1")
            assert r.status_code == 200 and len(r.json()["data"]) == 1
    finally:
        app.dependency_overrides.clear()


def test_showtime_exact_start_and_legacy_missing_snapshot(gate_env, monkeypatch):
    app.dependency_overrides[get_upstream] = lambda: UpstreamClient(transport=httpx.MockTransport(gate_env))
    try:
        with TestClient(app) as c:
            b1 = _hold(c, seats=["D3"])
            b2 = _hold(c, seats=["D4"])
            from datetime import datetime
            start_dt = datetime.fromisoformat(b1["showTime"].replace("Z", "+00:00"))

            # Xóa show_time snapshot trên b2 (dữ liệu cũ)
            with get_connection() as conn:
                conn.execute("UPDATE bookings SET show_time = '' WHERE id = ?", (b2["id"],))
                conn.execute("UPDATE bookings SET created_at = ? WHERE id = ?", (clock.format_time(start_dt), b1["id"]))
                conn.execute("UPDATE bookings SET created_at = ? WHERE id = ?", (clock.format_time(start_dt), b2["id"]))

            monkeypatch.setattr(clock, "now", lambda: start_dt)
            # Đúng giờ chiếu -> 400 SHOWTIME_CLOSED
            r1 = c.post(f"/api/booking/{b1['id']}/pay", json={"username": "user1", "paymentMethod": "MOMO"})
            assert r1.status_code == 400 and r1.json()["code"] == "SHOWTIME_CLOSED"

            # b2 không có snapshot nhưng Showtime còn sống -> tra Showtime và chặn 400
            r2 = c.post(f"/api/booking/{b2['id']}/pay", json={"username": "user1", "paymentMethod": "MOMO"})
            assert r2.status_code == 400 and r2.json()["code"] == "SHOWTIME_CLOSED"

            # Nếu Showtime sập với đơn cũ không có snapshot -> không chặn thanh toán
            gate_env.down.add("showtime")
            b3_id = b2["id"]
            r3 = c.post(f"/api/booking/{b3_id}/pay", json={"username": "user1", "paymentMethod": "MOMO"})
            assert r3.status_code == 200 and r3.json()["data"]["status"] == "PAID"
    finally:
        app.dependency_overrides.clear()
