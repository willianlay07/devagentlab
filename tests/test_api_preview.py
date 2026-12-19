from urllib.parse import urlsplit

import pytest

from fastapi.testclient import TestClient
from pydantic import SecretStr
from pwdlib import PasswordHash

from app.api.config import APIConfig
from app.api.main import create_app
from app.api.preview_service import PreviewAccessError
from app.preview.main import create_preview_app


TEST_PASSWORD = "devagent-test-password"

WORKSPACE_ID = "project_" + "1" * 32

RUNTIME_TASK_ID = "task_" + "2" * 32


@pytest.fixture(scope="module")
def password_hash():

    return PasswordHash.recommended().hash(
        TEST_PASSWORD
    )


@pytest.fixture
def config(tmp_path, password_hash):

    return APIConfig(
        _env_file=None,
        admin_username="admin",
        admin_password_hash=SecretStr(password_hash),
        auth_cookie_secure=False,
        project_storage_root=tmp_path / "projects",
        job_storage_root=tmp_path / "jobs",
        preview_workspace_root=tmp_path / "workspaces",
        preview_signing_secret=SecretStr("a" * 64),
        preview_ttl_seconds=300,
        preview_max_file_bytes=4096,
        preview_base_url="http://localhost:8001",
    )


@pytest.fixture
def clients(config):

    with TestClient(
        create_app(config)
    ) as api_client:

        with TestClient(
            create_preview_app(config),
            base_url="http://localhost:8001",
        ) as preview_client:

            yield api_client, preview_client


@pytest.fixture
def csrf_headers(clients):

    api, _ = clients

    response = api.post(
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
def ready_project(config, clients):

    api, _ = clients

    manager = api.app.state.project_manager

    project = manager.create_project(
        owner="admin",
        name="Test Website",
        instruction="Create a website.",
    )

    workspace = (
        config.preview_workspace_root
        / WORKSPACE_ID
    )

    (workspace / "assets/css").mkdir(
        parents=True
    )

    (workspace / "assets/js").mkdir(
        parents=True
    )

    (workspace / "index.html").write_text(
        """
        <!DOCTYPE html>
        <html>
        <head>
            <link rel="stylesheet"
                  href="assets/css/style.css">
        </head>
        <body>
            <h1>Hello DevAgent</h1>
            <script src="assets/js/main.js"></script>
        </body>
        </html>
        """,
        encoding="utf-8",
    )

    (workspace / "assets/css/style.css").write_text(
        "h1 { color: navy; }",
        encoding="utf-8",
    )

    (workspace / "assets/js/main.js").write_text(
        "console.log('DevAgent Preview');",
        encoding="utf-8",
    )

    return manager.link_workspace(
        project_id=project.project_id,
        owner="admin",
        workspace_id=WORKSPACE_ID,
        task_id=RUNTIME_TASK_ID,
    )


def issue_preview(
    clients,
    project,
    csrf_headers,
):

    api, _ = clients

    response = api.post(
        f"/api/projects/{project.project_id}/preview",
        headers=csrf_headers,
    )

    assert response.status_code == 200

    return response.json()


def preview_path(preview_result):

    return urlsplit(
        preview_result["preview_url"]
    ).path


def asset_url(preview_result, asset_path):

    base_path = preview_path(
        preview_result
    ).rsplit("/", 1)[0]

    return f"{base_path}/{asset_path}"


def test_preview_requires_authentication(
    clients,
    ready_project,
):

    api, _ = clients

    response = api.post(
        f"/api/projects/{ready_project.project_id}/preview"
    )

    assert response.status_code == 401


def test_preview_requires_csrf(
    clients,
    ready_project,
    csrf_headers,
):

    api, _ = clients

    response = api.post(
        f"/api/projects/{ready_project.project_id}/preview"
    )

    assert response.status_code == 403


def test_draft_project_preview_rejected(
    clients,
    csrf_headers,
):

    api, _ = clients

    project = api.app.state.project_manager.create_project(
        owner="admin",
        name="Draft Website",
        instruction="Create a website.",
    )

    response = api.post(
        f"/api/projects/{project.project_id}/preview",
        headers=csrf_headers,
    )

    assert response.status_code == 409


def test_issue_and_render_preview(
    clients,
    ready_project,
    csrf_headers,
):

    _, preview = clients

    result = issue_preview(
        clients,
        ready_project,
        csrf_headers,
    )

    assert result["expires_in_seconds"] == 300

    response = preview.get(
        preview_path(result)
    )

    assert response.status_code == 200

    assert "Hello DevAgent" in response.text

    assert "text/html" in response.headers[
        "content-type"
    ]


def test_preview_css_and_javascript(
    clients,
    ready_project,
    csrf_headers,
):

    _, preview = clients

    result = issue_preview(
        clients,
        ready_project,
        csrf_headers,
    )

    css = preview.get(
        asset_url(
            result,
            "assets/css/style.css",
        )
    )

    javascript = preview.get(
        asset_url(
            result,
            "assets/js/main.js",
        )
    )

    assert css.status_code == 200

    assert "text/css" in css.headers["content-type"]

    assert javascript.status_code == 200

    assert "text/javascript" in javascript.headers[
        "content-type"
    ]


def test_invalid_preview_ticket(clients):

    _, preview = clients

    response = preview.get(
        "/preview/invalid-ticket/index.html"
    )

    assert response.status_code == 404


def test_tampered_preview_ticket(
    clients,
    ready_project,
    csrf_headers,
):

    _, preview = clients

    result = issue_preview(
        clients,
        ready_project,
        csrf_headers,
    )

    ticket = preview_path(result).split("/")[2]

    payload, signature = ticket.split(".")

    replacement = (
        "0"
        if signature[0] != "0"
        else "1"
    )

    tampered = (
        f"{payload}.{replacement}{signature[1:]}"
    )

    response = preview.get(
        f"/preview/{tampered}/index.html"
    )

    assert response.status_code == 404


def test_expired_preview_ticket(
    clients,
    ready_project,
    csrf_headers,
    monkeypatch,
):

    _, preview = clients

    result = issue_preview(
        clients,
        ready_project,
        csrf_headers,
    )

    service = preview.app.state.preview_service

    future_time = service._clock() + 301

    monkeypatch.setattr(
        service,
        "_clock",
        lambda: future_time,
    )

    response = preview.get(
        preview_path(result)
    )

    assert response.status_code == 404


def test_archived_project_invalidates_preview(
    clients,
    ready_project,
    csrf_headers,
):

    api, preview = clients

    result = issue_preview(
        clients,
        ready_project,
        csrf_headers,
    )

    archived = api.delete(
        f"/api/projects/{ready_project.project_id}",
        headers=csrf_headers,
    )

    assert archived.status_code == 204

    response = preview.get(
        preview_path(result)
    )

    assert response.status_code == 404


def test_needs_review_invalidates_preview(
    clients,
    ready_project,
    csrf_headers,
):

    api, preview = clients

    result = issue_preview(
        clients,
        ready_project,
        csrf_headers,
    )

    api.app.state.project_manager.mark_needs_review(
        project_id=ready_project.project_id,
        owner="admin",
    )

    response = preview.get(
        preview_path(result)
    )

    assert response.status_code == 404


def test_modified_revision_invalidates_old_ticket(
    clients,
    ready_project,
    csrf_headers,
):

    api, preview = clients

    result = issue_preview(
        clients,
        ready_project,
        csrf_headers,
    )

    api.app.state.project_manager.link_workspace(
        project_id=ready_project.project_id,
        owner="admin",
        workspace_id=WORKSPACE_ID,
        task_id="task_" + "9" * 32,
    )

    response = preview.get(
        preview_path(result)
    )

    assert response.status_code == 404


def test_directory_traversal_rejected(
    clients,
    ready_project,
    csrf_headers,
):

    _, preview = clients

    result = issue_preview(
        clients,
        ready_project,
        csrf_headers,
    )

    service = preview.app.state.preview_service

    ticket = preview_path(result).split("/")[2]

    with pytest.raises(PreviewAccessError):

        service.read_asset(
            ticket=ticket,
            asset_path="../secret.html",
        )


def test_symlink_file_access_rejected(
    tmp_path,
    config,
    clients,
    ready_project,
    csrf_headers,
):

    _, preview = clients

    private_file = tmp_path / "private.css"

    private_file.write_text(
        "private information",
        encoding="utf-8",
    )

    symlink = (
        config.preview_workspace_root
        / WORKSPACE_ID
        / "assets"
        / "private.css"
    )

    symlink.symlink_to(private_file)

    result = issue_preview(
        clients,
        ready_project,
        csrf_headers,
    )

    response = preview.get(
        asset_url(
            result,
            "assets/private.css",
        )
    )

    assert response.status_code == 404


def test_private_files_rejected(
    config,
    clients,
    ready_project,
    csrf_headers,
):

    _, preview = clients

    workspace = (
        config.preview_workspace_root
        / WORKSPACE_ID
    )

    for filename in [
        ".env",
        "package.json",
        "tailwind.config.js",
    ]:

        (workspace / filename).write_text(
            "private",
            encoding="utf-8",
        )

    result = issue_preview(
        clients,
        ready_project,
        csrf_headers,
    )

    for filename in [
        ".env",
        "package.json",
        "tailwind.config.js",
    ]:

        response = preview.get(
            asset_url(result, filename)
        )

        assert response.status_code == 404


def test_preview_security_headers(
    clients,
    ready_project,
    csrf_headers,
):

    _, preview = clients

    result = issue_preview(
        clients,
        ready_project,
        csrf_headers,
    )

    response = preview.get(
        preview_path(result)
    )

    csp = response.headers[
        "content-security-policy"
    ]

    assert "sandbox allow-scripts" in csp

    assert "allow-same-origin" not in csp

    assert "connect-src 'none'" in csp

    assert "form-action 'none'" in csp

    assert (
        response.headers["cache-control"]
        == "no-store"
    )

    assert (
        response.headers["referrer-policy"]
        == "no-referrer"
    )


def test_preview_file_size_limit(
    config,
    clients,
    ready_project,
    csrf_headers,
):

    _, preview = clients

    large_file = (
        config.preview_workspace_root
        / WORKSPACE_ID
        / "large.css"
    )

    large_file.write_bytes(
        b"x" * 4097
    )

    result = issue_preview(
        clients,
        ready_project,
        csrf_headers,
    )

    response = preview.get(
        asset_url(result, "large.css")
    )

    assert response.status_code == 404


def test_preview_server_has_no_admin_auth_routes(
    clients,
):

    _, preview = clients

    response = preview.get("/api/auth/me")

    assert response.status_code == 404