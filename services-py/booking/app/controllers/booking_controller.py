"""Controller: đọc request -> kiểm tra đầu vào -> gọi Service -> dựng envelope + mã HTTP. Không viết SQL."""
import json
import hashlib
import json
import re
import time

from fastapi import Request
from pydantic import BaseModel, ValidationError

from app.core import config
from app.core.errors import BookingError, validation_error
from app.core.http import EnvelopeResponse, error, success
from app.core.jwt_auth import make_pay_token, verify_bearer, verify_pay_token
from app.entities import BOOKING_STATUSES, MAX_ID
from app.schemas import (
    BookingResponse,
    BookingResultResponse,
    CancelBookingRequest,
    CreateBookingRequest,
    OtpBookingRequest,
    OtpResponse,
    PayBookingRequest,
    UpdateBookingRequest,
)
from app.services import BookingService

MAX_BODY_BYTES = 64 * 1024
MAX_AVAILABILITY_IDS = 500
ADMIN_ROLE = "ADMIN"

_INT_RE = re.compile(r"\+?[0-9]+")

_HTTP_STATUS = {
    "VALIDATION_ERROR": 400,
    "SHOWTIME_CLOSED": 400,
    "UNAUTHORIZED": 401,
    "FORBIDDEN": 403,
    "NOT_FOUND": 404,
    "USER_NOT_FOUND": 404,
    "MOVIE_NOT_FOUND": 404,
    "SHOWTIME_NOT_FOUND": 404,
    "SEAT_TAKEN": 409,
    "ALREADY_PAID": 409,
    "BOOKING_CANCELLED": 409,
    "PAID_NOT_CANCELLABLE": 409,
    "PAID_NOT_DELETABLE": 409,
    "PAYMENT_IN_PROGRESS": 409,
    "PAYMENT_AMOUNT_MISMATCH": 409,
    "PAYLOAD_TOO_LARGE": 413,
    "OTP_REQUIRED": 400,
    "OTP_INVALID": 400,
    "OTP_EXPIRED": 400,
    "EMAIL_REQUIRED": 400,
    "OTP_LOCKED": 429,
    "OTP_TOO_SOON": 429,
    "VNPAY_NOT_CONFIGURED": 503,
    "IDEMPOTENCY_KEY_REUSED": 409,
}


def _http_status(code: str) -> int:
    if code.endswith("_SERVICE_ERROR"):
        return 502
    if code.endswith("_SERVICE_UNAVAILABLE"):
        return 503
    return _HTTP_STATUS.get(code, 500)


async def handle_booking_error(_: Request, exc: BookingError) -> EnvelopeResponse:
    status = _http_status(exc.code)
    resp = error(status, exc.code, exc.message)
    if status == 401:
        resp.headers["WWW-Authenticate"] = "Bearer"
    return resp


def _reject_json_constant(name: str) -> None:
    raise ValueError(f"{name} không phải JSON hợp lệ")


async def _read_json(request: Request) -> dict:
    """Đọc body JSON object; dừng ngay khi vượt 64 KiB. Không bao giờ crash vì body rỗng hoặc sai."""
    chunks, size = [], 0
    async for chunk in request.stream():
        size += len(chunk)
        if size > MAX_BODY_BYTES:
            raise BookingError("PAYLOAD_TOO_LARGE", "Body quá lớn")
        chunks.append(chunk)
    if size == 0:
        raise validation_error("Body yêu cầu rỗng")
    try:
        body = json.loads(b"".join(chunks), parse_constant=_reject_json_constant)
    except (ValueError, RecursionError) as exc:
        raise validation_error("JSON không hợp lệ") from exc
    if not isinstance(body, dict):
        raise validation_error("Body phải là một đối tượng JSON")
    return body


def _validated[T: BaseModel](model: type[T], data: dict) -> T:
    try:
        return model.model_validate(data)
    except ValidationError as exc:
        reason = exc.errors()[0].get("ctx", {}).get("error")
        raise validation_error(str(reason or "Dữ liệu yêu cầu không hợp lệ")) from exc


def _parse_positive_int(raw: str | None) -> int | None:
    """Số nguyên dương 32 bit (như int.TryParse của mã cũ); sai -> None."""
    text = (raw or "").strip()
    if not _INT_RE.fullmatch(text) or not 0 < int(text) <= MAX_ID:
        return None
    return int(text)


def _identity(request: Request) -> dict | None:
    """Claims JWT khi bật JWT_REQUIRED; tắt thì trả None và danh tính lấy từ body như baseline."""
    return verify_bearer(request.headers.get("authorization")) if config.JWT_REQUIRED else None


def _identity_for_booking(request: Request, booking_id: int) -> dict | None:
    """Cho phép JWT người dùng/admin hoặc payToken theo đúng bookingId khi quét QR trên điện thoại."""
    if not config.JWT_REQUIRED:
        return None
    auth = request.headers.get("authorization")
    pay_claims = verify_pay_token(auth, booking_id)
    if pay_claims is not None:
        return pay_claims
    return verify_bearer(auth)


def _is_admin(claims: dict | None) -> bool:
    return claims is not None and claims.get("role") == ADMIN_ROLE


class BookingController:
    def __init__(self, service: BookingService):
        self._service = service

    def health(self) -> EnvelopeResponse:
        self._service.ping()
        return success(200, {"service": config.SERVICE_NAME, "port": config.PORT})

    async def create(self, request: Request) -> EnvelopeResponse:
        claims = _identity(request)
        data = await _read_json(request)
        if claims:
            data["username"] = claims["sub"]  # không tin body
        body = _validated(CreateBookingRequest, data)
        idem_key = request.headers.get("idempotency-key")
        fingerprint = ""
        if idem_key is not None:
            if not re.fullmatch(r"[A-Za-z0-9._:-]{1,64}", idem_key):
                raise validation_error("Idempotency-Key phải gồm 1-64 ký tự chữ, số, . _ : -")
            fingerprint = hashlib.sha256(
                f"{body.username}|{body.movie_id}|{body.showtime_id}|{','.join(sorted(body.seats))}|{body.pay_now}".encode()
            ).hexdigest()
            stored = self._service._repo.get_idempotency(idem_key)
            if stored is not None:
                if stored["request_hash"] != fingerprint:
                    raise BookingError("IDEMPOTENCY_KEY_REUSED", "Idempotency-Key đã được dùng cho yêu cầu đặt vé khác")
                return EnvelopeResponse(
                    status_code=int(stored["status_code"]),
                    content=json.loads(stored["body"]),
                    headers={"Idempotency-Replayed": "true"},
                )
        result = await self._service.create_booking(
            body.username,
            body.movie_id,
            body.showtime_id,
            body.seats,
            body.payment_method,
            body.pay_now,
            request.headers.get("authorization"),
        )
        payload = BookingResultResponse.from_result(result).model_dump(by_alias=True)
        resp = success(201, payload)
        if idem_key is not None:
            self._service._repo.save_idempotency(
                idem_key, fingerprint, 201, resp.body.decode("utf-8"), int(time.time())
            )
        return resp

    async def pay(self, request: Request, booking_id: int) -> EnvelopeResponse:
        claims = _identity_for_booking(request, booking_id)
        data = await _read_json(request)
        if claims:
            data["username"] = claims["sub"]
        body = _validated(PayBookingRequest, data)
        result = await self._service.pay_booking(
            booking_id, body.username, body.payment_method, _is_admin(claims), request.headers.get("authorization"),
            body.otp,
        )
        return success(200, BookingResultResponse.from_result(result).model_dump(by_alias=True))

    async def otp(self, request: Request, booking_id: int) -> EnvelopeResponse:
        claims = _identity_for_booking(request, booking_id)
        data = await _read_json(request)
        if claims:
            data["username"] = claims["sub"]
        body = _validated(OtpBookingRequest, data)
        result = await self._service.request_otp(
            booking_id, body.username, _is_admin(claims), request.headers.get("authorization")
        )
        return success(200, OtpResponse(**result).model_dump(by_alias=True, exclude_none=True))

    async def vnpay(self, request: Request, booking_id: int) -> EnvelopeResponse:
        claims = _identity_for_booking(request, booking_id)
        data = await _read_json(request)
        if claims:
            data["username"] = claims["sub"]
        body = _validated(OtpBookingRequest, data)
        result = await self._service.create_vnpay_url(
            booking_id, body.username, _is_admin(claims), request.headers.get("authorization")
        )
        return success(201, result)

    async def cancel(self, request: Request, booking_id: int) -> EnvelopeResponse:
        claims = _identity(request)
        data = await _read_json(request)
        if claims:
            data["username"] = claims["sub"]
        body = _validated(CancelBookingRequest, data)
        result = await self._service.cancel_booking(booking_id, body.username, _is_admin(claims))
        return success(200, BookingResultResponse.from_result(result).model_dump(by_alias=True))

    async def update(self, request: Request, booking_id: int) -> EnvelopeResponse:
        claims = _identity(request)
        data = await _read_json(request)
        if claims:
            data["username"] = claims["sub"]
        body = _validated(UpdateBookingRequest, data)
        booking = await self._service.update_seats(booking_id, body.username, body.seats, _is_admin(claims))
        return success(200, BookingResponse.from_entity(booking).model_dump(by_alias=True))

    async def delete(self, request: Request, booking_id: int, username: str | None) -> EnvelopeResponse:
        claims = _identity(request)
        username = claims["sub"] if claims else (username or "").strip()  # DELETE không có body: lấy từ query
        if not username:
            raise validation_error("username là bắt buộc")
        booking = await self._service.delete_booking(booking_id, username, _is_admin(claims))
        return success(200, BookingResponse.from_entity(booking).model_dump(by_alias=True))

    async def list_bookings(
        self, request: Request, username: str | None, status: str | None, showtime_id: str | None
    ) -> EnvelopeResponse:
        claims = _identity(request)
        parsed_showtime_id = None
        if showtime_id:
            parsed_showtime_id = _parse_positive_int(showtime_id)
            if parsed_showtime_id is None:
                raise validation_error("showtimeId phải là số nguyên dương")
        status = status.upper() if status is not None else None
        if status is not None and status not in BOOKING_STATUSES:
            raise validation_error("status chỉ nhận PENDING, PAID hoặc CANCELLED")
        username = username if username and username.strip() else None
        # "Vé của tôi" của Client dùng chính endpoint này: USER chỉ được xem đơn của mình
        if claims and not _is_admin(claims) and (username or "").casefold() != claims["sub"].casefold():
            raise BookingError("FORBIDDEN", "Bạn không có quyền xem danh sách đơn này")
        bookings = await self._service.list_bookings(username, status, parsed_showtime_id)
        return success(200, [BookingResponse.from_entity(b).model_dump(by_alias=True) for b in bookings])

    async def get(self, request: Request, booking_id: int) -> EnvelopeResponse:
        claims = _identity_for_booking(request, booking_id)
        booking = await self._service.get_booking(booking_id, claims["sub"] if claims else None, _is_admin(claims))
        payload = BookingResponse.from_entity(booking).model_dump(by_alias=True)
        pt = make_pay_token(booking.id, booking.username)
        if pt:
            payload["payToken"] = pt
        return success(200, payload)

    async def seats(self, showtime_id: str | None) -> EnvelopeResponse:
        parsed = _parse_positive_int(showtime_id)
        if parsed is None:
            raise validation_error("showtimeId là bắt buộc (số nguyên dương)")
        return success(200, {"showtimeId": parsed, "seats": await self._service.taken_seats(parsed)})

    async def availability(self, showtime_ids: str | None) -> EnvelopeResponse:
        ids = []
        for part in filter(None, (piece.strip() for piece in (showtime_ids or "").split(","))):
            parsed = _parse_positive_int(part)
            if parsed is None:
                raise validation_error("showtimeIds là danh sách số nguyên dương, ví dụ 1,2,3")
            ids.append(parsed)
        if not 1 <= len(ids) <= MAX_AVAILABILITY_IDS:
            raise validation_error("showtimeIds cần từ 1 đến 500 suất chiếu")
        counts = await self._service.availability(ids)
        return success(200, [{"showtimeId": sid, "taken": taken} for sid, taken in counts.items()])

    async def list_orphans(self, request: Request) -> EnvelopeResponse:
        claims = _identity(request)
        if claims and not _is_admin(claims):
            raise BookingError("FORBIDDEN", "Chỉ quản trị viên mới được xem danh sách đối soát lệch tiền")
        return success(200, self._service.list_orphan_payments())
