from pathlib import Path

from app.core.exceptions import (
    WorkspaceError,
    FileSizeExceededError,
)

from app.managers.workspace_manager import (
    WorkspaceManager,
)


class FileTools:

    MAX_HTML_PAGES = 5

    def __init__(
        self,
        workspace_manager: WorkspaceManager,
        project_id: str,
    ):

        self.workspace_manager = workspace_manager

        self.project_id = project_id

        self.workspace_manager.validate_project_id(
            project_id
        )

    def _validate_page_limit(
        self,
        target: Path,
    ) -> None:

        if target.suffix.lower() != ".html":
            return

        if target.exists():
            return

        files = self.workspace_manager.list_files(
            self.project_id
        )

        html_files = [
            filename
            for filename in files
            if Path(filename).suffix.lower() == ".html"
        ]

        if len(html_files) >= self.MAX_HTML_PAGES:

            raise WorkspaceError(
                f"Maximum website page limit "
                f"of {self.MAX_HTML_PAGES} reached."
            )

    def create_file(
        self,
        path: str,
        content: str,
    ) -> str:

        target = (
            self.workspace_manager.validate_write(
                self.project_id,
                path,
                content,
            )
        )

        if target.exists():

            raise WorkspaceError(
                f"File already exists: {path}. "
                "Use update_file instead."
            )

        self._validate_page_limit(target)

        try:

            target.parent.mkdir(
                parents=True,
                exist_ok=True,
            )

            # Exclusive creation prevents accidental
            # overwriting of an existing file.

            with target.open(
                mode="x",
                encoding="utf-8",
            ) as file:

                file.write(content)

        except OSError as error:

            raise WorkspaceError(
                f"Unable to create file: {path}"
            ) from error

        return f"File created successfully: {path}"

    def read_file(
        self,
        path: str,
    ) -> str:

        target = (
            self.workspace_manager.resolve_file_path(
                self.project_id,
                path,
            )
        )

        if not target.is_file():

            raise WorkspaceError(
                f"File does not exist: {path}"
            )

        max_size = (
            self.workspace_manager
            .config.max_file_size_bytes
        )

        try:

            # Bounded reading prevents loading
            # excessively large files into memory.

            with target.open("rb") as file:

                data = file.read(max_size + 1)

            if len(data) > max_size:

                raise FileSizeExceededError(
                    f"File exceeds maximum "
                    f"read size: {path}"
                )

            return data.decode("utf-8")

        except UnicodeDecodeError as error:

            raise WorkspaceError(
                f"File is not valid UTF-8 text: {path}"
            ) from error

        except OSError as error:

            raise WorkspaceError(
                f"Unable to read file: {path}"
            ) from error

    def update_file(
        self,
        path: str,
        content: str,
    ) -> str:

        target = (
            self.workspace_manager.validate_write(
                self.project_id,
                path,
                content,
            )
        )

        if not target.is_file():

            raise WorkspaceError(
                f"File does not exist: {path}. "
                "Use create_file instead."
            )

        try:

            target.write_text(
                content,
                encoding="utf-8",
            )

        except OSError as error:

            raise WorkspaceError(
                f"Unable to update file: {path}"
            ) from error

        return f"File updated successfully: {path}"

    def list_files(self) -> list[str]:

        return self.workspace_manager.list_files(
            self.project_id
        )