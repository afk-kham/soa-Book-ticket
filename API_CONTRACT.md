# API_CONTRACT — Hợp đồng API chung của 6 service

> **Đây là nguồn sự thật duy nhất.** Mọi service, trang Admin và Client phải theo file này.
> Muốn đổi hợp đồng: tạo Pull Request sửa chính file này, được cả nhóm đồng ý rồi mới sửa code.

## 1. Quy ước chung

| Mục | Quy định |
|---|---|
| Định dạng | JSON UTF-8, `Content-Type: application/json; charset=utf-8` |
| Tên trường JSON | **camelCase** (`movieId`, `createdAt`). Cột DB vẫn là snake_case — service tự chuyển. |
| Thời gian | Chuỗi `"YYYY-MM-DD HH:MM:SS"` theo `Asia/Ho_Chi_Minh` (Showtime, Booking). Payment/Notification trả ISO-8601 UTC (`2026-10-01T10:01:00Z`). Client/Admin chuẩn hóa và định dạng bằng `Intl.DateTimeFormat(..., { timeZone: "Asia/Ho_Chi_Minh" })`. |
| Tiền | Số nguyên VND (`90000`), không dùng số thực. |
| CORS | Whitelist theo biến môi trường `CORS_ORIGINS` (mặc định dev cho phép `localhost:8000/8080/8081`). `OPTIONS` → **204**. |
| Cổng | Movie 5001 · Showtime 5002 · User 5003 · Booking 5004 · Payment 5005 · Notification 5006 · Gateway 8000 · Client 8080 · Admin 8081 |
| Biến môi trường | `PORT`, `DB_PATH`, `APP_ENV`, `APP_TIMEZONE`, `JWT_REQUIRED`, `JWT_SECRET`, `INTERNAL_KEY`, `CORS_ORIGINS`. Không hard-code. |

### Envelope thành công
```json
{ "status": "success", "data": { } }
```
`data` là object (một đối tượng) hoặc mảng (danh sách). Danh sách rỗng là `"data": []`, **không** phải lỗi 404.

### Envelope lỗi
```json
{ "status": "error", "code": "SEAT_TAKEN", "message": "Ghế đã có người đặt: A1" }
```
`message` đọc được bằng tiếng Việt; `code` để chương trình xử lý. **Không** đưa stack trace / lỗi SQL vào `message`.

### Mã HTTP
| Mã | Khi nào |
|---|---|
| 200 | Đọc/sửa/xóa thành công |
| 201 | Tạo mới thành công (kể cả Payment `FAILED` và Booking `CANCELLED`: giao dịch/đơn đã được ghi nhận) |
| 204 | Chỉ cho `OPTIONS` |
| 400 | Dữ liệu sai (`VALIDATION_ERROR`) hoặc tham chiếu sai (`MOVIE_NOT_FOUND` khi tạo suất chiếu) |
| 401 | Sai tên đăng nhập/mật khẩu (`UNAUTHORIZED`) |
| 404 | Không có tài nguyên (`NOT_FOUND`, `USER_NOT_FOUND`, `MOVIE_NOT_FOUND`, `SHOWTIME_NOT_FOUND`) |
| 405 | Sai phương thức (`METHOD_NOT_ALLOWED`) |
| 409 | Xung đột: `SEAT_TAKEN`, `CONFLICT` (trùng username), `ALREADY_PAID` |
| 413 | Body quá lớn |
| 500 | Lỗi nội bộ (`INTERNAL_ERROR`) |
| 502 / 503 | Service gọi service khác phản hồi lỗi / không với tới được (`*_SERVICE_ERROR`, `*_SERVICE_UNAVAILABLE`) |

## 2. Movie Service — `:5001`
| Method | Đường dẫn | Mô tả |
|---|---|---|
| GET | `/api/movies` | Danh sách phim |
| GET | `/api/movies/{id}` | Chi tiết |
| POST | `/api/movies` | Thêm `{title, genre, duration, poster}` → 201 |
| PUT | `/api/movies/{id}` | Sửa (đủ 4 trường) |
| DELETE | `/api/movies/{id}` | Xóa |

Phim: `{ "id": 1, "title": "Avengers: Endgame", "genre": "Hành động", "duration": 181, "poster": "poster1.jpg", "createdAt": "2026-10-01 09:00:00" }`

## 3. Showtime Service — `:5002`
| Method | Đường dẫn | Mô tả |
|---|---|---|
| GET | `/api/showtimes` | Danh sách; lọc `?movieId=1`, `?upcoming=1` (chỉ suất chưa bắt đầu). Mỗi lần gọi, service tự xếp lịch cho các ngày trong `AUTO_SCHEDULE_DAYS` (mặc định 7) **chưa có suất nào** — không đụng suất đã có. |
| GET | `/api/showtimes/{id}` | Chi tiết |
| POST | `/api/showtimes` | Thêm `{movieId, cinema, room, time, price}` → 201. Showtime gọi `GET {Movie}/api/movies/{movieId}` để kiểm tra phim có thật. |
| PUT | `/api/showtimes/{id}` | Sửa một phần (chỉ gửi trường cần đổi) |
| DELETE | `/api/showtimes/{id}` | Xóa |
| GET | `/health` | `{"service":"showtime-service","port":5002}` |

Suất chiếu: `{ "id": 1, "movieId": 1, "cinema": "CGV Vincom", "room": "P1", "time": "2026-10-10 18:00:00", "price": 90000 }`
Tên cũ `movie_id` (query và body) vẫn được nhận để tương thích, nhưng **response luôn là `movieId`**.

## 4. User/Auth Service — `:5003`
| Method | Đường dẫn | Mô tả |
|---|---|---|
| POST | `/api/register` | `{username, password, email?}` → 201 · trùng username → **409** |
| POST | `/api/login` | `{username, password}` → `{id, username, role, token}` · sai → 401 |
| GET | `/api/users` | Danh sách (không có mật khẩu); `?username=x` tìm một người (Booking dùng) |
| GET | `/api/users/{id}` | Chi tiết |
| POST | `/api/users` | Admin tạo người dùng `{username, password, email?, role?}` (`role` ∈ `USER`/`ADMIN`, mặc định `USER`) → 201 · trùng → 409 |
| PUT \| PATCH | `/api/users/{id}` | Sửa một phần `{username?, password?, email?, role?}` → 200 (`email` rỗng/null = xóa email; mật khẩu băm lại BCrypt) · không có → 404 · trùng username → 409 |
| DELETE | `/api/users/{id}` | Xóa → 200 `{id, deleted: true}` · không có → 404 |

Không được xóa hoặc hạ quyền **quản trị viên cuối cùng** → 409 `CONFLICT`. Xóa người dùng không xóa đơn/nhật ký ở service khác (chúng lưu `username` riêng).

`token` ở giữa kỳ là token demo (`demo-token-<username>`). Cuối kỳ: JWT ký bằng **một** `JWT_SECRET` chung; Booking đọc `sub` từ token thay vì tin `username` trong body.
Mật khẩu băm BCrypt; `passwordHash` **không bao giờ** xuất hiện trong response.

## 5. Booking Service — `:5004` (điều phối)
| Method | Đường dẫn | Mô tả |
|---|---|---|
| POST | `/api/booking` | Đặt vé (xem dưới) → 201 |
| POST | `/api/booking/{id}/pay` | Thanh toán đơn đang giữ ghế `{username, paymentMethod}` → 200. Đối soát Payment 3 trạng thái trước khi thu tiền (`COVERED` → chốt `PAID` không thu lại, kể cả khi bật OTP). Thất bại / Payment tạm sập: đơn **vẫn PENDING** để thử lại. Đang có giao dịch thanh toán chạy → 409 `PAYMENT_IN_PROGRESS`; tiền thu lệch → 409 `PAYMENT_AMOUNT_MISMATCH`; suất đã bắt đầu (chưa trả tiền) → 400 `SHOWTIME_CLOSED`; đã trả → 409 `ALREADY_PAID`; đã hủy/hết hạn → 409 `BOOKING_CANCELLED`; không phải chủ đơn → 403 `FORBIDDEN`. |
| POST | `/api/booking/{id}/cancel` | Hủy đơn đang giữ ghế `{username}` → 200 (nhả ghế). Đối soát Payment trước khi hủy: đã trả → 409 `PAID_NOT_CANCELLABLE`; Payment sập → 503 `PAYMENT_SERVICE_UNAVAILABLE`. |
| POST | `/api/booking/{id}/otp` | Xin mã OTP xác nhận thanh toán `{username}` → 200 `{bookingId, channel, maskedEmail, expiresInSeconds, delivery}` (`delivery` ∈ `SENT`/`SIMULATED`; `devOtp` chỉ có khi `OTP_DEBUG=true`). Mã gửi qua **email** của chủ đơn. Chỉ đơn `PENDING`; gửi lại quá sớm → 429 `OTP_TOO_SOON`; tài khoản chưa có email → 400 `EMAIL_REQUIRED`. |
| GET | `/api/booking` | Danh sách; lọc `?username=&status=&showtimeId=` |
| GET | `/api/booking/{id}` | Chi tiết |
| PUT | `/api/booking/{id}` | Đổi ghế của đơn đang giữ `{username, seats}` → 200. Giá = đơn giá cũ × số ghế mới, hạn giữ ghế không đổi. Đơn đang thanh toán → 409 `PAYMENT_IN_PROGRESS`; đã trả → 409 `ALREADY_PAID`; đã hủy/hết hạn → 409 `BOOKING_CANCELLED`; ghế mới đã có người giữ → 409 `SEAT_TAKEN`. |
| DELETE | `/api/booking/{id}?username=` | Xóa đơn → 200 (trả đơn vừa xóa). Đơn `PAID` chỉ cho phép `ADMIN` khi `JWT_REQUIRED=true` (khách hoặc khi tắt JWT → 409 `PAID_NOT_DELETABLE`). Đơn đang thanh toán → 409 `PAYMENT_IN_PROGRESS`; không phải chủ đơn → 403 `FORBIDDEN`. |
| GET | `/api/booking/seats?showtimeId=1` | Ghế đang bị giữ (PENDING/PAID) — Client vẽ sơ đồ ghế |
| GET | `/api/booking/availability?showtimeIds=1,2,3` | `[{showtimeId, taken}]` — số ghế đã bị giữ của nhiều suất (Client hiện "còn N ghế") |
| GET | `/health` | Kiểm tra sống (có ping DB) |

**Request**
```json
{ "username": "user1", "movieId": 1, "showtimeId": 1, "seats": ["A5", "A6"], "paymentMethod": "MOMO" }
```
Ghế dạng `^[A-F](10|[1-9])$` (hàng A–F, số 1–10, không có số 0 ở đầu; tự chuẩn hóa chữ thường thành chữ hoa), 1–10 ghế, không trùng. `paymentMethod` mặc định `MOMO`.
**OTP thanh toán:** khi `OTP_REQUIRED=true`, `/pay` phải kèm `"otp": "<6 số>"` và `payNow:true` bị từ chối (400 `OTP_REQUIRED`) — luồng là giữ ghế → `/otp` → `/pay`. Mã sai/hết hạn/bị khóa trả 400 `OTP_INVALID` / 400 `OTP_EXPIRED` / 429 `OTP_LOCKED` và **đơn vẫn `PENDING`** để nhập lại. VNPAY không cần OTP (cổng VNPAY tự xác thực).
`"payNow": false` → chỉ **giữ ghế**: trả đơn `PENDING` kèm `expiresAt` (= `createdAt` + `HOLD_MINUTES`, mặc định 10 phút), chưa gọi Payment; người dùng thanh toán qua `/pay`. Quá hạn, Booking đối soát Payment 3 trạng thái: `COVERED` → chốt `PAID`, `UNPAID` → `CANCELLED` (nhả ghế), `UNKNOWN` (Payment sập) → hoãn sang lần quét sau.
Suất chiếu đã bắt đầu → 400 `SHOWTIME_CLOSED` (áp dụng cả khi đặt mới và khi `POST /pay` cho đơn chưa trả tiền).
Giá **luôn lấy từ Showtime**; Booking không tin giá do client gửi.

**Response 201**
```json
{ "status": "success", "data": {
  "id": 4, "movieId": 1, "showtimeId": 1, "username": "user1", "seats": ["A5","A6"],
  "totalPrice": 180000, "status": "PAID", "createdAt": "2026-10-06 10:00:00",
  "expiresAt": null,
  "movieTitle": "Mai", "movieGenre": "Tâm lý", "unitPrice": 90000,
  "cinema": "CGV Vincom", "room": "P1", "showTime": "2026-10-10 18:00:00",
  "payment": { "status": "PAID", "method": "MOMO", "transactionId": "665f..." },
  "notification": "SENT" } }
```
`status` ∈ `PENDING | PAID | CANCELLED`. `notification` ∈ `SENT | FAILED | SKIPPED` (SKIPPED khi thanh toán thất bại hoặc chỉ giữ ghế).
Mọi đơn (kể cả `GET`) có thêm `expiresAt` (hạn giữ ghế của đơn `PENDING`, `null` với đơn khác) và 6 trường làm giàu dữ liệu (`movieTitle`, `movieGenre` từ Movie Service; `unitPrice`, `cinema`, `room`, `showTime` từ Showtime Service; `null` với đơn dữ liệu cũ).

## 6. Payment Service — `:5005`
| Method | Đường dẫn | Mô tả |
|---|---|---|
| POST | `/api/payment` | `{bookingId, amount, method}` (`method` ∈ `BANK_TRANSFER`, `MOMO`, `VNPAY`, `CASH`) → 201 `{id, bookingId, amount, method, status, paidAt}`. `status` = `PAID` hoặc `FAILED` (vẫn lưu). Đơn đã `PAID` mà gọi lại → **409 `ALREADY_PAID`**. Thêm `otp` (bắt buộc khi `OTP_REQUIRED=true`): thiếu → 400 `OTP_REQUIRED`; sai → 400 `OTP_INVALID`; hết hạn → 400 `OTP_EXPIRED`; sai quá số lần → 429 `OTP_LOCKED`. Mã dùng một lần. Header tùy chọn `Idempotency-Key`: gửi lại cùng khóa + cùng nội dung → trả lại kết quả cũ (`Idempotency-Replayed: true`), cùng khóa khác nội dung → 409 `IDEMPOTENCY_KEY_REUSED`. |
| POST | `/api/payment/otp` | **Nội bộ (Booking gọi)** `{bookingId}` → 201 `{bookingId, otp, ttlSeconds}`. Sinh OTP 6 số (lưu băm có muối, hiệu lực `OTP_TTL_SECONDS`=300, tối đa `OTP_MAX_ATTEMPTS`=5 lần sai, gửi lại cách nhau `OTP_RESEND_SECONDS`=30 → 429 `OTP_TOO_SOON`). |
| GET | `/api/payment` | Danh sách; lọc `?bookingId=` |
| GET | `/api/payment/vnpay/ipn` | Webhook IPN server-to-server từ VNPAY (`vnp_*` + `vnp_SecureHash`), trả JSON phẳng `{"RspCode","Message"}` (`00`/`02`/`97`/`99`) |
| GET | `/health` | Kiểm tra sống |

## 7. Notification Service — `:5006`
| Method | Đường dẫn | Mô tả |
|---|---|---|
| POST | `/api/notify/otp` | **Nội bộ (Booking gọi)** `{username, bookingId, email, otp, ttlSeconds?}` → 200 `{notificationId, ..., deliveryStatus}`. Gửi mã OTP qua email; nhật ký chỉ ghi "đã gửi OTP" (**không lưu mã**). |
| POST | `/api/notify` | `{username, bookingId, channel, email?}` → `{notificationId, bookingId, username, channel, deliveryStatus, message, sentAt}`. Gửi giả lập, có ghi log. Có `email` (và SMTP đã cấu hình) thì gửi **email thật**; `deliveryStatus` = `SENT` (email thật) hoặc `SIMULATED`. Lỗi SMTP: từ chối địa chỉ → 400 `EMAIL_REJECTED`, xác thực/SMTP → 502 `EMAIL_PROVIDER_ERROR`, kết nối/timeout → 503 `EMAIL_PROVIDER_UNAVAILABLE`. |
| GET | `/api/notify/logs` | Danh sách nhật ký gửi (mới nhất trước). Hỗ trợ lọc `?bookingId=&username=&channel=` |
| POST | `/api/notify/logs` | `{username, bookingId, channel, message?}` → Tạo bản ghi nhật ký thông báo mới |
| GET | `/api/notify/logs/{id}` | Chi tiết một bản ghi nhật ký thông báo theo ID |
| PUT / PATCH | `/api/notify/logs/{id}` | `{username?, bookingId?, channel?, message?}` → Cập nhật bản ghi nhật ký thông báo |
| DELETE | `/api/notify/logs/{id}` | Xóa một bản ghi nhật ký thông báo theo ID |

## 8. Thay đổi hợp đồng
## 8. Bảo mật RBAC, Vận hành & Các endpoint mở rộng
- **RBAC toàn hệ thống (khi `JWT_REQUIRED=true`)**:
  - `Movie` / `Showtime`: `GET` công khai; `POST/PUT/DELETE` chỉ `ADMIN`.
  - `User`: `POST /api/register`, `POST /api/login` (chặn `ADMIN` trả `403`), `POST /api/admin/login`, `POST /api/admin/login/verify`, `POST /api/password-reset/request`, `POST /api/password-reset/confirm` công khai; `GET/PUT /api/users/{id}` cho chính chủ hoặc `ADMIN`; `GET /api/users`, `POST /api/users`, `DELETE /api/users/{id}` chỉ `ADMIN` (hoặc `X-Internal-Key` nội bộ).
  - `Booking`: `GET /api/booking/seats` & `GET /api/booking/availability` công khai; `POST /api/booking` (hỗ trợ header `Idempotency-Key`), `POST /api/booking/{id}/otp`, `POST /api/booking/{id}/pay`, `POST /api/booking/{id}/vnpay`, `POST /api/booking/{id}/cancel` cho chủ đơn hoặc `ADMIN`; `GET /api/booking/orphans` chỉ `ADMIN`.
  - `Payment` & `Notification`: endpoint ghi nội bộ (`POST /api/payment`, `POST /api/payment/otp`, `POST /api/notify`, `POST /api/notify/otp`) bị Nginx chặn từ ngoài và yêu cầu `X-Internal-Key` (hoặc `ADMIN`); `GET /api/payment`, `GET /api/notify/logs` yêu cầu `ADMIN` (hoặc `X-Internal-Key`).
- **Luồng liên service bổ sung**: `User Service → Notification Service` (`POST /api/notify/otp` kèm `X-Internal-Key` & `X-Request-ID`) cho đăng nhập 2FA Admin và quên mật khẩu khách hàng.
- **Sức khỏe & Quan sát**: Cả 6 service có `/health/live` (liveness) và `/health/ready` (readiness, ping `SELECT 1`); Booking có `/metrics` (Prometheus text: `orphan_payment_total`, `seat_hold_expired_total`).

Sửa file này → PR → ít nhất **2 thành viên** (gồm người sở hữu service bị ảnh hưởng) duyệt → cập nhật `CHANGELOG.md`.
