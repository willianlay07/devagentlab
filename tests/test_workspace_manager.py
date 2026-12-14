from uuid import uuid4

import pytest

from app.core.config import AgentConfig

from app.core.exceptions import (
    WorkspaceError,
    WorkspaceAccessError,
    FileLimitExceededError,
    FileSizeExceededError,
)

from app.managers.workspace_manager import (
    WorkspaceManager,
)


@pytest.fixture
def workspace_manager(tmp_path):

    config = AgentConfig(
        _env_file=None,
        openai_api_key="test-key",
        workspace_root=tmp_path / "workspaces",
        max_project_files=3,
        max_file_size_bytes=100,
    )

    return WorkspaceManager(config)


@pytest.fixture
def project_id(workspace_manager):

    project_id = f"project_{uuid4().hex}"

    workspace_manager.create_workspace(
        project_id
    )

    return project_id


def test_create_workspace(
    workspace_manager,
    project_id,
):

    workspace = workspace_manager.get_workspace(
        project_id
    )

    assert workspace.is_dir()

    assert (workspace / "assets/css").is_dir()

    assert (workspace / "assets/js").is_dir()

    assert (workspace / "assets/images").is_dir()


def test_duplicate_workspace(
    workspace_manager,
    project_id,
):

    with pytest.raises(WorkspaceError):

        workspace_manager.create_workspace(
            project_id
        )


def test_invalid_project_id(workspace_manager):

    with pytest.raises(WorkspaceAccessError):

        workspace_manager.get_workspace(
            "../../invalid"
        )


def test_valid_file_path(
    workspace_manager,
    project_id,
):

    path = workspace_manager.resolve_file_path(
        project_id,
        "index.html",
    )

    assert path.name == "index.html"

    assert path.is_relative_to(
        workspace_manager.get_workspace(
            project_id
        )
    )


def test_directory_traversal(
    workspace_manager,
    project_id,
):

    with pytest.raises(WorkspaceAccessError):

        workspace_manager.resolve_file_path(
            project_id,
            "../../.env",
        )


def test_absolute_file_path(
    workspace_manager,
    project_id,
):

    with pytest.raises(WorkspaceAccessError):

        workspace_manager.resolve_file_path(
            project_id,
            "/etc/passwd",
        )


def test_hidden_file(
    workspace_manager,
    project_id,
):

    with pytest.raises(WorkspaceAccessError):

        workspace_manager.resolve_file_path(
            project_id,
            ".env",
        )


def test_invalid_extension(
    workspace_manager,
    project_id,
):

    with pytest.raises(WorkspaceAccessError):

        workspace_manager.resolve_file_path(
            project_id,
            "server.py",
        )


def test_list_files(
    workspace_manager,
    project_id,
):

    workspace = workspace_manager.get_workspace(
        project_id
    )

    (workspace / "index.html").write_text(
        "<html></html>",
        encoding="utf-8",
    )

    files = workspace_manager.list_files(
        project_id
    )

    assert files == ["index.html"]


def test_file_size_limit(workspace_manager):

    with pytest.raises(FileSizeExceededError):

        workspace_manager.validate_file_size(
            "a" * 101
        )


def test_file_size_utf8(workspace_manager):

    with pytest.raises(FileSizeExceededError):

        workspace_manager.validate_file_size(
            "é" * 51
        )


def test_file_count_limit(
    workspace_manager,
    project_id,
):

    workspace = workspace_manager.get_workspace(
        project_id
    )

    for filename in [
        "index.html",
        "about.html",
        "contact.html",
    ]:

        (workspace / filename).write_text(
            "test",
            encoding="utf-8",
        )

    with pytest.raises(FileLimitExceededError):

        workspace_manager.validate_file_limit(
            project_id,
            "blog.html",
        )


def test_update_existing_file_at_limit(
    workspace_manager,
    project_id,
):

    workspace = workspace_manager.get_workspace(
        project_id
    )

    for filename in [
        "index.html",
        "about.html",
        "contact.html",
    ]:

        (workspace / filename).write_text(
            "test",
            encoding="utf-8",
        )

    path = workspace_manager.validate_write(
        project_id,
        "index.html",
        "Updated content",
    )

    assert path.name == "index.html"


def test_validate_write(
    workspace_manager,
    project_id,
):

    path = workspace_manager.validate_write(
        project_id,
        "index.html",
        "<html>Hello</html>",
    )

    assert path.name == "index.html"


def test_symbolic_link_blocked(
    workspace_manager,
    project_id,
    tmp_path,
):

    workspace = workspace_manager.get_workspace(
        project_id
    )

    outside_file = tmp_path / "outside.html"

    outside_file.write_text(
        "Outside workspace",
        encoding="utf-8",
    )

    link = workspace / "external.html"

    link.symlink_to(outside_file)

    with pytest.raises(WorkspaceAccessError):

        workspace_manager.resolve_file_path(
            project_id,
            "external.html",
        )