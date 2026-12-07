# Booking Service - Python 3.12 (cá»‘ Ä‘á»‹nh, khÃ´ng tá»± nÃ¢ng 3.13+)
FROM python:3.12.12-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PORT=5004 \
    DB_PATH=/data/booking.db

WORKDIR /srv
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app ./app

# /data lÃ  volume chá»©a file SQLite cá»§a RIÃŠNG service nÃ y
RUN useradd --create-home --uid 10001 appuser && mkdir -p /data && chown appuser /data
USER appuser
VOLUME ["/data"]

EXPOSE 5004
HEALTHCHECK --interval=15s --timeout=3s --start-period=10s --retries=3 \
    CMD python -c "import os,urllib.request as u; u.urlopen('http://127.0.0.1:%s/health/ready' % os.environ['PORT'], timeout=2)"

# Tạo schema + dữ liệu mẫu nền dùng chung an toàn (CREATE IF NOT EXISTS + INSERT OR IGNORE, không ghi đè dữ liệu cũ).
CMD ["sh", "-c", "python -m app.db.init_db --seed && exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT}"]
