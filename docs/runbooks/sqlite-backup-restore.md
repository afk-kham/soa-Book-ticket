# Runbook: Sao lưu & Khôi phục CSDL SQLite (WAL Mode)

**Mức độ:** Thiết yếu (RPO/RTO vận hành) | **Phạm vi:** 6 file `.db` (`movie`, `showtime`, `user`, `booking`, `payment`, `notification`)

## 1. Nguyên tắc an toàn bắt buộc
- Cả 6 service bật `PRAGMA journal_mode = WAL` + `busy_timeout = 5000`.
- **TUYỆT ĐỐI KHÔNG** dùng `cp` / `Copy-Item` trực tiếp lên file `.db` khi service đang chạy vì sẽ bỏ sót dữ liệu chưa checkpoint trong `-wal` / `-shm`, dễ gây hỏng CSDL.
- Luôn dùng **SQLite Online Backup API** (`sqlite3 .backup` hoặc `sqlite3.Connection.backup()` qua script chuẩn).

## 2. Quy trình Sao lưu (Backup)
Chạy khi hệ thống đang hoạt động bình thường (hỗ trợ sao lưu nóng, không cần dừng container):
- **Windows (PowerShell):**
  ```powershell
  powershell -ExecutionPolicy Bypass -File scripts/backup-sqlite.ps1
  ```
- **Linux / macOS / Git Bash:**
  ```bash
  bash scripts/backup-sqlite.sh
  ```
Bản sao lưu được lưu vào `backups/<YYYYMMDD_HHMMSS>/<service>.db` và tự động kiểm tra `PRAGMA integrity_check;` ngay sau khi xuất.

## 3. Quy trình Khôi phục (Restore)
1. **Dừng service bị ảnh hưởng** để giải phóng file lock WAL:
   ```bash
   cd services-py && docker compose stop <ten-service>
   ```
   *(Hoặc `scripts\stop-all.bat` nếu chạy local.)*
2. **Sao lưu hiện trạng lỗi** trước khi ghi đè (đổi tên `*.db`, `*.db-wal`, `*.db-shm` sang `*.broken.<timestamp>`).
3. **Chép file backup đã kiểm tra toàn vẹn** vào đúng đường dẫn `services-py/<service>/data/<service>.db` (không mang theo `-wal`/`-shm` cũ).
4. **Kiểm tra toàn vẹn trước khi mở lại:**
   ```bash
   python -c "import sqlite3; c=sqlite3.connect('services-py/<service>/data/<service>.db'); print(c.execute('PRAGMA integrity_check').fetchone())"
   ```
   Kết quả bắt buộc là `('ok',)`.
5. **Khởi động lại service & kiểm tra `/health/ready`:**
   ```bash
   docker compose start <ten-service>
   curl -fsS http://127.0.0.1:<port>/health/ready
   ```
