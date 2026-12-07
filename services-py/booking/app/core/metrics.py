"""Prometheus-compatible lightweight metrics for Booking Service (zero external deps)."""
import threading

_lock = threading.Lock()
_counters: dict[str, int] = {
    "orphan_payment_total": 0,
    "seat_hold_expired_total": 0,
}


def inc_orphan_payment(amount: int = 1) -> None:
    if amount <= 0:
        return
    with _lock:
        _counters["orphan_payment_total"] += amount


def inc_seat_hold_expired(amount: int = 1) -> None:
    if amount <= 0:
        return
    with _lock:
        _counters["seat_hold_expired_total"] += amount


def snapshot() -> dict[str, int]:
    with _lock:
        return dict(_counters)


def render_prometheus() -> str:
    data = snapshot()
    lines = [
        "# HELP orphan_payment_total Total CANCELLED bookings detected as PAID in Payment Service.",
        "# TYPE orphan_payment_total counter",
        f"orphan_payment_total {data['orphan_payment_total']}",
        "# HELP seat_hold_expired_total Total expired PENDING seat holds cancelled by sweeper or expiry check.",
        "# TYPE seat_hold_expired_total counter",
        f"seat_hold_expired_total {data['seat_hold_expired_total']}",
        "",
    ]
    return "\n".join(lines)
