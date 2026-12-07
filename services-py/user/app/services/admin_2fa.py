"""Xác thực 2 lớp (2FA) qua email OTP cho đăng nhập Quản trị viên."""
import hashlib
import hmac
import json
import secrets
import time
import urllib.error
import urllib.request

from app.core import config
from app.core.request_id import request_id_var
from app.entities import UserAccount
from app.repositories import admin_2fa_repository

MAX_OTP_ATTEMPTS = 5


class Admin2faError(Exception):
    def __init__(self, status_code: int, code: str, message: str):
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message


def _mask_email(email: str) -> str:
    name, _, domain = email.partition("@")
    return f"{name[:2]}***@{domain}" if domain else "***"


def _hash_otp(challenge_id: str, otp: str) -> str:
    return hashlib.sha256(f"{challenge_id}:{otp}".encode("utf-8")).hexdigest()


def _send_email_otp(account: UserAccount, otp: str, ttl: int, purpose: str = "ADMIN_LOGIN") -> str:
    url = f"{config.NOTIFICATION_SERVICE_URL.rstrip('/')}/api/notify/otp"
    body = json.dumps({
        "username": account.username,
        "bookingId": account.id,
        "email": account.email,
        "otp": otp,
        "ttlSeconds": ttl,
        "purpose": purpose,
    }).encode("utf-8")
    headers = {"Content-Type": "application/json"}
    if config.INTERNAL_KEY:
        headers["X-Internal-Key"] = config.INTERNAL_KEY
    rid = request_id_var.get()
    if rid and rid != "-":
        headers["X-Request-ID"] = rid
    req = urllib.request.Request(url, data=body, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            raw = json.loads(resp.read().decode("utf-8"))
            data = raw.get("data") if isinstance(raw, dict) else None
            if isinstance(data, dict) and data.get("deliveryStatus"):
                return str(data["deliveryStatus"])
            return "SIMULATED"
    except (urllib.error.URLError, TimeoutError, ValueError, OSError):
        if config.OTP_DEBUG:
            return "DEV_FALLBACK"
        raise Admin2faError(
            503,
            "NOTIFICATION_SERVICE_UNAVAILABLE",
            "Không thể gửi mã xác thực qua email lúc này, vui lòng thử lại sau",
        )


def start_challenge(account: UserAccount) -> dict:
    """Tạo thử thách 2FA và gửi mã OTP 6 chữ số tới email của ADMIN."""
    if account.role != "ADMIN":
        raise Admin2faError(403, "FORBIDDEN", "Chỉ tài khoản ADMIN mới được phép đăng nhập trang quản trị")
    email = (account.email or "").strip()
    if not email:
        raise Admin2faError(400, "EMAIL_REQUIRED", "Tài khoản quản trị chưa có email để nhận mã xác thực")

    ttl = max(60, min(int(config.ADMIN_2FA_TTL_SECONDS), 900))
    resend_cd = max(0, int(getattr(config, "ADMIN_2FA_RESEND_SECONDS", 30)))
    now = int(time.time())
    if resend_cd > 0:
        prev = admin_2fa_repository.latest_challenge_for_user(account.username)
        if prev is not None and int(prev["used"]) == 0:
            prev_created = int(prev["expires_at"]) - ttl
            wait = resend_cd - (now - prev_created)
            if 0 < wait <= resend_cd:
                raise Admin2faError(429, "OTP_TOO_SOON", f"Vui lòng đợi {wait} giây trước khi gửi lại mã")

    challenge_id = secrets.token_urlsafe(24)
    otp = f"{secrets.randbelow(1000000):06d}"
    otp_hash = _hash_otp(challenge_id, otp)

    admin_2fa_repository.create_challenge(challenge_id, account.id, account.username, otp_hash, now + ttl, now)

    delivery = _send_email_otp(account, otp, ttl)
    result = {
        "requires2fa": True,
        "challengeId": challenge_id,
        "maskedEmail": _mask_email(email),
        "expiresInSeconds": ttl,
        "resendAfterSeconds": resend_cd,
        "delivery": delivery,
    }
    if config.OTP_DEBUG:
        result["devOtp"] = otp
    return result


def verify_challenge(challenge_id: str, otp: str) -> str:
    """Xác minh OTP 2FA, trả về username nếu hợp lệ."""
    cid = (challenge_id or "").strip()
    code = (otp or "").strip()
    if not cid or not code or cid.startswith("pwr_"):
        raise Admin2faError(400, "VALIDATION_ERROR", "Thiếu challengeId hoặc mã OTP")

    now = int(time.time())
    row = admin_2fa_repository.get_challenge(cid)
    if row is None or int(row["used"]) == 1:
        raise Admin2faError(401, "INVALID_OTP", "Phiên xác thực không tồn tại hoặc đã hết hạn")
    if int(row["expires_at"]) < now:
        admin_2fa_repository.mark_used(cid)
        raise Admin2faError(401, "OTP_EXPIRED", "Mã xác thực đã hết hạn, vui lòng đăng nhập lại")
    if int(row["attempts"]) >= MAX_OTP_ATTEMPTS:
        admin_2fa_repository.mark_used(cid)
        raise Admin2faError(429, "OTP_LOCKED", "Bạn đã nhập sai OTP quá nhiều lần, vui lòng đăng nhập lại")

    expected = row["otp_hash"]
    actual = _hash_otp(cid, code)
    if not hmac.compare_digest(expected, actual):
        new_attempts = int(row["attempts"]) + 1
        admin_2fa_repository.record_failed_attempt(cid, new_attempts, new_attempts >= MAX_OTP_ATTEMPTS)
        left = MAX_OTP_ATTEMPTS - new_attempts
        msg = (
            "Mã xác thực không chính xác (còn " + str(left) + " lần thử)"
            if left > 0
            else "Bạn đã nhập sai mã quá nhiều lần, vui lòng đăng nhập lại"
        )
        raise Admin2faError(401, "INVALID_OTP", msg)

    admin_2fa_repository.mark_used(cid)
    return str(row["username"])


def start_password_reset(account: UserAccount) -> dict:
    """Tạo thử thách đặt lại mật khẩu qua OTP email cho tài khoản khách hàng (không cho ADMIN)."""
    if account.role == "ADMIN":
        raise Admin2faError(403, "FORBIDDEN", "Tài khoản quản trị không hỗ trợ đặt lại mật khẩu công khai")
    email = (account.email or "").strip()
    if not email:
        raise Admin2faError(400, "EMAIL_REQUIRED", "Tài khoản chưa đăng ký email để nhận mã khôi phục")

    ttl = max(60, min(int(config.ADMIN_2FA_TTL_SECONDS), 900))
    resend_cd = max(0, int(getattr(config, "ADMIN_2FA_RESEND_SECONDS", 30)))
    now = int(time.time())
    if resend_cd > 0:
        prev = admin_2fa_repository.latest_challenge_for_user(account.username)
        if prev is not None and int(prev["used"]) == 0 and str(prev["challenge_id"]).startswith("pwr_"):
            prev_created = int(prev["expires_at"]) - ttl
            wait = resend_cd - (now - prev_created)
            if 0 < wait <= resend_cd:
                raise Admin2faError(429, "OTP_TOO_SOON", f"Vui lòng đợi {wait} giây trước khi gửi lại mã")

    challenge_id = "pwr_" + secrets.token_urlsafe(24)
    otp = f"{secrets.randbelow(1000000):06d}"
    otp_hash = _hash_otp(challenge_id, otp)
    admin_2fa_repository.create_challenge(challenge_id, account.id, account.username, otp_hash, now + ttl, now)

    delivery = _send_email_otp(account, otp, ttl, purpose="PASSWORD_RESET")
    result = {
        "challengeId": challenge_id,
        "maskedEmail": _mask_email(email),
        "expiresInSeconds": ttl,
        "resendAfterSeconds": resend_cd,
        "delivery": delivery,
    }
    if config.OTP_DEBUG:
        result["devOtp"] = otp
    return result


def verify_password_reset(challenge_id: str, otp: str) -> str:
    """Xác minh OTP đặt lại mật khẩu (chỉ chấp nhận challenge pwr_)."""
    cid = (challenge_id or "").strip()
    code = (otp or "").strip()
    if not cid or not code or not cid.startswith("pwr_"):
        raise Admin2faError(400, "VALIDATION_ERROR", "Phiên đặt lại mật khẩu không hợp lệ")

    now = int(time.time())
    row = admin_2fa_repository.get_challenge(cid)
    if row is None or int(row["used"]) == 1:
        raise Admin2faError(401, "INVALID_OTP", "Phiên đặt lại mật khẩu không tồn tại hoặc đã hết hạn")
    if int(row["expires_at"]) < now:
        admin_2fa_repository.mark_used(cid)
        raise Admin2faError(401, "OTP_EXPIRED", "Mã xác thực đã hết hạn, vui lòng yêu cầu mã mới")
    if int(row["attempts"]) >= MAX_OTP_ATTEMPTS:
        admin_2fa_repository.mark_used(cid)
        raise Admin2faError(429, "OTP_LOCKED", "Bạn đã nhập sai OTP quá nhiều lần, vui lòng yêu cầu mã mới")

    expected = row["otp_hash"]
    actual = _hash_otp(cid, code)
    if not hmac.compare_digest(expected, actual):
        new_attempts = int(row["attempts"]) + 1
        admin_2fa_repository.record_failed_attempt(cid, new_attempts, new_attempts >= MAX_OTP_ATTEMPTS)
        left = MAX_OTP_ATTEMPTS - new_attempts
        msg = (
            "Mã xác thực không chính xác (còn " + str(left) + " lần thử)"
            if left > 0
            else "Bạn đã nhập sai mã quá nhiều lần, vui lòng yêu cầu mã mới"
        )
        raise Admin2faError(401, "INVALID_OTP", msg)

    admin_2fa_repository.mark_used(cid)
    return str(row["username"])
