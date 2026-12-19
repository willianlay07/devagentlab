import io
import zipfile

from uuid import uuid4

import pytest

from fastapi.testclient import TestClient

from app.api.auth import PASSWORD_HASHER
from app.api.config import APIConfig
from app.api.main import create_app
from app.managers.export_manager import (
    WebsiteExportManager,
)


@pytest.fixture
def export_client(tmp_path):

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
    )

    application = create_app(config=config)

    with TestClient(application) as client:

        response = client.post(
            "/api/auth/login",
            json={
                "username": "admin",
                "password": "test-password",
            },
        )

        assert response.status_code == 200

        manager = application.state.project_manager

        project = manager.create_project(
            owner="admin",
            name="Studio North",
            instruction="Create a website",
        )

        workspace_id = f"project_{uuid4().hex}"

        workspace = (
            config.preview_workspace_root
            / workspace_id
        )

        workspace.mkdir(
            parents=True,
        )

        (workspace / "index.html").write_text(
            "<h1>Studio North</h1>"
        )

        manager.link_workspace(
            project_id=project.project_id,
            owner="admin",
            workspace_id=workspace_id,
            task_id="task_test",
        )

        yield (
            client,
            application,
            project,
            workspace,
        )


def test_download_ready_project(
    export_client,
    monkeypatch,
):

    client, app, project, _ = export_client

    original_build = WebsiteExportManager.build_zip

    def build_zip_with_lock(self, workspace_path):

        assert app.state.project_operation_lock.locked()

        return original_build(
            self,
            workspace_path,
        )

    monkeypatch.setattr(
        WebsiteExportManager,
        "build_zip",
        build_zip_with_lock,
    )

    response = client.get(
        f"/api/projects/{project.project_id}/download"
    )

    assert response.status_code == 200

    assert response.headers["content-type"] == (
        "application/zip"
    )

    assert response.headers["content-disposition"] == (
        'attachment; filename="studio-north.zip"'
    )

    assert response.headers["cache-control"] == (
        "no-store"
    )

    with zipfile.ZipFile(
        io.BytesIO(response.content)
    ) as archive:

        assert "index.html" in archive.namelist()

        assert archive.read("index.html") == (
            b"<h1>Studio North</h1>"
        )


def test_download_requires_authentication(
    export_client,
):

    client, _, project, _ = export_client

    client.cookies.clear()

    response = client.get(
        f"/api/projects/{project.project_id}/download"
    )

    assert response.status_code == 401


def test_cannot_download_draft(export_client):

    client, app, _, _ = export_client

    project = app.state.project_manager.create_project(
        owner="admin",
        name="Draft Website",
        instruction="Create a website",
    )

    response = client.get(
        f"/api/projects/{project.project_id}/download"
    )

    assert response.status_code == 409


def test_cannot_download_project_needing_review(
    export_client,
):

    client, app, project, _ = export_client

    app.state.project_manager.mark_needs_review(
        project_id=project.project_id,
        owner="admin",
    )

    response = client.get(
        f"/api/projects/{project.project_id}/download"
    )

    assert response.status_code == 409


def test_cannot_download_during_active_job(
    export_client,
    monkeypatch,
):

    client, app, project, _ = export_client

    monkeypatch.setattr(
        app.state.background_task_manager,
        "has_active_job",
        lambda project_id: True,
    )

    response = client.get(
        f"/api/projects/{project.project_id}/download"
    )

    assert response.status_code == 409

    assert response.json()["detail"] == (
        "Project has an active job."
    )


def test_cannot_download_another_owners_project(
    export_client,
):

    client, app, _, _ = export_client

    project = app.state.project_manager.create_project(
        owner="another-user",
        name="Private Website",
        instruction="Create a website",
    )

    response = client.get(
        f"/api/projects/{project.project_id}/download"
    )

    assert response.status_code == 404


def test_cannot_download_archived_project(
    export_client,
):

    client, app, project, _ = export_client

    app.state.project_manager.archive_project(
        project_id=project.project_id,
        owner="admin",
    )

    response = client.get(
        f"/api/projects/{project.project_id}/download"
    )

    assert response.status_code == 404


def test_cannot_download_missing_website(
    export_client,
):

    client, _, project, workspace = export_client

    (workspace / "index.html").unlink()

    response = client.get(
        f"/api/projects/{project.project_id}/download"
    )

    assert response.status_code == 409


def test_rejects_invalid_workspace_id(
    export_client,
):

    client, app, project, _ = export_client

    app.state.project_manager.link_workspace(
        project_id=project.project_id,
        owner="admin",
        workspace_id="../private",
        task_id="task_test",
    )

    response = client.get(
        f"/api/projects/{project.project_id}/download"
    )

    assert response.status_code == 409