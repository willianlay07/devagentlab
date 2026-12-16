import os
import shutil
import subprocess
from pathlib import Path
from time import monotonic

from app.core.config import AgentConfig
from app.core.schemas import ExecutionResult
from app.core.exceptions import (
    BuildEnvironmentError,
    BuildExecutionError,
)
from app.managers.workspace_manager import (
    WorkspaceManager,
)


class ExecutionManager:

    def __init__(
        self,
        config: AgentConfig,
        workspace_manager: WorkspaceManager,
    ):
        self.config = config
        self.workspace_manager = workspace_manager
        self.build_root = (
            config.build_environment_path
        )
        self.tailwind_cli = (
            config.tailwind_cli_path
        )

    # -----------------------------------------
    # Validate build environment
    # -----------------------------------------

    def validate_environment(self) -> None:

        if not self.build_root.is_dir():

            raise BuildEnvironmentError(
                "Build environment directory "
                "does not exist."
            )

        if shutil.which("node") is None:

            raise BuildEnvironmentError(
                "Node.js is not installed "
                "or is not available in PATH."
            )

        if not self.tailwind_cli.is_file():

            raise BuildEnvironmentError(
                "Tailwind CSS CLI is not installed."
            )

        if not os.access(
            self.tailwind_cli,
            os.X_OK,
        ):

            raise BuildEnvironmentError(
                "Tailwind CSS CLI is not executable."
            )

    # -----------------------------------------
    # Prepare restricted process environment
    # -----------------------------------------

    def _build_process_environment(
        self,
    ) -> dict[str, str]:

        environment = {
            "PATH": os.environ.get(
                "PATH",
                os.defpath,
            ),
            "LANG": "C",
            "NO_COLOR": "1",
        }

        return environment

    # -----------------------------------------
    # Normalize process output
    # -----------------------------------------

    def _normalize_output(
        self,
        value: str | bytes | None,
    ) -> str:

        if value is None:

            return ""

        if isinstance(value, bytes):

            value = value.decode(
                "utf-8",
                errors="replace",
            )

        max_chars = (
            self.config.build_max_output_chars
        )

        if len(value) > max_chars:

            return (
                value[:max_chars]
                + "\n[Output truncated]"
            )

        return value

    # -----------------------------------------
    # Resolve an existing project workspace
    # -----------------------------------------

    def get_project_workspace(
        self,
        project_id: str,
    ) -> Path:

        workspace = (
            self.workspace_manager.get_workspace(
                project_id
            )
        )

        if not workspace.is_dir():

            raise BuildExecutionError(
                "Project workspace does not exist."
            )

        return workspace

    # -----------------------------------------
    # Internal process execution
    # -----------------------------------------

    def _execute_process(
        self,
        operation: str,
        command: list[str],
        cwd: Path,
    ) -> ExecutionResult:

        started_at = monotonic()

        try:

            process = subprocess.run(

                command,

                cwd=str(cwd),

                env=(
                    self._build_process_environment()
                ),

                stdin=subprocess.DEVNULL,

                capture_output=True,

                text=True,

                encoding="utf-8",

                errors="replace",

                shell=False,

                timeout=(
                    self.config
                    .build_max_execution_seconds
                ),

                check=False,

            )

            elapsed = round(
                monotonic() - started_at,
                3,
            )

            success = (
                process.returncode == 0
            )

            return ExecutionResult(

                operation=operation,

                success=success,

                exit_code=process.returncode,

                stdout=self._normalize_output(
                    process.stdout
                ),

                stderr=self._normalize_output(
                    process.stderr
                ),

                execution_seconds=elapsed,

                timed_out=False,

                error=(
                    ""
                    if success
                    else (
                        "Process exited with code "
                        f"{process.returncode}."
                    )
                ),

            )

        except subprocess.TimeoutExpired as error:

            return ExecutionResult(

                operation=operation,

                success=False,

                exit_code=None,

                stdout=self._normalize_output(
                    error.stdout
                ),

                stderr=self._normalize_output(
                    error.stderr
                ),

                execution_seconds=round(
                    monotonic() - started_at,
                    3,
                ),

                timed_out=True,

                error=(
                    "Build execution timeout exceeded."
                ),

            )

        except OSError:

            return ExecutionResult(

                operation=operation,

                success=False,

                exit_code=None,

                execution_seconds=round(
                    monotonic() - started_at,
                    3,
                ),

                error=(
                    "Unable to start build process."
                ),

            )

    # -----------------------------------------
    # Check Node.js
    # -----------------------------------------

    def check_node(self) -> ExecutionResult:

        node_path = shutil.which("node")

        if node_path is None:

            raise BuildEnvironmentError(
                "Node.js is not available."
            )

        if not self.build_root.is_dir():

            raise BuildEnvironmentError(
                "Build environment directory "
                "does not exist."
            )

        return self._execute_process(

            operation="check_node",

            command=[
                node_path,
                "--version",
            ],

            cwd=self.build_root,

        )

    # -----------------------------------------
    # Check Tailwind CLI
    # -----------------------------------------

    def check_tailwind(self) -> ExecutionResult:

        self.validate_environment()

        return self._execute_process(

            operation="check_tailwind",

            command=[
                str(self.tailwind_cli),
                "--help",
            ],

            cwd=self.build_root,

        )

    # -----------------------------------------
    # Check complete build environment
    # -----------------------------------------

    def check_environment(
        self,
    ) -> dict[str, ExecutionResult]:

        self.validate_environment()

        return {

            "node": self.check_node(),

            "tailwind": self.check_tailwind(),

        }