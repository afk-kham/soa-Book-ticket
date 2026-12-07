# SOA Cinema — Fix Tracker (Phase 1 & Phase 2 Remediation)

**Branch**: `develop` | **Base commit**: `8c016ad`  
**Nguyên tắc**: Chỉ đánh dấu `DONE` sau khi chạy kiểm chứng thực tế và commit riêng từng task (`fix(<service|area>): <ID> <mô tả>`).

## Baseline (Bước 0)
- `movie`: `23 passed, 2 warnings in 1.25s`
- `showtime`: `32 passed, 2 warnings in 1.67s`
- `user`: `162 passed, 2 warnings in 9.43s`
- `booking`: `323 passed, 3 warnings in 11.52s`
- `payment`: `113 passed, 2 warnings in 3.37s`
- `notification`: `92 passed, 2 warnings in 2.76s`
- Tổng unit tests: **745 passed**
- `node --check` (`admin/js/*.js`, `client/js/*.js`): **OK**

---

## GIAI ĐOẠN 1 — QUICK WINS

### Bảo mật khẩn cấp
| ID | Mô tả | Trạng thái | Bằng chứng kiểm chứng | Commit |
|---|---|---|---|---|
| S1 | Chặn tài khoản `role=ADMIN` nhận token qua `POST /api/login` (trả 403, yêu cầu `/api/admin/login`) | TODO | — | — |
| V1 | `vnpay.py`: sửa regex IPN khớp 3 phần `{booking_id}_{ts}_{hex6}`; đổi `vnpay_orders` sang fail-closed (chỉ nới lỏng khi test) | TODO | — | — |

### Hạ tầng / DB
| ID | Mô tả | Trạng thái | Bằng chứng kiểm chứng | Commit |
|---|---|---|---|---|
| I1 | `payment/Dockerfile`: `init_db && exec uvicorn`; `notification/Dockerfile`: thêm `exec` | TODO | — | — |
| I2 | Bật `PRAGMA journal_mode=WAL` & `busy_timeout=5000` cho `payment` và `showtime` + test pragma | TODO | — | — |
| I3 | `docker-compose.yml`: hardening 6 backend (`no-new-privileges`, `cap_drop: ALL`, mem/cpu, logging rotation, pin ngrok) + tạo `docker-compose.prod.yml` | TODO | — | — |

### Hiệu năng backend
| ID | Mô tả | Trạng thái | Bằng chứng kiểm chứng | Commit |
|---|---|---|---|---|
| P1 | `booking_service`: chạy song song kiểm tra User/Movie/Showtime bằng `asyncio.gather` | TODO | — | — |
| P2 | Gỡ `expire_holds()` khỏi các đường GET nóng; lọc `PENDING` còn hạn trong query, giữ đúng reconcile/sweeper | TODO | — | — |
| P3 | `booking/upstream.py` bật keep-alive hợp lý; `showtime` dùng chung 1 `httpx.AsyncClient` đóng ở shutdown | TODO | — | — |

### UX Client — sửa lỗi hiển nhiên
| ID | Mô tả | Trạng thái | Bằng chứng kiểm chứng | Commit |
|---|---|---|---|---|
| C1 | Định nghĩa `.skel`, `.state`, `.panel`, `.status-*` (dark), `.btn-ghost`, `--cinema-accent`, nền `.hold-countdown-card` | TODO | — | — |
| C2 | Thống nhất màu CTA `.btn-primary` về màu thương hiệu (tương phản >= 4.5:1) & hover thẻ phim | TODO | — | — |
| C3 | Chống FOUC: bỏ `data-bs-theme="dark"` trên `<body>` Client; thêm inline script theme trong `<head>` Client & mọi `admin/*.html` | TODO | — | — |
| C4 | Lưu `payToken` vào `sessionStorage["soa.pt.<bookingId>"]` (xóa khi xong/hết hạn) + xóa `?pt=` khỏi URL | TODO | — | — |
| C5 | Màn `#/pay`: bỏ URL ngrok hard-code; bộ chọn phương thức thật (QR chuyển khoản / VNPAY Sandbox); CTA nổi bật | TODO | — | — |
| C6 | Thống nhất giới hạn số ghế (10) về 1 nguồn config; gỡ lời hứa MoMo/VietQR sai sự thật | TODO | — | — |

### UX Admin
| ID | Mô tả | Trạng thái | Bằng chứng kiểm chứng | Commit |
|---|---|---|---|---|
| A1 | Khai báo `--cinema-surface`, `--side-w: 256px`; nạp font `Be Vietnam Pro` ở toàn bộ trang Admin | TODO | — | — |
| A2 | `Admin.confirmBox()`: focus mặc định nút Hủy; Escape/backdrop gọi `resolve(false)`; khôi phục focus | TODO | — | — |
| A3 | OTP Admin: nút "Gửi lại mã" (cooldown 30s khớp backend), giữ username khi Quay lại | TODO | — | — |
| A4 | Dashboard Admin: phân biệt `data === null` (lỗi kết nối + Thử lại) với mảng rỗng trên tất cả biểu đồ | TODO | — | — |
| A5 | Sidebar mobile Admin: sửa `.sidebar.collapsed .side-foot` thành `display: block` ở `<= 860px` | TODO | — | — |

### UX chung
| ID | Mô tả | Trạng thái | Bằng chứng kiểm chứng | Commit |
|---|---|---|---|---|
| U1 | `AbortController` timeout (10s thường, 20s thanh toán/OTP) + banner offline toàn cục cho Client & Admin | TODO | — | — |
| U2 | Tạm dừng mọi polling khi `document.visibilityState === 'hidden'`, fetch ngay khi hiện lại | TODO | — | — |
| U3 | Khôi phục chỉ báo đồng bộ ghế (`live`/`liveTick`): hiện badge "Dữ liệu có thể đã cũ" + nút làm mới khi poll lỗi | TODO | — | — |

---

## GIAI ĐOẠN 2 — NGẮN HẠN

### RBAC toàn hệ thống
| ID | Mô tả | Trạng thái | Bằng chứng kiểm chứng | Commit |
|---|---|---|---|---|
| S2 | Áp dụng JWT + RBAC cho `user`, `movie`, `showtime`, `notification` + cập nhật Client/Admin/Tests + ma trận RBAC test | TODO | — | — |
| S3 | Fail-closed khi `APP_ENV=production` (bắt buộc `JWT_SECRET>=32B`, `INTERNAL_KEY`, `JWT_REQUIRED=true`, bỏ `demo-token-*`) | TODO | — | — |
| S4 | Giới hạn CORS backend về origin cấu hình qua env (bỏ `*`) | TODO | — | — |
| S5 | Thêm `pip-audit` vào CI; xử lý lỗ hổng High trở lên | TODO | — | — |

### Độ tin cậy & Quan sát
| ID | Mô tả | Trạng thái | Bằng chứng kiểm chứng | Commit |
|---|---|---|---|---|
| R1 | `upstream.py`: retry 1–2 lần có backoff+jitter cho GET idempotent; circuit breaker + bulkhead + fault-injection test | TODO | — | — |
| R2 | `Idempotency-Key` tùy chọn cho `POST /api/booking`; Client gửi key & disable nút submit | TODO | — | — |
| R3 | Notification chạy gửi email nền không chặn thanh toán; OTP lỗi hiện thông báo + nút Thử lại (không bỏ qua OTP) | TODO | — | — |
| R4 | Tách `/health/live` & `/health/ready` (`SELECT 1`) ở 6 service; `admin_2fa.py` forward `X-Request-ID` | TODO | — | — |
| R5 | Log JSON có cấu trúc ở 6 service + `/metrics` Prometheus nhẹ (`orphan_payment_total`, `seat_hold_expired_total`) | TODO | — | — |
| R6 | `ORPHAN_PAYMENT`: ghi bảng audit `orphan_payments` để `find_payment_mismatch.py` và Admin thấy được | TODO | — | — |

### CI/CD & Kiểm thử
| ID | Mô tả | Trạng thái | Bằng chứng kiểm chứng | Commit |
|---|---|---|---|---|
| T1 | CI: `paths` filter theo service/client/admin; build Docker image tag `git-sha`; bỏ `:scaffold` | TODO | — | — |
| T2 | CI job chạy `docker compose` qua Gateway với `JWT_REQUIRED=true` + `INTERNAL_KEY` (smoke + RBAC + `--expect-down` + `test_e2e.py`) | TODO | — | — |
| T3 | E2E Playwright (hoặc script E2E tự động) cho 2 luồng Khách và Admin | TODO | — | — |
| T4 | Script test tranh chấp ghế 50–100 request đồng thời (đúng 1 thắng, còn lại 409, 0 lỗi 5xx DB locked) | TODO | — | — |
| T5 | Thêm coverage report trong CI | TODO | — | — |

### Luồng người dùng
| ID | Mô tả | Trạng thái | Bằng chứng kiểm chứng | Commit |
|---|---|---|---|---|
| F1 | Cho xem sơ đồ ghế khi chưa đăng nhập; chỉ yêu cầu đăng nhập khi bấm "Giữ ghế & thanh toán" | TODO | — | — |
| F2 | Gộp `#/pay` & `#/confirm-pay` (hoặc tự gửi OTP khi vào), resend 30s, email che, đồng hồ giữ ghế rõ | TODO | — | — |
| F3 | Đăng ký: đánh dấu `*` bắt buộc, thêm xác nhận mật khẩu; Đăng xuất hỏi xác nhận khi `_accountDirty` | TODO | — | — |
| F4 | Quên mật khẩu qua OTP email (hoặc ghi rõ ngoài phạm vi nếu không phù hợp) | TODO | — | — |
| F5 | Client `#/my` dùng snapshot thay vì tải toàn bộ `/api/movies` & `/api/showtimes`; Admin phân trang bảng, `payment.html` lọc nhiều tiêu chí, bỏ gọi trùng `/api/showtimes` | TODO | — | — |

### Tiếp cận WCAG 2.2 AA
| ID | Mô tả | Trạng thái | Bằng chứng kiểm chứng | Commit |
|---|---|---|---|---|
| W1 | Tương phản >= 4.5:1 (`--cinema-text-dim` `#94a3b8`, `--cinema-gold` light `#b45309`, `.age-*`) + script kiểm tra | TODO | — | — |
| W2 | Bàn phím: `<tr class="clickable">` tabindex+Enter/Space; bỏ lồng `<button>` trong `<a>`; `:focus-within` overlay; `:focus-visible` | TODO | — | — |
| W3 | Focus trap + trả focus cho modal/drawer Admin; chặn phím mũi tên carousel khi đang nhập input; polling giữ focus | TODO | — | — |
| W4 | `<label for>` tự động trong `openForm()` và các field thiếu; `aria-live="polite"` `#toasts`; 1 `<h1>`/trang; skip-to-content | TODO | — | — |
| W5 | Vùng chạm >= 24×24px (44px mobile): `.soa-search-clear`, indicator hero, ghế 390px | TODO | — | — |

### Responsive & Hiệu năng cảm nhận
| ID | Mô tả | Trạng thái | Bằng chứng kiểm chứng | Commit |
|---|---|---|---|---|
| X1 | Navbar Client `< 640px` gom vào hamburger/offcanvas 1 hàng; sơ đồ ghế 390px không tràn | TODO | — | — |
| X2 | `-webkit-backdrop-filter`, fallback `100vh`, `@media (prefers-reduced-motion)` cho Admin | TODO | — | — |
| X3 | LCP: bỏ `loading="lazy"` + `fetchpriority="high"` slide Hero đầu; lazy backdrop slide sau; lazy YouTube API | TODO | — | — |
| X4 | `defer` + `?v=` cho script Client; lazy-load `regulations.js`, `qr.js`, `barcode.js` | TODO | — | — |
| X5 | Design tokens dùng chung giữa Client/Admin & giảm `!important` trong `admin.css` | TODO | — | — |

### Nội dung, Múi giờ, Tài liệu
| ID | Mô tả | Trạng thái | Bằng chứng kiểm chứng | Commit |
|---|---|---|---|---|
| M1 | Chuẩn hóa Microcopy (xóa CGV, MoMo, 72 byte UTF-8, Paid:/Pending:, băm, Movie Service, xử lý icon social) | TODO | — | — |
| M2 | Chuẩn hóa múi giờ `Asia/Ho_Chi_Minh` (ISO offset backend + `Intl.DateTimeFormat` frontend + test với `TZ=America/New_York`) | TODO | — | — |
| M3 | Đồng bộ tài liệu (`DATABASE_CONTRACT.md`, `README.md`, `services-py/README.md`, `API_CONTRACT.md`, `admin/js/config.js`, tạo `ARCHITECTURE.md`) | TODO | — | — |
| M4 | Viết 3 runbook 1 trang (`ORPHAN_PAYMENT`, backup/restore SQLite, xoay vòng secrets) + script backup SQLite | TODO | — | — |
| M5 | Client/Admin production chỉ gọi qua Gateway (bỏ hardcode `:5001-:5006` ngoài dev) | TODO | — | — |

---

## Phát sinh (nếu có)
*(Chưa có)*
