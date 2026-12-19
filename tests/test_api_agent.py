import time

from threading import Event

import pytest

from fastapi.testclient import TestClient
from pydantic import SecretStr
from pwdlib import PasswordHash

from app.api.config import APIConfig
from app.api.main import create_app


TEST_PASSWORD = "devagent-test-password"

WORKSPACE_ID = "project_" + "1" * 32

RUNTIME_TASK_ID = "task_" + "2" * 32


class FakeAgentRuntime:

    def __init__(self):

        self.calls = []

        self.output_overrides = {}

        self.raise_error = False

        self.started = Event()

        self.release = None

    def run(
        self,
        instruction,
        on_update=None,
        *,
        project_id=None,
        original_instruction="",
    ):

        self.calls.append(
            {
                "instruction": instruction,
                "project_id": project_id,
                "original_instruction": original_instruction,
            }
        )

        if on_update is not None:

            on_update(
                "initialize_task",
                {},
            )

            on_update(
                "invoke_coding_agent",
                {},
            )

        self.started.set()

        if self.release is not None:

            if not self.release.wait(timeout=5):

                raise TimeoutError(
                    "Test worker timed out."
                )

        if self.raise_error:

            raise RuntimeError(
                "Simulated runtime failure."
            )

        if on_update is not None:

            on_update(
                "evaluate_website",
                {},
            )

        return {
            "task_id": RUNTIME_TASK_ID,
            "project_id": project_id or WORKSPACE_ID,
            "status": "completed",
            "generated_files": [
                "index.html",
                "assets/css/style.css",
            ],
            "workspace_path": "/private/workspaces/test",
            "evaluation_result": {
                "status": "passed",
                "passed": True,
                "score": 95,
                "report_path": "/private/reports/test.json",
            },
            "usage": {
                "status": "completed",
                "total_input_tokens": 8000,
                "total_output_tokens": 2000,
                "total_tokens": 10000,
                "model_calls": 3,
                "estimated_cost_usd": 0.10,
                "execution_seconds": 2.5,
                "budget_exceeded": False,
            },
            **self.output_overrides,
        }


@pytest.fixture(scope="module")
def password_hash():

    return PasswordHash.recommended().hash(
        TEST_PASSWORD
    )


@pytest.fixture
def runtime():

    return FakeAgentRuntime()


@pytest.fixture
def client(
    tmp_path,
    password_hash,
    runtime,
):

    config = APIConfig(
        _env_file=None,
        admin_username="admin",
        admin_password_hash=SecretStr(password_hash),
        auth_cookie_secure=False,
        project_storage_root=tmp_path / "projects",
        job_storage_root=tmp_path / "jobs",
        job_max_active=3,
    )

    application = create_app(
        config,
        runtime_factory=lambda: runtime,
    )

    with TestClient(application) as test_client:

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


def create_project(client, csrf_headers):

    response = client.post(
        "/api/projects",
        headers=csrf_headers,
        json={
            "name": "Personal Portfolio",
            "instruction": (
                "Create a personal portfolio website."
            ),
        },
    )

    assert response.status_code == 201

    return response.json()


@pytest.fixture
def project(client, csrf_headers):

    return create_project(
        client,
        csrf_headers,
    )


def wait_for_job(
    client,
    job_id,
    timeout=5,
):

    deadline = time.monotonic() + timeout

    terminal_statuses = {
        "completed",
        "failed",
        "cancelled",
        "interrupted",
    }

    while time.monotonic() < deadline:

        response = client.get(
            f"/api/jobs/{job_id}"
        )

        assert response.status_code == 200

        job = response.json()

        if job["status"] in terminal_statuses:

            return job

        time.sleep(0.01)

    pytest.fail(
        "Job did not reach a terminal status."
    )


def generate_project(
    client,
    project,
    csrf_headers,
):

    project_id = project["project_id"]

    response = client.post(
        f"/api/projects/{project_id}/generate",
        headers=csrf_headers,
    )

    assert response.status_code == 202

    return wait_for_job(
        client,
        response.json()["job_id"],
    )


def test_generate_website(
    client,
    project,
    csrf_headers,
    runtime,
):

    job = generate_project(
        client,
        project,
        csrf_headers,
    )

    assert job["status"] == "completed"

    assert (
        job["result"]["workspace_id"]
        == WORKSPACE_ID
    )

    assert (
        job["result"]["runtime_task_id"]
        == RUNTIME_TASK_ID
    )

    assert runtime.calls[0]["project_id"] is None

    assert (
        runtime.calls[0]["instruction"]
        == project["original_instruction"]
    )

    project_id = project["project_id"]

    saved_project = client.get(
        f"/api/projects/{project_id}"
    ).json()

    assert saved_project["status"] == "ready"

    assert (
        saved_project["workspace_id"]
        == WORKSPACE_ID
    )


def test_execution_result_summary(
    client,
    project,
    csrf_headers,
):

    job = generate_project(
        client,
        project,
        csrf_headers,
    )

    result = job["result"]

    assert result["usage"]["total_tokens"] == 10000

    assert (
        result["usage"]["estimated_cost_usd"]
        == 0.10
    )

    assert result["evaluation"]["score"] == 95

    assert "index.html" in result["generated_files"]

    assert "workspace_path" not in result

    assert "report_path" not in result["evaluation"]


def test_modify_existing_website(
    client,
    project,
    csrf_headers,
    runtime,
):

    generate_project(
        client,
        project,
        csrf_headers,
    )

    project_id = project["project_id"]

    response = client.post(
        f"/api/projects/{project_id}/modify",
        headers=csrf_headers,
        json={
            "instruction": "Change the theme to navy.",
        },
    )

    assert response.status_code == 202

    job = wait_for_job(
        client,
        response.json()["job_id"],
    )

    assert job["status"] == "completed"

    assert job["operation"] == "modify"

    assert (
        runtime.calls[1]["project_id"]
        == WORKSPACE_ID
    )

    assert (
        runtime.calls[1]["original_instruction"]
        == project["original_instruction"]
    )

    assert (
        runtime.calls[1]["instruction"]
        == "Change the theme to navy."
    )

    history = client.get(
        f"/api/projects/{project_id}/jobs"
    ).json()

    assert len(history) == 2


def test_modify_draft_project_rejected(
    client,
    project,
    csrf_headers,
):

    project_id = project["project_id"]

    response = client.post(
        f"/api/projects/{project_id}/modify",
        headers=csrf_headers,
        json={
            "instruction": "Change the color.",
        },
    )

    assert response.status_code == 409


def test_generate_existing_project_rejected(
    client,
    project,
    csrf_headers,
):

    generate_project(
        client,
        project,
        csrf_headers,
    )

    project_id = project["project_id"]

    response = client.post(
        f"/api/projects/{project_id}/generate",
        headers=csrf_headers,
    )

    assert response.status_code == 409


def test_agent_endpoints_require_authentication(client):

    project_id = "proj_" + "0" * 32

    generate_response = client.post(
        f"/api/projects/{project_id}/generate"
    )

    modify_response = client.post(
        f"/api/projects/{project_id}/modify",
        json={
            "instruction": "Change the color.",
        },
    )

    assert generate_response.status_code == 401

    assert modify_response.status_code == 401


def test_agent_endpoints_require_csrf(
    client,
    project,
):

    project_id = project["project_id"]

    generate_response = client.post(
        f"/api/projects/{project_id}/generate"
    )

    modify_response = client.post(
        f"/api/projects/{project_id}/modify",
        json={
            "instruction": "Change the color.",
        },
    )

    assert generate_response.status_code == 403

    assert modify_response.status_code == 403


def test_invalid_modification_instruction(
    client,
    project,
    csrf_headers,
):

    project_id = project["project_id"]

    response = client.post(
        f"/api/projects/{project_id}/modify",
        headers=csrf_headers,
        json={
            "instruction": "   ",
        },
    )

    assert response.status_code == 422


def test_failed_generation_preserves_usage(
    client,
    project,
    csrf_headers,
    runtime,
):

    runtime.output_overrides = {
        "status": "failed",
        "usage": {
            "status": "budget_exceeded",
            "budget_exceeded": True,
            "total_tokens": 300000,
            "estimated_cost_usd": 1.85,
        },
    }

    job = generate_project(
        client,
        project,
        csrf_headers,
    )

    assert job["status"] == "failed"

    assert job["error"] == "Task usage budget exceeded."

    assert (
        job["result"]["usage"]["total_tokens"]
        == 300000
    )

    project_id = project["project_id"]

    saved_project = client.get(
        f"/api/projects/{project_id}"
    ).json()

    assert saved_project["status"] == "draft"

    assert saved_project["workspace_id"] is None


def test_failed_modification_requires_review(
    client,
    project,
    csrf_headers,
    runtime,
):

    generate_project(
        client,
        project,
        csrf_headers,
    )

    runtime.output_overrides = {
        "status": "failed",
        "modification_result": {
            "status": "failed",
            "rolled_back": True,
        },
    }

    project_id = project["project_id"]

    response = client.post(
        f"/api/projects/{project_id}/modify",
        headers=csrf_headers,
        json={
            "instruction": "Change the layout.",
        },
    )

    assert response.status_code == 202

    job = wait_for_job(
        client,
        response.json()["job_id"],
    )

    assert job["status"] == "failed"

    assert job["result"]["rolled_back"] is True

    saved_project = client.get(
        f"/api/projects/{project_id}"
    ).json()

    assert saved_project["status"] == "needs_review"

    assert (
        saved_project["workspace_id"]
        == WORKSPACE_ID
    )


def test_runtime_exception(
    client,
    project,
    csrf_headers,
    runtime,
):

    runtime.raise_error = True

    job = generate_project(
        client,
        project,
        csrf_headers,
    )

    assert job["status"] == "failed"

    assert job["result"] is None

    assert (
        job["error"]
        == "Background execution failed."
    )


def test_active_project_prevents_conflicting_operations(
    client,
    project,
    csrf_headers,
    runtime,
):

    runtime.release = Event()

    project_id = project["project_id"]

    try:

        response = client.post(
            f"/api/projects/{project_id}/generate",
            headers=csrf_headers,
        )

        assert response.status_code == 202

        assert runtime.started.wait(timeout=3)

        duplicate_response = client.post(
            f"/api/projects/{project_id}/generate",
            headers=csrf_headers,
        )

        assert duplicate_response.status_code == 409

        archive_response = client.delete(
            f"/api/projects/{project_id}",
            headers=csrf_headers,
        )

        assert archive_response.status_code == 409

    finally:

        runtime.release.set()


def test_generate_missing_project(
    client,
    csrf_headers,
):

    project_id = "proj_" + "0" * 32

    response = client.post(
        f"/api/projects/{project_id}/generate",
        headers=csrf_headers,
    )

    assert response.status_code == 404


def test_modification_rejects_unexpected_workspace(
    client,
    project,
    csrf_headers,
    runtime,
):

    generate_project(
        client,
        project,
        csrf_headers,
    )

    runtime.output_overrides = {
        "project_id": "project_" + "9" * 32,
    }

    project_id = project["project_id"]

    response = client.post(
        f"/api/projects/{project_id}/modify",
        headers=csrf_headers,
        json={
            "instruction": "Update the layout.",
        },
    )

    assert response.status_code == 202

    job = wait_for_job(
        client,
        response.json()["job_id"],
    )

    assert job["status"] == "failed"

    saved_project = client.get(
        f"/api/projects/{project_id}"
    ).json()

    assert (
        saved_project["workspace_id"]
        == WORKSPACE_ID
    )