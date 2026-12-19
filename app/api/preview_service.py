import base64
import hashlib
import hmac
import os
import re
import stat
import time

from contextlib import ExitStack
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlsplit

from pydantic import BaseModel

from app.api.config import (
    APIConfig,
    PROJECT_ROOT,
)

from app.api.project_manager import (
    ProjectManager,
    ProjectNotFoundError,
)

from app.api.schemas import PreviewURLResponse


WORKSPACE_ID_PATTERN = re.compile(
    r"project_[a-f0-9]{32}"
)

TICKET_PATTERN = re.compile(
    r"[A-Za-z0-9_-]+\.[a-f0-9]{64}"
)

ORIGIN_PATTERN = re.compile(
    r"https?://[A-Za-z0-9.-]+(?::[0-9]{1,5})?"
)


ALLOWED_MEDIA_TYPES = {
    ".html": "text/html",
    ".css": "text/css",
    ".js": "text/javascript",
    ".mjs": "text/javascript",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
    ".gif": "image/gif",
    ".avif": "image/avif",
    ".svg": "image/svg+xml",
    ".ico": "image/x-icon",
    ".woff": "font/woff",
    ".woff2": "font/woff2",
    ".ttf": "font/ttf",
}


BLOCKED_PATH_PARTS = {
    "node_modules",
    "reports",
    "data",
    "__pycache__",
    "venv",
}


class PreviewAccessError(RuntimeError):
    pass


class PreviewNotReadyError(RuntimeError):
    pass


class PreviewUnavailableError(RuntimeError):
    pass


class PreviewClaims(BaseModel):

    project_id: str

    workspace_id: str

    owner: str

    revision: str

    expires_at: int


class PreviewService:

    def __init__(
        self,
        config: APIConfig,
        project_manager: ProjectManager,
    ):

        self.config = config

        self.project_manager = project_manager

        self.workspace_root = (
            PROJECT_ROOT
            / config.preview_workspace_root
        ).resolve()

        self._clock = time.time

        self.preview_origin = (
            self._validate_origin(
                config.preview_base_url
            )
        )

        self.frame_ancestors = [
            self._validate_origin(origin)
            for origin
            in config.preview_frame_ancestors
        ]

        preview_host = urlsplit(
            self.preview_origin
        ).hostname

        if any(
            urlsplit(origin).hostname == preview_host
            for origin in self.frame_ancestors
        ):
            raise ValueError(
                "Preview and frontend must use "
                "different hostnames."
            )

    @staticmethod
    def _validate_origin(
        value: str,
    ) -> str:

        if not ORIGIN_PATTERN.fullmatch(value):

            raise ValueError(
                "Invalid preview origin."
            )

        parsed = urlsplit(value)

        if (
            parsed.port is not None
            and not 1 <= parsed.port <= 65535
        ):
            raise ValueError(
                "Invalid preview origin port."
            )

        return value

    def _get_signing_key(self) -> bytes:

        secret = self.config.preview_signing_secret

        if secret is None:

            raise PreviewUnavailableError(
                "Preview signing secret is not configured."
            )

        key = secret.get_secret_value().encode(
            "utf-8"
        )

        if len(key) < 32:

            raise PreviewUnavailableError(
                "Preview signing secret is too short."
            )

        return key

    def _sign_ticket(
        self,
        claims: PreviewClaims,
    ) -> str:

        payload = base64.urlsafe_b64encode(
            claims.model_dump_json().encode("utf-8")
        ).decode("ascii").rstrip("=")

        signature = hmac.new(
            self._get_signing_key(),
            payload.encode("ascii"),
            hashlib.sha256,
        ).hexdigest()

        return f"{payload}.{signature}"

    def _verify_ticket(
        self,
        ticket: str,
    ) -> PreviewClaims:

        if (
            len(ticket) > 2048
            or not TICKET_PATTERN.fullmatch(ticket)
        ):
            raise PreviewAccessError(
                "Invalid preview ticket."
            )

        payload, signature = ticket.split(
            ".",
            1,
        )

        expected_signature = hmac.new(
            self._get_signing_key(),
            payload.encode("ascii"),
            hashlib.sha256,
        ).hexdigest()

        if not hmac.compare_digest(
            signature,
            expected_signature,
        ):
            raise PreviewAccessError(
                "Invalid preview ticket."
            )

        try:

            padding = "=" * (
                -len(payload) % 4
            )

            decoded = base64.urlsafe_b64decode(
                payload + padding
            )

            claims = PreviewClaims.model_validate_json(
                decoded
            )

        except ValueError:

            raise PreviewAccessError(
                "Invalid preview ticket."
            ) from None

        if claims.expires_at <= int(self._clock()):

            raise PreviewAccessError(
                "Preview ticket expired."
            )

        return claims

    def issue_preview(
        self,
        project_id: str,
        owner: str,
    ) -> PreviewURLResponse:

        project = self.project_manager.get_project(
            project_id=project_id,
            owner=owner,
        )

        if (
            project.status != "ready"
            or not project.workspace_id
            or not project.latest_task_id
        ):
            raise PreviewNotReadyError(
                "Project is not ready for preview."
            )

        if not WORKSPACE_ID_PATTERN.fullmatch(
            project.workspace_id
        ):
            raise PreviewNotReadyError(
                "Project workspace is invalid."
            )

        # Verify that the website entry point exists
        try:

            self._read_file(
                workspace_id=project.workspace_id,
                asset_path="index.html",
            )

        except PreviewAccessError:

            raise PreviewNotReadyError(
                "Website preview files are unavailable."
            ) from None

        expires_at = (
            int(self._clock())
            + self.config.preview_ttl_seconds
        )

        claims = PreviewClaims(
            project_id=project.project_id,
            workspace_id=project.workspace_id,
            owner=project.owner,
            revision=project.latest_task_id,
            expires_at=expires_at,
        )

        ticket = self._sign_ticket(claims)

        return PreviewURLResponse(
            preview_url=(
                f"{self.preview_origin}"
                f"/preview/{ticket}/index.html"
            ),
            expires_at=datetime.fromtimestamp(
                expires_at,
                tz=UTC,
            ),
            expires_in_seconds=(
                self.config.preview_ttl_seconds
            ),
        )

    def _validate_project_revision(
        self,
        claims: PreviewClaims,
    ) -> None:

        try:

            project = (
                self.project_manager.get_project(
                    project_id=claims.project_id,
                    owner=claims.owner,
                )
            )

        except ProjectNotFoundError:

            raise PreviewAccessError(
                "Preview unavailable."
            ) from None

        if (
            project.status != "ready"
            or project.workspace_id != claims.workspace_id
            or project.latest_task_id != claims.revision
        ):
            raise PreviewAccessError(
                "Preview unavailable."
            )

    def _validate_asset_path(
        self,
        asset_path: str,
    ) -> tuple[list[str], str]:

        if (
            not asset_path
            or len(asset_path) > 1024
            or "\\" in asset_path
            or ":" in asset_path
            or any(
                ord(character) < 32
                or ord(character) == 127
                for character in asset_path
            )
        ):
            raise PreviewAccessError(
                "Invalid preview file."
            )

        parts = asset_path.split("/")

        if (
            len(parts) > 20
            or any(
                not part
                or part.startswith(".")
                or part.lower() in BLOCKED_PATH_PARTS
                for part in parts
            )
        ):
            raise PreviewAccessError(
                "Invalid preview file."
            )

        filename = parts[-1].lower()

        if ".config." in filename:

            raise PreviewAccessError(
                "Invalid preview file."
            )

        extension = Path(filename).suffix

        media_type = ALLOWED_MEDIA_TYPES.get(
            extension
        )

        if media_type is None:

            raise PreviewAccessError(
                "Unsupported preview file."
            )

        return parts, media_type

    def _read_file(
        self,
        workspace_id: str,
        asset_path: str,
    ) -> tuple[bytes, str]:

        if not WORKSPACE_ID_PATTERN.fullmatch(
            workspace_id
        ):
            raise PreviewAccessError(
                "Invalid workspace."
            )

        parts, media_type = (
            self._validate_asset_path(
                asset_path
            )
        )

        directory_flags = (
            os.O_RDONLY
            | os.O_DIRECTORY
            | os.O_NOFOLLOW
        )

        file_flags = (
            os.O_RDONLY
            | os.O_NOFOLLOW
            | os.O_NONBLOCK
        )

        try:

            with ExitStack() as stack:

                directory_fd = os.open(
                    self.workspace_root,
                    directory_flags,
                )

                stack.callback(
                    os.close,
                    directory_fd,
                )

                # Walk directories without following symlinks
                for directory in [
                    workspace_id,
                    *parts[:-1],
                ]:

                    directory_fd = os.open(
                        directory,
                        directory_flags,
                        dir_fd=directory_fd,
                    )

                    stack.callback(
                        os.close,
                        directory_fd,
                    )

                file_fd = os.open(
                    parts[-1],
                    file_flags,
                    dir_fd=directory_fd,
                )

                with os.fdopen(
                    file_fd,
                    "rb",
                ) as file:

                    information = os.fstat(
                        file.fileno()
                    )

                    # Only regular, non-hardlinked files
                    if (
                        not stat.S_ISREG(
                            information.st_mode
                        )
                        or information.st_nlink != 1
                    ):
                        raise PreviewAccessError(
                            "Invalid preview file."
                        )

                    if (
                        information.st_size
                        > self.config.preview_max_file_bytes
                    ):
                        raise PreviewAccessError(
                            "Preview file is too large."
                        )

                    content = file.read(
                        self.config.preview_max_file_bytes
                        + 1
                    )

                    if (
                        len(content)
                        > self.config.preview_max_file_bytes
                    ):
                        raise PreviewAccessError(
                            "Preview file is too large."
                        )

        except OSError:

            raise PreviewAccessError(
                "Preview file unavailable."
            ) from None

        return content, media_type

    def read_asset(
        self,
        ticket: str,
        asset_path: str,
    ) -> tuple[bytes, str]:

        claims = self._verify_ticket(ticket)

        self._validate_project_revision(
            claims
        )

        content, media_type = self._read_file(
            workspace_id=claims.workspace_id,
            asset_path=asset_path,
        )

        # Recheck readiness after reading the file.
        self._validate_project_revision(
            claims
        )

        return content, media_type

    def get_security_headers(self) -> dict[str, str]:

        origin = self.preview_origin

        frame_ancestors = (
            " ".join(self.frame_ancestors)
            if self.frame_ancestors
            else "'none'"
        )

        csp = "; ".join([
            "sandbox allow-scripts",
            "default-src 'none'",
            f"script-src {origin} 'unsafe-inline'",
            f"style-src {origin} 'unsafe-inline'",
            f"img-src {origin} data:",
            f"font-src {origin} data:",
            f"media-src {origin}",
            "connect-src 'none'",
            "form-action 'none'",
            "base-uri 'none'",
            "object-src 'none'",
            "frame-src 'none'",
            "worker-src 'none'",
            f"frame-ancestors {frame_ancestors}",
        ])

        return {
            "Content-Security-Policy": csp,
            "X-Content-Type-Options": "nosniff",
            "Referrer-Policy": "no-referrer",
            "Cache-Control": "no-store",
            "Permissions-Policy": (
                "camera=(), microphone=(), "
                "geolocation=(), payment=()"
            ),
        }