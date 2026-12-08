"""Khai báo riêng cho Swagger/OpenAPI của Booking Service (/docs, /openapi.json).

Chỉ ảnh hưởng tài liệu: Controller vẫn tự đọc body và tự dựng envelope, nên các model ở đây
KHÔNG được FastAPI dùng để kiểm tra hay chuyển đổi dữ liệu lúc chạy.

- Mã HTTP của từng mã lỗi lấy từ chính bảng của Controller, nên tài liệu không lệch với API thật.
- Bỏ 422 mà FastAPI tự thêm: lỗi đầu vào của service này luôn là 400 VALIDATION_ERROR.
- Khai báo Bearer JWT để Swagger UI có nút Authorize.
"""
from typing import Any, Literal

from fastapi import FastAPI
from pydantic import BaseModel, ConfigDict, Field
from pydantic.alias_generators import to_camel

from app.controllers.booking_controller import _http_status as http_status
from app.schemas import BookingResponse, BookingResultResponse, OtpResponse

BEARER_SCHEME = "bearerAuth"
SECURED: dict = {"security": [{BEARER_SCHEME: []}]}

DESCRIPTION = """
Booking Service (TV4, cổng 5004) là **orchestrator** của hệ thống đặt vé: kiểm tra User, Movie,
Showtime, gọi Payment để thanh toán và Notification để gửi email.

**Định dạng phản hồi**
- Thành công: `{"status": "success", "data": ...}`
- Lỗi: `{"status": "error", "code": "SEAT_TAKEN", "message": "..."}`. Lỗi dữ liệu đầu vào luôn là
  **400 VALIDATION_ERROR**.

**Xác thực** (các endpoint có ổ khóa, bắt buộc khi `JWT_REQUIRED=true`, mặc định trong Docker)
1. Đăng nhập ở User Service: `POST http://localhost:8000/api/login` với
   `{"username": "...", "password": "..."}`, lấy `data.token`.
2. Bấm **Authorize**, dán token (không gõ thêm chữ `Bearer`).
3. Khi có token, `username` trong body/query bị bỏ qua: danh tính lấy từ token.

**Vòng đời đơn**: `PENDING` (giữ ghế `HOLD_MINUTES` phút) → `PAID` hoặc `CANCELLED`.
Khi `OTP_REQUIRED=true`: đặt vé với `payNow=false` → `POST /api/booking/{id}/otp` →
`POST /api/booking/{id}/pay` kèm `otp`.
""".strip()

TAGS = [
    {"name": "Booking", "description": "Đặt vé, đổi ghế, thanh toán, hủy và tra cứu đơn"},
    {"name": "Health", "description": "Kiểm tra service còn sống và kết nối được CSDL"},
]


# ------------------------------------------------------------------ model chỉ dùng cho tài liệu
class _Camel(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)


class ErrorEnvelope(BaseModel):
    status: Literal["error"] = "error"
    code: str = Field(description="Mã lỗi để máy đọc, ví dụ SEAT_TAKEN")
    message: str = Field(description="Thông báo tiếng Việt để hiển thị cho người dùng")


class _Success(BaseModel):
    status: Literal["success"] = "success"


class HealthData(BaseModel):
    service: str = Field(examples=["booking-service"])
    port: int = Field(examples=[5004])


class BookingDetail(BookingResponse):
    pay_token: str | None = Field(
        default=None,
        description="Token ngắn hạn chỉ dùng cho đơn này (quét QR thanh toán trên điện thoại); có khi đã cấu hình JWT",
    )


class SeatsData(_Camel):
    showtime_id: int
    seats: list[str] = Field(description="Ghế đã PAID hoặc đang được giữ (PENDING còn hạn)", examples=[["A5", "A6"]])


class AvailabilityItem(_Camel):
    showtime_id: int
    taken: int = Field(description="Số ghế đã PAID hoặc đang được giữ")


class VnpayData(_Camel):
    payment_url: str = Field(description="Mở URL này để thanh toán trên cổng VNPAY Sandbox")
    txn_ref: str = Field(description="Mã giao dịch VNPAY: <bookingId>_<epoch>")


class HealthEnvelope(_Success):
    data: HealthData


class BookingEnvelope(_Success):
    data: BookingResponse


class BookingDetailEnvelope(_Success):
    data: BookingDetail


class BookingResultEnvelope(_Success):
    data: BookingResultResponse


class BookingListEnvelope(_Success):
    data: list[BookingResponse]


class SeatsEnvelope(_Success):
    data: SeatsData


class AvailabilityEnvelope(_Success):
    data: list[AvailabilityItem]


class OtpEnvelope(_Success):
    data: OtpResponse


class VnpayEnvelope(_Success):
    data: VnpayData


# ------------------------------------------------------------------ mã lỗi
ERROR_DESCRIPTIONS = {
    400: "Dữ liệu không hợp lệ hoặc vi phạm nghiệp vụ",
    401: "Thiếu hoặc sai token JWT (khi JWT_REQUIRED=true)",
    403: "Không có quyền với đơn hoặc danh sách này",
    404: "Không tìm thấy",
    409: "Xung đột trạng thái đơn hoặc ghế",
    413: "Body lớn hơn 64 KiB",
    429: "Thao tác OTP quá nhanh hoặc bị khóa",
    500: "Lỗi máy chủ nội bộ",
    502: "Service đối tác trả lỗi",
    503: "Không kết nối được service đối tác",
}

ERROR_MESSAGES = {
    "VALIDATION_ERROR": "Mỗi đơn đặt từ 1 đến 10 ghế",
    "SHOWTIME_CLOSED": "Suất chiếu đã bắt đầu, vui lòng chọn suất khác",
    "OTP_REQUIRED": "Thanh toán cần mã OTP: đặt vé với payNow=false, gọi /otp rồi /pay",
    "OTP_INVALID": "Mã OTP không đúng",
    "OTP_EXPIRED": "Mã OTP đã hết hạn, hãy yêu cầu gửi lại mã",
    "EMAIL_REQUIRED": "Tài khoản chưa có email để nhận mã OTP",
    "UNAUTHORIZED": "Thiếu token xác thực",
    "FORBIDDEN": "Bạn không có quyền thao tác với đơn này",
    "NOT_FOUND": "Không tìm thấy đơn đặt vé có id 1",
    "USER_NOT_FOUND": "Không tồn tại người dùng 'user9'",
    "MOVIE_NOT_FOUND": "Không tồn tại phim movieId = 99",
    "SHOWTIME_NOT_FOUND": "Không tồn tại suất chiếu showtimeId = 99",
    "SEAT_TAKEN": "Ghế đã có người đặt: A5",
    "ALREADY_PAID": "Đơn #1 đã được thanh toán",
    "BOOKING_CANCELLED": "Đơn #1 đã hết hạn giữ ghế hoặc đã bị hủy",
    "PAID_NOT_CANCELLABLE": "Vé đã thanh toán không thể hủy trực tuyến, vui lòng liên hệ quầy vé",
    "PAID_NOT_DELETABLE": "Vé đã thanh toán không thể xóa",
    "PAYMENT_IN_PROGRESS": "Đơn đặt vé đang trong quá trình thanh toán, vui lòng chờ giây lát",
    "PAYMENT_AMOUNT_MISMATCH": "Số tiền hoặc danh sách ghế đã thay đổi so với giao dịch thanh toán, vui lòng liên hệ hỗ trợ",
    "IDEMPOTENCY_KEY_REUSED": "Idempotency-Key đã được dùng cho yêu cầu đặt vé khác",
    "PAYLOAD_TOO_LARGE": "Body quá lớn",
    "OTP_LOCKED": "Nhập sai quá số lần cho phép, hãy yêu cầu gửi lại mã OTP",
    "OTP_TOO_SOON": "Vui lòng chờ 30 giây rồi yêu cầu gửi lại mã OTP",
    "VNPAY_NOT_CONFIGURED": "Cổng thanh toán VNPAY Sandbox chưa được cấu hình",
    "USER_SERVICE_ERROR": "User Service trả lỗi khi kiểm tra người dùng",
    "MOVIE_SERVICE_ERROR": "Movie Service trả lỗi khi kiểm tra phim",
    "SHOWTIME_SERVICE_ERROR": "Showtime Service trả lỗi khi kiểm tra suất chiếu",
    "PAYMENT_SERVICE_ERROR": "Payment Service trả lỗi khi đối soát giao dịch",
    "NOTIFICATION_SERVICE_ERROR": "Không gửi được mã OTP qua email, vui lòng thử lại",
    "INTERNAL_ERROR": "Lỗi máy chủ nội bộ",
}

_SERVICE_NAMES = {
    "USER": "User",
    "MOVIE": "Movie",
    "SHOWTIME": "Showtime",
    "PAYMENT": "Payment",
    "NOTIFICATION": "Notification",
}


def error_message(code: str) -> str:
    if code.endswith("_SERVICE_UNAVAILABLE"):
        name = _SERVICE_NAMES[code.removesuffix("_SERVICE_UNAVAILABLE")]
        return f"{name} Service đang không khả dụng, vui lòng thử lại sau"
    return ERROR_MESSAGES[code]


def responses(status: int, model: type[BaseModel], description: str, *error_codes: str) -> dict[int, dict]:
    """Phản hồi thành công + các mã lỗi, gom theo HTTP status; luôn kèm 500 INTERNAL_ERROR."""
    documented: dict[int, dict] = {status: {"model": model, "description": description}}
    grouped: dict[int, list[str]] = {}
    for code in (*error_codes, "INTERNAL_ERROR"):
        grouped.setdefault(http_status(code), []).append(code)
    for http, codes in sorted(grouped.items()):
        examples = {
            code: {"summary": code, "value": {"status": "error", "code": code, "message": error_message(code)}}
            for code in codes
        }
        documented[http] = {
            "model": ErrorEnvelope,
            "description": f"{ERROR_DESCRIPTIONS[http]}: {', '.join(codes)}",
            "content": {"application/json": {"examples": examples}},
        }
    return documented


# ------------------------------------------------------------------ body và ví dụ
def request_body(model: type[BaseModel], examples: dict[str, tuple[str, dict[str, Any]]]) -> dict:
    """Body khai báo tay (Controller tự đọc body); ``examples``: tên -> (mô tả, giá trị)."""
    return {
        "requestBody": {
            "required": True,
            "content": {
                "application/json": {
                    "schema": model.model_json_schema(by_alias=True),
                    "examples": {name: {"summary": summary, "value": value} for name, (summary, value) in examples.items()},
                }
            },
        }
    }


CREATE_EXAMPLES = {
    "hold": (
        "Giữ ghế, thanh toán sau (dùng khi OTP_REQUIRED=true)",
        {"username": "user1", "movieId": 1, "showtimeId": 1, "seats": ["A5", "A6"], "payNow": False},
    ),
    "payNow": (
        "Đặt và thanh toán ngay (chỉ khi OTP_REQUIRED=false)",
        {"username": "user1", "movieId": 1, "showtimeId": 1, "seats": ["A5", "A6"], "paymentMethod": "MOMO"},
    ),
}
UPDATE_EXAMPLES = {"changeSeats": ("Đổi sang ghế B1, B2", {"username": "user1", "seats": ["B1", "B2"]})}
PAY_EXAMPLES = {
    "momoWithOtp": (
        "Thanh toán MOMO kèm mã OTP nhận qua email",
        {"username": "user1", "paymentMethod": "MOMO", "otp": "123456"},
    )
}
OWNER_EXAMPLES = {"owner": ("Chủ đơn (bỏ qua khi đã Authorize bằng token)", {"username": "user1"})}

IDEMPOTENCY_HEADER = {
    "parameters": [
        {
            "name": "Idempotency-Key",
            "in": "header",
            "required": False,
            "description": "Tùy chọn. Gửi lại cùng khóa và cùng nội dung thì nhận lại đúng kết quả lần đầu, không tạo đơn trùng",
            "schema": {"type": "string", "pattern": "^[A-Za-z0-9._:-]{1,64}$"},
        }
    ]
}


def merge(*parts: dict) -> dict:
    out: dict = {}
    for part in parts:
        out.update(part)
    return out


# ------------------------------------------------------------------ hậu xử lý schema
def install_openapi(app: FastAPI) -> None:
    """Bỏ 422 tự sinh và khai báo Bearer JWT cho Swagger UI."""
    generate = app.openapi

    def openapi() -> dict:
        if app.openapi_schema:
            return app.openapi_schema
        schema = generate()
        for path_item in schema.get("paths", {}).values():
            for operation in path_item.values():
                operation.get("responses", {}).pop("422", None)
        components = schema.setdefault("components", {})
        for name in ("HTTPValidationError", "ValidationError"):
            components.get("schemas", {}).pop(name, None)
        components["securitySchemes"] = {
            BEARER_SCHEME: {
                "type": "http",
                "scheme": "bearer",
                "bearerFormat": "JWT",
                "description": "JWT do User Service cấp khi đăng nhập, hoặc payToken của đơn khi quét QR",
            }
        }
        app.openapi_schema = schema
        return schema

    app.openapi = openapi
