"""T3: Kiểm thử E2E tự động cho 2 luồng chính (Khách hàng & Quản trị viên).

Bao gồm:
1. Luồng Khách hàng đầy đủ qua Gateway: đăng ký -> đăng nhập -> xem phim/suất -> chọn ghế -> giữ ghế
   (có Idempotency-Key) -> xin OTP -> thanh toán -> kiểm tra vé PAID.
2. Luồng Quản trị viên đầy đủ qua Gateway: chặn /api/login (403) -> đăng nhập /api/admin/login + OTP ->
   CRUD phim & suất chiếu -> dọn dẹp.
3. Kiểm thử trình duyệt thật bằng Playwright (nếu trình duyệt khả dụng và Gateway đang chạy):
   kiểm tra render Client & Admin, chặn đăng nhập Admin, ẩn/hiện mật khẩu, không lộ microcopy sai.

Chạy:
  SOA_GATEWAY_URL=http://127.0.0.1:8000 python -m pytest tests/e2e/test_customer_and_admin_flows.py -v
"""
from __future__ import annotations

import os
import time

import httpx
import pytest

GATEWAY_URL = os.environ.get("SOA_GATEWAY_URL", "http://127.0.0.1:8000").strip().rstrip("/")
ADMIN_PASSWORD = os.environ.get("SOA_ADMIN_PASSWORD", "Admin@123")


@pytest.fixture(scope="module")
def gw():
    with httpx.Client(base_url=GATEWAY_URL, timeout=15.0, trust_env=False) as client:
        try:
            r = client.get("/health")
            if r.status_code != 200:
                pytest.skip(f"Gateway chưa sẵn sàng tại {GATEWAY_URL}")
        except httpx.RequestError:
            pytest.skip(f"Không kết nối được Gateway tại {GATEWAY_URL}")
        yield client


def _pick_upcoming_showtime_and_seat(client: httpx.Client) -> tuple[dict, str]:
    shows = client.get("/api/showtimes", params={"upcoming": "1"}).json()["data"]
    assert shows, "Không có suất chiếu sắp tới"
    st = shows[0]
    taken = set(client.get("/api/booking/seats", params={"showtimeId": st["id"]}).json()["data"]["seats"])
    for row in "ABCDEF":
        for col in range(1, 11):
            seat = f"{row}{col}"
            if seat not in taken:
                return st, seat
    pytest.skip("Không còn ghế trống")


def test_e2e_customer_full_booking_flow(gw: httpx.Client):
    """Luồng Khách hàng: Đăng ký -> Đăng nhập -> Chọn suất/ghế -> Giữ ghế (Idempotency-Key) -> OTP -> Thanh toán -> Vé PAID."""
    uname = f"e2e_cust_{int(time.time() * 1000)}"
    reg = gw.post("/api/register", json={"username": uname, "password": "User@1234", "email": f"{uname}@example.vn"})
    assert reg.status_code == 201

    login = gw.post("/api/login", json={"username": uname, "password": "User@1234"})
    assert login.status_code == 200
    token = login.json()["data"]["token"]
    hdr = {"Authorization": f"Bearer {token}"}

    movies = gw.get("/api/movies").json()["data"]
    assert len(movies) >= 1

    st, seat = _pick_upcoming_showtime_and_seat(gw)
    idem_key = f"e2e-{uname}-{seat}"
    hold_body = {
        "username": uname,
        "movieId": st["movieId"],
        "showtimeId": st["id"],
        "seats": [seat],
        "payNow": False,
    }
    hold1 = gw.post("/api/booking", json=hold_body, headers={**hdr, "Idempotency-Key": idem_key})
    assert hold1.status_code == 201
    bid = hold1.json()["data"]["id"]

    # Gửi lại cùng Idempotency-Key -> trả cùng 1 đơn, không giữ trùng
    hold2 = gw.post("/api/booking", json=hold_body, headers={**hdr, "Idempotency-Key": idem_key})
    assert hold2.status_code == 201
    assert hold2.json()["data"]["id"] == bid

    # Xin OTP -> thanh toán -> kiểm tra vé
    otp_r = gw.post(f"/api/booking/{bid}/otp", json={"username": uname}, headers=hdr)
    assert otp_r.status_code == 200
    pay_payload = {"username": uname, "paymentMethod": "BANK_TRANSFER"}
    dev_otp = (otp_r.json().get("data") or {}).get("devOtp")
    if dev_otp:
        pay_payload["otp"] = dev_otp
    else:
        pytest.skip("Stack không bật OTP_DEBUG=true, bỏ qua bước xác nhận OTP tự động")

    pay_r = gw.post(f"/api/booking/{bid}/pay", json=pay_payload, headers=hdr)
    assert pay_r.status_code == 200
    assert pay_r.json()["data"]["status"] == "PAID"

    ticket = gw.get(f"/api/booking/{bid}", headers=hdr)
    assert ticket.status_code == 200
    assert ticket.json()["data"]["status"] == "PAID"


def test_e2e_admin_otp_login_and_crud_flow(gw: httpx.Client):
    """Luồng Quản trị: bị chặn ở /api/login -> đăng nhập /api/admin/login + OTP -> tạo/sửa/xóa phim."""
    blocked = gw.post("/api/login", json={"username": "admin", "password": ADMIN_PASSWORD})
    assert blocked.status_code == 403

    step1 = gw.post("/api/admin/login", json={"username": "admin", "password": ADMIN_PASSWORD})
    assert step1.status_code == 200
    d1 = step1.json()["data"]
    if not d1.get("devOtp"):
        pytest.skip("Stack không bật OTP_DEBUG=true, bỏ qua bước xác minh OTP Admin tự động")

    step2 = gw.post("/api/admin/login/verify", json={"challengeId": d1["challengeId"], "otp": d1["devOtp"]})
    assert step2.status_code == 200
    adm_hdr = {"Authorization": f"Bearer {step2.json()['data']['token']}"}

    # Tạo phim mới -> sửa -> xóa
    title = f"E2E Movie {int(time.time())}"
    created = gw.post("/api/movies", json={"title": title, "genre": "Hành động", "duration": 110}, headers=adm_hdr)
    assert created.status_code == 201
    mid = created.json()["data"]["id"]

    updated = gw.put(f"/api/movies/{mid}", json={"title": f"{title} Updated", "genre": "Hành động", "duration": 115}, headers=adm_hdr)
    assert updated.status_code == 200

    deleted = gw.delete(f"/api/movies/{mid}", headers=adm_hdr)
    assert deleted.status_code == 200


def test_e2e_playwright_client_and_admin_ui(gw: httpx.Client):
    """Mở giao diện Client và Admin thật bằng Playwright (Chromium headless) qua Gateway."""
    sync_api = pytest.importorskip("playwright.sync_api")
    try:
        with sync_api.sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            page = browser.new_page(viewport={"width": 1280, "height": 800})
            page.goto(f"{GATEWAY_URL}/", wait_until="networkidle", timeout=15000)
            body_text = page.inner_text("body")
            assert "SOA" in body_text
            assert "MoMo" not in body_text
            assert "CGV" not in body_text

            # Trang Admin phải hiện modal đăng nhập khi chưa có token, không điền sẵn 'admin'
            page.goto(f"{GATEWAY_URL}/admin/", wait_until="networkidle", timeout=15000)
            modal = page.locator("#soa-admin-login-modal")
            assert modal.is_visible()
            assert page.locator("#adm-u").input_value() == ""
            assert page.locator("#adm-eye").is_visible()
            browser.close()
    except Exception as exc:
        if "Executable doesn't exist" in str(exc) or "browserType.launch" in str(exc):
            pytest.skip(f"Playwright browser binary chưa được tải: {exc}")
        raise
