"""Ma trận kiểm thử RBAC cho User Service (S2)."""
import time

import jwt

from app.core import config

SECRET = "s" * 32


def _tok(role: str, sub: str, uid: int) -> dict[str, str]:
    now = int(time.time())
    t = jwt.encode({"sub": sub, "userId": uid, "role": role, "iat": now, "exp": now + 3600}, SECRET, algorithm="HS256")
    return {"Authorization": f"Bearer {t}"}


def test_user_rbac_matrix(seeded_client, monkeypatch):
    monkeypatch.setattr(config, "JWT_SECRET", SECRET)
    monkeypatch.setattr(config, "JWT_REQUIRED", True)
    monkeypatch.setattr(config, "INTERNAL_KEY", "int-key-123")

    admin_hdr = _tok("ADMIN", "admin", 1)
    user1_hdr = _tok("USER", "user1", 2)

    # GET /api/users: no token -> 401, USER list all -> 403, USER self lookup -> 200, internal -> 200, ADMIN -> 200
    assert seeded_client.get("/api/users").status_code == 401
    assert seeded_client.get("/api/users", headers=user1_hdr).status_code == 403
    assert seeded_client.get("/api/users?username=user2", headers=user1_hdr).status_code == 403
    assert seeded_client.get("/api/users?username=user1", headers=user1_hdr).status_code == 200
    assert seeded_client.get("/api/users?username=user2", headers={"X-Internal-Key": "int-key-123"}).status_code == 200
    assert seeded_client.get("/api/users", headers=admin_hdr).status_code == 200

    # GET /api/users/{id}
    assert seeded_client.get("/api/users/2").status_code == 401
    assert seeded_client.get("/api/users/3", headers=user1_hdr).status_code == 403
    assert seeded_client.get("/api/users/2", headers=user1_hdr).status_code == 200
    assert seeded_client.get("/api/users/3", headers=admin_hdr).status_code == 200

    # POST /api/users: public USER allowed; creating ADMIN requires ADMIN token
    assert seeded_client.post("/api/users", json={"username": "pubuser", "password": "User@123", "role": "USER"}).status_code == 201
    assert seeded_client.post("/api/users", json={"username": "eviladmin", "password": "User@123", "role": "ADMIN"}).status_code == 401
    assert seeded_client.post("/api/users", json={"username": "eviladmin", "password": "User@123", "role": "ADMIN"}, headers=user1_hdr).status_code == 403
    assert seeded_client.post("/api/users", json={"username": "goodadmin", "password": "User@123", "role": "ADMIN"}, headers=admin_hdr).status_code == 201

    # PUT /api/users/{id}: self ok (no role escalation), other USER 403, ADMIN ok
    assert seeded_client.put("/api/users/2", json={"email": "new1@cinema.local"}).status_code == 401
    assert seeded_client.put("/api/users/3", json={"email": "hack@cinema.local"}, headers=user1_hdr).status_code == 403
    assert seeded_client.put("/api/users/2", json={"role": "ADMIN"}, headers=user1_hdr).status_code == 403
    assert seeded_client.put("/api/users/2", json={"email": "new1@cinema.local"}, headers=user1_hdr).status_code == 200
    assert seeded_client.put("/api/users/3", json={"email": "ok3@cinema.local"}, headers=admin_hdr).status_code == 200

    # DELETE /api/users/{id}: no token -> 401, other USER -> 403, ADMIN -> 200
    assert seeded_client.delete("/api/users/3").status_code == 401
    assert seeded_client.delete("/api/users/3", headers=user1_hdr).status_code == 403
    assert seeded_client.delete("/api/users/3", headers=admin_hdr).status_code == 200


def test_production_fail_closed(monkeypatch):
    import pytest
    from app.entities import UserAccount
    from app.services.user_service import UserService

    monkeypatch.setattr(config, "APP_ENV", "production")
    monkeypatch.setattr(config, "JWT_SECRET", "short")
    monkeypatch.setattr(config, "INTERNAL_KEY", "")
    with pytest.raises(RuntimeError):
        config.validate_production_config()
    with pytest.raises(RuntimeError):
        UserService._issue_token(UserAccount(id=2, username="user1", password_hash="h", email=None, role="USER"))

    monkeypatch.setattr(config, "JWT_SECRET", "a" * 32)
    with pytest.raises(RuntimeError):
        config.validate_production_config()

    monkeypatch.setattr(config, "INTERNAL_KEY", "secret-key")
    config.validate_production_config()
