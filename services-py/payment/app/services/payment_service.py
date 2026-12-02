"""Logic nghiệp vụ Payment. Không biết HTTP và không viết SQL."""
from datetime import datetime, timezone

from app.entities import PaymentTransaction
from app.repositories import (
    create_transaction,
    delete_transaction,
    get_transaction,
    has_other_paid_transaction,
    list_transactions,
    update_transaction,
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


def update_payment(
    transaction_id: int, updates: dict[str, int | str]
) -> PaymentTransaction:
    transaction = get_payment(transaction_id)
    updated = {
        "amount": updates.get("amount", transaction.amount),
        "method": updates.get("method", transaction.method),
        "status": updates.get("status", transaction.status),
    }
    if updated["status"] == "PAID" and (
        updated["amount"] <= 0 or updated["method"] not in ALLOWED_METHODS
    ):
        raise ServiceError(
            400,
            "VALIDATION_ERROR",
            "Giao dịch PAID cần amount dương và method được hỗ trợ",
        )
    if updated["status"] == "PAID" and has_other_paid_transaction(
        transaction.booking_id, transaction_id
    ):
        raise ServiceError(
            409,
            "ALREADY_PAID",
            f"Đơn #{transaction.booking_id} đã được thanh toán",
        )
    saved = update_transaction(transaction_id, updates)
    if saved is None:
        raise ServiceError(404, "NOT_FOUND", "Không tìm thấy giao dịch")
    return saved


def delete_payment(transaction_id: int) -> PaymentTransaction:
    transaction = delete_transaction(transaction_id)
    if transaction is None:
        raise ServiceError(404, "NOT_FOUND", "Không tìm thấy giao dịch")
    return transaction
