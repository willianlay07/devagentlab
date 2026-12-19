import pytest

from fastapi.testclient import TestClient
from pydantic import SecretStr
from pwdlib import PasswordHash

from app.api.auth import SESSION_COOKIE_NAME
from app.api.config import APIConfig
from app.api.main import create_app


TEST_USERNAME = "admin"

TEST_PASSWORD = "devagent-test-password"


@pytest.fixture(scope="module")
def password_hash():

    return PasswordHash.recommended().hash(
        TEST_PASSWORD
    )


@pytest.fixture
def auth_config(password_hash, tmp_path):

    return APIConfig(
        _env_file=None,
        admin_username=TEST_USERNAME,
        admin_password_hash=SecretStr(password_hash),
        auth_session_ttl_seconds=3600,
        auth_cookie_secure=False,
        docs_enabled=True,
        job_storage_root=tmp_path / "jobs",
    )


@pytest.fixture
def client(auth_config):

    with TestClient(
        create_app(auth_config)
    ) as test_client:

        yield test_client


def login_admin(client):

    return client.post(
        "/api/auth/login",
        json={
            "username": TEST_USERNAME,
            "password": TEST_PASSWORD,
        },
    )


def test_login_success(client):

    response = login_admin(client)

    assert response.status_code == 200

    assert response.json()["username"] == TEST_USERNAME

    assert response.json()["csrf_token"]

    assert SESSION_COOKIE_NAME in client.cookies

    assert "password" not in response.json()


def test_login_invalid_password(client):

    response = client.post(
        "/api/auth/login",
        json={
            "username": TEST_USERNAME,
            "password": "incorrect-password",
        },
    )

    assert response.status_code == 401

    assert SESSION_COOKIE_NAME not in client.cookies


def test_login_invalid_username(client):

    response = client.post(
        "/api/auth/login",
        json={
            "username": "unknown-user",
            "password": TEST_PASSWORD,
        },
    )

    assert response.status_code == 401


def test_login_missing_password(client):

    response = client.post(
        "/api/auth/login",
        json={
            "username": TEST_USERNAME,
        },
    )

    assert response.status_code == 422


def test_me_without_authentication(client):

    response = client.get("/api/auth/me")

    assert response.status_code == 401


def test_me_with_authentication(client):

    login_response = login_admin(client)

    response = client.get("/api/auth/me")

    assert response.status_code == 200

    assert response.json() == login_response.json()


def test_logout_success(client):

    login_response = login_admin(client)

    csrf_token = login_response.json()["csrf_token"]

    response = client.post(
        "/api/auth/logout",
        headers={
            "X-CSRF-Token": csrf_token,
        },
    )

    assert response.status_code == 200

    assert response.json() == {
        "status": "ok",
    }

    assert client.get("/api/auth/me").status_code == 401


def test_logout_requires_csrf_token(client):

    login_admin(client)

    response = client.post("/api/auth/logout")

    assert response.status_code == 403

    assert client.get("/api/auth/me").status_code == 200


def test_logout_rejects_invalid_csrf_token(client):

    login_admin(client)

    response = client.post(
        "/api/auth/logout",
        headers={
            "X-CSRF-Token": "invalid-token",
        },
    )

    assert response.status_code == 403


def test_revoked_session_cannot_be_reused(client):

    login_response = login_admin(client)

    session_id = client.cookies.get(
        SESSION_COOKIE_NAME
    )

    client.post(
        "/api/auth/logout",
        headers={
            "X-CSRF-Token": (
                login_response.json()["csrf_token"]
            ),
        },
    )

    response = client.get(
        "/api/auth/me",
        headers={
            "Cookie": (
                f"{SESSION_COOKIE_NAME}={session_id}"
            ),
        },
    )

    assert response.status_code == 401


def test_expired_session(client, monkeypatch):

    auth_service = client.app.state.auth_service

    monkeypatch.setattr(
        auth_service,
        "_clock",
        lambda: 1000.0,
    )

    login_admin(client)

    monkeypatch.setattr(
        auth_service,
        "_clock",
        lambda: 4601.0,
    )

    response = client.get("/api/auth/me")

    assert response.status_code == 401


def test_login_cookie_security(client):

    response = login_admin(client)

    cookie_header = (
        response.headers["set-cookie"].lower()
    )

    assert "httponly" in cookie_header

    assert "samesite=strict" in cookie_header

    assert "max-age=3600" in cookie_header

    assert "path=/api" in cookie_header


def test_secure_cookie_configuration(auth_config):

    config = auth_config.model_copy(
        update={
            "auth_cookie_secure": True,
        }
    )

    with TestClient(
        create_app(config),
        base_url="https://testserver",
    ) as client:

        response = login_admin(client)

        assert response.status_code == 200

        assert (
            "secure"
            in response.headers["set-cookie"].lower()
        )


def test_missing_admin_password_configuration(
    auth_config,
):

    config = auth_config.model_copy(
        update={
            "admin_password_hash": None,
        }
    )

    with TestClient(create_app(config)) as client:

        response = login_admin(client)

        assert response.status_code == 503


def test_health_remains_public(client):

    response = client.get("/api/health")

    assert response.status_code == 200