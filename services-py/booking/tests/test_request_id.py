"""Truy vết request: middleware X-Request-ID được đăng ký cho app thật và hoạt động đúng."""
import logging

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.core.request_id import RequestIdMiddleware, request_id_var
from app.main import app as real_app


def _mini():
    app = FastAPI()
    app.add_middleware(RequestIdMiddleware, service="mini")

    @app.get("/ping")
    def ping():
        return {"rid": request_id_var.get()}

    return TestClient(app)


def test_real_app_registers_request_id_middleware():
    assert any(m.cls is RequestIdMiddleware for m in real_app.user_middleware)


def test_generates_and_echoes_request_id():
    c = _mini()
    r = c.get("/ping")
    assert len(r.headers["x-request-id"]) == 16 and r.json()["rid"] == r.headers["x-request-id"]
    r = c.get("/ping", headers={"X-Request-ID": "gw-1.a_b"})
    assert r.headers["x-request-id"] == "gw-1.a_b" and r.json()["rid"] == "gw-1.a_b"


def test_unsafe_request_id_is_replaced():
    r = _mini().get("/ping", headers={"X-Request-ID": "a b<c>"})
    assert r.headers["x-request-id"] != "a b<c>" and len(r.headers["x-request-id"]) == 16


def test_access_log_has_rid_and_no_query_or_body(caplog):
    trace = logging.getLogger("trace")
    trace.propagate = True
    try:
        with caplog.at_level(logging.INFO, logger="trace"):
            _mini().get("/ping?otp=987654", headers={"X-Request-ID": "rid-9"})
    finally:
        trace.propagate = False
    lines = [r.getMessage() for r in caplog.records if r.name == "trace"]
    assert any("rid=rid-9" in m and "service=mini" in m and "GET /ping -> 200" in m for m in lines)
    assert not any("987654" in m for m in lines)


def test_booking_forwards_request_id_to_every_partner(client, upstreams, order):
    """Một lần đặt vé mang cùng X-Request-ID tới User, Movie, Showtime, Payment, Notification."""
    client.post("/api/booking", json=order(), headers={"X-Request-ID": "trace-42"})
    assert upstreams.calls and all(c.headers.get("x-request-id") == "trace-42" for c in upstreams.calls)


def test_booking_generated_request_id_is_forwarded_too(client, upstreams, order):
    r = client.post("/api/booking", json=order())
    assert {c.headers.get("x-request-id") for c in upstreams.calls} == {r.headers["x-request-id"]}


def test_r5_structured_json_log_format(caplog):
    import json
    from app.core.request_id import JsonLogFormatter

    trace = logging.getLogger("trace")
    trace.propagate = True
    try:
        with caplog.at_level(logging.INFO, logger="trace"):
            _mini().get("/ping?secret=abc", headers={"X-Request-ID": "json-rid-1"})
    finally:
        trace.propagate = False

    rec = next(r for r in caplog.records if r.name == "trace" and getattr(r, "rid", None) == "json-rid-1")
    formatted = JsonLogFormatter().format(rec)
    obj = json.loads(formatted)
    assert obj["service"] == "mini"
    assert obj["rid"] == "json-rid-1"
    assert obj["method"] == "GET"
    assert obj["path"] == "/ping"
    assert obj["status"] == 200
    assert isinstance(obj["latency_ms"], (int, float))
    assert "timestamp" in obj and "+07:00" in obj["timestamp"]
    assert "secret=abc" not in formatted


def test_r5_prometheus_metrics_endpoint(client):
    from app.core import metrics

    before = metrics.snapshot()
    metrics.inc_seat_hold_expired(2)
    metrics.inc_orphan_payment(1)

    res = client.get("/metrics")
    assert res.status_code == 200
    assert "text/plain" in res.headers["content-type"]
    body = res.text
    assert f"seat_hold_expired_total {before['seat_hold_expired_total'] + 2}" in body
    assert f"orphan_payment_total {before['orphan_payment_total'] + 1}" in body
