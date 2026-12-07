"""Router của Booking Service: chỉ khai báo path/method/mã HTTP và nối sang Controller.

Đặt/trả/hủy là hành động nên dùng POST. PUT chỉ đổi ghế của đơn đang giữ, DELETE xóa hẳn đơn.
Body được Controller tự đọc để giữ đúng thông báo lỗi của hợp đồng, nên phải khai báo tay cho Swagger
(model phản hồi, mã lỗi, ví dụ: xem ``openapi_docs.py``; chỉ ảnh hưởng tài liệu, không đổi hành vi).
"""
from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query, Request
from fastapi.responses import PlainTextResponse

from app.api import openapi_docs as docs
from app.api.deps import get_booking_controller
from app.controllers import BookingController
from app.core import metrics
from app.schemas import (
    CancelBookingRequest,
    CreateBookingRequest,
    OtpBookingRequest,
    PayBookingRequest,
    UpdateBookingRequest,
)

api_router = APIRouter()

BookingId = Annotated[int, Path(description="Mã đơn đặt vé")]


@api_router.get(
    "/health",
    tags=["Health"],
    summary="Kiểm tra sống, có ping CSDL",
    responses=docs.responses(200, docs.HealthEnvelope, "Service đang chạy và đọc được CSDL"),
)
def health(controller: BookingController = Depends(get_booking_controller)):
    return controller.health()


@api_router.get("/health/live", include_in_schema=False)
def health_live():
    return {"status": "success", "data": {"service": "booking-service", "live": True}}


@api_router.get("/health/ready", include_in_schema=False)
def health_ready(controller: BookingController = Depends(get_booking_controller)):
    return controller.health()


@api_router.get("/metrics", include_in_schema=False)
def prometheus_metrics():
    return PlainTextResponse(metrics.render_prometheus(), media_type="text/plain; version=0.0.4; charset=utf-8")


@api_router.post(
    "/api/booking",
    status_code=201,
    tags=["Booking"],
    summary="Đặt vé (điều phối). payNow=false: chỉ giữ ghế",
    description="Kiểm tra User, Movie, Showtime rồi giữ ghế. `payNow=true` (mặc định) thanh toán ngay qua Payment; "
    "khi `OTP_REQUIRED=true` phải đặt với `payNow=false` rồi gọi `/otp` và `/pay`.",
    responses=docs.responses(
        201,
        docs.BookingResultEnvelope,
        "Đã tạo đơn: PENDING khi payNow=false, PAID khi thanh toán ngay thành công",
        "VALIDATION_ERROR",
        "SHOWTIME_CLOSED",
        "OTP_REQUIRED",
        "UNAUTHORIZED",
        "USER_NOT_FOUND",
        "MOVIE_NOT_FOUND",
        "SHOWTIME_NOT_FOUND",
        "SEAT_TAKEN",
        "IDEMPOTENCY_KEY_REUSED",
        "PAYMENT_AMOUNT_MISMATCH",
        "PAYLOAD_TOO_LARGE",
        "USER_SERVICE_ERROR",
        "MOVIE_SERVICE_ERROR",
        "SHOWTIME_SERVICE_ERROR",
        "PAYMENT_SERVICE_ERROR",
        "USER_SERVICE_UNAVAILABLE",
        "MOVIE_SERVICE_UNAVAILABLE",
        "SHOWTIME_SERVICE_UNAVAILABLE",
        "PAYMENT_SERVICE_UNAVAILABLE",
    ),
    openapi_extra=docs.merge(
        docs.request_body(CreateBookingRequest, docs.CREATE_EXAMPLES), docs.IDEMPOTENCY_HEADER, docs.SECURED
    ),
)
async def create_booking(request: Request, controller: BookingController = Depends(get_booking_controller)):
    return await controller.create(request)


@api_router.get(
    "/api/booking",
    tags=["Booking"],
    summary="Danh sách đơn",
    description="ADMIN xem mọi đơn; USER chỉ xem được đơn của mình (phải truyền `username` trùng với token).",
    responses=docs.responses(
        200, docs.BookingListEnvelope, "Danh sách đơn theo bộ lọc", "VALIDATION_ERROR", "UNAUTHORIZED", "FORBIDDEN"
    ),
    openapi_extra=docs.SECURED,
)
async def list_bookings(
    request: Request,
    username: str | None = Query(default=None, description="Lọc theo chủ đơn"),
    status: str | None = Query(default=None, description="PENDING, PAID hoặc CANCELLED"),
    showtime_id: str | None = Query(default=None, alias="showtimeId", description="Lọc theo suất chiếu"),
    controller: BookingController = Depends(get_booking_controller),
):
    return await controller.list_bookings(request, username, status, showtime_id)


@api_router.get(
    "/api/booking/seats",
    tags=["Booking"],
    summary="Ghế đang giữ của một suất",
    responses=docs.responses(200, docs.SeatsEnvelope, "Ghế đã PAID hoặc đang giữ của suất chiếu", "VALIDATION_ERROR"),
)
async def taken_seats(
    showtime_id: str | None = Query(default=None, alias="showtimeId", description="Mã suất chiếu (bắt buộc)"),
    controller: BookingController = Depends(get_booking_controller),
):
    return await controller.seats(showtime_id)


@api_router.get(
    "/api/booking/availability",
    tags=["Booking"],
    summary="Số ghế đã giữ của nhiều suất",
    responses=docs.responses(200, docs.AvailabilityEnvelope, "Số ghế đã giữ của từng suất", "VALIDATION_ERROR"),
)
async def availability(
    showtime_ids: str | None = Query(default=None, alias="showtimeIds", description="Ví dụ 1,2,3 (tối đa 500)"),
    controller: BookingController = Depends(get_booking_controller),
):
    return await controller.availability(showtime_ids)


@api_router.get("/api/booking/orphans", include_in_schema=False)
async def list_orphan_payments(
    request: Request, controller: BookingController = Depends(get_booking_controller)
):
    return await controller.list_orphans(request)


@api_router.get(
    "/api/booking/{booking_id:int}",
    tags=["Booking"],
    summary="Chi tiết đơn",
    description="Chỉ chủ đơn hoặc ADMIN được xem; nhận cả payToken của chính đơn này.",
    responses=docs.responses(
        200, docs.BookingDetailEnvelope, "Chi tiết đơn", "UNAUTHORIZED", "FORBIDDEN", "NOT_FOUND"
    ),
    openapi_extra=docs.SECURED,
)
async def get_booking(
    request: Request, booking_id: BookingId, controller: BookingController = Depends(get_booking_controller)
):
    return await controller.get(request, booking_id)


@api_router.put(
    "/api/booking/{booking_id:int}",
    tags=["Booking"],
    summary="Đổi ghế của đơn đang giữ ghế (PENDING)",
    responses=docs.responses(
        200,
        docs.BookingEnvelope,
        "Đơn sau khi đổi ghế (tổng tiền tính lại)",
        "VALIDATION_ERROR",
        "UNAUTHORIZED",
        "FORBIDDEN",
        "NOT_FOUND",
        "SEAT_TAKEN",
        "ALREADY_PAID",
        "BOOKING_CANCELLED",
        "PAYMENT_IN_PROGRESS",
        "PAYLOAD_TOO_LARGE",
    ),
    openapi_extra=docs.merge(docs.request_body(UpdateBookingRequest, docs.UPDATE_EXAMPLES), docs.SECURED),
)
async def update_booking(
    request: Request, booking_id: BookingId, controller: BookingController = Depends(get_booking_controller)
):
    return await controller.update(request, booking_id)


@api_router.delete(
    "/api/booking/{booking_id:int}",
    tags=["Booking"],
    summary="Xóa hẳn đơn (chủ đơn hoặc ADMIN)",
    description="Chỉ xóa được đơn chưa thanh toán; đơn PAID trả 409 PAID_NOT_DELETABLE.",
    responses=docs.responses(
        200,
        docs.BookingEnvelope,
        "Đơn vừa bị xóa",
        "VALIDATION_ERROR",
        "UNAUTHORIZED",
        "FORBIDDEN",
        "NOT_FOUND",
        "PAID_NOT_DELETABLE",
        "PAYMENT_IN_PROGRESS",
    ),
    openapi_extra=docs.SECURED,
)
async def delete_booking(
    request: Request,
    booking_id: BookingId,
    username: str | None = Query(default=None, description="Bỏ qua khi bật JWT_REQUIRED: lấy từ token"),
    controller: BookingController = Depends(get_booking_controller),
):
    return await controller.delete(request, booking_id, username)


@api_router.post(
    "/api/booking/{booking_id:int}/pay",
    tags=["Booking"],
    summary="Thanh toán đơn đang giữ ghế; thất bại thì đơn vẫn PENDING",
    description="Khi `OTP_REQUIRED=true` phải gửi `otp` lấy từ `POST /api/booking/{id}/otp`. "
    "Nhận cả JWT người dùng lẫn payToken của chính đơn này.",
    responses=docs.responses(
        200,
        docs.BookingResultEnvelope,
        "Kết quả thanh toán: đơn PAID khi Payment xác nhận đủ tiền",
        "VALIDATION_ERROR",
        "SHOWTIME_CLOSED",
        "OTP_REQUIRED",
        "OTP_INVALID",
        "OTP_EXPIRED",
        "UNAUTHORIZED",
        "FORBIDDEN",
        "NOT_FOUND",
        "ALREADY_PAID",
        "BOOKING_CANCELLED",
        "PAYMENT_IN_PROGRESS",
        "PAYMENT_AMOUNT_MISMATCH",
        "PAYLOAD_TOO_LARGE",
        "OTP_LOCKED",
        "PAYMENT_SERVICE_ERROR",
        "SHOWTIME_SERVICE_UNAVAILABLE",
        "PAYMENT_SERVICE_UNAVAILABLE",
    ),
    openapi_extra=docs.merge(docs.request_body(PayBookingRequest, docs.PAY_EXAMPLES), docs.SECURED),
)
async def pay_booking(
    request: Request, booking_id: BookingId, controller: BookingController = Depends(get_booking_controller)
):
    return await controller.pay(request, booking_id)


@api_router.post(
    "/api/booking/{booking_id:int}/otp",
    tags=["Booking"],
    summary="Xin mã OTP thanh toán (gửi qua email của chủ đơn)",
    responses=docs.responses(
        200,
        docs.OtpEnvelope,
        "Đã gửi mã OTP tới email của chủ đơn (chế độ giả lập: mã nằm trong log Notification)",
        "VALIDATION_ERROR",
        "EMAIL_REQUIRED",
        "UNAUTHORIZED",
        "FORBIDDEN",
        "NOT_FOUND",
        "ALREADY_PAID",
        "BOOKING_CANCELLED",
        "PAYLOAD_TOO_LARGE",
        "OTP_TOO_SOON",
        "USER_SERVICE_ERROR",
        "PAYMENT_SERVICE_ERROR",
        "NOTIFICATION_SERVICE_ERROR",
        "USER_SERVICE_UNAVAILABLE",
        "PAYMENT_SERVICE_UNAVAILABLE",
    ),
    openapi_extra=docs.merge(docs.request_body(OtpBookingRequest, docs.OWNER_EXAMPLES), docs.SECURED),
)
async def request_otp(
    request: Request, booking_id: BookingId, controller: BookingController = Depends(get_booking_controller)
):
    return await controller.otp(request, booking_id)


@api_router.post(
    "/api/booking/{booking_id:int}/vnpay",
    status_code=201,
    tags=["Booking"],
    summary="Tạo liên kết thanh toán VNPAY Sandbox cho đơn đang giữ ghế",
    responses=docs.responses(
        201,
        docs.VnpayEnvelope,
        "Liên kết thanh toán VNPAY Sandbox",
        "VALIDATION_ERROR",
        "SHOWTIME_CLOSED",
        "UNAUTHORIZED",
        "FORBIDDEN",
        "NOT_FOUND",
        "ALREADY_PAID",
        "BOOKING_CANCELLED",
        "PAYLOAD_TOO_LARGE",
        "PAYMENT_SERVICE_ERROR",
        "SHOWTIME_SERVICE_UNAVAILABLE",
        "PAYMENT_SERVICE_UNAVAILABLE",
        "VNPAY_NOT_CONFIGURED",
    ),
    openapi_extra=docs.merge(docs.request_body(OtpBookingRequest, docs.OWNER_EXAMPLES), docs.SECURED),
)
async def create_vnpay(
    request: Request, booking_id: BookingId, controller: BookingController = Depends(get_booking_controller)
):
    return await controller.vnpay(request, booking_id)


@api_router.post(
    "/api/booking/{booking_id:int}/cancel",
    tags=["Booking"],
    summary="Hủy đơn đang giữ ghế (nhả ghế)",
    description="Đối soát với Payment trước khi hủy: nếu khách đã trả tiền thì đơn được chốt PAID và trả 409.",
    responses=docs.responses(
        200,
        docs.BookingResultEnvelope,
        "Đơn đã hủy (gọi lại với đơn đã hủy vẫn trả 200)",
        "VALIDATION_ERROR",
        "UNAUTHORIZED",
        "FORBIDDEN",
        "NOT_FOUND",
        "PAID_NOT_CANCELLABLE",
        "PAYMENT_IN_PROGRESS",
        "PAYLOAD_TOO_LARGE",
        "PAYMENT_SERVICE_UNAVAILABLE",
    ),
    openapi_extra=docs.merge(docs.request_body(CancelBookingRequest, docs.OWNER_EXAMPLES), docs.SECURED),
)
async def cancel_booking(
    request: Request, booking_id: BookingId, controller: BookingController = Depends(get_booking_controller)
):
    return await controller.cancel(request, booking_id)
