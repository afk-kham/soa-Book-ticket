"""Kết nối SQLite. Không tạo bảng hoặc nạp dữ liệu."""
import sqlite3
import threading
from contextlib import contextmanager
from pathlib import Path

from app.core import config

_wal_lock = threading.Lock()


@contextmanager
def get_connection():
    Path(config.DB_PATH).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(config.DB_PATH, timeout=5.0, isolation_level=None)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA busy_timeout = 5000")
    if str(conn.execute("PRAGMA journal_mode").fetchone()[0]).lower() != "wal":
        with _wal_lock:
            if str(conn.execute("PRAGMA journal_mode").fetchone()[0]).lower() != "wal":
                conn.execute("PRAGMA journal_mode = WAL")
    try:
        yield conn
    finally:
        if conn.in_transaction:
            conn.rollback()
        conn.close()
