"""Pydantic request/response (camelCase theo API_CONTRACT §7).

Request: trường lạ bị từ chối (extra=forbid); kiểu nghiêm ngặt để "1" hay 1.5 không lọt vào bookingId.
Trường vắng mặt nhận giá trị rỗng/0 để thông báo lỗi do service quyết định (giữ hành vi code cũ).
"""
from pydantic import BaseModel, ConfigDict, Field, StrictInt, StrictStr

from app.entities.notification_log import NotificationLog


class _Request(BaseModel):
    model_config = ConfigDict(extra="forbid", populate_by_name=False)


class NotifyRequest(_Request):
    username: StrictStr = ""
    booking_id: StrictInt = Field(0, alias="bookingId")
    channel: StrictStr = ""
    email: StrictStr | None = None  # tùy chọn: có SMTP thì gửi email thật tới địa chỉ này
    movie_title: StrictStr | None = Field(None, alias="movieTitle")
    cinema: StrictStr | None = None
    room: StrictStr | None = None
    show_time: StrictStr | None = Field(None, alias="showTime")
    seats: list[StrictStr] | None = None
    total_price: StrictInt | None = Field(None, alias="totalPrice")
    payment_method: StrictStr | None = Field(None, alias="paymentMethod")
    transaction_id: StrictStr | None = Field(None, alias="transactionId")


class OtpNotifyRequest(_Request):
    username: StrictStr = ""
    booking_id: StrictInt = Field(0, alias="bookingId")
    email: StrictStr = ""
    otp: StrictStr = ""
    ttl_seconds: StrictInt = Field(300, alias="ttlSeconds")
    purpose: StrictStr | None = None


class CreateLogRequest(_Request):
    username: StrictStr = ""
    booking_id: StrictInt = Field(0, alias="bookingId")
    channel: StrictStr = ""
    message: StrictStr = ""


class UpdateLogRequest(_Request):
    username: StrictStr | None = None
    booking_id: StrictInt | None = Field(None, alias="bookingId")
    channel: StrictStr | None = None
    message: StrictStr | None = None


def log_to_dict(n: NotificationLog) -> dict:
    return {"id": n.id, "bookingId": n.booking_id, "username": n.username,
            "channel": n.channel, "message": n.message, "sentAt": n.sent_at}


def notify_to_dict(n: NotificationLog) -> dict:
    return {"notificationId": n.id, "bookingId": n.booking_id, "username": n.username,
            "channel": n.channel, "deliveryStatus": n.delivery, "message": n.message, "sentAt": n.sent_at}
