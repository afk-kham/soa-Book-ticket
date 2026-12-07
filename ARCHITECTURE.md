# ARCHITECTURE — Kiến trúc hệ thống SOA Cinema

## 1. Tổng quan kiến trúc (6 Microservices + API Gateway)

SOA Cinema được xây dựng theo kiến trúc hướng dịch vụ (SOA / Microservices) với 6 dịch vụ Python/FastAPI độc lập, mỗi dịch vụ sở hữu một CSDL SQLite riêng (WAL mode), giao tiếp hoàn toàn qua HTTP/JSON và đi qua API Gateway (Nginx):

```mermaid
flowchart LR
    Client["Client SPA (:8080 / Gateway)"] --> GW["API Gateway (Nginx :8000)\nRate limit · X-Request-ID · Block internal routes"]
    Admin["Admin Portal (:8081)"] --> GW

    GW --> Movie["Movie Service (:5001)\nmovie.db"]
    GW --> Showtime["Showtime Service (:5002)\nshowtime.db"]
    GW --> User["User Service (:5003)\nuser.db"]
    GW --> Booking["Booking Service (:5004)\nOrchestrator · booking.db"]
    GW --> Payment["Payment Service (:5005)\npayment.db"]
    GW --> Notify["Notification Service (:5006)\nnotification.db"]

    Showtime -->|GET /api/movies/:id| Movie
    User -->|POST /api/notify/otp (2FA & Reset)| Notify
    Booking -->|asyncio.gather: User/Movie/Showtime| User
    Booking --> Movie
    Booking --> Showtime
    Booking -->|OTP / Pay / VNPAY / Reconcile| Payment
    Booking -->|Email Confirm / OTP (best-effort)| Notify
```

## 2. Ranh giới dịch vụ & Quyền sở hữu dữ liệu
- **Database-per-Service**: Mỗi service gắn 1 Docker volume SQLite riêng (`PRAGMA journal_mode=WAL`, `PRAGMA busy_timeout=5000`), tuyệt đối không chia sẻ file `.db` và không có `FOREIGN KEY` xuyên service.
- **Kiến trúc phân lớp 3 tầng trong mỗi service**: `api/ (Router) → controllers/ → services/ → repositories/ → db/ (SQLite)`.
- **Orchestrator duy nhất**: `Booking Service` điều phối luồng đặt vé (xác thực song song User/Movie/Showtime bằng `asyncio.gather`, giữ ghế nguyên tử bằng `BEGIN IMMEDIATE`, thanh toán có `pay_lock_until`, đối soát 3 trạng thái `COVERED / UNPAID / UNKNOWN`, gửi thông báo best-effort).

## 3. Độ tin cậy & Chịu lỗi (Resilience)
- **Timeout, Retry, Circuit Breaker & Bulkhead**: `booking/app/services/upstream.py` giữ kết nối keep-alive, giới hạn đồng thời theo từng service (`asyncio.Semaphore`), chỉ retry 1–2 lần có exponential backoff + jitter cho `GET` idempotent, và ngắt mạch tạm thời khi upstream liên tục lỗi 5xx/timeout.
- **Idempotency**: Cả `POST /api/booking` và `POST /api/payment` hỗ trợ header `Idempotency-Key` chống gửi trùng khi mạng chậm / double-click.
- **An toàn tiền tệ & Audit**:
  - Tranh chấp ghế đồng thời (60+ request) được tuần tự hóa bằng `BEGIN IMMEDIATE` → đúng 1 đơn thắng (`201`), phần còn lại `409 SEAT_TAKEN`, 0 lỗi `5xx`.
  - Đơn `CANCELLED` nhưng phát hiện `PAID` ở Payment được ghi vào bảng `orphan_payments` + tăng bộ đếm `orphan_payment_total` tại `/metrics` + hiển thị cảnh báo đỏ trên Admin.
- **Bất đồng bộ SMTP**: Khi bật `NOTIFY_ASYNC=true`, `Notification Service` đẩy gửi email xác nhận vào `BackgroundTasks` để không chặn luồng thanh toán.

## 4. Bảo mật (Defense-in-Depth)
- **Tách biệt hoàn toàn Client & Admin**: Tài khoản `ADMIN` bị chặn (`403`) ở `POST /api/login` thường và bắt buộc đăng nhập qua `POST /api/admin/login` + xác thực OTP email 6 chữ số (`/api/admin/login/verify`).
- **RBAC toàn hệ thống**: JWT HS256 (`JWT_REQUIRED=true`) kiểm tra vai trò `USER` / `ADMIN` trên cả 6 service; giao tiếp nội bộ giữa các service dùng `X-Internal-Key` (Nginx Gateway tự xóa header `X-Internal-Key` từ client ngoài và chặn trực tiếp các endpoint nội bộ).
- **Fail-closed khi `APP_ENV=production`**: Khởi động sẽ từ chối chạy nếu thiếu `JWT_SECRET` (≥ 32 byte), thiếu `INTERNAL_KEY`, hoặc tắt `JWT_REQUIRED`; vô hiệu hóa hoàn toàn `demo-token-*`.
- **VNPAY Sandbox**: Ký `HMAC-SHA512`, khớp regex `vnp_TxnRef` 3 phần (`{booking_id}_{ts}_{hex6}`) và xác minh fail-closed với bảng `vnpay_orders`.

## 5. Quan sát (Observability) & Múi giờ
- **Structured JSON Logging + Correlation ID**: Mọi request đều có `X-Request-ID` chuyển tiếp qua tất cả 6 service; log xuất JSON 1 dòng gồm `timestamp (+07:00)`, `level`, `service`, `rid`, `method`, `path`, `status`, `latency_ms` (không ghi body/query/OTP/mật khẩu).
- **Probes & Metrics**: `/health/live`, `/health/ready` (`SELECT 1`), và `/metrics` (Prometheus text format ở Booking).
- **Múi giờ chuẩn**: `Asia/Ho_Chi_Minh` (`+07:00`) xuyên suốt backend và frontend (`Intl.DateTimeFormat`).

## 6. Tài liệu liên quan
- Hợp đồng API: [`API_CONTRACT.md`](API_CONTRACT.md)
- Hợp đồng CSDL: [`DATABASE_CONTRACT.md`](DATABASE_CONTRACT.md)
- Sổ tay vận hành (Runbooks): [`docs/runbooks/`](docs/runbooks/)
