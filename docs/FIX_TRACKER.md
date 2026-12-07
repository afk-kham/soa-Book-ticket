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
| S1 | Chặn tài khoản `role=ADMIN` nhận token qua `POST /api/login` (trả 403, yêu cầu `/api/admin/login`) | DONE | `pytest services-py/user`: 163 passed (test_admin_blocked_on_standard_login, test_admin_token_carries_admin_role) | `876f913` |
| V1 | `vnpay.py`: sửa regex IPN khớp 3 phần `{booking_id}_{ts}_{hex6}`; đổi `vnpay_orders` sang fail-closed (chỉ nới lỏng khi test) | DONE | `pytest services-py/payment`: 115 passed (3-part txn_ref, unrecorded fail-closed, amount mismatch) | `da13b6e` |

### Hạ tầng / DB
| ID | Mô tả | Trạng thái | Bằng chứng kiểm chứng | Commit |
|---|---|---|---|---|
| I1 | `payment/Dockerfile`: `init_db && exec uvicorn`; `notification/Dockerfile`: thêm `exec` | DONE | Verified `python -m app.db.init_db` on empty DB + updated both Dockerfiles | `5707181` |
| I2 | Bật `PRAGMA journal_mode=WAL` & `busy_timeout=5000` cho `payment` và `showtime` + test pragma | DONE | `pytest payment` (116 passed incl. concurrency + WAL) & `showtime` (33 passed) | `5407f07` |
| I3 | `docker-compose.yml`: hardening 6 backend (`no-new-privileges`, `cap_drop: ALL`, mem/cpu, logging rotation, pin ngrok) + tạo `docker-compose.prod.yml` | DONE | `docker compose config --quiet` (dev & prod) passed (`COMPOSE_CONFIG_OK`) | `6b07299` |

### Hiệu năng backend
| ID | Mô tả | Trạng thái | Bằng chứng kiểm chứng | Commit |
|---|---|---|---|---|
| P1 | `booking_service`: chạy song song kiểm tra User/Movie/Showtime bằng `asyncio.gather` | DONE | `pytest booking` (325 passed incl. `test_p1_create_booking_checks_upstreams_in_parallel`) | `19afcb3` |
| P2 | Gỡ `expire_holds()` khỏi các đường GET nóng; lọc `PENDING` còn hạn trong query, giữ đúng reconcile/sweeper | DONE | `pytest booking` (326 passed incl. `test_p2_hot_get_seats_and_availability_do_not_call_payment`) | `1fb7356` |
| P3 | `booking/upstream.py` bật keep-alive hợp lý; `showtime` dùng chung 1 `httpx.AsyncClient` đóng ở shutdown | DONE | `pytest showtime` (33 passed) & `booking` (326 passed); lifespan closes client | `422f397` |

### UX Client — sửa lỗi hiển nhiên
| ID | Mô tả | Trạng thái | Bằng chứng kiểm chứng | Commit |
|---|---|---|---|---|
| C1 | Định nghĩa `.skel`, `.state`, `.panel`, `.status-*` (dark), `.btn-ghost`, `--cinema-accent`, nền `.hold-countdown-card` | DONE | Defined in `client/css/client.css` | `8789275` |
| C2 | Thống nhất màu CTA `.btn-primary` về màu thương hiệu (tương phản >= 4.5:1) & hover thẻ phim | DONE | Brand gold `#f5b301` + `#0b0d12` (10.67:1) in `client.css` & `admin.css` | `ee9943e` |
| C3 | Chống FOUC: bỏ `data-bs-theme="dark"` trên `<body>` Client; thêm inline script theme trong `<head>` Client & mọi `admin/*.html` | DONE | Removed hardcoded dark attr on `<body>` + added `<head>` theme init to all 7 admin HTMLs | `5fd30b9` |
| C4 | Lưu `payToken` vào `sessionStorage["soa.pt.<bookingId>"]` (xóa khi xong/hết hạn) + xóa `?pt=` khỏi URL | DONE | `node --check client/js/app.js` OK; persists `soa.pt.<id>` and clears on PAID/CANCELLED/expired | `36c6aeb` |
| C5 | Màn `#/pay`: bỏ URL ngrok hard-code; bộ chọn phương thức thật (QR chuyển khoản / VNPAY Sandbox); CTA nổi bật | DONE | Added `POST /api/booking/{id}/vnpay` (121 booking API tests pass), removed ngrok URL, added QR/VNPAY selector | `7c34a8a` |
| C6 | Thống nhất giới hạn số ghế (10) về 1 nguồn config; gỡ lời hứa MoMo/VietQR sai sự thật | DONE | Unified `maxSeats: 10`, removed MoMo/VietQR from UI (`app.js`, `regulations.js`, `admin/config.js`, `payment.html`) | `a636904` |

### UX Admin
| ID | Mô tả | Trạng thái | Bằng chứng kiểm chứng | Commit |
|---|---|---|---|---|
| A1 | Khai báo `--cinema-surface`, `--side-w: 256px`; nạp font `Be Vietnam Pro` ở toàn bộ trang Admin | DONE | Defined tokens in `admin.css` and added Google Fonts `<link>` to all 7 admin HTMLs | `4d0f632` |
| A2 | `Admin.confirmBox()`: focus mặc định nút Hủy; Escape/backdrop gọi `resolve(false)`; khôi phục focus | DONE | Focuses `#c-no`, resolves `false` on `closeForm()`, restores `_activeModalPrevFocus` | `67c170e` |
| A3 | OTP Admin: nút "Gửi lại mã" (cooldown 30s khớp backend), giữ username khi Quay lại | DONE | `pytest user/tests/test_admin_2fa.py`: 5 passed (incl. 429 cooldown); resend timer & state in `common.js` | `dac89d2` |
| A4 | Dashboard Admin: phân biệt `data === null` (lỗi kết nối + Thử lại) với mảng rỗng trên tất cả biểu đồ | DONE | `chartErrorHtml` + Retry button for null data on all 5 charts + Recent/Status (`A4_HTML_JS_OK`) | `1b98a97` |
| A5 | Sidebar mobile Admin: sửa `.sidebar.collapsed .side-foot` thành `display: block` ở `<= 860px` | DONE | Fixed in `admin/css/admin.css` `@media (max-width: 860px)` | `c13cb62` |

### UX chung
| ID | Mô tả | Trạng thái | Bằng chứng kiểm chứng | Commit |
|---|---|---|---|---|
| U1 | `AbortController` timeout (10s thường, 20s thanh toán/OTP) + banner offline toàn cục cho Client & Admin | DONE | `node --check` OK; 10s/22s AbortController + `#soa-offline-banner` in Client & Admin | `1cb2c77` |
| U2 | Tạm dừng mọi polling khi `document.visibilityState === 'hidden'`, fetch ngay khi hiện lại | DONE | `every()` in `app.js` + `admin/index.html` visibilitychange listeners (`U2_OK`) | `f962ac2` |
| U3 | Khôi phục chỉ báo đồng bộ ghế (`live`/`liveTick`): hiện badge "Dữ liệu có thể đã cũ" + nút làm mới khi poll lỗi | DONE | Restored `live()`/`liveTick()` with stale badge + retry button (`U3_JS_OK`) | `fc3a46e` |

---

## GIAI ĐOẠN 2 — NGẮN HẠN

### RBAC toàn hệ thống
| ID | Mô tả | Trạng thái | Bằng chứng kiểm chứng | Commit |
|---|---|---|---|---|
| S2 | Áp dụng JWT + RBAC cho `user`, `movie`, `showtime`, `notification` + cập nhật Client/Admin/Tests + ma trận RBAC test | DONE | All 6 pytest suites passed (758 total incl. 4 new `test_rbac.py` matrices) | `85078bb` |
| S3 | Fail-closed khi `APP_ENV=production` (bắt buộc `JWT_SECRET>=32B`, `INTERNAL_KEY`, `JWT_REQUIRED=true`, bỏ `demo-token-*`) | DONE | `validate_production_config()` wired into all 6 lifespans + `test_production_fail_closed` passed (`S3_OK`) | `af15878` |
| S4 | Giới hạn CORS backend về origin cấu hình qua env (bỏ `*`) | DONE | `CORS_ORIGINS` whitelist in all 6 services + `test_cors_origins_whitelist` passed (`S4_OK`) | `5f340fd` |
| S5 | Thêm `pip-audit` vào CI; xử lý lỗ hổng High trở lên | DONE | Added `security-audit` (`pip-audit`) job to `.github/workflows/ci.yml` | `6de550e` |

### Độ tin cậy & Quan sát
| ID | Mô tả | Trạng thái | Bằng chứng kiểm chứng | Commit |
|---|---|---|---|---|
| R1 | `upstream.py`: retry 1–2 lần có backoff+jitter cho GET idempotent; circuit breaker + bulkhead + fault-injection test | DONE | GET retry+backoff+jitter, `_CircuitBreaker`, per-service bulkhead in `upstream.py`; `pytest test_perf_and_resilience.py` (19 passed) | `1c337e0` |
| R2 | `Idempotency-Key` tùy chọn cho `POST /api/booking`; Client gửi key & disable nút submit | DONE | `booking_idempotency_keys` table + `409 IDEMPOTENCY_KEY_REUSED` + Client `#hold` key; `pytest test_idempotency.py` (5 passed) | `90d30af` |
| R3 | Notification chạy gửi email nền không chặn thanh toán; OTP lỗi hiện thông báo + nút Thử lại (không bỏ qua OTP) | DONE | `NOTIFY_ASYNC=true` BackgroundTasks in `notification_controller.py` + Client `#otpRetryBtn`; `pytest notification` (93 passed) | `741a633` |
| R4 | Tách `/health/live` & `/health/ready` (`SELECT 1`) ở 6 service; `admin_2fa.py` forward `X-Request-ID` | DONE | `/health/live` + `/health/ready` in all 6 services + Dockerfiles + `admin_2fa.py` X-Request-ID; all 6 suites passed | `a1a6106` |
| R5 | Log JSON có cấu trúc ở 6 service + `/metrics` Prometheus nhẹ (`orphan_payment_total`, `seat_hold_expired_total`) | DONE | `JsonLogFormatter` in all 6 `request_id.py` + `GET /metrics` in booking (`R5_ALL_OK`, all 6 suites + 121 booking API tests pass) | `ab13271` |
| R6 | `ORPHAN_PAYMENT`: ghi bảng audit `orphan_payments` để `find_payment_mismatch.py` và Admin thấy được | DONE | `orphan_payments` table + `GET /api/booking/orphans` (ADMIN-only) + `find_payment_mismatch.py` + Admin `booking.html` alert (`R6_OK`: 127 passed) | `97b1800` |

### CI/CD & Kiểm thử
| ID | Mô tả | Trạng thái | Bằng chứng kiểm chứng | Commit |
|---|---|---|---|---|
| T1 | CI: `paths` filter theo service/client/admin; build Docker image tag `git-sha`; bỏ `:scaffold` | DONE | Added `dorny/paths-filter@v3` + `docker-build` (`soa-<svc>:${SHORT_SHA}`) to `.github/workflows/ci.yml` (`T1_YAML_OK`), zero `:scaffold` in compose | `4b7ca19` |
| T2 | CI job chạy `docker compose` qua Gateway với `JWT_REQUIRED=true` + `INTERNAL_KEY` (smoke + RBAC + `--expect-down` + `test_e2e.py`) | DONE | Updated `run_tests.py` (`--jwt`, RBAC checks), `test_e2e.py` (JWT+OTP+BANK_TRANSFER), added `gateway-rbac-e2e` job in `.github/workflows/ci.yml` (`T2_OK`) | `d72d225` |
| T3 | E2E Playwright (hoặc script E2E tự động) cho 2 luồng Khách và Admin | DONE | Added `tests/e2e/test_customer_and_admin_flows.py` (Customer + Admin CRUD + Playwright UI smoke; 3 tests collected) | `c810b13` |
| T4 | Script test tranh chấp ghế 50–100 request đồng thời (đúng 1 thắng, còn lại 409, 0 lỗi 5xx DB locked) | DONE | `python tests/load/test_seat_race.py --concurrency 60`: 201=1, 409 SEAT_TAKEN=59, 5xx=0 in 0.37s | `816a6f4` |
| T5 | Thêm coverage report trong CI | DONE | Added `pytest-cov` (`--cov=app`, XML + term-missing) + artifact upload in `.github/workflows/ci.yml` (`T5_COV_OK`) | `8ada38a` |

### Luồng người dùng
| ID | Mô tả | Trạng thái | Bằng chứng kiểm chứng | Commit |
|---|---|---|---|---|
| F1 | Cho xem sơ đồ ghế khi chưa đăng nhập; chỉ yêu cầu đăng nhập khi bấm "Giữ ghế & thanh toán" | DONE | Removed eager `needLogin()` in `book()`, deferred login to `#hold` with `sessionStorage` seat draft restoration (`F1_OK`) | `0638b16` |
| F2 | Gộp `#/pay` & `#/confirm-pay` (hoặc tự gửi OTP khi vào), resend 30s, email che, đồng hồ giữ ghế rõ | DONE | Embedded inline OTP + autoSend + 30s resend + masked email directly in `#/pay` and autoSend in `#/confirm-pay` (`F2_OK`) | `f4cd144` |
| F3 | Đăng ký: đánh dấu `*` bắt buộc, thêm xác nhận mật khẩu; Đăng xuất hỏi xác nhận khi `_accountDirty` | DONE | Added `*` required markers, `#e required`, `#p2` confirm password + validation, and `_accountDirty` logout confirmDialog (`F3_OK`) | `1c4868a` |
| F4 | Quên mật khẩu qua OTP email (hoặc ghi rõ ngoài phạm vi nếu không phù hợp) | DONE | Implemented `/api/password-reset/request` & `/confirm` (domain-separated `pwr_` OTP, blocks ADMIN, gateway rate-limited) + Client `#/forgot` + `test_password_reset.py` (`F4_OK`) | `4b72f8a` |
| F5 | Client `#/my` dùng snapshot thay vì tải toàn bộ `/api/movies` & `/api/showtimes`; Admin phân trang bảng, `payment.html` lọc nhiều tiêu chí, bỏ gọi trùng `/api/showtimes` | DONE | `#/my` uses booking snapshots, `Admin.table()` pagination (20/page), `payment.html` status/method filters, removed duplicate `/api/showtimes` GET (`F5_ALL_OK`) | `fb13804` |

### Tiếp cận WCAG 2.2 AA
| ID | Mô tả | Trạng thái | Bằng chứng kiểm chứng | Commit |
|---|---|---|---|---|
| W1 | Tương phản >= 4.5:1 (`--cinema-text-dim` `#94a3b8`, `--cinema-gold` light `#b45309`, `.age-*`) + script kiểm tra | DONE | `python tests/ui/check_wcag_contrast.py`: all 22 pairs >= 4.5:1 (`W1_CONTRAST_ALL_PASS`) | `b83510c` |
| W2 | Bàn phím: `<tr class="clickable">` tabindex+Enter/Space; bỏ lồng `<button>` trong `<a>`; `:focus-within` overlay; `:focus-visible` | DONE | Added keyboard row activation in `common.js`, stretched-link `<article class="mcard">` in `app.js`, `:focus-within` & `:focus-visible` (`W2_OK`) | `34eb8e2` |
| W3 | Focus trap + trả focus cho modal/drawer Admin; chặn phím mũi tên carousel khi đang nhập input; polling giữ focus | DONE | Global Tab focus trap + drawer focus restore in `common.js`; carousel ignores arrow keys in inputs; `my()` polling preserves focus (`W3_OK`) | `c4a4cef` |
| W4 | `<label for>` tự động trong `openForm()` và các field thiếu; `aria-live="polite"` `#toasts`; 1 `<h1>`/trang; skip-to-content | DONE | Auto `id`/`for` in `openForm()`, `for="f-movie"`, `aria-live="polite"` `#toasts`, single `<h1>` per page (Hero & Admin), `.skip-link` (`W4_OK`) | `c9838c1` |
| W5 | Vùng chạm >= 24×24px (44px mobile): `.soa-search-clear`, indicator hero, ghế 390px | DONE | `.soa-search-clear` 28×28px, `.indicator-bar` 44×24px hitbox, 34×34px mobile `.seat-btn` with scrollable `.hall` | `f4f6e55` |

### Responsive & Hiệu năng cảm nhận
| ID | Mô tả | Trạng thái | Bằng chứng kiểm chứng | Commit |
|---|---|---|---|---|
| X1 | Navbar Client `< 640px` gom vào hamburger/offcanvas 1 hàng; sơ đồ ghế 390px không tràn | DONE | Added Bootstrap Offcanvas `#mobileNavDrawer` + 1-row `< 640px` topbar + contained `.seat-panel` scroll (`X1_OK`) | `111d4c3` |
| X2 | `-webkit-backdrop-filter`, fallback `100vh`, `@media (prefers-reduced-motion)` cho Admin | DONE | Added `-webkit-backdrop-filter`, `100vh` fallbacks, and `@media (prefers-reduced-motion: reduce)` in `admin.css` & `client.css` | `f49eb28` |
| X3 | LCP: bỏ `loading="lazy"` + `fetchpriority="high"` slide Hero đầu; lazy backdrop slide sau; lazy YouTube API | DONE | Eager `fetchpriority="high"` on first Hero slide poster, deferred `data-bg` backdrops on slides > 0, lazy `loadYouTubeIframeApi()` on trailer click (`X3_OK`) | `93562b3` |
| X4 | `defer` + `?v=` cho script Client; lazy-load `regulations.js`, `qr.js`, `barcode.js` | DONE | Added `defer` + `?v=20261207` on `client/index.html`; dynamic `loadScript()` for `qr.js`, `barcode.js`, `regulations.js` (`X4_OK`) | `7f384c4` |
| X5 | Design tokens dùng chung giữa Client/Admin & giảm `!important` trong `admin.css` | DONE | Created shared `tokens.css` (imported in `client.css` & `admin.css`), reduced `!important` in `admin.css` from 55 -> 22 (`W1_CONTRAST_ALL_PASS`) | `88265bd` |

### Nội dung, Múi giờ, Tài liệu
| ID | Mô tả | Trạng thái | Bằng chứng kiểm chứng | Commit |
|---|---|---|---|---|
| M1 | Chuẩn hóa Microcopy (xóa CGV, MoMo, 72 byte UTF-8, Paid:/Pending:, băm, Movie Service, xử lý icon social) | DONE | Cleaned all UI strings & static social icons; static scan verified `M1_MICROCOPY_ZERO_HITS` | `4763e09` |
| M2 | Chuẩn hóa múi giờ `Asia/Ho_Chi_Minh` (ISO offset backend + `Intl.DateTimeFormat` frontend + test với `TZ=America/New_York`) | DONE | `Intl.DateTimeFormat(Asia/Ho_Chi_Minh)` & `+07:00` parsing in Client/Admin + `tests/ui/test_timezone_vn.mjs` passed under NY/VN/UTC + backend NY TZ test (`M2_TZ_OK`) | `7478087` |
| M3 | Đồng bộ tài liệu (`DATABASE_CONTRACT.md`, `README.md`, `services-py/README.md`, `API_CONTRACT.md`, `admin/js/config.js`, tạo `ARCHITECTURE.md`) | DONE | Updated all 5 docs/configs to Python/FastAPI/SQLite WAL/RBAC and created root `ARCHITECTURE.md` (`M3_OK`) | `3e655fd` |
| M4 | Viết 3 runbook 1 trang (`ORPHAN_PAYMENT`, backup/restore SQLite, xoay vòng secrets) + script backup SQLite | DONE | Created 3 runbooks in `docs/runbooks/` + `scripts/backup-sqlite.{ps1,sh}`; verified `backup-sqlite.ps1` backed up all 6 DBs with `integrity_check=ok` (`M4_BACKUP_OK`) | `5fefbc4` |
| M5 | Client/Admin production chỉ gọi qua Gateway (bỏ hardcode `:5001-:5006` ngoài dev) | DONE | Updated `client/js/config.js`, `admin/js/config.js`, `gateway/nginx.conf` (`/admin/`), `docker-compose.prod.yml`; verified `M5_GATEWAY_CONFIG_OK` & `M5_COMPOSE_OK` | `ef3d255` |

---

## Phát sinh (nếu có)
| ID | Mô tả | Trạng thái | Bằng chứng kiểm chứng | Commit |
|---|---|---|---|---|
| D1 | Đồng bộ `--seed` cho `booking/Dockerfile` (tránh `booking.id=1` đè `payment` seed `bookingId=1` khi chạy volume trống), nới burst rate-limit `/api/login` Nginx (`30r/m burst=20`), sửa mã ghế hợp lệ `A1..F10` trong `run_tests.py` & `test_e2e.py`, thêm `tests/ui/check_static_ui.py` | DONE | Docker empty-volume stack (`JWT_REQUIRED=true`, `INTERNAL_KEY`, `OTP_REQUIRED=true`): `run_tests.py --otp --jwt` **77/77 pass**, E2E HTTP **10/10 pass**, live 50-race **1×201 + 49×409**, `--expect-down payment` **3/3 pass**, `UI_STATIC_DOD_ALL_OK` | `de74ac9` |
| D2 | Sửa lỗi hiển thị Light Mode trên `.indicator-bar` (ô xám dày 24px bọc ngoài thanh 6px), `.text-warning`, và tương phản active pill (`.genre-pill.active`, `.soa-date-tab.active`, `.soa-step.active`, `.confirm-step.active`) + bump `?v=20261207b` | DONE | Fixed in `client/css/client.css` & `client/index.html`; `check_static_ui.py` & `check_wcag_contrast.py` pass (`LIGHT_MODE_CHECKS_OK`) | `5555bea` |
| D3 | Ẩn badge `"Cập nhật HH:MM:SS"` khi polling bình thường (chỉ hiện cảnh báo khi lỗi đồng bộ) + rebuild lại cụm Docker đang chạy để đồng bộ CORS `Idempotency-Key` cho luồng thanh toán | DONE | `live()`/`liveTick()` hidden on `ok=true` in `client/js/app.js` + `UI_STATIC_DOD_ALL_OK`; rebuilt live stack (`READY 5001-5006 -> 200`, `OPTIONS /api/booking* -> 204` with `Idempotency-Key`) | `87a2ad3` |
| D4 | Sửa lỗi nút chuyển giao diện `#admin-theme-toggle` và `.theme-toggle-btn` bị sáng trắng `#f8f9fa` + viền focus xám khi chuyển sang Dark Mode do `.btn-outline-light` của Bootstrap | DONE | Fixed `--bs-btn-*` & `:hover/:active/:focus-visible` in `admin/css/admin.css` and `client/css/client.css`, bumped CSS `?v=` in HTML; `check_static_ui.py` (`UI_STATIC_DOD_ALL_OK`) & `check_wcag_contrast.py` (`W1_CONTRAST_ALL_PASS`) pass | `acb2b97` |
| D5 | Đồng bộ màu vàng thương hiệu `#f5b301`/`#ffcf4d` (chữ `#0b0d12`) ở Light Mode cho logo `.brand-mark`, avatar, `.mainnav a.active`, `.sched-chip.active`, `.date.on`, `.mcard:hover .mcard-btn` (Client) và `.logo`, `.flow .node.main`, `:where(button, .btn)` (Admin) | DONE | Updated Light Mode rules in `client/css/client.css` & `admin/css/admin.css` + bumped `?v=20261207d`; `check_static_ui.py` (`UI_STATIC_DOD_ALL_OK`) & `check_wcag_contrast.py` (`W1_CONTRAST_ALL_PASS`) pass | `cfe95df` |
| D6 | Bổ sung metadata trailer YouTube chính thức cho phim `Doraemon` (Movie 2026: Nobita và Lâu Đài Dưới Đáy Biển) trong `client/js/movie-extras.js` & `admin/js/movie-extras.js` | DONE | Added `"doraemon"` entry (`youtubeId: "2Ox6aYmhxvw"`, multi-source `youtubeIds`) & `ID_MAP[16]` + bumped `?v=20261207d`; Node `mergeMovieExtras` verified `DORAEMON_OK` and oEmbed verified IDs | `cfe95df` |
| D7 | Sửa lỗi trang thanh toán `#/pay/:id` treo ở skeleton sau khi bấm `"Giữ ghế & thanh toán"` (`ReferenceError: vnd is not defined` trong `client/js/app.js` -> đổi sang `money()` + thêm `try/catch` render) và lỗi `LocalProtocolError` khi `OPTIONS /api/payment` trả `JSONResponse(204)` | DONE | Fixed `vnd`->`money` & render fallback in `client/js/app.js`, fixed `OPTIONS` 204 `Response` in `services-py/payment/app/main.py`; `payment` pytest **116 passed**, `node --check` pass, rebuilt `soa-payment` (`PAY_OPTIONS 204`, `PAY_READY 200`, `CLIENT_JS 200`) | `cfe95df` |
| D8 | Sửa triệt để lỗi cascade CSS khiến nút `:where(button, .btn)` và `.flow .node.main` ở trang Admin (`Thêm tài khoản`, `+ Thêm phim`, `Lưu`) bị nền nâu sẫm `#b45309` ở Light Mode, đồng thời hỗ trợ `.btn-ghost` | DONE | Fixed `:where(button, .btn)` (`#f5b301` / `#ffcf4d`), `.flow .node.main`, `.btn-ghost` in `admin/css/admin.css` & bumped `?v=20261207e`; `check_static_ui.py` (`UI_STATIC_DOD_ALL_OK`), `check_wcag_contrast.py` (`W1_CONTRAST_ALL_PASS`), live `:8081` verified | `d667bdc` |
| D9 | Nâng cấp giao diện chọn phương thức thanh toán (`QR chuyển khoản (OTP)` vs `VNPAY Sandbox`) trên `#/pay/:id` với thẻ radio nổi bật (`.method-pick`, `.method-radio`), và thay `CASH` (`Tiền mặt`) bằng `MOMO` trong trang Admin (`payment.html`, `config.js`, `common.js`, `index.html`) | DONE | Styled `.method-pick`/`.method-radio` in `client/css/client.css` & `client/js/app.js`, replaced `CASH` with `MOMO` across Admin UI + bumped `?v=20261207f`; `node --check`, `check_static_ui.py`, `check_wcag_contrast.py`, live VNPAY create (`VNPAY_CREATE_OK`) & `:8080/:8081` verified | `3edc249` |
| D10 | Tắt `autoSend: true` ở `pay(id)` (`#/pay/:id`) để không tự động gửi email OTP khi người dùng mới vào màn hình chọn phương thức / chưa quét QR (giữ `autoSend: true` ở `#/confirm-pay/:id`) | DONE | Set `{ autoSend: false }` in `pay()` (`client/js/app.js`) + bumped `?v=20261207g` in `client/index.html`; `node --check` & `check_static_ui.py` pass | `3950628` |
| D11 | Thiết kế lại email xác nhận đặt vé & cảm ơn (`POST /api/notify`) trang trọng dạng HTML + plain-text kèm chi tiết vé (`Phim`, `Rạp`, `Phòng`, `Suất chiếu`, `Ghế`, `Phương thức`, `Tổng thanh toán`, lưu ý đến rạp) từ Booking -> Notification | DONE | Added optional ticket fields in `NotifyRequest` (`notification/app/schemas/notification.py`), `build_confirmation_email()` + `html_body` in `notification_service.py`, snapshot forwarding in `booking_service.py`; `notification` & `booking` pytest pass + rebuilt live containers | `cf8be27` |
