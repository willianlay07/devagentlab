from threading import Event

import pytest

from fastapi.testclient import TestClient
from pydantic import SecretStr
from pwdlib import PasswordHash

from app.api.config import APIConfig
from app.api.main import create_app
from app.api.schemas import JobResult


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
        job_max_active=3,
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


@pytest.fixture
def project(client, csrf_headers):

    response = client.post(
        "/api/projects",
        headers=csrf_headers,
        json={
            "name": "Test Website",
            "instruction": "Create a test website.",
        },
    )

    assert response.status_code == 201

    return response.json()


def successful_runner(on_progress):

    on_progress(
        "coding",
        "Generating website.",
    )

    return JobResult(
        summary="Website generated.",
    )


def test_job_api_requires_authentication(client):

    response = client.get(
        "/api/jobs/job_test"
    )

    assert response.status_code == 401


def test_missing_job_api(client, csrf_headers):

    response = client.get(
        f"/api/jobs/job_{'0' * 32}"
    )

    assert response.status_code == 404


def test_get_job_api(
    client,
    project,
):

    manager = (
        client.app.state.background_task_manager
    )

    job = manager.submit(
        owner="admin",
        project_id=project["project_id"],
        operation="generate",
        runner=successful_runner,
    )

    response = client.get(
        f"/api/jobs/{job.job_id}"
    )

    assert response.status_code == 200

    assert (
        response.json()["job_id"]
        == job.job_id
    )

    assert response.json()["status"] in {
        "queued",
        "running",
        "completed",
    }


def test_project_job_history(
    client,
    project,
):

    manager = (
        client.app.state.background_task_manager
    )

    job = manager.submit(
        owner="admin",
        project_id=project["project_id"],
        operation="generate",
        runner=successful_runner,
    )

    project_id = project["project_id"]

    response = client.get(
        f"/api/projects/{project_id}/jobs"
    )

    assert response.status_code == 200

    assert len(response.json()) == 1

    assert (
        response.json()[0]["job_id"]
        == job.job_id
    )


def test_cancel_job_requires_csrf(
    client,
    csrf_headers,
):

    response = client.post(
        "/api/jobs/job_test/cancel"
    )

    assert response.status_code == 403


def test_cancel_queued_job_api(
    client,
    project,
    csrf_headers,
):

    manager = (
        client.app.state.background_task_manager
    )

    project_manager = (
        client.app.state.project_manager
    )

    another_project = (
        project_manager.create_project(
            owner="admin",
            name="Second Project",
            instruction="Create another website.",
        )
    )

    started = Event()

    release = Event()

    def blocking_runner(on_progress):

        started.set()

        if not release.wait(timeout=5):
            raise TimeoutError(
                "Test worker timed out."
            )

        return JobResult()

    try:

        manager.submit(
            owner="admin",
            project_id=project["project_id"],
            operation="generate",
            runner=blocking_runner,
        )

        assert started.wait(timeout=3)

        queued_job = manager.submit(
            owner="admin",
            project_id=another_project.project_id,
            operation="generate",
            runner=successful_runner,
        )

        response = client.post(
            f"/api/jobs/{queued_job.job_id}/cancel",
            headers=csrf_headers,
        )

        assert response.status_code == 200

        assert (
            response.json()["status"]
            == "cancelled"
        )

    finally:

        release.set()