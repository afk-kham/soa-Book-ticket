# Notification Service - Python 3.12 (cá»‘ Ä‘á»‹nh, khÃ´ng tá»± nÃ¢ng 3.13+)
FROM python:3.12.12-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PORT=5006 \
    DB_PATH=/data/notification.db

WORKDIR /srv
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app ./app

# /data lÃ  volume chá»©a file SQLite cá»§a RIÃŠNG service nÃ y
RUN useradd --create-home --uid 10001 appuser && mkdir -p /data && chown appuser /data
USER appuser
VOLUME ["/data"]

EXPOSE 5006
HEALTHCHECK --interval=15s --timeout=3s --start-period=10s --retries=3 \
    CMD python -c "import os,urllib.request as u; u.urlopen('http://127.0.0.1:%s/health/ready' % os.environ['PORT'], timeout=2)"

# Táº¡o báº£ng (idempotent, khÃ´ng náº¡p dá»¯ liá»‡u máº«u) rá»“i cháº¡y má»™t worker Uvicorn (D-03)
CMD ["sh", "-c", "python -m app.db.init_db && exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT}"]
