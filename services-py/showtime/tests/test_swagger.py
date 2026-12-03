from fastapi.testclient import TestClient

from app.main import app
from app.core import config
from app.db import connection


def test_swagger_has_all_crud_operations():
    spec = TestClient(app).get("/openapi.json").json()
    paths = spec["paths"]

    assert "get" in paths["/api/showtimes"]
    assert "post" in paths["/api/showtimes"]

    detail = paths["/api/showtimes/{showtime_id}"]

    assert "get" in detail
    assert "put" in detail
    assert "delete" in detail


def test_swagger_request_body_and_responses():
    spec = TestClient(app).get("/openapi.json").json()

    post = spec["paths"]["/api/showtimes"]["post"]
    put = spec["paths"]["/api/showtimes/{showtime_id}"]["put"]

    post_body = post["requestBody"]["content"]["application/json"]
    put_body = put["requestBody"]["content"]["application/json"]

    assert post["requestBody"]["required"] is True
    assert put["requestBody"]["required"] is True

    assert set(post_body["schema"]["required"]) == {
        "movieId", "cinema", "room", "time", "price"
    }

    assert put_body["schema"]["minProperties"] == 1
    assert "201" in post["responses"]
    assert "200" in put["responses"]

    for operation in (post, put):
        assert "400" in operation["responses"]
        assert "502" in operation["responses"]
        assert "503" in operation["responses"]
        assert "422" not in operation["responses"]


def test_swagger_examples_work_with_crud(tmp_path, monkeypatch):
    monkeypatch.setattr(
        connection, "DB_PATH", str(tmp_path / "showtime.db")
    )
    monkeypatch.setattr(config, "VALIDATE_MOVIE", False)
    monkeypatch.setattr(config, "AUTO_SCHEDULE_DAYS", 0)

    with TestClient(app) as client:
        spec = client.get("/openapi.json").json()

        post = spec["paths"]["/api/showtimes"]["post"]
        put = spec["paths"]["/api/showtimes/{showtime_id}"]["put"]

        create_data = post["requestBody"]["content"]["application/json"]["example"]
        update_data = put["requestBody"]["content"]["application/json"]["example"]

        created = client.post("/api/showtimes", json=create_data)
        assert created.status_code == 201

        showtime_id = created.json()["data"]["id"]
        url = f"/api/showtimes/{showtime_id}"

        assert client.get(url).status_code == 200

        updated = client.put(url, json=update_data)
        assert updated.status_code == 200
        assert updated.json()["data"]["price"] == update_data["price"]

        deleted = client.delete(url)
        assert deleted.status_code == 200
        assert deleted.json()["data"]["deleted"] is True

        assert client.get(url).status_code == 404
