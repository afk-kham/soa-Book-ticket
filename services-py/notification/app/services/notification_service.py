"""Nghiệp vụ Notification: kiểm tra dữ liệu, sinh nội dung, điều phối repository/sender.

Không biết HTTP (chỉ ném ApiError) và không viết SQL. Thông báo lỗi giữ nguyên như mã Go cũ.
"""
import html
import logging
import re
import smtplib
from datetime import datetime, timezone

from app.core.errors import ApiError
from app.entities.notification_log import NotificationLog
from app.repositories.notification_repository import NotificationRepository
from app.schemas.notification import CreateLogRequest, NotifyRequest, OtpNotifyRequest, UpdateLogRequest
from app.services.sender import SENT, ConsoleSender, DeliverySender

logger = logging.getLogger("notification")

MAX_BOOKING_ID = 2147483647
CHANNELS = ("EMAIL",)
_STORE_ERRORS = {
    "ghi": "Không thể lưu nhật ký thông báo",
    "đọc": "Không thể đọc nhật ký thông báo",
    "sửa": "Không thể cập nhật nhật ký thông báo",
    "xóa": "Không thể xóa nhật ký thông báo",
}


EMAIL_RE = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")
OTP_RE = re.compile(r"[0-9]{4,8}")


_METHOD_LABELS = {
    "BANK_TRANSFER": "QR chuyển khoản",
    "VNPAY": "VNPAY Sandbox",
    "MOMO": "Ví MOMO",
    "CASH": "Tiền mặt",
}


def _format_show_time(raw: str | None) -> str | None:
    if not raw or not raw.strip():
        return None
    s = raw.strip()
    try:
        dt = datetime.fromisoformat(s.replace(" ", "T"))
        return dt.strftime("%H:%M · %d/%m/%Y")
    except ValueError:
        return s


def _format_vnd(amount: int | None) -> str | None:
    if amount is None:
        return None
    return f"{amount:,}".replace(",", ".") + " đ"


def build_confirmation_email(req: NotifyRequest, username: str) -> tuple[str, str, str]:
    """Tạo tiêu đề, nội dung văn bản và HTML trang trọng cho email xác nhận đặt vé."""
    subject = f"SOA Cinema - Xác nhận đặt vé thành công #{req.booking_id}"
    rows: list[tuple[str, str]] = [("Mã đặt vé", f"#{req.booking_id}")]
    if req.movie_title and req.movie_title.strip():
        rows.append(("Phim", req.movie_title.strip()))
    if req.cinema and req.cinema.strip():
        rows.append(("Rạp chiếu", req.cinema.strip()))
    if req.room and req.room.strip():
        room_txt = req.room.strip()
        rows.append(("Phòng chiếu", room_txt if room_txt.lower().startswith("phòng") else f"Phòng {room_txt}"))
    show_fmt = _format_show_time(req.show_time)
    if show_fmt:
        rows.append(("Suất chiếu", show_fmt))
    if req.seats:
        seats_clean = [s.strip() for s in req.seats if s and s.strip()]
        if seats_clean:
            rows.append(("Ghế đã chọn", ", ".join(seats_clean)))
    if req.payment_method and req.payment_method.strip():
        key = req.payment_method.strip().upper()
        rows.append(("Phương thức thanh toán", _METHOD_LABELS.get(key, req.payment_method.strip())))
    if req.transaction_id and req.transaction_id.strip():
        rows.append(("Mã giao dịch", req.transaction_id.strip()))
    total_fmt = _format_vnd(req.total_price)
    if total_fmt:
        rows.append(("Tổng thanh toán", total_fmt))
    rows.append(("Trạng thái", "Đã xác nhận thanh toán"))

    lines = "\n".join(f"- {label}: {value}" for label, value in rows)
    plain_body = (
        f"Kính chào Quý khách {username},\n\n"
        f"SOA Cinema trân trọng xác nhận Quý khách đã đặt vé và thanh toán thành công "
        f"cho đơn #{req.booking_id}.\n\n"
        f"THÔNG TIN VÉ ĐIỆN TỬ\n"
        f"----------------------------------------\n"
        f"{lines}\n"
        f"----------------------------------------\n\n"
        f"Lưu ý khi đến rạp:\n"
        f"- Quý khách vui lòng có mặt trước giờ chiếu ít nhất 15 phút để làm thủ tục soát vé.\n"
        f"- Xuất trình mã đặt vé #{req.booking_id} hoặc vé điện tử trong mục \"Vé của tôi\" tại quầy soát vé.\n"
        f"- Mọi thắc mắc hoặc cần hỗ trợ, vui lòng liên hệ hotro@soacinema.vn.\n\n"
        f"Trân trọng cảm ơn Quý khách đã đồng hành cùng SOA Cinema!\n"
        f"Hệ thống Rạp chiếu phim SOA Cinema"
    )

    safe_user = html.escape(username)
    table_rows_html = "".join(
        '<tr>'
        f'<td style="padding:10px 14px;border-bottom:1px solid #e2e8f0;color:#475569;font-size:14px;width:42%;">{html.escape(label)}</td>'
        f'<td style="padding:10px 14px;border-bottom:1px solid #e2e8f0;color:#0f172a;font-size:14px;'
        f'font-weight:{"700" if label in ("Mã đặt vé", "Tổng thanh toán", "Ghế đã chọn", "Phim") else "600"};'
        f'text-align:right;">{html.escape(value)}</td>'
        '</tr>'
        for label, value in rows
    )
    html_body = (
        '<!DOCTYPE html><html><body style="margin:0;padding:24px 12px;background:#f1f5f9;'
        'font-family:Segoe UI,Arial,sans-serif;color:#0f172a;line-height:1.6;">'
        '<table role="presentation" cellpadding="0" cellspacing="0" width="100%" '
        'style="max-width:600px;margin:0 auto;background:#ffffff;border-radius:14px;'
        'overflow:hidden;border:1px solid #cbd5e1;box-shadow:0 8px 24px rgba(15,23,42,0.08);">'
        '<tr><td style="background:#0f172a;padding:22px 26px;">'
        '<table role="presentation" width="100%" cellpadding="0" cellspacing="0"><tr>'
        '<td style="color:#f5b301;font-size:20px;font-weight:800;letter-spacing:-0.01em;">SOA <span style="color:#ffffff;">Cinema</span></td>'
        '<td style="text-align:right;"><span style="display:inline-block;padding:4px 10px;border-radius:999px;'
        'background:rgba(16,185,129,0.18);color:#34d399;font-size:11px;font-weight:700;letter-spacing:0.04em;">'
        'ĐẶT VÉ THÀNH CÔNG</span></td>'
        '</tr></table>'
        '</td></tr>'
        '<tr><td style="padding:26px;">'
        f'<p style="margin:0 0 12px;font-size:15px;">Kính chào Quý khách <strong>{safe_user}</strong>,</p>'
        f'<p style="margin:0 0 20px;color:#334155;font-size:14px;">SOA Cinema trân trọng xác nhận Quý khách đã đặt vé và thanh toán thành công cho đơn <strong>#{req.booking_id}</strong>. Dưới đây là thông tin chi tiết vé điện tử của Quý khách:</p>'
        '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" '
        'style="border:1px solid #cbd5e1;border-radius:10px;border-collapse:separate;overflow:hidden;margin-bottom:20px;background:#f8fafc;">'
        f'{table_rows_html}'
        '</table>'
        '<div style="background:#fffbeb;border:1px solid #fde68a;border-radius:10px;padding:14px 16px;margin-bottom:22px;">'
        '<div style="font-size:13px;font-weight:700;color:#92400e;margin-bottom:6px;">Lưu ý khi đến rạp</div>'
        '<ul style="margin:0;padding-left:18px;font-size:13px;color:#78350f;">'
        '<li>Quý khách vui lòng có mặt trước giờ chiếu ít nhất <strong>15 phút</strong> để làm thủ tục soát vé.</li>'
        f'<li>Xuất trình mã đặt vé <strong>#{req.booking_id}</strong> hoặc vé điện tử trong mục <em>Vé của tôi</em> tại quầy soát vé.</li>'
        '</ul>'
        '</div>'
        '<p style="margin:0 0 6px;font-size:14px;color:#334155;">Trân trọng cảm ơn Quý khách đã tin tưởng và lựa chọn dịch vụ tại SOA Cinema. Chúc Quý khách có những phút giây thưởng thức điện ảnh trọn vẹn!</p>'
        '<p style="margin:0;font-size:14px;font-weight:700;color:#0f172a;">Hệ thống Rạp chiếu phim SOA Cinema</p>'
        '</td></tr>'
        '<tr><td style="background:#f8fafc;padding:16px 26px;border-top:1px solid #e2e8f0;font-size:12px;color:#64748b;">'
        'Email được gửi tự động từ hệ thống SOA Cinema · Hỗ trợ khách hàng: '
        '<a href="mailto:hotro@soacinema.vn" style="color:#b45309;text-decoration:none;font-weight:600;">hotro@soacinema.vn</a>'
        '</td></tr>'
        '</table></body></html>'
    )
    return subject, plain_body, html_body


def compose_message(booking_id: int) -> str:
    return f"Đặt vé thành công cho đơn #{booking_id}"


def now_utc() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")



def _check_booking_id(booking_id: int) -> None:
    if booking_id <= 0 or booking_id > MAX_BOOKING_ID:
        raise ApiError(400, "bookingId phải là số nguyên dương")


def _check_channel(channel: str) -> None:
    if channel not in CHANNELS:
        raise ApiError(400, "Hệ thống chỉ hỗ trợ thông báo qua EMAIL", "UNSUPPORTED_CHANNEL")


class NotificationService:
    def __init__(self, repo: NotificationRepository | None = None, sender: DeliverySender | None = None):
        self.repo = repo or NotificationRepository()
        self.sender = sender or DeliverySender()

    def _store(self, action: str, fn, *args):
        """Gọi repository; lỗi CSDL được ghi log nội bộ và đổi thành 500 (không lộ chi tiết SQL)."""
        try:
            return fn(*args)
        except Exception:
            logger.exception("Thao tác CSDL '%s' thất bại", action)
            raise ApiError(500, _STORE_ERRORS[action])

    # POST /api/notify
    def notify(self, req: NotifyRequest) -> NotificationLog:
        username, channel = req.username.strip(), req.channel.strip().upper()
        _check_booking_id(req.booking_id)
        if username == "" or len(username) > 50:
            raise ApiError(400, "username phải có từ 1 đến 50 ký tự Unicode")
        _check_channel(channel)
        email = (req.email or "").strip()
        if email and (len(email) > 100 or not EMAIL_RE.fullmatch(email)):
            raise ApiError(400, "email không hợp lệ")
        n = NotificationLog(0, req.booking_id, username, channel, compose_message(req.booking_id), now_utc())
        subject, body, html_body = build_confirmation_email(req, username)
        n.delivery = self._deliver(n, email, subject, body, html_body=html_body)
        n.id = self._store("ghi", self.repo.insert, n.booking_id, n.username, n.channel, n.message, n.sent_at)
        return n

    def prepare_notify(self, req: NotifyRequest) -> tuple[NotificationLog, tuple | None]:
        """R3: Ghi log xác nhận ngay và trả tham số gửi email nền để không chặn đường thanh toán."""
        username, channel = req.username.strip(), req.channel.strip().upper()
        _check_booking_id(req.booking_id)
        if username == "" or len(username) > 50:
            raise ApiError(400, "username phải có từ 1 đến 50 ký tự Unicode")
        _check_channel(channel)
        email = (req.email or "").strip()
        if email and (len(email) > 100 or not EMAIL_RE.fullmatch(email)):
            raise ApiError(400, "email không hợp lệ")
        n = NotificationLog(0, req.booking_id, username, channel, compose_message(req.booking_id), now_utc())
        n.delivery = SENT if email else "SIMULATED"
        n.id = self._store("ghi", self.repo.insert, n.booking_id, n.username, n.channel, n.message, n.sent_at)
        subject, body, html_body = build_confirmation_email(req, username)
        mail_args = (n, email, subject, body, html_body) if email else None
        return n, mail_args

    def deliver_background(self, n: NotificationLog, email: str, subject: str, body: str, html_body: str | None = None) -> None:
        try:
            self._deliver(n, email, subject, body, html_body=html_body)
        except Exception:
            logger.exception("Gửi email xác nhận nền thất bại cho bookingId=%d", n.booking_id)

    # POST /api/notify/otp
    def send_otp(self, req: OtpNotifyRequest) -> NotificationLog:
        """Gửi mã OTP thanh toán qua email. Nhật ký KHÔNG lưu mã (chỉ ghi đã gửi)."""
        username, email, otp = req.username.strip(), req.email.strip(), req.otp.strip()
        _check_booking_id(req.booking_id)
        if username == "" or len(username) > 50:
            raise ApiError(400, "username phải có từ 1 đến 50 ký tự Unicode")
        if not email or len(email) > 100 or not EMAIL_RE.fullmatch(email):
            raise ApiError(400, "email không hợp lệ")
        if not OTP_RE.fullmatch(otp):
            raise ApiError(400, "otp phải gồm 4 đến 8 chữ số")
        if not 30 <= req.ttl_seconds <= 3600:
            raise ApiError(400, "ttlSeconds phải từ 30 đến 3600")
        is_admin_2fa = (req.purpose or "").strip().upper() == "ADMIN_LOGIN"
        log_msg = (
            f"Đã gửi mã OTP 2FA đăng nhập quản trị cho {username}"
            if is_admin_2fa
            else f"Đã gửi mã OTP xác nhận thanh toán cho đơn #{req.booking_id}"
        )
        purpose_label = (
            "Đăng nhập trang Quản trị viên (2FA)"
            if is_admin_2fa
            else f"Xác nhận thanh toán đơn đặt vé #{req.booking_id}"
        )
        subject = (
            "SOA Cinema - Mã xác thực 2FA Quản trị viên"
            if is_admin_2fa
            else f"Mã xác thực (OTP) SOA Cinema - Đơn #{req.booking_id}"
        )
        n = NotificationLog(0, req.booking_id, username, "EMAIL", log_msg, now_utc())
        spaced_otp = " ".join(otp)
        body = (
            f"Xin chào {username},\n\n"
            f"Mã OTP của bạn:\n\n"
            f"{spaced_otp}\n\n"
            f"Dùng cho: {purpose_label}\n"
            f"Mã có hiệu lực {req.ttl_seconds} giây ({req.ttl_seconds // 60} phút) và chỉ dùng được một lần.\n\n"
            f"SOA Cinema không bao giờ hỏi mã OTP qua điện thoại hay chat. "
            f"Không chia sẻ mã này với bất kỳ ai, kể cả người tự xưng là nhân viên rạp.\n\n"
            f"Nếu bạn không thực hiện thao tác này, hãy bỏ qua email và đổi mật khẩu tài khoản ngay.\n\n"
            f"SOA Cinema (ứng dụng đặt vé xem phim)"
        )
        safe_user = html.escape(username)
        safe_otp_spaced = html.escape(spaced_otp)
        safe_purpose = html.escape(purpose_label)
        html_body = (
            '<!DOCTYPE html><html><body style="margin:0;padding:24px;background:#ffffff;'
            'font-family:Segoe UI,Arial,sans-serif;color:#111827;line-height:1.6;">'
            '<div style="max-width:600px;">'
            f'<p style="margin:0 0 16px;">Xin chào {safe_user},</p>'
            '<p style="margin:0 0 12px;">Mã OTP của bạn:</p>'
            f'<div style="margin:8px 0 20px;font-size:32px;font-weight:700;letter-spacing:4px;color:#0f172a;font-family:Segoe UI,Arial,sans-serif;">{safe_otp_spaced}</div>'
            f'<p style="margin:0 0 4px;">Dùng cho: <strong>{safe_purpose}</strong></p>'
            f'<p style="margin:0 0 16px;">Mã có hiệu lực {req.ttl_seconds} giây và chỉ dùng được một lần.</p>'
            '<p style="margin:0 0 16px;color:#b91c1c;">'
            '<strong>SOA Cinema không bao giờ hỏi mã OTP qua điện thoại hay chat.</strong> '
            'Không chia sẻ mã này với bất kỳ ai, kể cả người tự xưng là nhân viên rạp.'
            '</p>'
            '<p style="margin:0 0 20px;">Nếu bạn không thực hiện thao tác này, hãy bỏ qua email và đổi mật khẩu tài khoản ngay.</p>'
            '<p style="margin:0;font-size:12px;color:#6b7280;">SOA Cinema (ứng dụng đặt vé xem phim)</p>'
            '</div></body></html>'
        )
        n.delivery = self._deliver(
            n,
            email,
            subject,
            body,
            html_body=html_body,
        )
        if n.delivery != SENT:  # chỉ ở chế độ giả lập: in mã ra log để demo/kiểm thử (không lưu DB)
            logger.info("SIMULATED OTP bookingId=%d email=%s otp=%s", req.booking_id, email, otp)
        n.id = self._store("ghi", self.repo.insert, n.booking_id, n.username, n.channel, n.message, n.sent_at)
        return n

    def _deliver(self, n: NotificationLog, email: str, subject: str, body: str, html_body: str | None = None) -> str:
        try:
            return self.sender.deliver(n, email or None, subject, body, html_body)
        except (smtplib.SMTPRecipientsRefused, smtplib.SMTPSenderRefused):
            logger.exception("Địa chỉ email bị từ chối khi gửi thông báo")
            raise ApiError(400, "Địa chỉ email không hợp lệ hoặc bị máy chủ từ chối", "EMAIL_REJECTED")
        except smtplib.SMTPAuthenticationError:
            logger.exception("Xác thực máy chủ gửi email thất bại")
            raise ApiError(502, "Dịch vụ gửi email tạm thời gặp sự cố xác thực", "EMAIL_PROVIDER_ERROR")
        except smtplib.SMTPException:
            logger.exception("Máy chủ gửi email trả lỗi")
            raise ApiError(502, "Dịch vụ gửi email tạm thời gặp sự cố", "EMAIL_PROVIDER_ERROR")
        except (TimeoutError, OSError):
            logger.exception("Không kết nối được tới máy chủ gửi email")
            raise ApiError(
                503,
                "Không thể kết nối tới dịch vụ gửi email, vui lòng thử lại sau",
                "EMAIL_PROVIDER_UNAVAILABLE",
            )
        except Exception:
            logger.exception("Gửi thông báo thất bại")
            raise ApiError(500, "Không thể xử lý thông báo")

    # GET /api/notify/logs
    def list_logs(self, booking_id: str | None, username: str | None, channel: str | None) -> list[NotificationLog]:
        bid = None
        if booking_id not in (None, ""):
            if not re.fullmatch(r"[0-9]+", booking_id) or not 0 < int(booking_id) <= MAX_BOOKING_ID:
                raise ApiError(400, "bookingId phải là số nguyên dương")
            bid = int(booking_id)
        ch = (channel or "").strip().upper()
        if ch and ch not in CHANNELS:
            raise ApiError(400, "Hệ thống chỉ hỗ trợ thông báo qua EMAIL", "UNSUPPORTED_CHANNEL")
        return self._store("đọc", self.repo.list, bid, (username or "").strip(), ch)

    # GET /api/notify/logs/{id}
    def get_log(self, log_id: int) -> NotificationLog:
        n = self._store("đọc", self.repo.get, log_id)
        if n is None:
            raise ApiError(404, "Không tìm thấy nhật ký thông báo")
        return n

    # POST /api/notify/logs
    def create_log(self, req: CreateLogRequest) -> NotificationLog:
        username, message, channel = req.username.strip(), req.message.strip(), req.channel.strip().upper()

        _check_booking_id(req.booking_id)
        _check_channel(channel)
        if username == "" or len(username) > 50:
            raise ApiError(400, "username phải có từ 1 đến 50 ký tự Unicode")
        if message == "":
            message = compose_message(req.booking_id)
        elif len(message) > 255:
            raise ApiError(400, "message tối đa 255 ký tự")

        n = NotificationLog(0, req.booking_id, username, channel, message, now_utc())
        n.id = self._store("ghi", self.repo.insert, n.booking_id, n.username, n.channel, n.message, n.sent_at)
        return n

    # PUT|PATCH /api/notify/logs/{id}
    def update_log(self, log_id: int, req: UpdateLogRequest) -> NotificationLog:
        username, message = req.username, req.message
        if username is not None:
            username = username.strip()
            if username == "" or len(username) > 50:
                raise ApiError(400, "Người nhận không được để trống và tối đa 50 ký tự")
        channel = None
        if req.channel is not None:
            channel = req.channel.strip().upper()
            _check_channel(channel)

        existing = None
        if message is not None:
            existing = self._store("đọc", self.repo.get, log_id)
            if existing is None:
                raise ApiError(404, "Không tìm thấy nhật ký thông báo để cập nhật")

        if req.booking_id is not None:
            _check_booking_id(req.booking_id)

        if message is not None:
            message = message.strip()
            if existing is not None and existing.booking_id == 0:  # nhật ký thử nghiệm cũ giữ tiền tố
                message = message.removeprefix("[Thử nghiệm] ")
                if message == "" or len(message) > 242:
                    raise ApiError(400, "Nội dung thử nghiệm phải có tối đa 242 ký tự")
                message = "[Thử nghiệm] " + message
            if message == "" or len(message) > 255:
                raise ApiError(400, "message không được rỗng và tối đa 255 ký tự")

        fields = {k: v for k, v in (("username", username), ("channel", channel), ("message", message),
                                    ("booking_id", req.booking_id)) if v is not None}
        updated = self._store("sửa", self.repo.update, log_id, fields)
        if updated is None:
            raise ApiError(404, "Không tìm thấy nhật ký thông báo để cập nhật")
        return updated

    # DELETE /api/notify/logs/{id}
    def delete_log(self, log_id: int) -> None:
        if not self._store("xóa", self.repo.delete, log_id):
            raise ApiError(404, "Không tìm thấy nhật ký thông báo để xóa")

    # GET /api/notify/logs/find?keyword=
    def find_key_word(self, keyword: str) -> list[NotificationLog]:
        keyword = keyword.strip()
        if keyword == "":
            raise ApiError(400, "Từ khóa tìm kiếm không được để trống")
        return self._store("đọc", self.repo.find_key_word, keyword)
