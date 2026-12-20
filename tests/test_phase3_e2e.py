import io
import time
import zipfile

from html import escape
from pathlib import Path
from threading import Event
from urllib.parse import urlsplit
from uuid import uuid4

import pytest

from fastapi.testclient import TestClient

from app.api.auth import PASSWORD_HASHER
from app.api.config import APIConfig
from app.api.main import create_app
from app.api.preview_service import PreviewAccessError


class RuntimeControl:

    def __init__(self):

        self.entered = Event()
        self.release = Event()
        self.release.set()
        self.fail = False


class FakeWebsiteRuntime:

    def __init__(self, workspace_root: Path, control):

        self.workspace_root = workspace_root
        self.control = control

    def run(
        self,
        instruction,
        on_update=None,
        project_id=None,
        original_instruction="",
    ):

        workspace_id = (
            project_id
            or f"project_{uuid4().hex}"
        )

        task_id = f"task_{uuid4().hex}"

        if on_update:
            on_update("plan_website", {})
            on_update("invoke_coding_agent", {})

        self.control.entered.set()

        if not self.control.release.wait(timeout=15):
            raise RuntimeError(
                "Test runtime was not released."
            )

        if self.control.fail:
            return {
                "status": "failed",
                "project_id": workspace_id,
                "task_id": task_id,
                "usage": {
                    "status": "budget_exceeded",
                    "budget_exceeded": True,
                },
            }

        workspace = self.workspace_root / workspace_id

        css_dir = workspace / "assets" / "css"
        js_dir = workspace / "assets" / "js"

        css_dir.mkdir(parents=True, exist_ok=True)
        js_dir.mkdir(parents=True, exist_ok=True)

        content = escape(instruction)

        (workspace / "index.html").write_text(
            f"""<!DOCTYPE html>
<html lang="en">
<head>
    <title>Integration Test</title>
    <link rel="stylesheet" href="assets/css/output.css">
</head>
<body>
    <h1>{content}</h1>
    <script src="assets/js/main.js"></script>
</body>
</html>""",
            encoding="utf-8",
        )

        (css_dir / "output.css").write_text(
            "body { color: navy; }",
            encoding="utf-8",
        )

        (js_dir / "main.js").write_text(
            'console.log("Website ready");',
            encoding="utf-8",
        )

        if on_update:
            on_update("evaluate_website", {})
            on_update("finalize_usage", {})

        return {
            "status": "completed",
            "project_id": workspace_id,
            "task_id": task_id,
            "generated_files": [
                "index.html",
                "assets/css/output.css",
                "assets/js/main.js",
            ],
            "usage": {
                "status": "completed",
                "total_input_tokens": 1000,
                "total_output_tokens": 500,
                "total_tokens": 1500,
                "model_calls": 2,
                "estimated_cost_usd": 0.02,
                "execution_seconds": 1.5,
                "max_task_tokens": 300000,
                "max_task_cost_usd": 2.0,
                "budget_exceeded": False,
            },
            "evaluation_result": {
                "status": "completed",
                "passed": True,
                "score": 95,
                "total_errors": 0,
                "total_warnings": 0,
            },
        }

@pytest.fixture
def e2e_client(tmp_path):

    control = RuntimeControl()

    config = APIConfig(
        _env_file=None,
        admin_username="admin",
        admin_password_hash=PASSWORD_HASHER.hash(
            "test-password"
        ),
        auth_cookie_secure=False,
        project_storage_root=tmp_path / "projects",
        job_storage_root=tmp_path / "jobs",
        preview_workspace_root=tmp_path / "workspaces",
        preview_base_url="http://localhost:8001",
        preview_frame_ancestors=[
            "http://127.0.0.1:5173"
        ],
        preview_signing_secret="test-secret-" * 4,
        job_max_active=3,
    )

    application = create_app(
        config=config,
        runtime_factory=lambda: FakeWebsiteRuntime(
            config.preview_workspace_root,
            control,
        ),
    )

    with TestClient(application) as client:

        response = client.post(
            "/api/auth/login",
            json={
                "username": "admin",
                "password": "test-password",
            },
        )

        assert response.status_code == 200

        client.headers.update({
            "X-CSRF-Token": response.json()["csrf_token"],
        })

        try:
            yield client, application, control

        finally:
            control.release.set()


def create_project(client):

    response = client.post(
        "/api/projects",
        json={
            "name": "Integration Website",
            "instruction": "Create a personal website",
        },
    )

    assert response.status_code == 201

    return response.json()


def wait_for_job(client, job_id):

    deadline = time.monotonic() + 10

    while time.monotonic() < deadline:

        response = client.get(
            f"/api/jobs/{job_id}"
        )

        assert response.status_code == 200

        job = response.json()

        if job["status"] in {
            "completed",
            "failed",
            "cancelled",
            "interrupted",
        }:
            return job

        time.sleep(0.05)

    pytest.fail(f"Job did not finish: {job_id}")


def generate_project(client, project_id):

    response = client.post(
        f"/api/projects/{project_id}/generate"
    )

    assert response.status_code == 202

    job = wait_for_job(
        client,
        response.json()["job_id"],
    )

    assert job["status"] == "completed", job

    return job


def request_preview(client, project_id):

    response = client.post(
        f"/api/projects/{project_id}/preview"
    )

    assert response.status_code == 200

    url = response.json()["preview_url"]

    return urlsplit(url).path.split("/")[2]

def test_complete_project_lifecycle(e2e_client):

    client, app, _ = e2e_client

    # 1. Verify authentication
    response = client.get("/api/auth/me")

    assert response.status_code == 200

    # 2. Create a project
    project = create_project(client)
    project_id = project["project_id"]

    assert project["status"] == "draft"

    # 3. Generate the website
    generation = generate_project(
        client,
        project_id,
    )

    assert (
        generation["result"]["usage"]["total_tokens"]
        == 1500
    )

    assert (
        generation["result"]["evaluation"]["passed"]
        is True
    )

    # 4. Verify persistent project state
    response = client.get(
        f"/api/projects/{project_id}"
    )

    assert response.status_code == 200

    project = response.json()

    assert project["status"] == "ready"

    workspace_id = project["workspace_id"]

    assert workspace_id is not None

    # 5. Request website preview
    ticket = request_preview(
        client,
        project_id,
    )

    content, _ = app.state.preview_service.read_asset(
        ticket=ticket,
        asset_path="index.html",
    )

    assert b"Create a personal website" in content

    # 6. Verify CSS preview
    content, _ = app.state.preview_service.read_asset(
        ticket=ticket,
        asset_path="assets/css/output.css",
    )

    assert b"color: navy" in content

    # 7. Download website ZIP
    response = client.get(
        f"/api/projects/{project_id}/download"
    )

    assert response.status_code == 200

    with zipfile.ZipFile(
        io.BytesIO(response.content)
    ) as archive:

        assert set(archive.namelist()) == {
            "index.html",
            "assets/css/output.css",
            "assets/js/main.js",
        }

    # 8. Submit follow-up modification
    response = client.post(
        f"/api/projects/{project_id}/modify",
        json={
            "instruction": "Update website design",
        },
    )

    assert response.status_code == 202

    modification = wait_for_job(
        client,
        response.json()["job_id"],
    )

    assert modification["status"] == "completed"

    # 9. Verify workspace reuse
    response = client.get(
        f"/api/projects/{project_id}"
    )

    assert response.status_code == 200

    project = response.json()

    assert project["status"] == "ready"
    assert project["workspace_id"] == workspace_id

    # 10. Verify old preview ticket is invalid
    with pytest.raises(PreviewAccessError):

        app.state.preview_service.read_asset(
            ticket=ticket,
            asset_path="index.html",
        )

    # 11. Request updated website preview
    new_ticket = request_preview(
        client,
        project_id,
    )

    content, _ = app.state.preview_service.read_asset(
        ticket=new_ticket,
        asset_path="index.html",
    )

    assert b"Update website design" in content

    # 12. Download updated website
    response = client.get(
        f"/api/projects/{project_id}/download"
    )

    assert response.status_code == 200

    with zipfile.ZipFile(
        io.BytesIO(response.content)
    ) as archive:

        assert (
            b"Update website design"
            in archive.read("index.html")
        )

    # 13. Verify job history
    response = client.get(
        f"/api/projects/{project_id}/jobs"
    )

    assert response.status_code == 200

    jobs = response.json()

    assert len(jobs) == 2
    assert jobs[0]["operation"] == "modify"
    assert jobs[1]["operation"] == "generate"

    # 14. Archive project
    response = client.delete(
        f"/api/projects/{project_id}"
    )

    assert response.status_code == 204

    response = client.get(
        f"/api/projects/{project_id}"
    )

    assert response.status_code == 404

    # 15. Verify physical website files remain
    workspace = (
        app.state.preview_service.workspace_root
        / workspace_id
    )

    assert (workspace / "index.html").exists()

    # 16. Logout
    response = client.post("/api/auth/logout")

    assert response.status_code == 200

    response = client.get("/api/projects")

    assert response.status_code == 401

def test_active_job_protection(e2e_client):

    client, _, control = e2e_client

    project = create_project(client)
    project_id = project["project_id"]

    # Generate the initial website.
    generate_project(client, project_id)

    # Hold the next job in the running state.
    control.entered.clear()
    control.release.clear()

    try:

        # Start a modification job.
        response = client.post(
            f"/api/projects/{project_id}/modify",
            json={
                "instruction": "Change website color",
            },
        )

        assert response.status_code == 202

        job_id = response.json()["job_id"]

        # Wait until the fake runtime starts.
        assert control.entered.wait(timeout=5)

        # Prevent overlapping modification jobs.
        response = client.post(
            f"/api/projects/{project_id}/modify",
            json={
                "instruction": "Another modification",
            },
        )

        assert response.status_code == 409

        # Prevent preview during modification.
        response = client.post(
            f"/api/projects/{project_id}/preview"
        )

        assert response.status_code == 409

        # Prevent download during modification.
        response = client.get(
            f"/api/projects/{project_id}/download"
        )

        assert response.status_code == 409

        assert response.json()["detail"] == (
            "Project has an active job."
        )

        # Prevent archiving during modification.
        response = client.delete(
            f"/api/projects/{project_id}"
        )

        assert response.status_code == 409

    finally:

        # Allow the modification job to finish.
        control.release.set()

    job = wait_for_job(client, job_id)

    assert job["status"] == "completed"

def test_failed_modification_requires_review(
    e2e_client,
):

    client, _, control = e2e_client

    project = create_project(client)
    project_id = project["project_id"]

    # Generate the initial website successfully.
    generate_project(client, project_id)

    # Simulate an agent token budget failure.
    control.fail = True

    response = client.post(
        f"/api/projects/{project_id}/modify",
        json={
            "instruction": "Modify the website",
        },
    )

    assert response.status_code == 202

    job = wait_for_job(
        client,
        response.json()["job_id"],
    )

    # Verify failed job status.
    assert job["status"] == "failed"

    # Verify budget failure is recorded.
    assert (
        job["result"]["usage"]["budget_exceeded"]
        is True
    )

    # Verify the project requires review.
    response = client.get(
        f"/api/projects/{project_id}"
    )

    assert response.status_code == 200

    assert (
        response.json()["status"]
        == "needs_review"
    )

    # Do not permit preview of an unverified website.
    response = client.post(
        f"/api/projects/{project_id}/preview"
    )

    assert response.status_code == 409

    # Do not permit download.
    response = client.get(
        f"/api/projects/{project_id}/download"
    )

    assert response.status_code == 409