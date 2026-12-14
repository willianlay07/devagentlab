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

from app.tools.file_tools import FileTools


@pytest.fixture
def file_tools(tmp_path):

    config = AgentConfig(
        _env_file=None,
        openai_api_key="test-key",
        workspace_root=tmp_path / "workspaces",
        max_project_files=10,
        max_file_size_bytes=100,
    )

    workspace_manager = WorkspaceManager(
        config
    )

    project_id = f"project_{uuid4().hex}"

    workspace_manager.create_workspace(
        project_id
    )

    return FileTools(
        workspace_manager=workspace_manager,
        project_id=project_id,
    )


def test_create_file(file_tools):

    result = file_tools.create_file(
        "index.html",
        "<h1>Hello</h1>",
    )

    assert "successfully" in result

    assert file_tools.read_file(
        "index.html"
    ) == "<h1>Hello</h1>"


def test_create_nested_file(file_tools):

    file_tools.create_file(
        "pages/about.html",
        "<h1>About</h1>",
    )

    assert "pages/about.html" in (
        file_tools.list_files()
    )


def test_create_duplicate_file(file_tools):

    file_tools.create_file(
        "index.html",
        "Original content",
    )

    with pytest.raises(WorkspaceError):

        file_tools.create_file(
            "index.html",
            "New content",
        )

    assert file_tools.read_file(
        "index.html"
    ) == "Original content"


def test_read_file(file_tools):

    file_tools.create_file(
        "index.html",
        "<h1>Hello</h1>",
    )

    result = file_tools.read_file(
        "index.html"
    )

    assert result == "<h1>Hello</h1>"


def test_read_missing_file(file_tools):

    with pytest.raises(WorkspaceError):

        file_tools.read_file(
            "missing.html"
        )


def test_update_file(file_tools):

    file_tools.create_file(
        "index.html",
        "Original content",
    )

    file_tools.update_file(
        "index.html",
        "Updated content",
    )

    assert file_tools.read_file(
        "index.html"
    ) == "Updated content"


def test_update_missing_file(file_tools):

    with pytest.raises(WorkspaceError):

        file_tools.update_file(
            "missing.html",
            "New content",
        )


def test_list_files(file_tools):

    file_tools.create_file(
        "index.html",
        "Homepage",
    )

    file_tools.create_file(
        "about.html",
        "About page",
    )

    assert file_tools.list_files() == [
        "about.html",
        "index.html",
    ]


def test_path_traversal_blocked(file_tools):

    with pytest.raises(WorkspaceAccessError):

        file_tools.create_file(
            "../../outside.html",
            "Invalid content",
        )


def test_file_size_limit(file_tools):

    with pytest.raises(FileSizeExceededError):

        file_tools.create_file(
            "index.html",
            "a" * 101,
        )


def test_html_page_limit(file_tools):

    for index in range(5):

        file_tools.create_file(
            f"page{index}.html",
            "Page content",
        )

    with pytest.raises(WorkspaceError):

        file_tools.create_file(
            "page6.html",
            "Extra page",
        )


def test_update_at_html_page_limit(file_tools):

    for index in range(5):

        file_tools.create_file(
            f"page{index}.html",
            "Original content",
        )

    file_tools.update_file(
        "page0.html",
        "Updated content",
    )

    assert file_tools.read_file(
        "page0.html"
    ) == "Updated content"


def test_project_file_limit(file_tools):

    for index in range(10):

        file_tools.create_file(
            f"file{index}.css",
            "body {}",
        )

    with pytest.raises(FileLimitExceededError):

        file_tools.create_file(
            "extra.css",
            "body {}",
        )


def test_read_oversized_file(file_tools):

    workspace = (
        file_tools.workspace_manager.get_workspace(
            file_tools.project_id
        )
    )

    # Simulate a file created outside FileTools.

    (workspace / "large.html").write_text(
        "a" * 101,
        encoding="utf-8",
    )

    with pytest.raises(FileSizeExceededError):

        file_tools.read_file(
            "large.html"
        )


def test_cross_project_access_blocked(
    file_tools,
):

    another_project = f"project_{uuid4().hex}"

    workspace = (
        file_tools.workspace_manager.create_workspace(
            another_project
        )
    )

    (workspace / "index.html").write_text(
        "Another project's content",
        encoding="utf-8",
    )

    with pytest.raises(WorkspaceAccessError):

        file_tools.read_file(
            f"../{another_project}/index.html"
        )