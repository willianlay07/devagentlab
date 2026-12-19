import pytest

from app.api.project_manager import (
    ProjectManager,
    ProjectNotFoundError,
)


@pytest.fixture
def manager(tmp_path):

    return ProjectManager(
        storage_root=tmp_path / "projects",
    )


@pytest.fixture
def project(manager):

    return manager.create_project(
        owner="admin",
        name="Personal Portfolio",
        instruction="Create a portfolio website.",
    )


def test_create_project(manager, project):

    assert project.project_id.startswith("proj_")

    assert project.owner == "admin"

    assert project.name == "Personal Portfolio"

    assert project.status == "draft"

    assert project.workspace_id is None

    path = (
        manager.storage_root
        / f"{project.project_id}.json"
    )

    assert path.exists()


def test_project_persists_after_restart(
    manager,
    project,
):

    new_manager = ProjectManager(
        storage_root=manager.storage_root,
    )

    saved_project = new_manager.get_project(
        project_id=project.project_id,
        owner="admin",
    )

    assert saved_project == project


def test_list_projects(manager, project):

    manager.create_project(
        owner="another-user",
        name="Other Project",
        instruction="Create a restaurant website.",
    )

    projects = manager.list_projects(
        owner="admin",
    )

    assert len(projects) == 1

    assert projects[0].project_id == project.project_id


def test_get_missing_project(manager):

    with pytest.raises(ProjectNotFoundError):

        manager.get_project(
            project_id="proj_" + "0" * 32,
            owner="admin",
        )


def test_project_ownership(manager, project):

    with pytest.raises(ProjectNotFoundError):

        manager.get_project(
            project_id=project.project_id,
            owner="another-user",
        )


def test_rename_project(manager, project):

    updated_project = manager.rename_project(
        project_id=project.project_id,
        owner="admin",
        name="Updated Portfolio",
    )

    assert updated_project.name == "Updated Portfolio"

    assert (
        updated_project.created_at
        == project.created_at
    )

    assert (
        updated_project.updated_at
        >= project.updated_at
    )

    saved_project = manager.get_project(
        project_id=project.project_id,
        owner="admin",
    )

    assert saved_project.name == "Updated Portfolio"


def test_link_workspace(manager, project):

    updated_project = manager.link_workspace(
        project_id=project.project_id,
        owner="admin",
        workspace_id="project_" + "1" * 32,
        task_id="task_" + "2" * 32,
    )

    assert updated_project.status == "ready"

    assert (
        updated_project.workspace_id
        == "project_" + "1" * 32
    )

    assert (
        updated_project.latest_task_id
        == "task_" + "2" * 32
    )

    saved_project = manager.get_project(
        project_id=project.project_id,
        owner="admin",
    )

    assert saved_project == updated_project


def test_archive_project(manager, project):

    manager.archive_project(
        project_id=project.project_id,
        owner="admin",
    )

    assert manager.list_projects(owner="admin") == []

    with pytest.raises(ProjectNotFoundError):

        manager.get_project(
            project_id=project.project_id,
            owner="admin",
        )

    path = (
        manager.storage_root
        / f"{project.project_id}.json"
    )

    assert path.exists()


def test_reject_invalid_project_id(manager):

    with pytest.raises(ProjectNotFoundError):

        manager.get_project(
            project_id="../../.env",
            owner="admin",
        )


def test_empty_project_storage(manager):

    assert manager.list_projects(
        owner="admin",
    ) == []

    assert not manager.storage_root.exists()