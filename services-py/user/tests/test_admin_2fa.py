"""Test đăng nhập Admin 2 lớp (2FA qua email OTP)."""
from app.core import config
from app.services import admin_2fa


def test_admin_blocked_on_standard_login(client):
    client.post("/api/users", json={"username": "admin", "password": "Admin@123", "email": "admin@cinema.local", "role": "ADMIN"})
    client.post("/api/users", json={"username": "user1", "password": "User@123", "email": "user1@cinema.local", "role": "USER"})
    r_admin = client.post("/api/login", json={"username": "admin", "password": "Admin@123"})
    assert r_admin.status_code == 403 and r_admin.json()["code"] == "FORBIDDEN"
    r_user = client.post("/api/login", json={"username": "user1", "password": "User@123"})
    assert r_user.status_code == 200


def test_admin_2fa_rejects_non_admin(client):
    client.post("/api/users", json={"username": "user1", "password": "User@123", "email": "user1@cinema.local", "role": "USER"})
    r = client.post("/api/admin/login", json={"username": "user1", "password": "User@123"})
    assert r.status_code == 403
    assert r.json()["code"] == "FORBIDDEN"


def test_admin_2fa_rejects_wrong_password(client):
    client.post("/api/users", json={"username": "admin", "password": "Admin@123", "email": "admin@cinema.local", "role": "ADMIN"})
    r = client.post("/api/admin/login", json={"username": "admin", "password": "wrong-password"})
    assert r.status_code == 401
    assert r.json()["code"] == "UNAUTHORIZED"


def test_admin_2fa_full_flow(client, monkeypatch):
    client.post("/api/users", json={"username": "admin", "password": "Admin@123", "email": "admin@cinema.local", "role": "ADMIN"})
    monkeypatch.setattr(config, "OTP_DEBUG", True)
    monkeypatch.setattr(config, "JWT_SECRET", "a" * 32)
    monkeypatch.setattr(admin_2fa, "_send_email_otp", lambda account, otp, ttl: "SIMULATED")

    r1 = client.post("/api/admin/login", json={"username": "admin", "password": "Admin@123"})
    assert r1.status_code == 200, r1.text
    data = r1.json()["data"]
    assert data["requires2fa"] is True
    assert data["challengeId"]
    assert data["maskedEmail"] == "ad***@cinema.local"
    otp = data["devOtp"]

    # Sai OTP -> 401
    r_bad = client.post("/api/admin/login/verify", json={"challengeId": data["challengeId"], "otp": "000000" if otp != "000000" else "999999"})
    assert r_bad.status_code == 401
    assert r_bad.json()["code"] == "INVALID_OTP"

    # Đúng OTP -> 200 + JWT ADMIN
    r_ok = client.post("/api/admin/login/verify", json={"challengeId": data["challengeId"], "otp": otp})
    assert r_ok.status_code == 200, r_ok.text
    login_data = r_ok.json()["data"]
    assert login_data["username"] == "admin"
    assert login_data["role"] == "ADMIN"
    assert len(login_data["token"].split(".")) == 3

    # Không thể dùng lại challengeId đã xác thực
    r_reuse = client.post("/api/admin/login/verify", json={"challengeId": data["challengeId"], "otp": otp})
    assert r_reuse.status_code == 401


def test_admin_2fa_resend_cooldown(client, monkeypatch):
    client.post("/api/users", json={"username": "admin", "password": "Admin@123", "email": "admin@cinema.local", "role": "ADMIN"})
    monkeypatch.setattr(config, "OTP_DEBUG", True)
    monkeypatch.setattr(config, "ADMIN_2FA_RESEND_SECONDS", 30)
    monkeypatch.setattr(admin_2fa, "_send_email_otp", lambda account, otp, ttl: "SIMULATED")

    r1 = client.post("/api/admin/login", json={"username": "admin", "password": "Admin@123"})
    assert r1.status_code == 200
    assert r1.json()["data"]["resendAfterSeconds"] == 30

    r2 = client.post("/api/admin/login", json={"username": "admin", "password": "Admin@123"})
    assert r2.status_code == 429 and r2.json()["code"] == "OTP_TOO_SOON"
