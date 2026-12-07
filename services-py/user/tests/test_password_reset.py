"""F4: Kiểm thử luồng Quên mật khẩu qua OTP email trên User Service."""
from app.core import config
from app.services import admin_2fa


def test_password_reset_full_flow_and_security(seeded_client, monkeypatch):
    client = seeded_client
    monkeypatch.setattr(config, "OTP_DEBUG", True)
    monkeypatch.setattr(config, "ADMIN_2FA_RESEND_SECONDS", 30)
    monkeypatch.setattr(admin_2fa, "_send_email_otp", lambda account, otp, ttl, purpose="PASSWORD_RESET": "SIMULATED")

    # 1. Đăng ký tài khoản khách có email
    reg = client.post("/api/register", json={"username": "reset_u1", "password": "OldPassword1", "email": "reset1@example.vn"})
    assert reg.status_code == 201

    # 2. Tài khoản ADMIN bị chặn tự đặt lại mật khẩu qua endpoint công khai
    adm_req = client.post("/api/password-reset/request", json={"username": "admin"})
    assert adm_req.status_code == 403

    # 3. Khách hàng yêu cầu mã OTP
    r1 = client.post("/api/password-reset/request", json={"username": "reset_u1"})
    assert r1.status_code == 200
    data = r1.json()["data"]
    assert data["challengeId"].startswith("pwr_")
    assert "***" in data["maskedEmail"]
    otp = data["devOtp"]

    # 4. Không thể dùng challengeId của password-reset để đăng nhập Admin 2FA
    cross = client.post("/api/admin/login/verify", json={"challengeId": data["challengeId"], "otp": otp})
    assert cross.status_code == 400

    # 5. Gửi lại quá sớm -> 429
    r_soon = client.post("/api/password-reset/request", json={"username": "reset_u1"})
    assert r_soon.status_code == 429

    # 6. Sai OTP -> 401
    wrong = client.post(
        "/api/password-reset/confirm",
        json={"challengeId": data["challengeId"], "otp": "000000" if otp != "000000" else "111111", "newPassword": "NewPassword2"},
    )
    assert wrong.status_code == 401

    # 7. Đúng OTP -> 200, đăng nhập được bằng mật khẩu mới, mật khẩu cũ hết tác dụng
    ok = client.post(
        "/api/password-reset/confirm",
        json={"challengeId": data["challengeId"], "otp": otp, "newPassword": "NewPassword2"},
    )
    assert ok.status_code == 200
    assert client.post("/api/login", json={"username": "reset_u1", "password": "OldPassword1"}).status_code == 401
    assert client.post("/api/login", json={"username": "reset_u1", "password": "NewPassword2"}).status_code == 200

    # 8. Dùng lại challenge đã xác nhận -> 401
    replay = client.post(
        "/api/password-reset/confirm",
        json={"challengeId": data["challengeId"], "otp": otp, "newPassword": "NewPassword3"},
    )
    assert replay.status_code == 401
