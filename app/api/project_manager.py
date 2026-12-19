import os
import re
import tempfile

from datetime import UTC, datetime
from pathlib import Path
from threading import Lock
from uuid import uuid4

from app.api.schemas import ProjectRecord


PROJECT_ID_PATTERN = re.compile(
    r"proj_[a-f0-9]{32}"
)


class ProjectNotFoundError(LookupError):
    pass


class ProjectManager:

    def __init__(
        self,
        storage_root: Path,
    ):

        self.storage_root = Path(
            storage_root
        ).resolve()

        self._lock = Lock()

    def _get_project_path(
        self,
        project_id: str,
    ) -> Path:

        if not PROJECT_ID_PATTERN.fullmatch(project_id):
            raise ProjectNotFoundError(
                "Project not found."
            )

        return (
            self.storage_root
            / f"{project_id}.json"
        )

    def _save_project(
        self,
        project: ProjectRecord,
    ) -> None:

        path = self._get_project_path(
            project.project_id
        )

        self.storage_root.mkdir(
            parents=True,
            exist_ok=True,
        )

        temp_path = None

        try:
            # Write to a temporary file first
            with tempfile.NamedTemporaryFile(
                mode="w",
                encoding="utf-8",
                dir=self.storage_root,
                prefix=".project-",
                suffix=".tmp",
                delete=False,
            ) as temp_file:

                temp_path = Path(temp_file.name)

                temp_file.write(
                    project.model_dump_json(indent=2)
                )

                temp_file.flush()

                os.fsync(temp_file.fileno())

            # Atomically replace the project record
            os.replace(temp_path, path)

        finally:

            if temp_path is not None:
                temp_path.unlink(missing_ok=True)

    def _read_project(
        self,
        project_id: str,
    ) -> ProjectRecord:

        path = self._get_project_path(project_id)

        if path.is_symlink():
            raise RuntimeError(
                "Invalid project storage record."
            )

        try:

            content = path.read_text(
                encoding="utf-8"
            )

        except FileNotFoundError:
            raise ProjectNotFoundError(
                "Project not found."
            ) from None

        project = ProjectRecord.model_validate_json(
            content
        )

        if project.project_id != project_id:
            raise RuntimeError(
                "Invalid project storage record."
            )

        return project

    def _get_owned_project(
        self,
        project_id: str,
        owner: str,
    ) -> ProjectRecord:

        project = self._read_project(project_id)

        if (
            project.owner != owner
            or project.archived_at is not None
        ):
            raise ProjectNotFoundError(
                "Project not found."
            )

        return project

    def create_project(
        self,
        owner: str,
        name: str,
        instruction: str,
    ) -> ProjectRecord:

        now = datetime.now(UTC)

        project = ProjectRecord(
            project_id=f"proj_{uuid4().hex}",
            owner=owner,
            name=name,
            original_instruction=instruction,
            status="draft",
            created_at=now,
            updated_at=now,
        )

        with self._lock:

            self._save_project(project)

        return project

    def list_projects(
        self,
        owner: str,
    ) -> list[ProjectRecord]:

        projects = []

        with self._lock:

            for path in self.storage_root.glob(
                "proj_*.json"
            ):

                if not PROJECT_ID_PATTERN.fullmatch(
                    path.stem
                ):
                    continue

                project = self._read_project(
                    path.stem
                )

                if project.owner != owner:
                    continue

                if project.archived_at is not None:
                    continue

                projects.append(project)

        return sorted(
            projects,
            key=lambda project: (
                project.updated_at,
                project.project_id,
            ),
            reverse=True,
        )

    def get_project(
        self,
        project_id: str,
        owner: str,
    ) -> ProjectRecord:

        with self._lock:

            return self._get_owned_project(
                project_id=project_id,
                owner=owner,
            )

    def rename_project(
        self,
        project_id: str,
        owner: str,
        name: str,
    ) -> ProjectRecord:

        with self._lock:

            project = self._get_owned_project(
                project_id=project_id,
                owner=owner,
            )

            data = project.model_dump()

            data["name"] = name

            data["updated_at"] = datetime.now(UTC)

            updated_project = (
                ProjectRecord.model_validate(data)
            )

            self._save_project(updated_project)

            return updated_project

    def link_workspace(
        self,
        project_id: str,
        owner: str,
        workspace_id: str,
        task_id: str,
    ) -> ProjectRecord:

        if not workspace_id.strip():
            raise ValueError(
                "Workspace ID is required."
            )

        if not task_id.strip():
            raise ValueError(
                "Task ID is required."
            )

        with self._lock:

            project = self._get_owned_project(
                project_id=project_id,
                owner=owner,
            )

            updated_project = project.model_copy(
                update={
                    "workspace_id": workspace_id,
                    "latest_task_id": task_id,
                    "status": "ready",
                    "updated_at": datetime.now(UTC),
                }
            )

            self._save_project(updated_project)

            return updated_project

    def mark_needs_review(
        self,
        project_id: str,
        owner: str,
    ) -> ProjectRecord:

        with self._lock:

            project = self._get_owned_project(
                project_id=project_id,
                owner=owner,
            )

            if project.workspace_id is None:
                raise ValueError(
                    "Project does not have a workspace."
                )

            updated_project = project.model_copy(
                update={
                    "status": "needs_review",
                    "updated_at": datetime.now(UTC),
                }
            )

            self._save_project(updated_project)

            return updated_project

    def archive_project(
        self,
        project_id: str,
        owner: str,
    ) -> None:

        with self._lock:

            project = self._get_owned_project(
                project_id=project_id,
                owner=owner,
            )

            now = datetime.now(UTC)

            archived_project = project.model_copy(
                update={
                    "archived_at": now,
                    "updated_at": now,
                }
            )

            self._save_project(archived_project)