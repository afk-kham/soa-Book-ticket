"""Pydantic schemas cho request/response Payment API."""
from typing import Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StrictInt,
    StrictStr,
    field_validator,
    model_validator,
)


class PaymentCreateRequest(BaseModel):
    model_config = ConfigDict(extra="ignore", populate_by_name=True)

    bookingId: StrictInt = Field(gt=0, le=9223372036854775807)
    amount: StrictInt = Field(ge=-9223372036854775808, le=9223372036854775807)
    method: StrictStr = Field(min_length=1, max_length=100)
    otp: StrictStr | None = Field(default=None, max_length=12)

    @field_validator("method")
    @classmethod
    def validate_method(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("method là bắt buộc")
        return value.strip()


class PaymentResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    bookingId: int
    amount: int
    method: str
    status: Literal["PAID", "FAILED"]
    paidAt: str


class PaymentUpdateRequest(BaseModel):
    """Cho phép sửa có chọn lọc giao dịch FAILED."""

    model_config = ConfigDict(extra="forbid")

    amount: StrictInt | None = Field(
        default=None,
        ge=-9223372036854775808,
        le=9223372036854775807,
        description="Số tiền nguyên VND",
    )
    method: StrictStr | None = Field(default=None, min_length=1, max_length=100)

    @field_validator("method")
    @classmethod
    def normalize_method(cls, value: str | None) -> str | None:
        if value is None or not value.strip():
            raise ValueError("method không được để trống")
        return value.strip().upper()

    @model_validator(mode="after")
    def require_mutable_field(self):
        if not self.model_fields_set:
            raise ValueError("Cần cung cấp ít nhất một trường để cập nhật")
        if any(getattr(self, field) is None for field in self.model_fields_set):
            raise ValueError("Trường cập nhật không được để trống")
        return self


class PaymentEnvelope(BaseModel):
    status: Literal["success"]
    data: PaymentResponse


class PaymentDeleteData(BaseModel):
    id: str
    deleted: Literal[True]


class PaymentDeleteEnvelope(BaseModel):
    status: Literal["success"]
    data: PaymentDeleteData


class ErrorEnvelope(BaseModel):
    status: Literal["error"]
    code: str
    message: str


class VnpayCreateRequest(BaseModel):
    model_config = ConfigDict(extra="ignore")

    bookingId: StrictInt = Field(gt=0, le=9223372036854775807)
    amount: StrictInt = Field(gt=0, le=2000000000)
    # Hạn giữ ghế của đơn (trường expiresAt Booking trả về); link VNPAY không được sống lâu hơn
    expiresAt: StrictStr | None = Field(default=None, max_length=40)


class OtpCreateRequest(BaseModel):
    model_config = ConfigDict(extra="ignore")

    bookingId: StrictInt = Field(gt=0, le=9223372036854775807)
