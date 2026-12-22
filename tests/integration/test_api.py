import logging
from uuid import UUID

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from ezcare_core.config import Settings
from ezcare_core.main import create_app


@pytest.fixture
def client() -> TestClient:
    return TestClient(create_app(Settings(_env_file=None)))


def test_versioned_health(client: TestClient) -> None:
    response = client.get("/api/v1/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "mode": "sandbox", "auth_mode": "unconfigured"}
    assert response.headers["cache-control"] == "no-store"
    assert UUID(response.headers["x-request-id"]).version == 4


@pytest.mark.parametrize("origin", ["http://localhost:5173", "http://127.0.0.1:5173"])
def test_allows_development_origins(client: TestClient, origin: str) -> None:
    headers = {"Origin": origin}
    preflight = client.options(
        "/api/v1/health", headers={**headers, "Access-Control-Request-Method": "GET"}
    )
    response = client.get("/api/v1/health", headers=headers)

    assert preflight.status_code == 200
    assert preflight.headers["access-control-allow-methods"] == "GET, POST"
    assert preflight.headers["access-control-allow-origin"] == origin
    assert response.headers["access-control-allow-origin"] == origin
    assert "access-control-allow-credentials" not in response.headers


def test_denies_unlisted_origin(client: TestClient) -> None:
    headers = {"Origin": "http://localhost:5174"}
    preflight = client.options(
        "/api/v1/health", headers={**headers, "Access-Control-Request-Method": "GET"}
    )
    response = client.get("/api/v1/health", headers=headers)

    assert preflight.status_code == 400
    assert "access-control-allow-origin" not in preflight.headers
    assert "access-control-allow-origin" not in response.headers


def test_denies_unlisted_method_in_preflight(client: TestClient) -> None:
    response = client.options(
        "/api/v1/health",
        headers={
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "PUT",
        },
    )

    assert response.status_code == 400


def test_http_errors_preserve_status_and_allowed_method(client: TestClient) -> None:
    missing = client.get("/api/v1/unknown")
    wrong_method = client.post("/api/v1/health")

    assert missing.status_code == 404
    assert missing.json() == {"detail": "Resource not found."}
    assert wrong_method.status_code == 405
    assert wrong_method.json() == {"detail": "Method not allowed."}
    assert wrong_method.headers["allow"] == "GET"


def test_http_exception_omits_detail_and_headers() -> None:
    app = create_app(Settings(_env_file=None))

    @app.get("/test/http-error")
    async def rejected() -> None:
        raise HTTPException(
            400, detail="synthetic-detail", headers={"X-Private": "synthetic-header"}
        )

    response = TestClient(app).get("/test/http-error")

    assert response.status_code == 400
    assert response.json() == {"detail": "Request could not be completed."}
    assert "x-private" not in response.headers


def test_validation_error_omits_request_input() -> None:
    app = create_app(Settings(_env_file=None))

    @app.post("/test/validation")
    async def accept_number(body: dict[str, int]) -> None:
        pass

    response = TestClient(app).post("/test/validation", json={"number": "synthetic-input"})

    assert response.status_code == 422
    assert response.json() == {"detail": "Invalid request."}


def test_unexpected_error_and_logs_omit_sensitive_content(caplog: pytest.LogCaptureFixture) -> None:
    app = create_app(Settings(_env_file=None))

    @app.post("/test/synthetic-path")
    async def fail(body: dict[str, str]) -> None:
        raise RuntimeError(body["value"])

    with caplog.at_level(logging.INFO, logger="ezcare_core"):
        response = TestClient(app).post(
            "/test/synthetic-path?token=synthetic-query",
            headers={
                "Authorization": "Bearer synthetic-token",
                "Cookie": "session=synthetic-cookie",
                "Origin": "http://localhost:5173",
                "X-Request-ID": "synthetic-id",
            },
            json={"value": "synthetic-body"},
        )

    assert response.status_code == 500
    assert response.json() == {"detail": "Internal server error."}
    assert response.headers["access-control-allow-origin"] == "http://localhost:5173"
    request_id = response.headers["x-request-id"]
    assert UUID(request_id).version == 4
    assert f"request_completed request_id={request_id} status=500" in caplog.text
    assert "synthetic-" not in caplog.text
    assert all(record.exc_info is None for record in caplog.records)
