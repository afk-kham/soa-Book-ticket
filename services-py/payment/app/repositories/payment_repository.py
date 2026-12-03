"""Repository SQLite cho giao dịch và các kiểm tra cập nhật nguyên tử."""
import json
import sqlite3
from typing import Optional

from app.db.connection import get_connection
from app.entities import PaymentTransaction


def _entity(row) -> PaymentTransaction:
    return PaymentTransaction(
        id=int(row["id"]),
        booking_id=int(row["booking_id"]),
        amount=int(row["amount"]),
        method=str(row["method"]),
        status=str(row["status"]),
        paid_at=str(row["paid_at"]),
    )


def create_transaction(
    transaction: PaymentTransaction,
) -> tuple[Optional[PaymentTransaction], bool]:
    with get_connection() as conn:
        conn.execute("BEGIN IMMEDIATE")
        try:
            paid = conn.execute(
                "SELECT 1 FROM transactions "
                "WHERE booking_id = ? AND status = 'PAID' LIMIT 1",
                (transaction.booking_id,),
            ).fetchone()
            if paid:
                conn.rollback()
                return None, True

            conn.execute(
                "INSERT INTO transactions "
                "(booking_id, amount, method, status, paid_at) VALUES (?, ?, ?, ?, ?)",
                (
                    transaction.booking_id,
                    transaction.amount,
                    transaction.method,
                    transaction.status,
                    transaction.paid_at,
                ),
            )
            row = conn.execute(
                "SELECT id, booking_id, amount, method, status, paid_at "
                "FROM transactions WHERE rowid = last_insert_rowid()"
            ).fetchone()
            conn.commit()
            return _entity(row), False
        except Exception:
            conn.rollback()
            raise


def list_transactions(booking_id: Optional[int] = None):
    sql = "SELECT id, booking_id, amount, method, status, paid_at FROM transactions"
    params = ()
    if booking_id is not None:
        sql += " WHERE booking_id = ?"
        params = (booking_id,)
    sql += " ORDER BY paid_at DESC, id DESC"

    with get_connection() as conn:
        rows = conn.execute(sql, params).fetchall()
    return [_entity(row) for row in rows]


def get_transaction(transaction_id: int) -> Optional[PaymentTransaction]:
    with get_connection() as conn:
        row = conn.execute(
            "SELECT id, booking_id, amount, method, status, paid_at "
            "FROM transactions WHERE id = ?",
            (transaction_id,),
        ).fetchone()
    return _entity(row) if row else None


def _table_exists(conn: sqlite3.Connection, table: str) -> bool:
    return conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?",
        (table,),
    ).fetchone() is not None


def _has_active_otp(conn: sqlite3.Connection, booking_id: int, now: int) -> bool:
    if not _table_exists(conn, "otp_challenges"):
        return False
    row = conn.execute(
        "SELECT 1 FROM otp_challenges WHERE booking_id = ? AND expires_at > ?",
        (booking_id, now),
    ).fetchone()
    return row is not None


def _has_idempotency_replay(conn: sqlite3.Connection, transaction_id: int) -> bool:
    if not _table_exists(conn, "idempotency_keys"):
        return False
    for row in conn.execute("SELECT response_body FROM idempotency_keys"):
        envelope = json.loads(row["response_body"])
        data = envelope.get("data") if isinstance(envelope, dict) else None
        if isinstance(data, dict) and data.get("id") == str(transaction_id):
            return True
    return False


def _mutation_block_reason(
    conn: sqlite3.Connection, row: sqlite3.Row, now: int
) -> str | None:
    if row["status"] != "FAILED":
        return "PAID"
    if str(row["method"]).strip().upper() == "VNPAY":
        return "VNPAY"
    if _has_active_otp(conn, int(row["booking_id"]), now):
        return "OTP"
    if _has_idempotency_replay(conn, int(row["id"])):
        return "IDEMPOTENCY"
    return None


def update_failed_transaction(
    transaction_id: int, updates: dict[str, int | str], now: int
) -> tuple[Optional[PaymentTransaction], str | None]:
    with get_connection() as conn:
        conn.execute("BEGIN IMMEDIATE")
        try:
            row = conn.execute(
                "SELECT id, booking_id, amount, method, status, paid_at "
                "FROM transactions WHERE id = ?",
                (transaction_id,),
            ).fetchone()
            if row is None:
                conn.rollback()
                return None, None
            blocked = _mutation_block_reason(conn, row, now)
            if blocked:
                conn.rollback()
                return _entity(row), blocked

            columns = {"amount": "amount", "method": "method"}
            assignments = ", ".join(f"{columns[field]} = ?" for field in updates)
            values = tuple(updates.values()) + (transaction_id,)
            result = conn.execute(
                f"UPDATE transactions SET {assignments} "
                "WHERE id = ? AND status = 'FAILED'",
                values,
            )
            if result.rowcount != 1:
                conn.rollback()
                return None, "PAID"
            updated = conn.execute(
                "SELECT id, booking_id, amount, method, status, paid_at "
                "FROM transactions WHERE id = ?",
                (transaction_id,),
            ).fetchone()
            conn.commit()
            return _entity(updated), None
        except Exception:
            conn.rollback()
            raise


def delete_failed_transaction(
    transaction_id: int, now: int
) -> tuple[Optional[PaymentTransaction], str | None]:
    with get_connection() as conn:
        conn.execute("BEGIN IMMEDIATE")
        try:
            row = conn.execute(
                "SELECT id, booking_id, amount, method, status, paid_at "
                "FROM transactions WHERE id = ?",
                (transaction_id,),
            ).fetchone()
            if row is None:
                conn.rollback()
                return None, None
            blocked = _mutation_block_reason(conn, row, now)
            if blocked:
                conn.rollback()
                return _entity(row), blocked

            result = conn.execute(
                "DELETE FROM transactions WHERE id = ? AND status = 'FAILED'",
                (transaction_id,),
            )
            if result.rowcount != 1:
                conn.rollback()
                return None, "PAID"
            conn.commit()
            return _entity(row), None
        except Exception:
            conn.rollback()
            raise
