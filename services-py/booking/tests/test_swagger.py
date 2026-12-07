"""Swagger/OpenAPI phải khớp với API thật: mã lỗi, model phản hồi, Bearer JWT, ví dụ body chạy được."""
import pytest

from app.controllers.booking_controller import _http_status
from app.core import config
from app.schemas import (
    CancelBookingRequest,
    CreateBookingRequest,
    OtpBookingRequest,
    PayBookingRequest,
    UpdateBookingRequest,
)

SECURED = {
    ("post", "/api/booking"),
    ("get", "/api/booking"),
    ("get", "/api/booking/{booking_id}"),
    ("put", "/api/booking/{booking_id}"),
    ("delete", "/api/booking/{booking_id}"),
    ("post", "/api/booking/{booking_id}/pay"),
    ("post", "/api/booking/{booking_id}/otp"),
    ("post", "/api/booking/{booking_id}/vnpay"),
    ("post", "/api/booking/{booking_id}/cancel"),
}
PUBLIC = {("get", "/health"), ("get", "/api/booking/seats"), ("get", "/api/booking/availability")}

REQUEST_MODELS = {
    ("post", "/api/booking"): CreateBookingRequest,
    ("put", "/api/booking/{booking_id}"): UpdateBookingRequest,
    ("post", "/api/booking/{booking_id}/pay"): PayBookingRequest,
    ("post", "/api/booking/{booking_id}/otp"): OtpBookingRequest,
    ("post", "/api/booking/{booking_id}/vnpay"): OtpBookingRequest,
    ("post", "/api/booking/{booking_id}/cancel"): CancelBookingRequest,
}


@pytest.fixture
def spec(client):
    return client.get("/openapi.json").json()


def _operations(spec):
    for path, item in spec["paths"].items():
        for method, operation in item.items():
            yield method, path, operation


def _body_examples(operation):
    return operation["requestBody"]["content"]["application/json"]["examples"]


def test_swagger_ui_and_spec_are_served(client):
    assert client.get("/docs").status_code == 200
    assert client.get("/openapi.json").status_code == 200


def test_every_operation_is_classified_secured_or_public(spec):
    assert {(m, p) for m, p, _ in _operations(spec)} == SECURED | PUBLIC


def test_bearer_scheme_gives_swagger_an_authorize_button(spec):
    scheme = spec["components"]["securitySchemes"]["bearerAuth"]
    assert scheme == {**scheme, "type": "http", "scheme": "bearer", "bearerFormat": "JWT"}
    for method, path, operation in _operations(spec):
        if (method, path) in SECURED:
            assert operation["security"] == [{"bearerAuth": []}], (method, path)
            assert "401" in operation["responses"], (method, path)
        else:
            assert "security" not in operation, (method, path)


def test_no_fastapi_422_because_validation_errors_are_400(client, spec):
    assert not {"HTTPValidationError", "ValidationError"} & set(spec["components"]["schemas"])
    for method, path, operation in _operations(spec):
        assert "422" not in operation["responses"], (method, path)
    resp = client.get("/api/booking/seats", params={"showtimeId": "abc"})
    assert resp.status_code == 400
    assert resp.json()["code"] == "VALIDATION_ERROR"


def test_every_operation_documents_its_success_envelope(spec):
    for method, path, operation in _operations(spec):
        success = [code for code in operation["responses"] if code.startswith("2")]
        assert len(success) == 1, (method, path)
        ref = operation["responses"][success[0]]["content"]["application/json"]["schema"]["$ref"]
        assert ref.endswith("Envelope"), (method, path, ref)


def test_documented_error_examples_use_the_controller_status_table(spec):
    for method, path, operation in _operations(spec):
        assert "500" in operation["responses"], (method, path)
        for status, response in operation["responses"].items():
            if status.startswith("2"):
                continue
            content = response["content"]["application/json"]
            assert content["schema"]["$ref"].endswith("/ErrorEnvelope"), (method, path, status)
            for example in content["examples"].values():
                value = example["value"]
                assert value["status"] == "error" and value["message"], (method, path, status)
                assert _http_status(value["code"]) == int(status), (method, path, value["code"])


def test_request_examples_pass_the_real_request_validation(spec):
    for (method, path), model in REQUEST_MODELS.items():
        operation = spec["paths"][path][method]
        assert operation["requestBody"]["required"] is True
        examples = _body_examples(operation)
        assert examples, (method, path)
        for example in examples.values():
            model.model_validate(example["value"])


def test_create_documents_optional_idempotency_key_header(spec):
    params = spec["paths"]["/api/booking"]["post"]["parameters"]
    header = next(p for p in params if p["name"] == "Idempotency-Key")
    assert header["in"] == "header" and header["required"] is False


def test_swagger_examples_work_end_to_end(client, spec, monkeypatch):
    monkeypatch.setattr(config, "JWT_REQUIRED", False)
    monkeypatch.setattr(config, "OTP_REQUIRED", False)
    paths = spec["paths"]
    schemas = spec["components"]["schemas"]

    hold = _body_examples(paths["/api/booking"]["post"])["hold"]["value"]
    created = client.post("/api/booking", json=hold)
    assert created.status_code == 201, created.text
    data = created.json()["data"]
    assert data["status"] == "PENDING"
    assert set(schemas["BookingResultResponse"]["required"]) <= set(data)

    booking_id = data["id"]
    change = _body_examples(paths["/api/booking/{booking_id}"]["put"])["changeSeats"]["value"]
    updated = client.put(f"/api/booking/{booking_id}", json=change)
    assert updated.status_code == 200, updated.text
    assert updated.json()["data"]["seats"] == change["seats"]

    seats = client.get("/api/booking/seats", params={"showtimeId": hold["showtimeId"]})
    assert set(schemas["SeatsData"]["required"]) <= set(seats.json()["data"])

    owner = _body_examples(paths["/api/booking/{booking_id}/cancel"]["post"])["owner"]["value"]
    cancelled = client.post(f"/api/booking/{booking_id}/cancel", json=owner)
    assert cancelled.status_code == 200, cancelled.text
    assert cancelled.json()["data"]["status"] == "CANCELLED"
