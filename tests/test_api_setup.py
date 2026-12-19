import pytest

from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.api.config import APIConfig
from app.api.main import create_app


@pytest.fixture
def api_config(tmp_path):

    return APIConfig(
        _env_file=None,
        title="DevAgent Lab API",
        version="1.0.0",
        docs_enabled=True,
        job_storage_root=tmp_path / "jobs",
        cors_origins=[
            "http://localhost:5173",
            "http://127.0.0.1:5173",
        ],
    )


@pytest.fixture
def client(api_config):

    with TestClient(create_app(api_config)) as test_client:
        yield test_client


def test_health_endpoint(client):

    response = client.get("/api/health")

    assert response.status_code == 200

    assert response.json() == {
        "status": "ok",
        "service": "devagent-lab",
    }


def test_health_endpoint_rejects_post(client):

    response = client.post("/api/health")

    assert response.status_code == 405


def test_cors_allows_configured_origin(client):

    response = client.options(
        "/api/health",
        headers={
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "GET",
        },
    )

    assert response.status_code == 200

    assert (
        response.headers["access-control-allow-origin"]
        == "http://localhost:5173"
    )

    assert (
        response.headers["access-control-allow-credentials"]
        == "true"
    )


def test_cors_rejects_unknown_origin(client):

    response = client.options(
        "/api/health",
        headers={
            "Origin": "https://untrusted.example",
            "Access-Control-Request-Method": "GET",
        },
    )

    assert response.status_code == 400

    assert (
        "access-control-allow-origin"
        not in response.headers
    )


def test_wildcard_cors_origin_not_allowed():

    with pytest.raises(ValidationError):
        APIConfig(
            _env_file=None,
            cors_origins=["*"],
        )


def test_api_documentation_enabled(client):

    response = client.get("/docs")

    assert response.status_code == 200

    openapi_response = client.get("/openapi.json")

    assert openapi_response.status_code == 200

    assert (
        "/api/health"
        in openapi_response.json()["paths"]
    )


def test_api_documentation_disabled(api_config):

    config = api_config.model_copy(
        update={
            "docs_enabled": False,
        }
    )

    with TestClient(create_app(config)) as client:

        assert client.get("/docs").status_code == 404

        assert client.get("/redoc").status_code == 404

        assert (
            client.get("/openapi.json").status_code
            == 404
        )

        assert (
            client.get("/api/health").status_code
            == 200
        )


def test_api_environment_configuration(monkeypatch):

    monkeypatch.setenv(
        "API_CORS_ORIGINS",
        '["http://localhost:3000"]',
    )

    monkeypatch.setenv(
        "API_DOCS_ENABLED",
        "false",
    )

    config = APIConfig(_env_file=None)

    assert config.cors_origins == [
        "http://localhost:3000",
    ]

    assert config.docs_enabled is False