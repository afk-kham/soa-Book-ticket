"""Cấu hình Payment Service - đọc từ biến môi trường (không hard-code).

Chỉ thêm biến mới khi đã ghi vào .env.example và README.md của service.
"""
import os

SERVICE_NAME = "payment-service"
HOST = os.environ.get("HOST", "0.0.0.0")
PORT = int(os.environ.get("PORT", "5005"))

# SQLite: MỖI service một file riêng (database-per-service). Trong Docker: /data/<tên>.db (volume).
DB_PATH = os.environ.get("DB_PATH", "./data/payment.db")

# Biến riêng của service (URL service khác đọc từ env, KHÔNG hard-code rải rác trong source)
APP_ENV = os.environ.get("APP_ENV", "development").strip().lower()
JWT_SECRET = os.environ.get("JWT_SECRET", "")
JWT_REQUIRED = os.environ.get("JWT_REQUIRED", "true" if APP_ENV == "production" else "false").strip().lower() in ("1", "true", "yes")
INTERNAL_KEY = os.environ.get("INTERNAL_KEY", "")
CORS_ORIGINS = os.environ.get("CORS_ORIGINS", "*").strip()


def validate_production_config() -> None:
    if APP_ENV == "production":
        if len(JWT_SECRET.encode("utf-8")) < 32:
            raise RuntimeError("APP_ENV=production yêu cầu JWT_SECRET tối thiểu 32 byte")
        if not INTERNAL_KEY:
            raise RuntimeError("APP_ENV=production yêu cầu INTERNAL_KEY không được rỗng")

# VNPAY Sandbox (thanh toán thử). Lấy từ env/.env — KHÔNG commit khóa thật (xem .env.example).
VNPAY_TMN_CODE = os.environ.get("VNPAY_TMN_CODE", "")
VNPAY_HASH_SECRET = os.environ.get("VNPAY_HASH_SECRET", "")
VNPAY_ALLOW_UNRECORDED_ORDERS = os.environ.get("VNPAY_ALLOW_UNRECORDED_ORDERS", "false").strip().lower() in ("1", "true", "yes")
VNPAY_URL = os.environ.get("VNPAY_URL", "https://sandbox.vnpayment.vn/paymentv2/vpcpay.html")
# URL mà trình duyệt được VNPAY chuyển về sau khi thanh toán (phải truy cập được từ máy người dùng)
VNPAY_RETURN_URL = os.environ.get("VNPAY_RETURN_URL", f"http://localhost:{PORT}/api/payment/vnpay/return")
# Trang Client để đưa người dùng quay lại sau khi VNPAY trả kết quả
CLIENT_URL = os.environ.get("CLIENT_URL", "http://localhost:8080")

# OTP xác nhận thanh toán. OTP_REQUIRED=1: POST /api/payment bắt buộc có `otp` hợp lệ (VNPAY tự xác thực nên không áp dụng).
OTP_REQUIRED = os.environ.get("OTP_REQUIRED", "false").strip().lower() in ("1", "true", "yes")
OTP_TTL_SECONDS = int(os.environ.get("OTP_TTL_SECONDS", "300"))
OTP_MAX_ATTEMPTS = int(os.environ.get("OTP_MAX_ATTEMPTS", "5"))
OTP_RESEND_SECONDS = int(os.environ.get("OTP_RESEND_SECONDS", "30"))
