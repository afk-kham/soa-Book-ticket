"""Ma trận kiểm thử RBAC cho Showtime Service (S2)."""
import time

import jwt
import pytest
from fastapi.testclient import TestClient

from app import services
from app.core import config
from app.db import connection
from app.main import app

SECRET = "s" * 32


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(connection, "DB_PATH", str(tmp_path / "showtime.db"))
    monkeypatch.setattr(config, "AUTO_SCHEDULE_DAYS", 0)

    async def durations(_movie_id):
        return {1: 120}

    monkeypatch.setattr(services, "_movie_durations_for_mutation", durations)
    return TestClient(app)


def _tok(role: str, sub: str = "tester", uid: int = 2) -> dict[str, str]:
    now = int(time.time())
    t = jwt.encode({"sub": sub, "userId": uid, "role": role, "iat": now, "exp": now + 3600}, SECRET, algorithm="HS256")
    return {"Authorization": f"Bearer {t}"}


def test_showtime_rbac_matrix(client, monkeypatch):
    monkeypatch.setattr(config, "JWT_SECRET", SECRET)
    monkeypatch.setattr(config, "JWT_REQUIRED", True)
    monkeypatch.setattr(config, "VALIDATE_MOVIE", False)

    # GET công khai
    assert client.get("/api/showtimes").status_code == 200

    body = {"movieId": 1, "cinema": "SOA Cinema", "room": "P1", "time": "2030-05-01 19:00:00", "price": 90000}
    assert client.post("/api/showtimes", json=body).status_code == 401
    assert client.post("/api/showtimes", json=body, headers=_tok("USER")).status_code == 403
    r_create = client.post("/api/showtimes", json=body, headers=_tok("ADMIN", "admin", 1))
    assert r_create.status_code == 201
    sid = r_create.json()["data"]["id"]

    assert client.put(f"/api/showtimes/{sid}", json={"price": 95000}).status_code == 401
    assert client.put(f"/api/showtimes/{sid}", json={"price": 95000}, headers=_tok("USER")).status_code == 403
    assert client.put(f"/api/showtimes/{sid}", json={"price": 95000}, headers=_tok("ADMIN", "admin", 1)).status_code == 200

    assert client.delete(f"/api/showtimes/{sid}").status_code == 401
    assert client.delete(f"/api/showtimes/{sid}", headers=_tok("USER")).status_code == 403
    assert client.delete(f"/api/showtimes/{sid}", headers=_tok("ADMIN", "admin", 1)).status_code == 200
