# Runbook: Xử lý ORPHAN_PAYMENT (Thanh toán lẻ / Lệch tiền)

**Mức độ:** Cao (P1 — ảnh hưởng tài chính) | **Service liên quan:** `booking`, `payment`

## 1. Dấu hiệu nhận biết
- Metric `orphan_payment_total` tại `GET /metrics` (Booking `:5004`) tăng lên.
- Log Booking xuất hiện dòng JSON mức `ERROR` chứa `"ORPHAN_PAYMENT bookingId=... amount=... tx=..."`.
- Cảnh báo đỏ trên trang **Admin → Đặt vé** (`GET /api/booking/orphans`) hoặc lệnh CLI:
  ```bash
  python services-py/booking/tools/find_payment_mismatch.py --token "<ADMIN_JWT>"
  ```

## 2. Nguyên nhân gốc thường gặp
1. Khách thanh toán ở cổng ngoài (VNPAY Sandbox / QR) đúng lúc đơn `PENDING` hết hạn 10 phút và bị sweeper chuyển `CANCELLED`.
2. Phản hồi `POST /api/payment` timeout nên Booking đánh dấu `CANCELLED`, nhưng Payment đã commit giao dịch `PAID`.

## 3. Quy trình xử lý (5 bước)
1. **Cô lập & lấy chứng từ:** Lấy `rid`, `bookingId`, `transactionId`, `paidAmount` từ `GET /api/booking/orphans` (qua Gateway với Admin JWT).
2. **Đối chiếu 2 phía:**
   - Kiểm tra trạng thái đơn: `GET /api/booking/{bookingId}` (xác nhận `status == CANCELLED`, ghế đã nhả).
   - Kiểm tra giao dịch Payment: `GET /api/payment?bookingId={bookingId}` (xác nhận có bản ghi `PAID` và số tiền thực thu).
3. **Kiểm tra ghế suất chiếu hiện tại:** `GET /api/booking/seats?showtimeId={showtimeId}`.
   - **Nếu ghế vẫn trống và khách muốn giữ vé:** Hướng dẫn khách đặt đơn mới hoặc hỗ trợ tạo lại đơn và cấn trừ thủ công theo biên nhận giao dịch.
   - **Nếu ghế đã có người khác đặt hoặc suất đã chiếu:** Thực hiện **hoàn tiền (refund)** trên cổng thanh toán / chuyển khoản đối soát cho khách hàng.
4. **Cập nhật trạng thái xử lý:** Ghi nhận mã hoàn tiền/biên bản vào bảng `orphan_payments` (`status = 'RESOLVED'`) theo quy trình kế toán nội bộ (chạy qua tài khoản vận hành, không xóa bản ghi audit).
5. **Xác nhận sau xử lý:** Chạy lại `find_payment_mismatch.py` và kiểm tra cảnh báo trên Admin.
