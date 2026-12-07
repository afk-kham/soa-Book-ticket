"""Ma trận kiểm thử RBAC cho Notification Service (S2)."""
import time

import jwt
import pytest
from fastapi.testclient import TestClient

from app.core import config
from app.db.init_db import init_schema
from app.main import app

SECRET = "s" * 32


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DB_PATH", str(tmp_path / "notification.db"))
    init_schema(seed=False)
    return TestClient(app)


def _tok(role: str, sub: str = "tester", uid: int = 2) -> dict[str, str]:
    now = int(time.time())
    t = jwt.encode({"sub": sub, "userId": uid, "role": role, "iat": now, "exp": now + 3600}, SECRET, algorithm="HS256")
    return {"Authorization": f"Bearer {t}"}


def test_notification_logs_rbac_matrix(client, monkeypatch):
    monkeypatch.setattr(config, "JWT_SECRET", SECRET)
    monkeypatch.setattr(config, "JWT_REQUIRED", True)
    monkeypatch.setattr(config, "INTERNAL_KEY", "int-key-123")

    # GET logs: không token -> 401, USER -> 403, ADMIN -> 200
    assert client.get("/api/notify/logs").status_code == 401
    assert client.get("/api/notify/logs", headers=_tok("USER")).status_code == 403
    assert client.get("/api/notify/logs", headers=_tok("ADMIN", "admin", 1)).status_code == 200

    # POST log: không token -> 401, USER -> 403, ADMIN -> 201
    body = {"username": "user1", "bookingId": 1, "channel": "EMAIL", "message": "Test RBAC"}
    assert client.post("/api/notify/logs", json=body).status_code == 401
    assert client.post("/api/notify/logs", json=body, headers=_tok("USER")).status_code == 403
    r_create = client.post("/api/notify/logs", json=body, headers=_tok("ADMIN", "admin", 1))
    assert r_create.status_code == 201
    lid = r_create.json()["data"]["id"]

    # GET / PUT / DELETE / find
    assert client.get(f"/api/notify/logs/{lid}").status_code == 401
    assert client.get(f"/api/notify/logs/{lid}", headers=_tok("USER")).status_code == 403
    assert client.get(f"/api/notify/logs/{lid}", headers=_tok("ADMIN", "admin", 1)).status_code == 200
    assert client.get("/api/notify/logs/find?keyword=RBAC", headers=_tok("USER")).status_code == 403
    assert client.get("/api/notify/logs/find?keyword=RBAC", headers=_tok("ADMIN", "admin", 1)).status_code == 200
    assert client.put(f"/api/notify/logs/{lid}", json={"message": "Edited"}, headers=_tok("USER")).status_code == 403
    assert client.put(f"/api/notify/logs/{lid}", json={"message": "Edited"}, headers=_tok("ADMIN", "admin", 1)).status_code == 200
    assert client.delete(f"/api/notify/logs/{lid}", headers=_tok("USER")).status_code == 403
    assert client.delete(f"/api/notify/logs/{lid}", headers=_tok("ADMIN", "admin", 1)).status_code == 200

    # Internal send: không có X-Internal-Key -> 403, có key -> 200
    notify_body = {"username": "user1", "bookingId": 1, "channel": "EMAIL"}
    assert client.post("/api/notify", json=notify_body).status_code == 403
    assert client.post("/api/notify", json=notify_body, headers={"X-Internal-Key": "int-key-123"}).status_code == 200
