import pytest

from fastapi.testclient import TestClient
from pydantic import SecretStr
from pwdlib import PasswordHash

from app.api.config import APIConfig
from app.api.main import create_app


TEST_PASSWORD = "devagent-test-password"


@pytest.fixture(scope="module")
def password_hash():

    return PasswordHash.recommended().hash(
        TEST_PASSWORD
    )


@pytest.fixture
def client(tmp_path, password_hash):

    config = APIConfig(
        _env_file=None,
        admin_username="admin",
        admin_password_hash=SecretStr(password_hash),
        auth_cookie_secure=False,
        project_storage_root=tmp_path / "projects",
        job_storage_root=tmp_path / "jobs",
    )

    with TestClient(
        create_app(config)
    ) as test_client:

        yield test_client


@pytest.fixture
def csrf_headers(client):

    response = client.post(
        "/api/auth/login",
        json={
            "username": "admin",
            "password": TEST_PASSWORD,
        },
    )

    assert response.status_code == 200

    return {
        "X-CSRF-Token": response.json()["csrf_token"],
    }


def create_test_project(
    client,
    csrf_headers,
):

    return client.post(
        "/api/projects",
        headers=csrf_headers,
        json={
            "name": "Personal Portfolio",
            "instruction": "Create a portfolio website.",
        },
    )


def test_projects_requires_authentication(client):

    response = client.get("/api/projects")

    assert response.status_code == 401


def test_create_project_without_authentication(client):

    response = client.post(
        "/api/projects",
        json={
            "name": "Portfolio",
            "instruction": "Create a website.",
        },
    )

    assert response.status_code == 401


def test_create_project_requires_csrf(
    client,
    csrf_headers,
):

    response = client.post(
        "/api/projects",
        json={
            "name": "Portfolio",
            "instruction": "Create a website.",
        },
    )

    assert response.status_code == 403


def test_create_project_api(
    client,
    csrf_headers,
):

    response = create_test_project(
        client,
        csrf_headers,
    )

    assert response.status_code == 201

    project = response.json()

    assert project["owner"] == "admin"

    assert project["status"] == "draft"

    assert project["workspace_id"] is None

    assert project["project_id"]


def test_list_projects_api(
    client,
    csrf_headers,
):

    create_test_project(
        client,
        csrf_headers,
    )

    response = client.get("/api/projects")

    assert response.status_code == 200

    assert len(response.json()) == 1


def test_get_project_api(
    client,
    csrf_headers,
):

    project = create_test_project(
        client,
        csrf_headers,
    ).json()

    response = client.get(
        f"/api/projects/{project['project_id']}"
    )

    assert response.status_code == 200

    assert response.json() == project


def test_get_missing_project_api(
    client,
    csrf_headers,
):

    project_id = "proj_" + "0" * 32

    response = client.get(
        f"/api/projects/{project_id}"
    )

    assert response.status_code == 404


def test_invalid_project_input(
    client,
    csrf_headers,
):

    response = client.post(
        "/api/projects",
        headers=csrf_headers,
        json={
            "name": "   ",
            "instruction": "Create a website.",
        },
    )

    assert response.status_code == 422


def test_rename_project_api(
    client,
    csrf_headers,
):

    project = create_test_project(
        client,
        csrf_headers,
    ).json()

    project_id = project["project_id"]

    response = client.patch(
        f"/api/projects/{project_id}",
        headers=csrf_headers,
        json={
            "name": "Updated Portfolio",
        },
    )

    assert response.status_code == 200

    assert (
        response.json()["name"]
        == "Updated Portfolio"
    )


def test_archive_project_api(
    client,
    csrf_headers,
):

    project = create_test_project(
        client,
        csrf_headers,
    ).json()

    project_id = project["project_id"]

    response = client.delete(
        f"/api/projects/{project_id}",
        headers=csrf_headers,
    )

    assert response.status_code == 204

    assert response.content == b""

    assert client.get(
        "/api/projects"
    ).json() == []

    assert client.get(
        f"/api/projects/{project_id}"
    ).status_code == 404