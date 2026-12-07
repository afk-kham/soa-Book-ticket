"""Ma trận kiểm thử RBAC cho Movie Service (S2)."""
import time

import jwt

from app.core import config

SECRET = "s" * 32


def _tok(role: str, sub: str = "tester", uid: int = 2) -> dict[str, str]:
    now = int(time.time())
    t = jwt.encode({"sub": sub, "userId": uid, "role": role, "iat": now, "exp": now + 3600}, SECRET, algorithm="HS256")
    return {"Authorization": f"Bearer {t}"}


def test_movie_rbac_matrix(client, monkeypatch):
    monkeypatch.setattr(config, "JWT_SECRET", SECRET)
    monkeypatch.setattr(config, "JWT_REQUIRED", True)

    # GET công khai
    assert client.get("/api/movies").status_code == 200

    # POST: không token -> 401, USER -> 403, ADMIN -> 201
    body = {"title": "Phim RBAC", "genre": "Hành động", "duration": 120}
    assert client.post("/api/movies", json=body).status_code == 401
    assert client.post("/api/movies", json=body, headers=_tok("USER")).status_code == 403
    r_create = client.post("/api/movies", json=body, headers=_tok("ADMIN", "admin", 1))
    assert r_create.status_code == 201
    mid = r_create.json()["data"]["id"]

    # PUT: không token -> 401, USER -> 403, ADMIN -> 200
    assert client.put(f"/api/movies/{mid}", json={"title": "Updated"}).status_code == 401
    assert client.put(f"/api/movies/{mid}", json={"title": "Updated"}, headers=_tok("USER")).status_code == 403
    assert client.put(f"/api/movies/{mid}", json={"title": "Updated"}, headers=_tok("ADMIN", "admin", 1)).status_code == 200

    # DELETE: không token -> 401, USER -> 403, ADMIN -> 200
    assert client.delete(f"/api/movies/{mid}").status_code == 401
    assert client.delete(f"/api/movies/{mid}", headers=_tok("USER")).status_code == 403
    assert client.delete(f"/api/movies/{mid}", headers=_tok("ADMIN", "admin", 1)).status_code == 200


def test_cors_origins_whitelist(client, monkeypatch):
    monkeypatch.setattr(config, "CORS_ORIGINS", "http://localhost:8080,http://localhost:8081")
    r_ok = client.get("/api/movies", headers={"Origin": "http://localhost:8080"})
    assert r_ok.headers.get("access-control-allow-origin") == "http://localhost:8080"
    r_bad = client.get("/api/movies", headers={"Origin": "https://evil.example"})
    assert "access-control-allow-origin" not in r_bad.headers
