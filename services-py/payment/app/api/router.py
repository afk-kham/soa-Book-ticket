"""Router của Payment Service."""
import re

from fastapi import APIRouter, Body, Header, Path, Query, Request
from fastapi.responses import JSONResponse

from app.core import config
from app.controllers import (
    delete_payment_controller,
    get_payment_controller,
    get_payments_controller,
    post_otp,
    post_payment,
    put_payment,
)
from app.controllers.vnpay_controller import create_vnpay_url, vnpay_ipn, vnpay_return
from app.schemas import (
    ErrorEnvelope,
    OtpCreateRequest,
    PaymentCreateRequest,
    PaymentDeleteEnvelope,
    PaymentEnvelope,
    PaymentUpdateRequest,
    VnpayCreateRequest,
)

api_router = APIRouter()


@api_router.get("/health")
def health():
    return {"status": "success", "data": {"service": config.SERVICE_NAME, "port": config.PORT}}


@api_router.post("/api/payment", status_code=201)
def create_payment(
    payload: PaymentCreateRequest = Body(...),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key", description="Gửi lại cùng khóa = cùng kết quả"),
):
    return post_payment(payload, idempotency_key)


@api_router.post("/api/payment/otp", status_code=201)
def create_otp(payload: OtpCreateRequest = Body(...)):
    return post_otp(payload.bookingId)


@api_router.post("/api/payment/vnpay/create", status_code=201)
def vnpay_create(request: Request, payload: VnpayCreateRequest = Body(...)):
    return create_vnpay_url(payload, request)


@api_router.get("/api/payment/vnpay/return", include_in_schema=False)
def vnpay_callback(request: Request):
    return vnpay_return(request)


@api_router.get("/api/payment/vnpay/ipn", include_in_schema=False)
def vnpay_ipn_webhook(request: Request):
    return vnpay_ipn(request)


@api_router.get("/api/payment", status_code=200)
def list_payments(bookingId: str | None = Query(default=None, alias="bookingId")):
    if bookingId is None:
        return get_payments_controller()
    if (
        not re.fullmatch(r"[0-9]+", bookingId)
        or int(bookingId) <= 0
        or int(bookingId) > 9223372036854775807
    ):
        return JSONResponse(
            status_code=400,
            content={
                "status": "error",
                "code": "VALIDATION_ERROR",
                "message": "bookingId phải là số nguyên dương",
            },
        )
    return get_payments_controller(int(bookingId))


@api_router.get(
    "/api/payment/{id}",
    status_code=200,
    response_model=PaymentEnvelope,
    tags=["Payment"],
    summary="Lấy giao dịch theo ID",
    description="Trả về một giao dịch theo ID số nguyên của Payment.",
    responses={
        400: {"model": ErrorEnvelope, "description": "ID không hợp lệ"},
        404: {"model": ErrorEnvelope, "description": "Không tìm thấy giao dịch"},
        500: {"model": ErrorEnvelope, "description": "Lỗi máy chủ nội bộ"},
    },
)
def get_payment_by_id(
    id: int = Path(..., gt=0, le=9223372036854775807, description="ID giao dịch"),
):
    return get_payment_controller(id)


@api_router.put(
    "/api/payment/{id}",
    status_code=200,
    response_model=PaymentEnvelope,
    tags=["Payment"],
    summary="Cập nhật giao dịch chưa thanh toán",
    description=(
        "Cập nhật một phần amount và/hoặc method cho giao dịch FAILED đủ điều kiện. "
        "Không thể sửa id, bookingId, paidAt, status hoặc dữ liệu VNPAY/OTP."
    ),
    responses={
        400: {"model": ErrorEnvelope, "description": "ID hoặc dữ liệu cập nhật không hợp lệ"},
        404: {"model": ErrorEnvelope, "description": "Không tìm thấy giao dịch"},
        409: {"model": ErrorEnvelope, "description": "Giao dịch đã thanh toán hoặc đang được bảo vệ"},
        500: {"model": ErrorEnvelope, "description": "Lỗi máy chủ nội bộ"},
    },
)
def update_payment_by_id(
    payload: PaymentUpdateRequest = Body(...),
    id: int = Path(..., gt=0, le=9223372036854775807, description="ID giao dịch"),
):
    return put_payment(id, payload)


@api_router.delete(
    "/api/payment/{id}",
    status_code=200,
    response_model=PaymentDeleteEnvelope,
    tags=["Payment"],
    summary="Xóa giao dịch chưa thanh toán",
    description=(
        "Xóa cứng giao dịch FAILED đủ điều kiện. PAID, VNPAY, OTP còn hiệu lực "
        "hoặc giao dịch có Idempotency-Key sẽ bị từ chối."
    ),
    responses={
        400: {"model": ErrorEnvelope, "description": "ID không hợp lệ"},
        404: {"model": ErrorEnvelope, "description": "Không tìm thấy giao dịch"},
        409: {"model": ErrorEnvelope, "description": "Giao dịch đã thanh toán hoặc đang được bảo vệ"},
        500: {"model": ErrorEnvelope, "description": "Lỗi máy chủ nội bộ"},
    },
)
def remove_payment(
    id: int = Path(..., gt=0, le=9223372036854775807, description="ID giao dịch"),
):
    return delete_payment_controller(id)
