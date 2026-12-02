"""Repository SQLite cho bảng transactions. Không chứa quy tắc nghiệp vụ."""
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


def has_other_paid_transaction(booking_id: int, transaction_id: int) -> bool:
    with get_connection() as conn:
        row = conn.execute(
            "SELECT 1 FROM transactions "
            "WHERE booking_id = ? AND status = 'PAID' AND id != ? LIMIT 1",
            (booking_id, transaction_id),
        ).fetchone()
    return row is not None


def update_transaction(
    transaction_id: int, updates: dict[str, int | str]
) -> Optional[PaymentTransaction]:
    columns = {"amount": "amount", "method": "method", "status": "status"}
    assignments = ", ".join(f"{columns[field]} = ?" for field in updates)
    values = tuple(updates.values()) + (transaction_id,)
    with get_connection() as conn:
        result = conn.execute(
            f"UPDATE transactions SET {assignments} WHERE id = ?",
            values,
        )
        if result.rowcount == 0:
            return None
        conn.commit()
        row = conn.execute(
            "SELECT id, booking_id, amount, method, status, paid_at "
            "FROM transactions WHERE id = ?",
            (transaction_id,),
        ).fetchone()
    return _entity(row) if row else None


def delete_transaction(transaction_id: int) -> Optional[PaymentTransaction]:
    with get_connection() as conn:
        row = conn.execute(
            "SELECT id, booking_id, amount, method, status, paid_at "
            "FROM transactions WHERE id = ?",
            (transaction_id,),
        ).fetchone()
        if row is None:
            return None
        conn.execute("DELETE FROM transactions WHERE id = ?", (transaction_id,))
        conn.commit()
    return _entity(row)
