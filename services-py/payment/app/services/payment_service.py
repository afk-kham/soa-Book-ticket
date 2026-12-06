"""Logic nghiệp vụ Payment. Không biết HTTP và không viết SQL."""
from datetime import datetime, timezone
import time

from app.entities import PaymentTransaction
from app.repositories import (
    create_transaction,
    delete_failed_transaction,
    get_transaction,
    list_transactions,
    update_failed_transaction,
)


ALLOWED_METHODS = {"BANK_TRANSFER", "MOMO", "VNPAY", "CASH"}


class ServiceError(Exception):
    def __init__(self, status_code: int, code: str, message: str):
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message


def _utc_now_z() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def create_payment(booking_id: int, amount: int, method: str) -> PaymentTransaction:
    normalized_method = method.strip().upper()
    status = "PAID" if amount > 0 and normalized_method in ALLOWED_METHODS else "FAILED"
    transaction = PaymentTransaction(
        id=0,
        booking_id=booking_id,
        amount=amount,
        method=normalized_method,
        status=status,
        paid_at=_utc_now_z(),
    )
    stored, already_paid = create_transaction(transaction)
    if already_paid or stored is None:
        raise ServiceError(409, "ALREADY_PAID", f"Đơn #{booking_id} đã được thanh toán")
    return stored


def get_payments(booking_id: int | None = None) -> list[PaymentTransaction]:
    return list_transactions(booking_id)


def get_payment(transaction_id: int) -> PaymentTransaction:
    transaction = get_transaction(transaction_id)
    if transaction is None:
        raise ServiceError(404, "NOT_FOUND", "Không tìm thấy giao dịch")
    return transaction


def _mutation_error(reason: str) -> ServiceError:
    messages = {
        "PAID": "Giao dịch đã thanh toán không thể sửa hoặc xóa",
        "VNPAY": "Giao dịch VNPAY không thể sửa hoặc xóa",
        "OTP": "Đơn đang có OTP hiệu lực, không thể sửa hoặc xóa giao dịch",
        "IDEMPOTENCY": "Giao dịch đã gắn với Idempotency-Key, không thể sửa hoặc xóa",
    }
    return ServiceError(
        409,
        "PAYMENT_NOT_MUTABLE",
        messages.get(reason, "Giao dịch không thể sửa hoặc xóa"),
    )


def update_payment(
    transaction_id: int, updates: dict[str, int | str]
) -> PaymentTransaction:
    get_payment(transaction_id)
    if updates.get("method", "").upper() == "VNPAY":
        raise ServiceError(
            409,
            "PAYMENT_NOT_MUTABLE",
            "Không thể đổi phương thức giao dịch sang VNPAY",
        )
    transaction, blocked = update_failed_transaction(
        transaction_id, updates, int(time.time())
    )
    if blocked:
        raise _mutation_error(blocked)
    if transaction is None:
        raise ServiceError(404, "NOT_FOUND", "Không tìm thấy giao dịch")
    return transaction


def delete_payment(transaction_id: int) -> PaymentTransaction:
    transaction, blocked = delete_failed_transaction(
        transaction_id, int(time.time())
    )
    if blocked:
        raise _mutation_error(blocked)
    if transaction is None:
        raise ServiceError(404, "NOT_FOUND", "Không tìm thấy giao dịch")
    return transaction
