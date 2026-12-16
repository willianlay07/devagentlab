import os
import re
import shutil
import subprocess
import tempfile

from pathlib import Path
from time import monotonic

from app.core.config import AgentConfig

from app.core.schemas import ExecutionResult

from app.core.exceptions import (
    DevAgentError,
    BuildEnvironmentError,
    BuildExecutionError,
)

from app.managers.workspace_manager import (
    WorkspaceManager,
)


class ExecutionManager:

    INPUT_CSS = "assets/css/input.css"

    OUTPUT_CSS = "assets/css/style.css"

    BUILD_SOURCE_EXTENSIONS = {
        ".html",
        ".js",
    }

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
    # Restricted process environment
    # -----------------------------------------

    def _build_process_environment(
        self,
    ) -> dict[str, str]:

        return {
            "PATH": os.environ.get(
                "PATH",
                os.defpath,
            ),
            "LANG": "C",
            "NO_COLOR": "1",
        }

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
    # Resolve project workspace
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
    # Check complete environment
    # -----------------------------------------

    def check_environment(
        self,
    ) -> dict[str, ExecutionResult]:

        self.validate_environment()

        return {

            "node": self.check_node(),

            "tailwind": self.check_tailwind(),

        }

    # =========================================
    # STEP 2.2 - TAILWIND CSS COMPILATION
    # =========================================

    # -----------------------------------------
    # Validate generated CSS source
    # -----------------------------------------

    def validate_css_source(
        self,
        content: str,
    ) -> None:

        if not content.strip():

            raise BuildExecutionError(
                "Tailwind input CSS is empty."
            )

        # Remove comments for basic directive checks.

        normalized = re.sub(
            r"/\*.*?\*/",
            "",
            content,
            flags=re.DOTALL,
        )

        # Reject escaped syntax in this MVP.
        # This is deliberately conservative.

        if "\\" in normalized:

            raise BuildExecutionError(
                "Escaped CSS syntax is not supported "
                "by the current build environment."
            )

        # Do not allow generated CSS to load
        # plugins, configs or arbitrary source paths.

        blocked_directives = re.compile(
            r"@\s*(plugin|config|source|reference)"
            r"(?![\w-])",
            flags=re.IGNORECASE,
        )

        if blocked_directives.search(normalized):

            raise BuildExecutionError(
                "Unsupported Tailwind build directive."
            )

        # Only allow the trusted Tailwind import.

        imports = re.findall(
            r"@\s*import\b[^;]*;",
            normalized,
            flags=re.IGNORECASE,
        )

        allowed_import = re.compile(
            r"""@\s*import\s+["']tailwindcss["']\s*;""",
            flags=re.IGNORECASE,
        )

        if len(imports) != 1:

            raise BuildExecutionError(
                "CSS must contain exactly one "
                "Tailwind import."
            )

        if not allowed_import.fullmatch(
            imports[0].strip()
        ):

            raise BuildExecutionError(
                "Only the Tailwind CSS package "
                "may be imported."
            )

        import_count = len(
            re.findall(
                r"@\s*import\b",
                normalized,
                flags=re.IGNORECASE,
            )
        )

        if import_count != 1:

            raise BuildExecutionError(
                "Unsupported CSS import syntax."
            )

    # -----------------------------------------
    # Prepare temporary CSS source
    # -----------------------------------------

    def prepare_css_source(
        self,
        content: str,
    ) -> str:

        self.validate_css_source(content)

        # Remove comments from the temporary copy.
        # Original project CSS remains unchanged.

        normalized = re.sub(
            r"/\*.*?\*/",
            "",
            content,
            flags=re.DOTALL,
        )

        # Disable automatic source discovery.
        # Explicitly scan only the temporary project.

        prepared = re.sub(
            r"""@\s*import\s+["']tailwindcss["']\s*;""",

            (
                '@import "tailwindcss" source(none);\n'
                '@source "../../";'
            ),

            normalized,

            count=1,

            flags=re.IGNORECASE,

        )

        return prepared

    # -----------------------------------------
    # Read and validate input CSS
    # -----------------------------------------

    def read_input_css(
        self,
        project_id: str,
    ) -> str:

        input_path = (
            self.workspace_manager.resolve_file_path(
                project_id,
                self.INPUT_CSS,
            )
        )

        if not input_path.is_file():

            raise BuildExecutionError(
                "Tailwind input CSS does not exist: "
                f"{self.INPUT_CSS}"
            )

        if (
            input_path.stat().st_size
            > self.config.max_file_size_bytes
        ):

            raise BuildExecutionError(
                "Tailwind input CSS exceeds "
                "the source file size limit."
            )

        try:

            content = input_path.read_text(
                encoding="utf-8"
            )

        except UnicodeError as error:

            raise BuildExecutionError(
                "Tailwind input CSS is not valid UTF-8."
            ) from error

        self.validate_css_source(content)

        return content

    # -----------------------------------------
    # Prepare temporary build workspace
    # -----------------------------------------

    def prepare_build_workspace(
        self,
        project_id: str,
        build_workspace: Path,
    ) -> Path:

        content = self.read_input_css(
            project_id
        )

        files = (
            self.workspace_manager.list_files(
                project_id
            )
        )

        for filename in files:

            relative_path = Path(filename)

            if (
                relative_path.suffix.lower()
                not in self.BUILD_SOURCE_EXTENSIONS
            ):

                continue

            source = (
                self.workspace_manager.resolve_file_path(
                    project_id,
                    filename,
                )
            )

            if not source.is_file():

                continue

            if (
                source.stat().st_size
                > self.config.max_file_size_bytes
            ):

                raise BuildExecutionError(
                    f"Source file exceeds size limit: "
                    f"{filename}"
                )

            destination = (
                build_workspace / relative_path
            ).resolve()

            if not destination.is_relative_to(
                build_workspace.resolve()
            ):

                raise BuildExecutionError(
                    "Invalid temporary build path."
                )

            destination.parent.mkdir(
                parents=True,
                exist_ok=True,
            )

            shutil.copyfile(
                source,
                destination,
            )

        temporary_input = (
            build_workspace / self.INPUT_CSS
        )

        temporary_input.parent.mkdir(
            parents=True,
            exist_ok=True,
        )

        temporary_input.write_text(

            self.prepare_css_source(content),

            encoding="utf-8",

        )

        return temporary_input

    # -----------------------------------------
    # Verify compiled CSS
    # -----------------------------------------

    def verify_compiled_css(
        self,
        output_path: Path,
    ) -> int:

        if not output_path.is_file():

            raise BuildExecutionError(
                "Tailwind compilation did not "
                "generate style.css."
            )

        size = output_path.stat().st_size

        if size == 0:

            raise BuildExecutionError(
                "Compiled CSS file is empty."
            )

        if (
            size
            > self.config.max_file_size_bytes
        ):

            raise BuildExecutionError(
                "Compiled CSS exceeds "
                "the configured file size limit."
            )

        return size

    # -----------------------------------------
    # Publish compiled CSS
    # -----------------------------------------

    def publish_compiled_css(
        self,
        project_id: str,
        compiled_path: Path,
    ) -> Path:

        destination = (
            self.workspace_manager.resolve_file_path(
                project_id,
                self.OUTPUT_CSS,
            )
        )

        destination.parent.mkdir(
            parents=True,
            exist_ok=True,
        )

        temporary_path = None

        try:

            # Create the temporary output in the
            # destination directory for atomic replace.

            with tempfile.NamedTemporaryFile(

                dir=destination.parent,

                prefix=".style_",

                suffix=".tmp",

                delete=False,

            ) as temporary_file:

                temporary_path = Path(
                    temporary_file.name
                )

            shutil.copyfile(
                compiled_path,
                temporary_path,
            )

            os.chmod(
                temporary_path,
                0o644,
            )

            os.replace(
                temporary_path,
                destination,
            )

            return destination

        finally:

            if (
                temporary_path is not None
                and temporary_path.exists()
            ):

                temporary_path.unlink()

    # -----------------------------------------
    # Compile Tailwind CSS
    # -----------------------------------------

    def compile_tailwind(
        self,
        project_id: str,
    ) -> ExecutionResult:

        started_at = monotonic()

        result = None

        try:

            self.validate_environment()

            self.get_project_workspace(
                project_id
            )

            # Reserve space for the compiled artifact.

            files = (
                self.workspace_manager.list_files(
                    project_id
                )
            )

            if (
                self.OUTPUT_CSS not in files
                and len(files)
                >= self.config.max_project_files
            ):

                raise BuildExecutionError(
                    "Project file limit exceeded."
                )

            # Each compilation receives its own
            # temporary build directory.

            with tempfile.TemporaryDirectory(

                prefix="build_tmp_",

                dir=self.build_root,

            ) as temporary_directory:

                build_workspace = Path(
                    temporary_directory
                )

                temporary_input = (
                    self.prepare_build_workspace(
                        project_id=project_id,
                        build_workspace=build_workspace,
                    )
                )

                temporary_output = (
                    build_workspace
                    / self.OUTPUT_CSS
                )

                command = [

                    str(self.tailwind_cli),

                    "-i",
                    str(temporary_input),

                    "-o",
                    str(temporary_output),

                    "--minify",

                ]

                result = self._execute_process(

                    operation="compile_tailwind",

                    command=command,

                    cwd=build_workspace,

                )

                if not result.success:

                    return result.model_copy(
                        update={
                            "execution_seconds": round(
                                monotonic() - started_at,
                                3,
                            ),
                        }
                    )

                output_size = (
                    self.verify_compiled_css(
                        temporary_output
                    )
                )

                self.publish_compiled_css(

                    project_id=project_id,

                    compiled_path=temporary_output,

                )

                return result.model_copy(
                    update={

                        "output_file": (
                            self.OUTPUT_CSS
                        ),

                        "output_size_bytes": (
                            output_size
                        ),

                        "execution_seconds": round(
                            monotonic() - started_at,
                            3,
                        ),

                    }
                )

        except DevAgentError as error:

            return ExecutionResult(

                operation="compile_tailwind",

                success=False,

                exit_code=(
                    result.exit_code
                    if result is not None
                    else None
                ),

                stdout=(
                    result.stdout
                    if result is not None
                    else ""
                ),

                stderr=(
                    result.stderr
                    if result is not None
                    else ""
                ),

                execution_seconds=round(
                    monotonic() - started_at,
                    3,
                ),

                error=str(error),

            )

        except OSError:

            return ExecutionResult(

                operation="compile_tailwind",

                success=False,

                execution_seconds=round(
                    monotonic() - started_at,
                    3,
                ),

                error=(
                    "Unable to prepare or publish "
                    "the compiled CSS."
                ),

            )