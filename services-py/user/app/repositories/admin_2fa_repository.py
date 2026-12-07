"""Repository SQLite cho bảng admin_2fa_challenges."""
import sqlite3

from app.core import config

_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS admin_2fa_challenges (
    challenge_id TEXT PRIMARY KEY,
    user_id      INTEGER NOT NULL,
    username     TEXT NOT NULL,
    otp_hash     TEXT NOT NULL,
    attempts     INTEGER NOT NULL DEFAULT 0,
    expires_at   INTEGER NOT NULL,
    used         INTEGER NOT NULL DEFAULT 0
);
"""


def _conn() -> sqlite3.Connection:
    conn = sqlite3.connect(config.DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute(_SCHEMA_SQL)
    return conn


def create_challenge(
    challenge_id: str,
    user_id: int,
    username: str,
    otp_hash: str,
    expires_at: int,
    now: int,
) -> None:
    with _conn() as conn:
        conn.execute("DELETE FROM admin_2fa_challenges WHERE expires_at < ? OR used = 1", (now - 3600,))
        conn.execute(
            """
            INSERT INTO admin_2fa_challenges (challenge_id, user_id, username, otp_hash, attempts, expires_at, used)
            VALUES (?, ?, ?, ?, 0, ?, 0)
            """,
            (challenge_id, user_id, username, otp_hash, expires_at),
        )
        conn.commit()


def latest_challenge_for_user(username: str) -> dict | None:
    with _conn() as conn:
        row = conn.execute(
            "SELECT challenge_id, username, expires_at, used FROM admin_2fa_challenges WHERE username = ? ORDER BY expires_at DESC LIMIT 1",
            (username,),
        ).fetchone()
        return dict(row) if row is not None else None


def get_challenge(challenge_id: str) -> dict | None:
    with _conn() as conn:
        row = conn.execute(
            "SELECT challenge_id, username, otp_hash, attempts, expires_at, used FROM admin_2fa_challenges WHERE challenge_id = ?",
            (challenge_id,),
        ).fetchone()
        return dict(row) if row is not None else None


def mark_used(challenge_id: str) -> None:
    with _conn() as conn:
        conn.execute("UPDATE admin_2fa_challenges SET used = 1 WHERE challenge_id = ?", (challenge_id,))
        conn.commit()


def record_failed_attempt(challenge_id: str, new_attempts: int, lock: bool) -> None:
    with _conn() as conn:
        conn.execute(
            "UPDATE admin_2fa_challenges SET attempts = ?, used = ? WHERE challenge_id = ?",
            (new_attempts, 1 if lock else 0, challenge_id),
        )
        conn.commit()
