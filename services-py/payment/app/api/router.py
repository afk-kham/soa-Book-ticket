"""Router của Payment Service."""
import re

from fastapi import APIRouter, Body, Header, Query, Request
from fastapi.responses import JSONResponse

from app.core import config
from app.controllers import get_payments_controller, post_otp, post_payment
from app.controllers.payment_controller import check_internal_key, check_internal_or_jwt
from app.controllers.vnpay_controller import create_vnpay_url, vnpay_ipn, vnpay_return
from app.schemas import OtpCreateRequest, PaymentCreateRequest, VnpayCreateRequest

api_router = APIRouter()


@api_router.get("/health")
def health():
    return {"status": "success", "data": {"service": config.SERVICE_NAME, "port": config.PORT}}


@api_router.get("/health/live", include_in_schema=False)
def health_live():
    return {"status": "success", "data": {"service": config.SERVICE_NAME, "live": True}}


@api_router.get("/health/ready", include_in_schema=False)
def health_ready():
    from app.db.connection import get_connection
    with get_connection() as conn:
        conn.execute("SELECT 1").fetchone()
    return {"status": "success", "data": {"service": config.SERVICE_NAME, "ready": True, "db": "ok"}}


@api_router.post("/api/payment", status_code=201)
def create_payment(
    payload: PaymentCreateRequest = Body(...),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key", description="Gửi lại cùng khóa = cùng kết quả"),
    x_internal_key: str | None = Header(default=None, alias="X-Internal-Key", include_in_schema=False),
):
    denied = check_internal_key(x_internal_key)
    if denied is not None:
        return denied
    return post_payment(payload, idempotency_key)


@api_router.post("/api/payment/otp", status_code=201)
def create_otp(
    payload: OtpCreateRequest = Body(...),
    x_internal_key: str | None = Header(default=None, alias="X-Internal-Key", include_in_schema=False),
):
    denied = check_internal_key(x_internal_key)
    if denied is not None:
        return denied
    return post_otp(payload.bookingId)


@api_router.post("/api/payment/vnpay/create", status_code=201)
def vnpay_create(
    request: Request,
    payload: VnpayCreateRequest = Body(...),
    authorization: str | None = Header(default=None, alias="Authorization", include_in_schema=False),
    x_internal_key: str | None = Header(default=None, alias="X-Internal-Key", include_in_schema=False),
):
    denied = check_internal_or_jwt(x_internal_key, authorization, required_role="ADMIN")
    if denied is not None:
        return denied
    return create_vnpay_url(payload, request)


@api_router.get("/api/payment/vnpay/return", include_in_schema=False)
def vnpay_callback(request: Request):
    return vnpay_return(request)


@api_router.get("/api/payment/vnpay/ipn", include_in_schema=False)
def vnpay_ipn_webhook(request: Request):
    return vnpay_ipn(request)


@api_router.get("/api/payment", status_code=200)
def list_payments(
    bookingId: str | None = Query(default=None, alias="bookingId"),
    authorization: str | None = Header(default=None, alias="Authorization", include_in_schema=False),
    x_internal_key: str | None = Header(default=None, alias="X-Internal-Key", include_in_schema=False),
):
    denied = check_internal_or_jwt(x_internal_key, authorization, required_role="ADMIN")
    if denied is not None:
        return denied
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
