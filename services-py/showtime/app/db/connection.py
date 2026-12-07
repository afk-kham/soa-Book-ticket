"""Open the service-owned SQLite database without import/startup side effects."""
import sqlite3
import threading
from contextlib import contextmanager
from pathlib import Path

from app.core.config import DB_PATH

_wal_lock = threading.Lock()


@contextmanager
def get_connection():
    Path(DB_PATH).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH, timeout=5.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA busy_timeout = 5000")
    if str(conn.execute("PRAGMA journal_mode").fetchone()[0]).lower() != "wal":
        with _wal_lock:
            if str(conn.execute("PRAGMA journal_mode").fetchone()[0]).lower() != "wal":
                conn.execute("PRAGMA journal_mode = WAL")
    try:
        yield conn
    finally:
        conn.close()
