"""Công cụ chỉ đọc phát hiện lệch tiền giữa Booking Service (5004) và Payment Service (5005).

Chỉ dùng thư viện chuẩn Python, gọi qua HTTP API (không đọc trực tiếp file .db).
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.request
from datetime import datetime, timezone


def _fetch_json(url: str, token: str | None) -> list[dict]:
    headers = {"Accept": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(url, headers=headers, method="GET")
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"HTTP {exc.code} khi gọi {url}: {body}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"Không kết nối được {url}: {exc.reason}") from exc

    data = payload.get("data", payload) if isinstance(payload, dict) else payload
    if not isinstance(data, list):
        raise RuntimeError(f"Phản hồi từ {url} không phải danh sách: {type(data).__name__}")
    return [item for item in data if isinstance(item, dict)]


def _parse_iso(raw: str | None) -> datetime | None:
    if not raw or not isinstance(raw, str):
        return None
    text = raw.strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(text)
    except ValueError:
        return None
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)


def analyze(bookings: list[dict], transactions: list[dict], now: datetime | None = None) -> list[dict]:
    """Phân tích 4 nhóm lệch tiền (a)-(d) và trả danh sách phát hiện."""
    now = now or datetime.now(timezone.utc)
    by_id = {b["id"]: b for b in bookings if "id" in b}
    paid_by_booking: dict[int, list[dict]] = {}
    findings: list[dict] = []

    for tx in transactions:
        if str(tx.get("status", "")).upper() != "PAID":
            continue
        bid = tx.get("bookingId")
        tx_id = tx.get("id")
        amt = int(tx.get("amount") or 0)
        if bid not in by_id:
            findings.append({
                "type": "(c) PAID_TX_NO_BOOKING",
                "bookingId": bid,
                "txId": tx_id,
                "bookingStatus": "-",
                "totalPrice": 0,
                "paidSum": amt,
                "detail": "Giao dịch PAID nhưng bookingId không tồn tại",
            })
            continue
        paid_by_booking.setdefault(bid, []).append(tx)
        b = by_id[bid]
        status = str(b.get("status", "")).upper()
        if status == "CANCELLED":
            findings.append({
                "type": "(a) PAID_TX_FOR_CANCELLED",
                "bookingId": bid,
                "txId": tx_id,
                "bookingStatus": status,
                "totalPrice": int(b.get("totalPrice") or 0),
                "paidSum": amt,
                "detail": "Đơn đã CANCELLED nhưng có giao dịch PAID (ORPHAN_PAYMENT)",
            })
        elif status == "PENDING":
            exp = _parse_iso(b.get("expiresAt"))
            if exp is not None and exp <= now:
                findings.append({
                    "type": "(a) PAID_TX_FOR_EXPIRED_PENDING",
                    "bookingId": bid,
                    "txId": tx_id,
                    "bookingStatus": "PENDING(EXPIRED)",
                    "totalPrice": int(b.get("totalPrice") or 0),
                    "paidSum": amt,
                    "detail": "Đơn PENDING đã quá hạn giữ ghế nhưng có giao dịch PAID",
                })

    for bid, b in by_id.items():
        if str(b.get("status", "")).upper() != "PAID":
            continue
        total_price = int(b.get("totalPrice") or 0)
        paid_txs = paid_by_booking.get(bid, [])
        paid_sum = sum(int(tx.get("amount") or 0) for tx in paid_txs)
        if not paid_txs:
            findings.append({
                "type": "(d) PAID_BOOKING_NO_TX",
                "bookingId": bid,
                "txId": "-",
                "bookingStatus": "PAID",
                "totalPrice": total_price,
                "paidSum": 0,
                "detail": "Đơn PAID nhưng không có giao dịch PAID nào ở Payment",
            })
        elif paid_sum < total_price:
            findings.append({
                "type": "(b) UNDERPAID_BOOKING",
                "bookingId": bid,
                "txId": ",".join(str(tx.get("id")) for tx in paid_txs),
                "bookingStatus": "PAID",
                "totalPrice": total_price,
                "paidSum": paid_sum,
                "detail": f"Tổng tiền PAID ({paid_sum}) < totalPrice ({total_price})",
            })

    return findings


def _print_table(findings: list[dict]) -> None:
    if not findings:
        print("OK: Không phát hiện lệch tiền giữa Booking Service và Payment Service.")
        return
    headers = ("LOẠI LỆCH", "BOOKING", "TX_ID", "TRẠNG THÁI", "GIÁ ĐƠN", "ĐÃ THU", "CHI TIẾT")
    rows = [
        (
            str(f["type"]),
            str(f["bookingId"]),
            str(f["txId"]),
            str(f["bookingStatus"]),
            str(f["totalPrice"]),
            str(f["paidSum"]),
            str(f["detail"]),
        )
        for f in findings
    ]
    widths = [max(len(h), *(len(r[i]) for r in rows)) for i, h in enumerate(headers)]
    fmt = " | ".join(f"{{:<{w}}}" for w in widths)
    print(fmt.format(*headers))
    print("-+-".join("-" * w for w in widths))
    for r in rows:
        print(fmt.format(*r))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Kiểm tra lệch tiền Booking <-> Payment (chỉ đọc HTTP).")
    parser.add_argument("--booking-url", default=os.getenv("BOOKING_SERVICE_URL", "http://127.0.0.1:5004"))
    parser.add_argument("--payment-url", default=os.getenv("PAYMENT_SERVICE_URL", "http://127.0.0.1:5005"))
    parser.add_argument("--token", default=os.getenv("BOOKING_TOKEN") or None, help="Bearer JWT (nếu JWT_REQUIRED=true)")
    args = parser.parse_args(argv)

    bookings = _fetch_json(f"{args.booking_url.rstrip('/')}/api/booking", args.token)
    transactions = _fetch_json(f"{args.payment_url.rstrip('/')}/api/payment", args.token)
    findings = analyze(bookings, transactions)
    try:
        orphans = _fetch_json(f"{args.booking_url.rstrip('/')}/api/booking/orphans", args.token)
    except RuntimeError:
        orphans = []
    seen_pairs = {(f["bookingId"], str(f["txId"])) for f in findings}
    for o in orphans:
        if str(o.get("status", "OPEN")).upper() != "OPEN":
            continue
        pair = (o.get("bookingId"), str(o.get("transactionId") or "-"))
        if pair in seen_pairs:
            continue
        findings.append({
            "type": "(audit) ORPHAN_PAYMENT_LOGGED",
            "bookingId": o.get("bookingId"),
            "txId": o.get("transactionId") or "-",
            "bookingStatus": "CANCELLED",
            "totalPrice": int(o.get("expectedAmount") or 0),
            "paidSum": int(o.get("paidAmount") or 0),
            "detail": f"Audit table ghi nhận lúc {o.get('detectedAt', '?')}",
        })
    _print_table(findings)
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main())
