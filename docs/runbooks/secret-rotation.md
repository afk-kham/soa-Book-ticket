# Runbook: Xoay vòng Secrets (`JWT_SECRET`, `INTERNAL_KEY`, `VNPAY_HASH_SECRET`, `SMTP_PASSWORD`)

**Mức độ:** Bảo mật định kỳ / Ứng cứu sự cố lộ secret | **Chu kỳ khuyến nghị:** 90 ngày/lần hoặc ngay lập tức khi nghi lộ secret.

## 1. Danh sách Secrets đang dùng
| Biến | Service sử dụng | Yêu cầu |
|---|---|---|
| `JWT_SECRET` | Cả 6 service + `booking` (`payToken`) | Tối thiểu 32 byte ngẫu nhiên (`openssl rand -hex 32`) |
| `INTERNAL_KEY` | Cả 6 service (`X-Internal-Key`) | Tối thiểu 32 byte ngẫu nhiên dùng chung nội bộ |
| `VNPAY_HASH_SECRET` | `payment` | Lấy từ Cổng đối tác VNPAY Sandbox/Merchant |
| `SMTP_PASSWORD` | `notification` | Google App Password 16 ký tự |

> Không bao giờ commit `.env`, chỉ lưu tại `services-py/.env` (được `.gitignore` chặn).

## 2. Quy trình xoay vòng
1. **Sinh secret mới** (không dùng ký tự dễ đoán, >= 32 byte):
   ```bash
   python -c "import secrets; print('JWT_SECRET=' + secrets.token_hex(32)); print('INTERNAL_KEY=' + secrets.token_hex(32))"
   ```
2. **Cập nhật `services-py/.env`** với giá trị mới (nếu xoay vòng `VNPAY_HASH_SECRET` hoặc `SMTP_PASSWORD`, cập nhật đồng thời trên portal nhà cung cấp).
3. **Triển khai lại đồng loạt cả 6 service** để đồng bộ key mới ngay:
   ```bash
   cd services-py
   docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d --force-recreate movie showtime user booking payment notification
   ```
   *(Lưu ý: khi đổi `JWT_SECRET`, mọi JWT & `payToken` cũ sẽ hết hiệu lực ngay — người dùng và Admin cần đăng nhập lại; nên thực hiện vào khung giờ thấp điểm.)*
4. **Kiểm tra sau xoay vòng:**
   - Xác minh cả 6 `/health/ready` đều trả `200` (không dính lỗi fail-closed khi `APP_ENV=production`).
   - Đăng nhập lại Admin qua `/api/admin/login` + OTP email để xác nhận luồng `User → Notification` (`INTERNAL_KEY` mới) hoạt động.
   - Chạy `python tests/integration/run_tests.py --otp --jwt` kiểm tra khói toàn luồng.
