# DATABASE_CONTRACT — Mỗi service một CSDL SQLite riêng (WAL Mode)

**Nguyên tắc vàng:** CSDL thuộc về đúng **một** service (Database-per-Service). Không service nào được đọc/ghi trực tiếp file `.db` của service khác, không dùng khóa ngoại (`FOREIGN KEY`) xuyên service. Cần dữ liệu của service khác → **gọi HTTP API**.

| Service | File SQLite (trong volume riêng) | Chế độ | Các bảng chính | Người sở hữu |
|---|---|---|---|---|
| Movie | `movie.db` | SQLite WAL (`busy_timeout=5000`) | `movies` | TV1 |
| Showtime | `showtime.db` | SQLite WAL (`busy_timeout=5000`) | `showtimes` | TV2 |
| User | `user.db` | SQLite WAL (`busy_timeout=5000`) | `users`, `admin_2fa_challenges` | TV3 |
| Booking | `booking.db` | SQLite WAL (`busy_timeout=5000`) | `bookings`, `booking_idempotency_keys`, `orphan_payments` | TV4 |
| Payment | `payment.db` | SQLite WAL (`busy_timeout=5000`) | `transactions`, `idempotency_keys`, `payment_otps`, `vnpay_orders` | TV5 |
| Notification | `notification.db` | SQLite WAL (`busy_timeout=5000`) | `notification_logs` | TV6 |

> Mỗi container chạy đúng **1 tiến trình Uvicorn** và gắn 1 Docker volume riêng (`movie-data`, `showtime-data`, `user-data`, `booking-data`, `payment-data`, `notification-data`). Không mount chéo volume.

## Tham chiếu logic (không phải khóa ngoại)
- `showtimes.movie_id` → id của phim trong Movie Service. Showtime xác thực bằng `GET /api/movies/{id}`.
- `bookings.movie_id`, `bookings.showtime_id`, `bookings.username` → Movie / Showtime / User. Booking xác thực song song bằng HTTP API (`asyncio.gather`) trước khi giữ ghế.
- `transactions.booking_id` và `notification_logs.booking_id` → `bookings.id`. Hai service này chỉ lưu mã đơn, không đọc `booking.db`.

## Khởi tạo schema & dữ liệu mẫu
- Mỗi service khởi tạo schema idempotent qua `python -m app.db.init_db [--seed]` (`CREATE TABLE IF NOT EXISTS`, `INSERT OR IGNORE`).
- Tài khoản mẫu (chỉ lưu băm BCrypt trong `password_hash`, không bao giờ trả mật khẩu ra API):
  - `admin / Admin@123` (role `ADMIN`, bắt buộc đăng nhập qua `/api/admin/login` + OTP email)
  - `user1 / User@123`, `user2 / User@123` (role `USER`)

## Ràng buộc nghiệp vụ & an toàn giao dịch
- **Booking**: `status ∈ PENDING | PAID | CANCELLED`; `seats` lưu dạng `"A1,A2"`; `total_price` số nguyên VND. Giữ ghế dùng `BEGIN IMMEDIATE` đảm bảo 60+ request tranh chấp cùng 1 ghế chỉ có đúng 1 đơn thắng (`201`), còn lại `409 SEAT_TAKEN`.
- **Payment**: `status ∈ PAID | FAILED`; `Idempotency-Key` chống trừ tiền kép; `vnpay_orders` đối soát fail-closed theo `txn_ref` 3 phần `{booking_id}_{ts}_{hex6}`.
- **Audit đối soát**: Đơn `CANCELLED` nhưng phát hiện giao dịch `PAID` ở Payment sẽ được ghi vào bảng `orphan_payments` (và xuất chỉ số `orphan_payment_total` tại `/metrics`).
- **Múi giờ**: Mọi nghiệp vụ suất chiếu, giữ ghế, hiển thị Client/Admin chuẩn hóa theo `Asia/Ho_Chi_Minh` (`+07:00`).
- **Sao lưu**: Dùng `scripts/backup-sqlite.ps1` hoặc `scripts/backup-sqlite.sh` (`sqlite3 .backup` an toàn cho WAL, không copy thô file `.db` khi đang ghi).
