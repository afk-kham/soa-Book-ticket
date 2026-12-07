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
NOTIFICATION_SERVICE_URL = os.environ.get("NOTIFICATION_SERVICE_URL", "http://notification:5006")
INTERNAL_KEY = os.environ.get("INTERNAL_KEY", "")
OTP_DEBUG = os.environ.get("OTP_DEBUG", "false").strip().lower() in ("1", "true", "yes")
ADMIN_2FA_TTL_SECONDS = int(os.environ.get("ADMIN_2FA_TTL_SECONDS", "300"))
ADMIN_2FA_RESEND_SECONDS = int(os.environ.get("ADMIN_2FA_RESEND_SECONDS", "30"))
