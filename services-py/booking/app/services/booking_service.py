"""Nghiệp vụ Booking: ORCHESTRATOR của luồng đặt vé (thay Program.cs).

User -> Movie -> Showtime -> giữ ghế (PENDING) -> Payment -> PAID/CANCELLED -> Notification.
Không biết mã HTTP trả cho client (chỉ ném BookingError), không viết SQL.

Đồng thời: SQL chạy tuần tự trên event loop, còn "kiểm tra ghế + lưu đơn" nằm trong một giao dịch
BEGIN IMMEDIATE nên hai yêu cầu cùng giành một ghế chỉ có đúng một yêu cầu thắng (D-10).
Không có giao dịch phân tán: dùng trạng thái + bù trừ kiểu Saga đơn giản (INTEGRATION_FLOW.md §3).
"""
import asyncio
import logging
from datetime import datetime, timedelta

from app.core import clock, config, metrics
from app.core.errors import BookingError, validation_error
from app.entities import (
    CANCELLED,
    MAX_ID,
    NOTIFICATION_FAILED,
    NOTIFICATION_SENT,
    NOTIFICATION_SKIPPED,
    PAID,
    PAYMENT_FAILED,
    PAYMENT_PAID,
    PENDING,
    Booking,
    BookingResult,
    PaymentOutcome,
)
from app.repositories import BookingRepository
from app.services.upstream import Reply, UpstreamClient

_LOOKUP = object()  # chưa biết email người dùng
OTP_ERROR_CODES = frozenset({"OTP_REQUIRED", "OTP_INVALID", "OTP_EXPIRED", "OTP_LOCKED", "OTP_TOO_SOON"})


logger = logging.getLogger("booking-service")

NOTIFICATION_TIMEOUT_SECONDS = config.NOTIFICATION_TIMEOUT_SECONDS
RECONCILE_TIMEOUT_SECONDS = config.RECONCILE_TIMEOUT_SECONDS
PAY_LOCK_SECONDS = max(config.UPSTREAM_TIMEOUT_SECONDS + config.RECONCILE_TIMEOUT_SECONDS + 5, 12)
EXPIRE_BATCH_LIMIT = 20

RECONCILE_COVERED = "COVERED"
RECONCILE_UNPAID = "UNPAID"
RECONCILE_UNKNOWN = "UNKNOWN"


def _starts_at(value: object) -> datetime | None:
    if not isinstance(value, str):
        return None
    try:
        return datetime.fromisoformat(value).replace(tzinfo=None)
    except ValueError:
        return None


def _outcome(transaction: dict, method: str) -> PaymentOutcome:
    """Giao dịch Payment -> kết quả thanh toán. id vẫn đọc được nếu Payment đổi kiểu số/chuỗi (D-04)."""
    transaction_id = transaction.get("id")
    return PaymentOutcome(
        status=str(transaction.get("status") or PAYMENT_FAILED),
        method=method,
        transaction_id=None if transaction_id is None else str(transaction_id),
    )


def _covers(transaction: dict, total_price: int) -> bool:
    """Giao dịch PAID trả đủ tiền đơn. Payment ghi amount do bên gọi gửi (Client tự gửi khi tạo link VNPAY,
    ai cũng gọi được POST /api/payment), nên không được tin chỉ vì status = PAID."""
    amount = transaction.get("amount")
    return (
        transaction.get("status") == PAYMENT_PAID
        and isinstance(amount, (int, float))
        and not isinstance(amount, bool)
        and amount >= total_price
    )


class BookingService:
    def __init__(self, repository: BookingRepository, upstream: UpstreamClient):
        self._repo = repository
        self._upstream = upstream

    def ping(self) -> None:
        self._repo.ping()

    async def expire_holds(self) -> int:
        """Hủy các đơn PENDING quá HOLD_MINUTES phút theo 2 pha (ngoài DB transaction):
        (a) Lấy tối đa EXPIRE_BATCH_LIMIT đơn quá hạn chưa bị khóa thanh toán;
        (b) Đối soát với Payment: ĐÃ TRẢ ĐỦ -> chốt PAID, CHƯA TRẢ -> hủy có điều kiện, KHÔNG BIẾT -> hoãn.
        """
        now = clock.now()
        now_str = clock.format_time(now)
        cutoff_str = clock.format_time(now - timedelta(minutes=config.HOLD_MINUTES))
        expired = self._repo.find_expired_pending(cutoff_str, now_str, limit=EXPIRE_BATCH_LIMIT)
        if not expired:
            return 0

        cancelled = 0
        for booking in expired:
            state, outcome, paid_amount, _ = await self._reconcile_status(booking, "BANK_TRANSFER", None)
            if state == RECONCILE_COVERED:
                if self._settle_if_covered(booking, outcome, paid_amount=paid_amount):
                    await self._notify(
                        booking.username, booking.id, booking=booking,
                        payment_method=outcome.method, transaction_id=outcome.transaction_id,
                    )
            elif state == RECONCILE_UNPAID:
                if self._repo.try_cancel_pending(booking.id, now_str):
                    cancelled += 1
            else:
                logger.warning("Đơn #%d hết hạn nhưng Payment không xác minh được -> hoãn hủy", booking.id)
        if cancelled:
            metrics.inc_seat_hold_expired(cancelled)
            logger.info("%d đơn hết hạn giữ ghế -> CANCELLED", cancelled)
        return cancelled

    @staticmethod
    def _is_pay_locked(booking: Booking, now_str: str) -> bool:
        return bool(booking.pay_lock_until and booking.pay_lock_until >= now_str)

    # ------------------------------------------------------------------ đặt vé
    async def create_booking(
        self,
        username: str,
        movie_id: int,
        showtime_id: int,
        seats: list[str],
        method: str,
        pay_now: bool,
        authorization: str | None = None,
    ) -> BookingResult:
        # 1) Xác thực tham chiếu logic song song bằng API của các service sở hữu dữ liệu (giữ thứ tự lỗi User -> Movie -> Showtime)
        results = await asyncio.gather(
            self._ensure_user_exists(username),
            self._ensure_movie_exists(movie_id),
            self._showtime_details(showtime_id, movie_id),
            return_exceptions=True,
        )
        for res in results:
            if isinstance(res, BaseException):
                raise res
        user, movie, (price, showtime) = results
        canonical_username = _optional_str(user.get("username")) or username
        if pay_now and config.OTP_REQUIRED:
            raise BookingError("OTP_REQUIRED", "Thanh toán cần mã OTP: đặt vé với payNow=false, gọi /otp rồi /pay")

        # 2) Hết hạn giữ ghế theo 2 pha (ngoài DB transaction) trước khi mở giao dịch giữ ghế
        await self.expire_holds()
        pending = self._hold_seats(
            movie_id,
            showtime_id,
            canonical_username,
            seats,
            price * len(seats),
            movie_title=_optional_str(movie.get("title")),
            movie_genre=_optional_str(movie.get("genre")),
            unit_price=price,
            cinema=_optional_str(showtime.get("cinema")),
            room=_optional_str(showtime.get("room")),
            show_time=_optional_str(showtime.get("time")),
        )
        if not pay_now:  # chỉ giữ ghế: chưa gọi Payment
            return BookingResult(pending, None, NOTIFICATION_SKIPPED)

        # 3) Thanh toán (lỗi -> hủy đơn, nhả ghế)
        payment = await self._charge_or_cancel(pending, method, authorization)
        final_status = PAID if payment.status == PAYMENT_PAID else CANCELLED
        self._repo.update_status(pending.id, final_status)

        # 4) Thông báo (best-effort): Notification lỗi KHÔNG làm hỏng đơn đã PAID
        notification = (
            await self._notify(
                canonical_username, pending.id, user.get("email"), booking=pending,
                payment_method=payment.method, transaction_id=payment.transaction_id,
            )
            if final_status == PAID
            else NOTIFICATION_SKIPPED
        )
        return BookingResult(self._find(pending.id), payment, notification)

    async def _ensure_user_exists(self, username: str) -> dict:
        headers = {"X-Internal-Key": config.INTERNAL_KEY} if config.INTERNAL_KEY else None
        reply = await self._upstream.send(
            "GET",
            f"{config.USER_SERVICE_URL.rstrip('/')}/api/users",
            "User Service",
            "USER_SERVICE_UNAVAILABLE",
            params={"username": username},
            headers=headers,
        )
        if not reply.ok:
            raise BookingError("USER_SERVICE_ERROR", "User Service trả lỗi khi kiểm tra người dùng")
        if not isinstance(reply.data, list) or not reply.data:
            raise BookingError("USER_NOT_FOUND", f"Không tồn tại người dùng '{username}'")
        user = reply.data[0]
        return user if isinstance(user, dict) else {}

    async def _ensure_movie_exists(self, movie_id: int) -> dict:
        reply = await self._upstream.send(
            "GET",
            f"{config.MOVIE_SERVICE_URL.rstrip('/')}/api/movies/{movie_id}",
            "Movie Service",
            "MOVIE_SERVICE_UNAVAILABLE",
        )
        if reply.status == 404:
            raise BookingError("MOVIE_NOT_FOUND", f"Không tồn tại phim movieId = {movie_id}")
        if not reply.ok:
            raise BookingError("MOVIE_SERVICE_ERROR", "Movie Service trả lỗi khi kiểm tra phim")
        return reply.data if isinstance(reply.data, dict) else {}

    async def _showtime_details(self, showtime_id: int, movie_id: int) -> tuple[int, dict]:
        """Kiểm tra suất chiếu còn đặt được và trả (giá một ghế, thông tin suất chiếu)."""
        reply = await self._upstream.send(
            "GET",
            f"{config.SHOWTIME_SERVICE_URL.rstrip('/')}/api/showtimes/{showtime_id}",
            "Showtime Service",
            "SHOWTIME_SERVICE_UNAVAILABLE",
        )
        if reply.status == 404:
            raise BookingError("SHOWTIME_NOT_FOUND", f"Không tồn tại suất chiếu showtimeId = {showtime_id}")
        showtime = reply.data if reply.ok and isinstance(reply.data, dict) else {}
        price = showtime.get("price")
        if not isinstance(price, int) or not isinstance(showtime.get("movieId"), int):
            raise BookingError("SHOWTIME_SERVICE_ERROR", "Showtime Service trả lỗi khi kiểm tra suất chiếu")
        if showtime["movieId"] != movie_id:
            raise validation_error("Suất chiếu không thuộc phim đã chọn (movieId không khớp)")
        starts_at = _starts_at(showtime.get("time"))
        if starts_at is not None and starts_at <= clock.now():
            raise BookingError("SHOWTIME_CLOSED", "Suất chiếu đã bắt đầu, vui lòng chọn suất khác")
        return price, showtime

    def _hold_seats(
        self,
        movie_id: int,
        showtime_id: int,
        username: str,
        seats: list[str],
        total_price: int,
        *,
        movie_title: str | None = None,
        movie_genre: str | None = None,
        unit_price: int | None = None,
        cinema: str | None = None,
        room: str | None = None,
        show_time: str | None = None,
    ) -> Booking:
        with self._repo.transaction() as tx:
            taken = tx.taken_seats(showtime_id)
            clash = [seat for seat in seats if seat in taken]
            if clash:
                raise BookingError("SEAT_TAKEN", f"Ghế đã có người đặt: {', '.join(clash)}")
            return tx.insert_pending(
                movie_id,
                showtime_id,
                username,
                seats,
                total_price,
                clock.format_time(clock.now()),
                movie_title=movie_title,
                movie_genre=movie_genre,
                unit_price=unit_price,
                cinema=cinema,
                room=room,
                show_time=show_time,
            )

    async def _charge_or_cancel(self, booking: Booking, method: str, authorization: str | None) -> PaymentOutcome:
        """Luồng đặt-và-trả-ngay: Payment lỗi hoặc không với tới được -> hủy đơn (nhả ghế) rồi báo lỗi."""
        try:
            payment, _ = await self._charge(booking, method, authorization)
            return payment
        except BookingError as exc:
            self._repo.update_status(booking.id, CANCELLED)
            raise BookingError(exc.code, f"{exc.message}. Đơn #{booking.id} đã bị hủy, ghế được nhả lại") from exc

    # ------------------------------------------------------------------ thanh toán sau
    async def pay_booking(
        self,
        booking_id: int,
        username: str,
        method: str,
        is_admin: bool = False,
        authorization: str | None = None,
        otp: str | None = None,
    ) -> BookingResult:
        """Thanh toán đơn đang giữ ghế. Khác đặt-và-trả-ngay: thanh toán thất bại hoặc Payment tạm sập
        thì đơn VẪN PENDING để người dùng thử lại / đổi phương thức cho tới khi hết hạn giữ ghế."""
        await self.expire_holds()
        booking = self._owned(booking_id, username, is_admin)
        if booking.status == PAID:
            raise BookingError("ALREADY_PAID", f"Đơn #{booking_id} đã được thanh toán")
        if booking.status == CANCELLED:
            await self._log_orphan_if_paid(booking)
            raise BookingError("BOOKING_CANCELLED", f"Đơn #{booking_id} đã hết hạn giữ ghế hoặc đã bị hủy")

        now = clock.now()
        now_str = clock.format_time(now)
        lock_until = clock.format_time(now + timedelta(seconds=PAY_LOCK_SECONDS))
        if not self._repo.acquire_pay_lock(booking_id, now_str, lock_until):
            latest = self._find(booking_id)
            if latest.status == PAID:
                raise BookingError("ALREADY_PAID", f"Đơn #{booking_id} đã được thanh toán")
            if latest.status == CANCELLED:
                raise BookingError("BOOKING_CANCELLED", f"Đơn #{booking_id} đã hết hạn giữ ghế hoặc đã bị hủy")
            raise BookingError("PAYMENT_IN_PROGRESS", "Đơn đặt vé đang được thanh toán, vui lòng chờ giây lát")

        try:
            booking = self._find(booking_id)
            snap_total = booking.total_price
            snap_seats = list(booking.seats)
            headers = {"Authorization": authorization.encode("latin-1")} if authorization else None

            # 1) Đối soát trước (Lỗi 3: VNPAY đã thu tiền thì chốt luôn, không gọi POST /api/payment hay đòi OTP)
            state, outcome, paid_amount, unknown_code = await self._reconcile_status(booking, method, headers)
            if state == RECONCILE_COVERED and outcome is not None:
                notification = NOTIFICATION_SKIPPED
                if self._settle_if_covered(booking, outcome, snap_total, snap_seats, paid_amount=paid_amount):
                    notification = await self._notify(
                        booking.username, booking_id, booking=booking,
                        payment_method=outcome.method, transaction_id=outcome.transaction_id,
                    )
                return BookingResult(self._find(booking_id), outcome, notification)
            if state == RECONCILE_UNKNOWN:
                if unknown_code == "PAYMENT_SERVICE_ERROR":
                    raise BookingError("PAYMENT_SERVICE_ERROR", "Payment Service trả lỗi khi đối soát giao dịch")
                raise BookingError("PAYMENT_SERVICE_UNAVAILABLE", "Payment Service đang không khả dụng, vui lòng thử lại sau")

            # 2) Chỉ khi chưa trả tiền: kiểm tra suất chiếu chưa bắt đầu (Lỗi 8)
            starts_at = await self._showtime_start_for_booking(booking)
            if starts_at is not None and starts_at <= clock.now():
                raise BookingError("SHOWTIME_CLOSED", "Suất chiếu đã bắt đầu, không thể thanh toán")

            # 3) Gọi Payment thu tiền
            payment, paid_amt = await self._charge(booking, method, authorization, otp)
            notification = NOTIFICATION_SKIPPED
            if payment.status == PAYMENT_PAID and self._settle_paid(
                booking, snap_total, snap_seats, paid_amount=paid_amt, tx_id=payment.transaction_id
            ):
                notification = await self._notify(
                    booking.username, booking_id, booking=booking,
                    payment_method=payment.method, transaction_id=payment.transaction_id,
                )
            return BookingResult(self._find(booking_id), payment, notification)
        finally:
            self._repo.release_pay_lock(booking_id)

    async def _showtime_start_for_booking(self, booking: Booking) -> datetime | None:
        if booking.show_time:
            return _starts_at(booking.show_time)
        try:
            reply = await self._upstream.send(
                "GET",
                f"{config.SHOWTIME_SERVICE_URL.rstrip('/')}/api/showtimes/{booking.showtime_id}",
                "Showtime Service",
                "SHOWTIME_SERVICE_UNAVAILABLE",
                timeout=RECONCILE_TIMEOUT_SECONDS,
            )
            if reply.ok and isinstance(reply.data, dict):
                return _starts_at(reply.data.get("time"))
        except BookingError:
            logger.warning("Không kiểm tra được giờ chiếu cho đơn #%d từ Showtime Service", booking.id)
        return None

    def _settle_if_covered(
        self,
        booking: Booking,
        outcome: PaymentOutcome | None,
        snap_total: int | None = None,
        snap_seats: list[str] | None = None,
        paid_amount: int | None = None,
    ) -> bool:
        return self._settle_paid(
            booking,
            snap_total if snap_total is not None else booking.total_price,
            snap_seats if snap_seats is not None else list(booking.seats),
            paid_amount=paid_amount,
            tx_id=outcome.transaction_id if outcome else None,
        )

    def _settle_paid(
        self,
        booking: Booking,
        snap_total: int | None = None,
        snap_seats: list[str] | None = None,
        paid_amount: int | None = None,
        tx_id: str | None = None,
    ) -> bool:
        """Chốt PAID có điều kiện + phòng thủ chiều sâu so khớp số tiền và ghế."""
        expected_total = snap_total if snap_total is not None else booking.total_price
        expected_seats = snap_seats if snap_seats is not None else list(booking.seats)
        fresh = self._find(booking.id)
        if fresh.total_price != expected_total or fresh.seats != expected_seats or (
            paid_amount is not None and paid_amount < fresh.total_price
        ):
            logger.error(
                "PAYMENT_MISMATCH bookingId=%d expected=%d paid=%s tx=%s",
                booking.id,
                fresh.total_price,
                paid_amount,
                tx_id,
            )
            raise BookingError(
                "PAYMENT_AMOUNT_MISMATCH",
                "Số tiền hoặc danh sách ghế đã thay đổi so với giao dịch thanh toán, vui lòng liên hệ hỗ trợ",
            )
        if self._repo.try_settle_paid(booking.id, expected_total, ",".join(expected_seats)):
            return True
        # Đơn vừa rời PENDING (bị quét hết hạn hoặc yêu cầu song song đã chốt trước)
        with self._repo.transaction() as tx:
            current = self._find(booking.id, tx)
            if current.status == PAID:
                return False
            if current.total_price != expected_total or current.seats != expected_seats:
                logger.error(
                    "PAYMENT_MISMATCH bookingId=%d expected=%d paid=%s tx=%s",
                    booking.id,
                    current.total_price,
                    paid_amount,
                    tx_id,
                )
                raise BookingError(
                    "PAYMENT_AMOUNT_MISMATCH",
                    "Số tiền hoặc danh sách ghế đã thay đổi so với giao dịch thanh toán, vui lòng liên hệ hỗ trợ",
                )
            if tx.taken_seats(booking.showtime_id) & set(expected_seats):
                logger.error(
                    "ORPHAN_PAYMENT bookingId=%d amount=%s tx=%s (ghế đã bị lấy sau khi hết hạn - cần hoàn tiền thủ công)",
                    booking.id,
                    paid_amount,
                    tx_id,
                )
                return False
            tx.update_status(booking.id, PAID)
            return True

    # ------------------------------------------------------------------ hủy
    async def cancel_booking(self, booking_id: int, username: str, is_admin: bool = False) -> BookingResult:
        await self.expire_holds()
        booking = self._owned(booking_id, username, is_admin)
        now_str = clock.format_time(clock.now())
        if booking.status == PAID:
            raise BookingError(
                "PAID_NOT_CANCELLABLE", "Vé đã thanh toán không thể hủy trực tuyến, vui lòng liên hệ quầy vé"
            )
        if booking.status == CANCELLED:
            await self._log_orphan_if_paid(booking)
            return BookingResult(booking, None, NOTIFICATION_SKIPPED)
        if self._is_pay_locked(booking, now_str):
            raise BookingError("PAYMENT_IN_PROGRESS", "Đơn đặt vé đang trong quá trình thanh toán, vui lòng chờ giây lát")

        state, outcome, paid_amount, _ = await self._reconcile_status(booking, "BANK_TRANSFER", None)
        if state == RECONCILE_COVERED:
            if self._settle_if_covered(booking, outcome, paid_amount=paid_amount):
                await self._notify(
                    booking.username, booking_id, booking=booking,
                    payment_method=outcome.method, transaction_id=outcome.transaction_id,
                )
            raise BookingError(
                "PAID_NOT_CANCELLABLE", "Vé đã được xác nhận thanh toán, không thể hủy trực tuyến"
            )
        if state == RECONCILE_UNKNOWN:
            raise BookingError(
                "PAYMENT_SERVICE_UNAVAILABLE", "Không thể xác minh trạng thái thanh toán lúc này, vui lòng thử lại sau"
            )
        if not self._repo.try_cancel_pending(booking_id, now_str):
            latest = self._find(booking_id)
            if latest.status == PAID:
                raise BookingError(
                    "PAID_NOT_CANCELLABLE", "Vé đã thanh toán không thể hủy trực tuyến, vui lòng liên hệ quầy vé"
                )
            if latest.status == PENDING and self._is_pay_locked(latest, clock.format_time(clock.now())):
                raise BookingError("PAYMENT_IN_PROGRESS", "Đơn đặt vé đang trong quá trình thanh toán, vui lòng chờ giây lát")
        return BookingResult(self._find(booking_id), None, NOTIFICATION_SKIPPED)

    # ------------------------------------------------------------------ đổi ghế / xóa
    async def update_seats(self, booking_id: int, username: str, seats: list[str], is_admin: bool = False) -> Booking:
        """Đổi ghế của đơn đang giữ. Giá tính lại theo đơn giá cũ (không gọi Showtime), hạn giữ ghế giữ nguyên."""
        await self.expire_holds()
        now_str = clock.format_time(clock.now())
        with self._repo.transaction() as tx:
            booking = self._owned(booking_id, username, is_admin, tx)
            if booking.status == PAID:
                raise BookingError("ALREADY_PAID", f"Đơn #{booking_id} đã thanh toán, không thể đổi ghế")
            if booking.status == CANCELLED:
                raise BookingError("BOOKING_CANCELLED", f"Đơn #{booking_id} đã hết hạn giữ ghế hoặc đã bị hủy")
            if self._is_pay_locked(booking, now_str):
                raise BookingError("PAYMENT_IN_PROGRESS", "Đơn đặt vé đang trong quá trình thanh toán, vui lòng chờ giây lát")
            taken = tx.taken_seats(booking.showtime_id) - set(booking.seats)  # ghế của chính đơn này chọn lại được
            clash = [seat for seat in seats if seat in taken]
            if clash:
                raise BookingError("SEAT_TAKEN", f"Ghế đã có người đặt: {', '.join(clash)}")
            unit_price = booking.total_price // len(booking.seats)
            tx.update_seats(booking_id, seats, unit_price * len(seats))
            return self._find(booking_id, tx)

    async def delete_booking(self, booking_id: int, username: str, is_admin: bool = False) -> Booking:
        """Xóa hẳn đơn. Đơn PAID chỉ ADMIN (JWT hợp lệ) mới được xóa; đơn đang khóa thanh toán bị từ chối."""
        await self.expire_holds()
        now_str = clock.format_time(clock.now())
        with self._repo.transaction() as tx:
            booking = self._owned(booking_id, username, is_admin, tx)
            if booking.status == PAID and not is_admin:
                raise BookingError("PAID_NOT_DELETABLE", "Vé đã thanh toán không thể xóa")
            if booking.status == PENDING and self._is_pay_locked(booking, now_str):
                raise BookingError("PAYMENT_IN_PROGRESS", "Đơn đặt vé đang trong quá trình thanh toán, vui lòng chờ giây lát")
            tx.delete(booking_id)
        return booking

    # ------------------------------------------------------------------ đọc
    async def list_bookings(self, username: str | None, status: str | None, showtime_id: int | None) -> list[Booking]:
        await self.expire_holds()
        return self._repo.find_all(username, status, showtime_id)

    async def get_booking(self, booking_id: int, viewer: str | None = None, is_admin: bool = False) -> Booking:
        """Chi tiết đơn. Có ``viewer`` (đã bật JWT) thì chỉ chủ đơn hoặc ADMIN được xem."""
        await self.expire_holds()
        if viewer is None:
            return self._find(booking_id)
        return self._owned(booking_id, viewer, is_admin)

    async def taken_seats(self, showtime_id: int) -> list[str]:
        # P2: đường GET nóng không gọi expire_holds() đồng bộ; lọc PENDING còn hạn ngay trong SQL
        now = clock.now()
        cutoff_str = clock.format_time(now - timedelta(minutes=config.HOLD_MINUTES))
        now_str = clock.format_time(now)
        return sorted(self._repo.taken_seats(showtime_id, active_cutoff=cutoff_str, now_str=now_str))

    async def availability(self, showtime_ids: list[int]) -> dict[int, int]:
        # P2: đường GET nóng không gọi expire_holds() đồng bộ; lọc PENDING còn hạn ngay trong SQL
        now = clock.now()
        cutoff_str = clock.format_time(now - timedelta(minutes=config.HOLD_MINUTES))
        now_str = clock.format_time(now)
        return self._repo.taken_counts(showtime_ids, active_cutoff=cutoff_str, now_str=now_str)

    def _find(self, booking_id: int, repo: BookingRepository | None = None) -> Booking:
        booking = (repo or self._repo).get(booking_id) if booking_id <= MAX_ID else None
        if booking is None:
            raise BookingError("NOT_FOUND", f"Không tìm thấy đơn đặt vé có id {booking_id}")
        return booking

    def _owned(
        self, booking_id: int, username: str, is_admin: bool, repo: BookingRepository | None = None
    ) -> Booking:
        booking = self._find(booking_id, repo)
        if not is_admin and booking.username.casefold() != username.casefold():
            raise BookingError("FORBIDDEN", "Bạn không có quyền thao tác với đơn này")
        return booking

    # ------------------------------------------------------------------ gọi Payment / Notification
    async def _charge(
        self, booking: Booking, method: str, authorization: str | None, otp: str | None = None
    ) -> tuple[PaymentOutcome, int | None]:
        """Gọi Payment, trả (PaymentOutcome, amount). Không đổi trạng thái đơn; lỗi -> BookingError."""
        headers = {"Authorization": authorization.encode("latin-1")} if authorization else None
        charge_headers = {**(headers or {}), "Idempotency-Key": f"pay-{booking.id}-{method.lower()}-{booking.total_price}"[:64]}
        if config.INTERNAL_KEY:
            charge_headers["X-Internal-Key"] = config.INTERNAL_KEY
        try:
            reply = await self._upstream.send(
                "POST",
                f"{config.PAYMENT_SERVICE_URL.rstrip('/')}/api/payment",
                "Payment Service",
                "PAYMENT_SERVICE_UNAVAILABLE",
                json={"bookingId": booking.id, "amount": booking.total_price, "method": method,
                      **({"otp": otp} if otp else {})},
                headers=charge_headers,
            )
        except BookingError:
            state, known, paid_amt, _ = await self._reconcile_status(booking, method, headers)
            if state == RECONCILE_COVERED and known is not None:
                return known, paid_amt
            raise
        if reply.ok and isinstance(reply.data, dict) and "status" in reply.data:
            raw_amt = reply.data.get("amount")
            amt = int(raw_amt) if isinstance(raw_amt, (int, float)) and not isinstance(raw_amt, bool) else None
            return _outcome(reply.data, method), amt
        if reply.code in OTP_ERROR_CODES:
            raise BookingError(reply.code, reply.message or "Mã OTP không hợp lệ")
        if reply.status == 409:  # ALREADY_PAID: đơn đã trả trước đó
            state, known, paid_amt, _ = await self._reconcile_status(booking, method, headers)
            if state == RECONCILE_COVERED and known is not None:
                return known, paid_amt
            if state == RECONCILE_UNPAID and known is not None:
                raise BookingError(
                    "PAYMENT_SERVICE_ERROR", f"Giao dịch đã ghi nhận cho đơn #{booking.id} không đủ số tiền của đơn"
                )
        raise BookingError("PAYMENT_SERVICE_ERROR", f"Payment Service từ chối giao dịch ({self._reason(reply)})")

    @staticmethod
    def _reason(reply: Reply) -> str:
        return reply.message or f"HTTP {reply.status}"

    async def _reconcile_status(
        self, booking: Booking, method: str, headers: dict | None
    ) -> tuple[str, PaymentOutcome | None, int | None, str | None]:
        """Đối soát 3 trạng thái: COVERED (đã trả đủ), UNPAID (chưa có giao dịch đủ), UNKNOWN (Payment lỗi)."""
        reconcile_headers = dict(headers) if headers else {}
        if config.INTERNAL_KEY:
            reconcile_headers["X-Internal-Key"] = config.INTERNAL_KEY
        try:
            reply = await self._upstream.send(
                "GET",
                f"{config.PAYMENT_SERVICE_URL.rstrip('/')}/api/payment",
                "Payment Service",
                "PAYMENT_SERVICE_UNAVAILABLE",
                params={"bookingId": booking.id},
                headers=reconcile_headers or None,
                timeout=RECONCILE_TIMEOUT_SECONDS,
            )
        except BookingError:
            return RECONCILE_UNKNOWN, None, None, "PAYMENT_SERVICE_UNAVAILABLE"
        if not reply.ok or not isinstance(reply.data, list):
            return RECONCILE_UNKNOWN, None, None, "PAYMENT_SERVICE_ERROR"
        transactions = [tx for tx in reply.data if isinstance(tx, dict)]
        if not transactions:
            return RECONCILE_UNPAID, None, None, None
        paid = next((tx for tx in transactions if _covers(tx, booking.total_price)), None)
        if paid is not None:
            return RECONCILE_COVERED, _outcome(paid, method), int(paid["amount"]), None
        latest = _outcome(transactions[0], method)
        if latest.status == PAYMENT_PAID:
            logger.warning("Đơn #%s: giao dịch PAID không đủ %s đ, không chốt đơn", booking.id, booking.total_price)
            return RECONCILE_UNPAID, PaymentOutcome(status=PAYMENT_FAILED, method=method, transaction_id=latest.transaction_id), None, None
        return RECONCILE_UNPAID, latest, None, None

    async def _log_orphan_if_paid(self, booking: Booking) -> None:
        """Nếu đơn đã CANCELLED nhưng Payment có giao dịch PAID -> ghi bảng audit orphan_payments + log ORPHAN_PAYMENT."""
        state, outcome, paid_amount, _ = await self._reconcile_status(booking, "BANK_TRANSFER", None)
        if state == RECONCILE_COVERED:
            metrics.inc_orphan_payment()
            tx_id = outcome.transaction_id if outcome else None
            self._repo.record_orphan_payment(
                booking_id=booking.id,
                username=booking.username,
                expected_amount=booking.total_price,
                paid_amount=int(paid_amount or 0),
                transaction_id=tx_id,
                detected_at=clock.format_time(clock.now()),
            )
            logger.error(
                "ORPHAN_PAYMENT bookingId=%d amount=%s tx=%s",
                booking.id,
                paid_amount,
                tx_id,
            )

    def list_orphan_payments(self) -> list[dict]:
        return self._repo.list_orphan_payments()

    async def _notify(
        self,
        username: str,
        booking_id: int,
        email: object = _LOOKUP,
        booking: Booking | None = None,
        payment_method: str | None = None,
        transaction_id: str | None = None,
    ) -> str:
        """Gửi thông báo xác nhận (best-effort) -> SENT | FAILED."""
        headers = {"X-Internal-Key": config.INTERNAL_KEY} if config.INTERNAL_KEY else None
        payload: dict[str, object] = {"username": username, "bookingId": booking_id, "channel": "EMAIL"}
        snap = booking or self._repo.get(booking_id)
        if snap is not None:
            if snap.movie_title:
                payload["movieTitle"] = snap.movie_title
            if snap.cinema:
                payload["cinema"] = snap.cinema
            if snap.room:
                payload["room"] = snap.room
            if snap.show_time:
                payload["showTime"] = snap.show_time
            if snap.seats:
                payload["seats"] = list(snap.seats)
            if snap.total_price is not None:
                payload["totalPrice"] = int(snap.total_price)
        if payment_method:
            payload["paymentMethod"] = payment_method
        if transaction_id:
            payload["transactionId"] = transaction_id
        if email is _LOOKUP:  # đơn trả sau: chưa có email trong tay thì tra User Service
            try:
                email = (await self._ensure_user_exists(username)).get("email")
            except BookingError:
                email = None  # không tra được email: vẫn gửi thông báo (giả lập)
        if isinstance(email, str) and email:
            payload["email"] = email  # có SMTP thì Notification gửi email thật
        try:
            reply = await self._upstream.send(
                "POST",
                f"{config.NOTIFICATION_SERVICE_URL.rstrip('/')}/api/notify",
                "Notification Service",
                "NOTIFICATION_SERVICE_UNAVAILABLE",
                json=payload,
                headers=headers,
                timeout=NOTIFICATION_TIMEOUT_SECONDS,
            )
        except BookingError:
            reply = None
        if reply is not None and reply.ok:
            return NOTIFICATION_SENT
        logger.warning("Không gửi được thông báo cho đơn #%d (đơn vẫn PAID)", booking_id)
        return NOTIFICATION_FAILED


    # ------------------------------------------------------------------ OTP thanh toán
    async def request_otp(
        self, booking_id: int, username: str, is_admin: bool = False, authorization: str | None = None
    ) -> dict:
        """Xin mã OTP xác nhận thanh toán: Payment sinh mã, Notification gửi tới email của người dùng."""
        await self.expire_holds()
        booking = self._owned(booking_id, username, is_admin)
        if booking.status == PAID:
            raise BookingError("ALREADY_PAID", f"Đơn #{booking_id} đã được thanh toán")
        if booking.status == CANCELLED:
            raise BookingError("BOOKING_CANCELLED", f"Đơn #{booking_id} đã hết hạn giữ ghế hoặc đã bị hủy")
        user = await self._ensure_user_exists(booking.username)
        email = user.get("email")
        if not isinstance(email, str) or not email:
            raise BookingError("EMAIL_REQUIRED", "Tài khoản chưa có email để nhận mã OTP")

        headers = {}
        if authorization:
            headers["Authorization"] = authorization.encode("latin-1")
        if config.INTERNAL_KEY:
            headers["X-Internal-Key"] = config.INTERNAL_KEY
        issued = await self._upstream.send(
            "POST",
            f"{config.PAYMENT_SERVICE_URL.rstrip('/')}/api/payment/otp",
            "Payment Service",
            "PAYMENT_SERVICE_UNAVAILABLE",
            json={"bookingId": booking_id},
            headers=headers or None,
        )
        if issued.code in OTP_ERROR_CODES:
            raise BookingError(issued.code, issued.message or "Chưa thể gửi lại mã OTP")
        if not issued.ok or not isinstance(issued.data, dict) or not issued.data.get("otp"):
            raise BookingError("PAYMENT_SERVICE_ERROR", f"Payment Service không tạo được OTP ({self._reason(issued)})")
        otp, ttl = str(issued.data["otp"]), int(issued.data.get("ttlSeconds") or 300)

        notify_headers = {"X-Internal-Key": config.INTERNAL_KEY} if config.INTERNAL_KEY else None
        sent = await self._upstream.send(
            "POST",
            f"{config.NOTIFICATION_SERVICE_URL.rstrip('/')}/api/notify/otp",
            "Notification Service",
            "NOTIFICATION_SERVICE_UNAVAILABLE",
            json={"username": booking.username, "bookingId": booking_id, "email": email, "otp": otp, "ttlSeconds": ttl},
            headers=notify_headers,
            timeout=NOTIFICATION_TIMEOUT_SECONDS,
        )
        if not sent.ok:
            raise BookingError("NOTIFICATION_SERVICE_ERROR", "Không gửi được mã OTP qua email, vui lòng thử lại")
        delivery = sent.data.get("deliveryStatus") if isinstance(sent.data, dict) else None
        result = {
            "bookingId": booking_id,
            "channel": "EMAIL",
            "maskedEmail": _mask_email(email),
            "expiresInSeconds": ttl,
            "delivery": delivery or "SIMULATED",
        }
        if config.OTP_DEBUG:
            result["devOtp"] = otp
        return result

    async def create_vnpay_url(
        self, booking_id: int, username: str, is_admin: bool = False, authorization: str | None = None
    ) -> dict:
        """C5: Ủy quyền tạo link VNPAY Sandbox qua Booking (dùng số tiền & hạn giữ ghế chuẩn từ DB)."""
        await self.expire_holds()
        booking = self._owned(booking_id, username, is_admin)
        if booking.status == PAID:
            raise BookingError("ALREADY_PAID", f"Đơn #{booking_id} đã được thanh toán")
        if booking.status == CANCELLED:
            raise BookingError("BOOKING_CANCELLED", f"Đơn #{booking_id} đã hết hạn giữ ghế hoặc đã bị hủy")
        starts_at = await self._showtime_start_for_booking(booking)
        if starts_at is not None and starts_at <= clock.now():
            raise BookingError("SHOWTIME_CLOSED", "Suất chiếu đã bắt đầu, không thể thanh toán")

        created_dt = _starts_at(booking.created_at)
        expires_at = clock.format_time(created_dt + timedelta(minutes=config.HOLD_MINUTES)) if created_dt else None
        headers = {}
        if authorization:
            headers["Authorization"] = authorization.encode("latin-1")
        if config.INTERNAL_KEY:
            headers["X-Internal-Key"] = config.INTERNAL_KEY
        payload = {"bookingId": booking.id, "amount": booking.total_price}
        if expires_at:
            payload["expiresAt"] = expires_at
        reply = await self._upstream.send(
            "POST",
            f"{config.PAYMENT_SERVICE_URL.rstrip('/')}/api/payment/vnpay/create",
            "Payment Service",
            "PAYMENT_SERVICE_UNAVAILABLE",
            json=payload,
            headers=headers or None,
        )
        if reply.code == "VNPAY_NOT_CONFIGURED":
            raise BookingError("VNPAY_NOT_CONFIGURED", reply.message or "Cổng thanh toán VNPAY Sandbox chưa được cấu hình")
        if reply.code == "HOLD_EXPIRED":
            raise BookingError("BOOKING_CANCELLED", reply.message or "Đơn đặt vé đã sắp hết thời gian giữ ghế")
        if not reply.ok or not isinstance(reply.data, dict) or not reply.data.get("paymentUrl"):
            raise BookingError("PAYMENT_SERVICE_ERROR", f"Không tạo được liên kết VNPAY ({self._reason(reply)})")
        return reply.data


def _mask_email(email: str) -> str:
    name, _, domain = email.partition("@")
    return f"{name[:2]}***@{domain}" if domain else "***"


def _optional_str(value: object) -> str | None:
    return value if isinstance(value, str) and value else None
