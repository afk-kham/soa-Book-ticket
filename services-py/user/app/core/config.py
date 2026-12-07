"""Cấu hình User Service - đọc từ biến môi trường (không hard-code).

Chỉ thêm biến mới khi đã ghi vào .env.example và README.md của service.
"""
import os

SERVICE_NAME = "user-service"
HOST = os.environ.get("HOST", "0.0.0.0")
PORT = int(os.environ.get("PORT", "5003"))

# SQLite: MỖI service một file riêng (database-per-service). Trong Docker: /data/<tên>.db (volume).
DB_PATH = os.environ.get("DB_PATH", "./data/user.db")

# Biến riêng của service (URL service khác đọc từ env, KHÔNG hard-code rải rác trong source)
JWT_SECRET = os.environ.get("JWT_SECRET", "")
APP_ENV = os.environ.get("APP_ENV", "development").strip().lower()
JWT_REQUIRED = os.environ.get("JWT_REQUIRED", "true" if APP_ENV == "production" else "false").strip().lower() in ("1", "true", "yes")
CORS_ORIGINS = os.environ.get("CORS_ORIGINS", "*").strip()


def validate_production_config() -> None:
    if APP_ENV == "production":
        if len(JWT_SECRET.encode("utf-8")) < 32:
            raise RuntimeError("APP_ENV=production yêu cầu JWT_SECRET tối thiểu 32 byte")
        if not INTERNAL_KEY:
            raise RuntimeError("APP_ENV=production yêu cầu INTERNAL_KEY không được rỗng")
NOTIFICATION_SERVICE_URL = os.environ.get("NOTIFICATION_SERVICE_URL", "http://notification:5006")
INTERNAL_KEY = os.environ.get("INTERNAL_KEY", "")
OTP_DEBUG = os.environ.get("OTP_DEBUG", "false").strip().lower() in ("1", "true", "yes")
ADMIN_2FA_TTL_SECONDS = int(os.environ.get("ADMIN_2FA_TTL_SECONDS", "300"))
ADMIN_2FA_RESEND_SECONDS = int(os.environ.get("ADMIN_2FA_RESEND_SECONDS", "30"))
