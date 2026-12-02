"""Router của Payment Service."""
import re

from fastapi import APIRouter, Body, Path, Query
from fastapi.responses import JSONResponse

from app.core import config
from app.controllers import (
    delete_payment_controller,
    get_payment_controller,
    get_payments_controller,
    post_payment,
    put_payment,
)
from app.schemas import (
    ErrorEnvelope,
    PaymentCreateRequest,
    PaymentDeleteEnvelope,
    PaymentEnvelope,
    PaymentListEnvelope,
    PaymentUpdateRequest,
)

api_router = APIRouter()


@api_router.get("/health")
def health():
    return {"status": "success", "data": {"service": config.SERVICE_NAME, "port": config.PORT}}


@api_router.post(
    "/api/payment",
    status_code=201,
    response_model=PaymentEnvelope,
    tags=["Payment"],
    summary="Ghi nhận giao dịch thanh toán",
    responses={
        400: {"model": ErrorEnvelope, "description": "Dữ liệu không hợp lệ"},
        409: {"model": ErrorEnvelope, "description": "Đơn đã có giao dịch PAID"},
        500: {"model": ErrorEnvelope, "description": "Lỗi máy chủ"},
    },
)
def create_payment(payload: PaymentCreateRequest = Body(...)):
    return post_payment(payload)


@api_router.get(
    "/api/payment",
    status_code=200,
    response_model=PaymentListEnvelope,
    tags=["Payment"],
    summary="Tra cứu danh sách giao dịch",
    responses={
        400: {"model": ErrorEnvelope, "description": "bookingId không hợp lệ"},
        500: {"model": ErrorEnvelope, "description": "Lỗi máy chủ"},
    },
)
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
    summary="Lấy một giao dịch theo ID",
    responses={
        400: {"model": ErrorEnvelope, "description": "ID không hợp lệ"},
        404: {"model": ErrorEnvelope, "description": "Không tìm thấy giao dịch"},
        500: {"model": ErrorEnvelope, "description": "Lỗi máy chủ"},
    },
)
def get_payment_by_id(
    id: int = Path(
        ..., gt=0, le=9223372036854775807, description="ID giao dịch"
    ),
):
    return get_payment_controller(id)


@api_router.put(
    "/api/payment/{id}",
    status_code=200,
    response_model=PaymentEnvelope,
    tags=["Payment"],
    summary="Cập nhật giao dịch theo ID",
    description=(
        "Cập nhật một phần các trường amount, method, status. "
        "Không thể sửa id, bookingId hoặc paidAt. Giao dịch PAID cần "
        "amount dương và method được hỗ trợ."
    ),
    responses={
        400: {"model": ErrorEnvelope, "description": "ID hoặc dữ liệu không hợp lệ"},
        404: {"model": ErrorEnvelope, "description": "Không tìm thấy giao dịch"},
        409: {"model": ErrorEnvelope, "description": "Đơn đã có giao dịch PAID"},
        500: {"model": ErrorEnvelope, "description": "Lỗi máy chủ"},
    },
)
def update_payment_by_id(
    payload: PaymentUpdateRequest = Body(...),
    id: int = Path(
        ..., gt=0, le=9223372036854775807, description="ID giao dịch"
    ),
):
    return put_payment(id, payload)


@api_router.delete(
    "/api/payment/{id}",
    status_code=200,
    response_model=PaymentDeleteEnvelope,
    tags=["Payment"],
    summary="Xóa giao dịch theo ID",
    responses={
        400: {"model": ErrorEnvelope, "description": "ID không hợp lệ"},
        404: {"model": ErrorEnvelope, "description": "Không tìm thấy giao dịch"},
        500: {"model": ErrorEnvelope, "description": "Lỗi máy chủ"},
    },
)
def remove_payment(
    id: int = Path(
        ..., gt=0, le=9223372036854775807, description="ID giao dịch"
    ),
):
    return delete_payment_controller(id)
