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
    model_config = ConfigDict(extra="forbid")

    amount: StrictInt | None = Field(
        default=None,
        ge=-9223372036854775808,
        le=9223372036854775807,
        description="Số tiền nguyên VND",
    )
    method: StrictStr | None = Field(default=None, min_length=1, max_length=100)
    status: Literal["PAID", "FAILED"] | None = None

    @field_validator("method")
    @classmethod
    def normalize_method(cls, value: str | None) -> str | None:
        if value is None or not value.strip():
            raise ValueError("method là bắt buộc")
        return value.strip().upper()

    @field_validator("status", mode="before")
    @classmethod
    def normalize_status(cls, value: str | None) -> str | None:
        if not isinstance(value, str):
            raise ValueError("status phải là PAID hoặc FAILED")
        normalized = value.strip().upper()
        if normalized not in {"PAID", "FAILED"}:
            raise ValueError("status phải là PAID hoặc FAILED")
        return normalized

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


class PaymentListEnvelope(BaseModel):
    status: Literal["success"]
    data: list[PaymentResponse]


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
