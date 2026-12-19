import io
import os
import re
import stat
import zipfile
from pathlib import Path


class WebsiteExportError(Exception):
    pass


class WebsiteExportManager:
    MAX_FILES = 500
    MAX_TOTAL_BYTES = 25 * 1024 * 1024

    ALLOWED_EXTENSIONS = {
        ".html",
        ".css",
        ".js",
        ".mjs",
        ".png",
        ".jpg",
        ".jpeg",
        ".webp",
        ".gif",
        ".svg",
        ".ico",
        ".avif",
        ".woff",
        ".woff2",
        ".ttf",
        ".otf",
    }

    EXCLUDED_DIRECTORIES = {
        "node_modules",
        "reports",
        "data",
        "logs",
        "__pycache__",
    }

    def _is_allowed_file(
        self,
        relative_path: Path,
    ) -> bool:
        parts = relative_path.parts

        if any(
            part.startswith(".")
            or part.lower() in self.EXCLUDED_DIRECTORIES
            or "\\" in part
            or ":" in part
            for part in parts
        ):
            return False

        # Include top-level HTML pages and README.
        if len(parts) == 1:
            return (
                relative_path.suffix.lower() == ".html"
                or relative_path.name == "README.md"
            )

        # Include supported website assets.
        return (
            parts[0] == "assets"
            and relative_path.suffix.lower()
            in self.ALLOWED_EXTENSIONS
        )

    def build_zip(
        self,
        workspace_path: Path,
    ) -> bytes:
        workspace_path = Path(workspace_path)

        if (
            workspace_path.is_symlink()
            or not workspace_path.is_dir()
        ):
            raise WebsiteExportError(
                "Website workspace is not available."
            )

        root = workspace_path.resolve()

        buffer = io.BytesIO()
        file_count = 0
        total_bytes = 0
        included_files = set()

        with zipfile.ZipFile(
            buffer,
            mode="w",
            compression=zipfile.ZIP_DEFLATED,
        ) as archive:

            for directory, subdirectories, files in os.walk(
                root,
                followlinks=False,
            ):
                directory = Path(directory)

                subdirectories[:] = sorted(
                    name
                    for name in subdirectories
                    if not name.startswith(".")
                    and name.lower()
                    not in self.EXCLUDED_DIRECTORIES
                    and not (directory / name).is_symlink()
                    and (
                        directory != root
                        or name == "assets"
                    )
                )

                for filename in sorted(files):
                    path = directory / filename
                    relative_path = path.relative_to(root)

                    if not self._is_allowed_file(
                        relative_path
                    ):
                        continue

                    if path.is_symlink():
                        continue

                    if not path.resolve().is_relative_to(root):
                        continue

                    if not path.is_file():
                        continue

                    if file_count >= self.MAX_FILES:
                        raise WebsiteExportError(
                            "Website exceeds the export file limit."
                        )

                    remaining = (
                        self.MAX_TOTAL_BYTES - total_bytes
                    )

                    # Reject symlink files and special files
                    # when opening them on macOS/Linux.
                    try:
                        fd = os.open(
                            path,
                            os.O_RDONLY
                            | os.O_NOFOLLOW
                            | os.O_NONBLOCK,
                        )

                        with os.fdopen(fd, "rb") as source:
                            information = os.fstat(source.fileno())

                            if (
                                not stat.S_ISREG(information.st_mode)
                                or information.st_nlink != 1
                            ):
                                continue

                            content = source.read(remaining + 1)

                    except OSError as exc:
                        raise WebsiteExportError(
                            "Unable to read a website file."
                        ) from exc

                    if len(content) > remaining:
                        raise WebsiteExportError(
                            "Website exceeds the export size limit."
                        )

                    archive_name = relative_path.as_posix()

                    archive.writestr(
                        archive_name,
                        content,
                    )

                    included_files.add(archive_name)
                    file_count += 1
                    total_bytes += len(content)

        if "index.html" not in included_files:
            raise WebsiteExportError(
                "Website index.html is missing."
            )

        return buffer.getvalue()

    def build_filename(
        self,
        project_name: str,
    ) -> str:
        safe_name = re.sub(
            r"[^a-z0-9]+",
            "-",
            project_name.lower(),
        ).strip("-")

        safe_name = safe_name[:80].strip("-")

        return f"{safe_name or 'website'}.zip"