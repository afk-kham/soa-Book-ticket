"""Repository: mọi câu SQL của Booking (tham số hóa bằng ?). Không chứa quy tắc nghiệp vụ."""
import sqlite3
from contextlib import contextmanager
from typing import Iterator

from app.db.connection import get_connection
from app.entities import CANCELLED, PENDING, Booking

_COLUMNS = (
    "id, movie_id, showtime_id, username, seats, total_price, status, created_at, "
    "movie_title, movie_genre, unit_price, cinema, room, show_time, pay_lock_until"
)


def _split_seats(seats: str) -> list[str]:
    return [seat.strip() for seat in seats.split(",") if seat.strip()]


def _to_entity(row: sqlite3.Row) -> Booking:
    return Booking(
        id=row["id"],
        movie_id=row["movie_id"],
        showtime_id=row["showtime_id"],
        username=row["username"],
        seats=_split_seats(row["seats"]),
        total_price=row["total_price"],
        status=row["status"],
        created_at=row["created_at"],
        movie_title=row["movie_title"],
        movie_genre=row["movie_genre"],
        unit_price=row["unit_price"],
        cinema=row["cinema"],
        room=row["room"],
        show_time=row["show_time"],
        pay_lock_until=row["pay_lock_until"],
    )


class BookingRepository:
    def __init__(self, conn: sqlite3.Connection | None = None):
        self._conn = conn

    @contextmanager
    def _connection(self) -> Iterator[sqlite3.Connection]:
        if self._conn is not None:
            yield self._conn
        else:
            with get_connection() as conn:
                yield conn

    @contextmanager
    def transaction(self) -> Iterator["BookingRepository"]:
        """Giao dịch ghi BEGIN IMMEDIATE: giành quyền ghi ngay từ đầu nên "đọc rồi ghi" là nguyên tử (D-10)."""
        with get_connection() as conn:
            conn.execute("BEGIN IMMEDIATE")
            yield BookingRepository(conn)

    def ping(self) -> None:
        with self._connection() as conn:
            conn.execute("SELECT 1").fetchone()

    def get_idempotency(self, key: str) -> dict | None:
        with self._connection() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS booking_idempotency_keys (
                    key TEXT PRIMARY KEY,
                    request_hash TEXT NOT NULL,
                    status_code INTEGER NOT NULL,
                    body TEXT NOT NULL,
                    created_at INTEGER NOT NULL
                )
                """
            )
            row = conn.execute(
                "SELECT request_hash, status_code, body FROM booking_idempotency_keys WHERE key = ?",
                (key,),
            ).fetchone()
            return dict(row) if row is not None else None

    def save_idempotency(self, key: str, request_hash: str, status_code: int, body: str, now: int) -> None:
        with self._connection() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS booking_idempotency_keys (
                    key TEXT PRIMARY KEY,
                    request_hash TEXT NOT NULL,
                    status_code INTEGER NOT NULL,
                    body TEXT NOT NULL,
                    created_at INTEGER NOT NULL
                )
                """
            )
            conn.execute(
                """
                INSERT OR IGNORE INTO booking_idempotency_keys (key, request_hash, status_code, body, created_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (key, request_hash, status_code, body, now),
            )

    def record_orphan_payment(
        self,
        booking_id: int,
        username: str,
        expected_amount: int,
        paid_amount: int,
        transaction_id: str | None,
        detected_at: str,
    ) -> None:
        with self._connection() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS orphan_payments (
                    id              INTEGER PRIMARY KEY AUTOINCREMENT,
                    booking_id      INTEGER NOT NULL,
                    username        TEXT    NOT NULL,
                    expected_amount INTEGER NOT NULL,
                    paid_amount     INTEGER NOT NULL,
                    transaction_id  TEXT    NOT NULL DEFAULT '',
                    status          TEXT    NOT NULL DEFAULT 'OPEN',
                    detected_at     TEXT    NOT NULL,
                    UNIQUE (booking_id, transaction_id)
                )
                """
            )
            conn.execute(
                """
                INSERT OR IGNORE INTO orphan_payments
                    (booking_id, username, expected_amount, paid_amount, transaction_id, status, detected_at)
                VALUES (?, ?, ?, ?, ?, 'OPEN', ?)
                """,
                (booking_id, username, expected_amount, paid_amount, transaction_id or "", detected_at),
            )

    def list_orphan_payments(self) -> list[dict]:
        with self._connection() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS orphan_payments (
                    id              INTEGER PRIMARY KEY AUTOINCREMENT,
                    booking_id      INTEGER NOT NULL,
                    username        TEXT    NOT NULL,
                    expected_amount INTEGER NOT NULL,
                    paid_amount     INTEGER NOT NULL,
                    transaction_id  TEXT    NOT NULL DEFAULT '',
                    status          TEXT    NOT NULL DEFAULT 'OPEN',
                    detected_at     TEXT    NOT NULL,
                    UNIQUE (booking_id, transaction_id)
                )
                """
            )
            rows = conn.execute(
                """
                SELECT id, booking_id, username, expected_amount, paid_amount, transaction_id, status, detected_at
                FROM orphan_payments
                ORDER BY id DESC
                """
            ).fetchall()
            return [
                {
                    "id": row["id"],
                    "bookingId": row["booking_id"],
                    "username": row["username"],
                    "expectedAmount": row["expected_amount"],
                    "paidAmount": row["paid_amount"],
                    "transactionId": row["transaction_id"] or None,
                    "status": row["status"],
                    "detectedAt": row["detected_at"],
                }
                for row in rows
            ]

    def find_all(self, username: str | None, status: str | None, showtime_id: int | None) -> list[Booking]:
        with self._connection() as conn:
            rows = conn.execute(
                f"""
                SELECT {_COLUMNS} FROM bookings
                WHERE (:username IS NULL OR username = :username)
                  AND (:status IS NULL OR status = :status)
                  AND (:showtime_id IS NULL OR showtime_id = :showtime_id)
                ORDER BY id
                """,
                {"username": username, "status": status, "showtime_id": showtime_id},
            ).fetchall()
        return [_to_entity(row) for row in rows]

    def get(self, booking_id: int) -> Booking | None:
        with self._connection() as conn:
            row = conn.execute(f"SELECT {_COLUMNS} FROM bookings WHERE id = ?", (booking_id,)).fetchone()
        return _to_entity(row) if row else None

    def taken_seats(
        self, showtime_id: int, active_cutoff: str | None = None, now_str: str | None = None
    ) -> set[str]:
        """Ghế đang bị giữ của một suất: PAID hoặc PENDING chưa hết hạn (hoặc đang khóa thanh toán)."""
        with self._connection() as conn:
            if active_cutoff is None:
                rows = conn.execute(
                    "SELECT seats FROM bookings WHERE showtime_id = ? AND status <> ?",
                    (showtime_id, CANCELLED),
                ).fetchall()
            else:
                now_val = now_str or active_cutoff
                rows = conn.execute(
                    """
                    SELECT seats FROM bookings
                    WHERE showtime_id = ?
                      AND (
                          status = 'PAID'
                          OR (
                              status = ?
                              AND (created_at > ? OR (pay_lock_until IS NOT NULL AND pay_lock_until >= ?))
                          )
                      )
                    """,
                    (showtime_id, PENDING, active_cutoff, now_val),
                ).fetchall()
        return {seat for row in rows for seat in _split_seats(row["seats"])}

    def taken_counts(
        self, showtime_ids: list[int], active_cutoff: str | None = None, now_str: str | None = None
    ) -> dict[int, int]:
        """Số ghế đang bị giữ của nhiều suất, giữ thứ tự id truyền vào, bỏ id trùng."""
        counts = dict.fromkeys(showtime_ids, 0)
        placeholders = ", ".join("?" for _ in counts)
        with self._connection() as conn:
            if active_cutoff is None:
                rows = conn.execute(
                    f"SELECT showtime_id, seats FROM bookings WHERE status <> ? AND showtime_id IN ({placeholders})",
                    (CANCELLED, *counts),
                ).fetchall()
            else:
                now_val = now_str or active_cutoff
                rows = conn.execute(
                    f"""
                    SELECT showtime_id, seats FROM bookings
                    WHERE showtime_id IN ({placeholders})
                      AND (
                          status = 'PAID'
                          OR (
                              status = ?
                              AND (created_at > ? OR (pay_lock_until IS NOT NULL AND pay_lock_until >= ?))
                          )
                      )
                    """,
                    (*counts, PENDING, active_cutoff, now_val),
                ).fetchall()
        for row in rows:
            counts[row["showtime_id"]] += len(_split_seats(row["seats"]))
        return counts

    def insert_pending(
        self,
        movie_id: int,
        showtime_id: int,
        username: str,
        seats: list[str],
        total_price: int,
        created_at: str,
        *,
        movie_title: str | None = None,
        movie_genre: str | None = None,
        unit_price: int | None = None,
        cinema: str | None = None,
        room: str | None = None,
        show_time: str | None = None,
    ) -> Booking:
        with self._connection() as conn:
            cursor = conn.execute(
                """
                INSERT INTO bookings (
                    movie_id, showtime_id, username, seats, total_price, status, created_at,
                    movie_title, movie_genre, unit_price, cinema, room, show_time
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    movie_id,
                    showtime_id,
                    username,
                    ",".join(seats),
                    total_price,
                    PENDING,
                    created_at,
                    movie_title,
                    movie_genre,
                    unit_price,
                    cinema,
                    room,
                    show_time,
                ),
            )
            row = conn.execute(f"SELECT {_COLUMNS} FROM bookings WHERE id = ?", (cursor.lastrowid,)).fetchone()
        return _to_entity(row)

    def update_status(self, booking_id: int, status: str) -> None:
        with self._connection() as conn:
            conn.execute("UPDATE bookings SET status = ? WHERE id = ?", (status, booking_id))

    def update_seats(self, booking_id: int, seats: list[str], total_price: int) -> None:
        with self._connection() as conn:
            conn.execute(
                "UPDATE bookings SET seats = ?, total_price = ? WHERE id = ?",
                (",".join(seats), total_price, booking_id),
            )

    def delete(self, booking_id: int) -> None:
        with self._connection() as conn:
            conn.execute("DELETE FROM bookings WHERE id = ?", (booking_id,))

    def try_update_status(self, booking_id: int, current: str, new: str) -> bool:
        """Đổi trạng thái chỉ khi đơn đang ở ``current`` (tránh ghi đè khi hai yêu cầu chạy song song)."""
        with self._connection() as conn:
            cursor = conn.execute(
                "UPDATE bookings SET status = ? WHERE id = ? AND status = ?", (new, booking_id, current)
            )
            return cursor.rowcount > 0

    def expire_pending(self, cutoff: str) -> int:
        """Hủy các đơn PENDING tạo trước ``cutoff``. Trả về số đơn bị hủy."""
        with self._connection() as conn:
            cursor = conn.execute(
                "UPDATE bookings SET status = ? WHERE status = ? AND created_at < ?",
                (CANCELLED, PENDING, cutoff),
            )
            return cursor.rowcount

    def acquire_pay_lock(self, booking_id: int, now_str: str, lock_until: str) -> bool:
        """Đặt khóa thanh toán nguyên tử trên đơn PENDING chưa bị khóa hoặc đã hết hạn khóa."""
        with self._connection() as conn:
            cursor = conn.execute(
                """
                UPDATE bookings
                SET pay_lock_until = ?
                WHERE id = ? AND status = ?
                  AND (pay_lock_until IS NULL OR pay_lock_until < ?)
                """,
                (lock_until, booking_id, PENDING, now_str),
            )
            return cursor.rowcount > 0

    def release_pay_lock(self, booking_id: int) -> None:
        with self._connection() as conn:
            conn.execute("UPDATE bookings SET pay_lock_until = NULL WHERE id = ?", (booking_id,))

    def try_settle_paid(self, booking_id: int, total_price: int, seats_csv: str) -> bool:
        """Chốt PAID có điều kiện: chỉ thành công khi đơn vẫn PENDING và khớp số tiền + ghế đã chụp."""
        with self._connection() as conn:
            cursor = conn.execute(
                """
                UPDATE bookings
                SET status = 'PAID', pay_lock_until = NULL
                WHERE id = ? AND status = ? AND total_price = ? AND seats = ?
                """,
                (booking_id, PENDING, total_price, seats_csv),
            )
            return cursor.rowcount > 0

    def find_expired_pending(self, cutoff: str, now_str: str, limit: int = 20) -> list[Booking]:
        """Lấy tối đa ``limit`` đơn PENDING quá hạn và không đang bị khóa thanh toán."""
        with self._connection() as conn:
            rows = conn.execute(
                f"""
                SELECT {_COLUMNS} FROM bookings
                WHERE status = ? AND created_at < ?
                  AND (pay_lock_until IS NULL OR pay_lock_until < ?)
                ORDER BY id
                LIMIT ?
                """,
                (PENDING, cutoff, now_str, limit),
            ).fetchall()
        return [_to_entity(row) for row in rows]

    def try_cancel_pending(self, booking_id: int, now_str: str) -> bool:
        """Hủy đơn PENDING chỉ khi không đang bị khóa thanh toán."""
        with self._connection() as conn:
            cursor = conn.execute(
                """
                UPDATE bookings
                SET status = ?, pay_lock_until = NULL
                WHERE id = ? AND status = ?
                  AND (pay_lock_until IS NULL OR pay_lock_until < ?)
                """,
                (CANCELLED, booking_id, PENDING, now_str),
            )
            return cursor.rowcount > 0
