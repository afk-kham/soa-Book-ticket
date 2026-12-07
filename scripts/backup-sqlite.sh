#!/usr/bin/env bash
# Sao lưu an toàn 6 CSDL SQLite (WAL mode) bằng SQLite Online Backup API + kiểm tra PRAGMA integrity_check.
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
STAMP="${1:-$(date +%Y%m%d_%H%M%S)}"
OUT_DIR="${BACKUP_DIR:-$ROOT_DIR/backups/$STAMP}"
mkdir -p "$OUT_DIR"

SERVICES=(movie showtime user booking payment notification)
COUNT=0

for svc in "${SERVICES[@]}"; do
  SRC="$ROOT_DIR/services-py/$svc/data/$svc.db"
  if [[ ! -f "$SRC" ]]; then
    echo "[SKIP] $svc: không tìm thấy $SRC"
    continue
  fi
  DST="$OUT_DIR/$svc.db"
  if command -v sqlite3 >/dev/null 2>&1; then
    sqlite3 "$SRC" ".backup '$DST'"
    STATUS="$(sqlite3 "$DST" "PRAGMA integrity_check;")"
  else
    python3 - "$SRC" "$DST" <<'PY'
import sqlite3, sys
src_path, dst_path = sys.argv[1], sys.argv[2]
with sqlite3.connect(src_path, timeout=10.0) as src, sqlite3.connect(dst_path) as dst:
    src.backup(dst)
with sqlite3.connect(dst_path) as chk:
    res = chk.execute("PRAGMA integrity_check;").fetchone()[0]
    if res != "ok":
        raise SystemExit(f"integrity_check failed: {res}")
PY
    STATUS="ok"
  fi
  if [[ "$STATUS" != "ok" ]]; then
    echo "[ERROR] $svc: integrity_check = $STATUS" >&2
    exit 1
  fi
  echo "[OK] $svc -> $DST (integrity_check=ok)"
  COUNT=$((COUNT + 1))
done

echo "Hoàn tất sao lưu $COUNT CSDL tại: $OUT_DIR"
