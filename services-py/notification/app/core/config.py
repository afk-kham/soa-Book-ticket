"""Cấu hình Notification Service - đọc từ biến môi trường (không hard-code).

Chỉ thêm biến mới khi đã ghi vào .env.example và README.md của service.
"""
import os

SERVICE_NAME = "notification-service"
HOST = os.environ.get("HOST", "0.0.0.0")
PORT = int(os.environ.get("PORT", "5006"))

# SQLite: MỖI service một file riêng (database-per-service). Trong Docker: /data/<tên>.db (volume).
DB_PATH = os.environ.get("DB_PATH", "./data/notification.db")

# Biến riêng của service (URL service khác đọc từ env, KHÔNG hard-code rải rác trong source)
JWT_SECRET = os.environ.get("JWT_SECRET", "")
APP_ENV = os.environ.get("APP_ENV", "development").strip().lower()
JWT_REQUIRED = os.environ.get("JWT_REQUIRED", "true" if APP_ENV == "production" else "false").strip().lower() in ("1", "true", "yes")
INTERNAL_KEY = os.environ.get("INTERNAL_KEY", "")
CORS_ORIGINS = os.environ.get("CORS_ORIGINS", "*").strip()


def validate_production_config() -> None:
    if APP_ENV == "production":
        if len(JWT_SECRET.encode("utf-8")) < 32:
            raise RuntimeError("APP_ENV=production yêu cầu JWT_SECRET tối thiểu 32 byte")
        if not INTERNAL_KEY:
            raise RuntimeError("APP_ENV=production yêu cầu INTERNAL_KEY không được rỗng")

# Email THẬT qua SMTP (để trống SMTP_HOST = chỉ giả lập, ghi log). Ví dụ Gmail: smtp.gmail.com:587 + mật khẩu ứng dụng.
SMTP_HOST = os.environ.get("SMTP_HOST", "")
SMTP_PORT = int(os.environ.get("SMTP_PORT", "587"))
SMTP_USER = os.environ.get("SMTP_USER", "")
SMTP_PASSWORD = os.environ.get("SMTP_PASSWORD", "")
SMTP_FROM = os.environ.get("SMTP_FROM", "")
SMTP_STARTTLS = os.environ.get("SMTP_STARTTLS", "true").strip().lower() in ("1", "true", "yes")
SMTP_SSL = os.environ.get("SMTP_SSL", "false").strip().lower() in ("1", "true", "yes")
SMTP_TIMEOUT = int(os.environ.get("SMTP_TIMEOUT", "10"))
NOTIFY_ASYNC = os.environ.get("NOTIFY_ASYNC", "false").strip().lower() in ("1", "true", "yes")
