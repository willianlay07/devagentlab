import re
from pathlib import Path

from app.core.config import AgentConfig
from app.core.exceptions import (
    WorkspaceError,
    WorkspaceAccessError,
    FileLimitExceededError,
    FileSizeExceededError,
)


class WorkspaceManager:

    PROJECT_ID_PATTERN = re.compile(
        r"project_[a-f0-9]{32}"
    )

    ALLOWED_EXTENSIONS = {
        ".html",
        ".css",
        ".js",
        ".json",
        ".md",
        ".txt",
        ".svg",
        ".png",
        ".jpg",
        ".jpeg",
        ".webp",
        ".ico",
    }

    def __init__(
        self, 
        config: AgentConfig
    ):
        self.config = config

        self.root = config.workspace_path

        self.root.mkdir(
            parents=True,
            exist_ok=True,
        )

    def validate_project_id(
        self,
        project_id: str,
    ) -> None:

        if not self.PROJECT_ID_PATTERN.fullmatch(
            project_id
        ):
            raise WorkspaceAccessError(
                "Invalid project ID."
            )

    def get_workspace(
        self,
        project_id: str,
    ) -> Path:

        self.validate_project_id(project_id)

        workspace = self.root / project_id

        if workspace.is_symlink():
            raise WorkspaceAccessError(
                "Symbolic link workspaces "
                "are not allowed."
            )

        workspace = workspace.resolve()

        if not workspace.is_relative_to(
            self.root
        ):

            raise WorkspaceAccessError(
                "Invalid workspace location."
            )

        return workspace

    def create_workspace(
        self,
        project_id: str,
    ) -> Path:

        workspace = self.get_workspace(
            project_id
        )

        try:

            workspace.mkdir(
                parents=False,
                exist_ok=False,
            )

            (workspace / "assets/css").mkdir(
                parents=True
            )

            (workspace / "assets/js").mkdir(
                parents=True
            )

            (workspace / "assets/images").mkdir(
                parents=True
            )

        except FileExistsError as error:

            raise WorkspaceError(
                "Project workspace already exists."
            ) from error

        except OSError as error:

            raise WorkspaceError(
                "Unable to create project workspace."
            ) from error

        return workspace

    def resolve_file_path(
        self,
        project_id: str,
        relative_path: str,
    ) -> Path:

        workspace = self.get_workspace(
            project_id
        )

        if not workspace.is_dir():

            raise WorkspaceError(
                "Project workspace does not exist."
            )

        if (
            not relative_path.strip()
            or "\\" in relative_path
            or "\x00" in relative_path
        ):

            raise WorkspaceAccessError(
                "Invalid file path."
            )

        path = Path(relative_path)

        if path.is_absolute():

            raise WorkspaceAccessError(
                "Absolute paths are not allowed."
            )

        if ".." in path.parts:

            raise WorkspaceAccessError(
                "Parent directory traversal "
                "is not allowed."
            )

        if any(
            part.startswith(".")
            for part in path.parts
        ):

            raise WorkspaceAccessError(
                "Hidden files and directories "
                "are not allowed."
            )

        # Reject symbolic links in every
        # component of the requested path.

        candidate = workspace

        for part in path.parts:

            candidate = candidate / part

            if candidate.is_symlink():

                raise WorkspaceAccessError(
                    "Symbolic links are not allowed."
                )

        target = candidate.resolve()

        if (
            target == workspace
            or not target.is_relative_to(workspace)
        ):

            raise WorkspaceAccessError(
                "Access outside the project "
                "workspace is prohibited."
            )

        if (
            target.suffix.lower()
            not in self.ALLOWED_EXTENSIONS
        ):

            raise WorkspaceAccessError(
                "File extension is not allowed."
            )

        return target

    def list_files(
        self,
        project_id: str,
    ) -> list[str]:

        workspace = self.get_workspace(
            project_id
        )

        if not workspace.is_dir():

            raise WorkspaceError(
                "Project workspace does not exist."
            )

        files: list[str] = []

        for path in workspace.rglob("*"):

            if path.is_symlink():

                raise WorkspaceAccessError(
                    "Symbolic links are not allowed."
                )

            if path.is_file():

                files.append(
                    path.relative_to(
                        workspace
                    ).as_posix()
                )

        return sorted(files)

    def validate_file_size(
        self,
        content: str,
    ) -> None:

        size = len(
            content.encode("utf-8")
        )

        if size > self.config.max_file_size_bytes:

            raise FileSizeExceededError(
                f"File size exceeds "
                f"{self.config.max_file_size_bytes} "
                f"bytes."
            )

    def validate_file_limit(
        self,
        project_id: str,
        relative_path: str,
    ) -> None:

        target = self.resolve_file_path(
            project_id,
            relative_path,
        )

        # Updating an existing file does not
        # increase the total file count.

        if target.is_file():
            return

        files = self.list_files(project_id)

        if len(files) >= self.config.max_project_files:

            raise FileLimitExceededError(
                f"Maximum project file limit "
                f"of {self.config.max_project_files} "
                f"reached."
            )

    def validate_write(
        self,
        project_id: str,
        relative_path: str,
        content: str,
    ) -> Path:

        target = self.resolve_file_path(
            project_id,
            relative_path,
        )

        if target.exists() and not target.is_file():

            raise WorkspaceError(
                "Target path is not a file."
            )

        self.validate_file_size(content)

        self.validate_file_limit(
            project_id,
            relative_path,
        )

        return target