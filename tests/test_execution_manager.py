import subprocess

from unittest.mock import patch

from uuid import uuid4

import pytest

from app.core.config import AgentConfig

from app.core.schemas import ExecutionResult

from app.core.exceptions import (
    BuildEnvironmentError,
    BuildExecutionError,
    WorkspaceAccessError,
)

from app.managers.workspace_manager import (
    WorkspaceManager,
)

from app.managers.execution_manager import (
    ExecutionManager,
)


@pytest.fixture
def execution_manager(tmp_path):

    build_root = (
        tmp_path / "build_environment"
    )

    cli_path = (
        build_root
        / "node_modules"
        / ".bin"
        / "tailwindcss"
    )

    cli_path.parent.mkdir(
        parents=True
    )

    cli_path.write_text(
        "#!/bin/sh\nexit 0\n",
        encoding="utf-8",
    )

    cli_path.chmod(0o755)

    config = AgentConfig(

        _env_file=None,

        openai_api_key="test-key",

        workspace_root=(
            tmp_path / "workspaces"
        ),

        build_environment_root=build_root,

        build_max_execution_seconds=30,

        build_max_output_chars=100,

    )

    workspace_manager = WorkspaceManager(
        config
    )

    return ExecutionManager(

        config=config,

        workspace_manager=workspace_manager,

    )


def test_build_environment_path(
    execution_manager,
):

    assert execution_manager.build_root.is_dir()

    assert execution_manager.tailwind_cli.is_file()


def test_validate_environment(
    execution_manager,
):

    with patch(
        "app.managers.execution_manager.shutil.which",
        return_value="/usr/bin/node",
    ):

        execution_manager.validate_environment()


def test_missing_node(
    execution_manager,
):

    with patch(
        "app.managers.execution_manager.shutil.which",
        return_value=None,
    ):

        with pytest.raises(
            BuildEnvironmentError
        ):

            execution_manager.validate_environment()


def test_missing_tailwind(
    execution_manager,
):

    execution_manager.tailwind_cli.unlink()

    with patch(
        "app.managers.execution_manager.shutil.which",
        return_value="/usr/bin/node",
    ):

        with pytest.raises(
            BuildEnvironmentError
        ):

            execution_manager.validate_environment()


def test_missing_build_directory(
    execution_manager,
):

    execution_manager.build_root = (
        execution_manager.build_root
        / "missing"
    )

    with pytest.raises(
        BuildEnvironmentError
    ):

        execution_manager.validate_environment()


def test_environment_excludes_secrets(
    execution_manager,
    monkeypatch,
):

    monkeypatch.setenv(
        "OPENAI_API_KEY",
        "secret-test-key",
    )

    monkeypatch.setenv(
        "AWS_SECRET_ACCESS_KEY",
        "secret-aws-key",
    )

    environment = (
        execution_manager
        ._build_process_environment()
    )

    assert "OPENAI_API_KEY" not in environment

    assert "AWS_SECRET_ACCESS_KEY" not in environment

    assert "PATH" in environment


def test_successful_execution(
    execution_manager,
):

    with patch(
        "app.managers.execution_manager.subprocess.run"
    ) as mock_run:

        mock_run.return_value = (
            subprocess.CompletedProcess(
                args=["node", "--version"],
                returncode=0,
                stdout="v22.0.0",
                stderr="",
            )
        )

        result = (
            execution_manager._execute_process(
                operation="check_node",
                command=["node", "--version"],
                cwd=execution_manager.build_root,
            )
        )

    assert isinstance(
        result,
        ExecutionResult,
    )

    assert result.success is True

    assert result.exit_code == 0

    assert result.stdout == "v22.0.0"

    assert result.timed_out is False


def test_failed_execution(
    execution_manager,
):

    with patch(
        "app.managers.execution_manager.subprocess.run"
    ) as mock_run:

        mock_run.return_value = (
            subprocess.CompletedProcess(
                args=["node"],
                returncode=1,
                stdout="",
                stderr="Process failed",
            )
        )

        result = (
            execution_manager._execute_process(
                operation="test_failure",
                command=["node"],
                cwd=execution_manager.build_root,
            )
        )

    assert result.success is False

    assert result.exit_code == 1

    assert result.stderr == "Process failed"

    assert result.error


def test_execution_timeout(
    execution_manager,
):

    with patch(
        "app.managers.execution_manager.subprocess.run"
    ) as mock_run:

        mock_run.side_effect = (
            subprocess.TimeoutExpired(
                cmd=["node"],
                timeout=30,
                output=b"Partial output",
            )
        )

        result = (
            execution_manager._execute_process(
                operation="test_timeout",
                command=["node"],
                cwd=execution_manager.build_root,
            )
        )

    assert result.success is False

    assert result.timed_out is True

    assert result.exit_code is None

    assert result.stdout == "Partial output"


def test_process_start_failure(
    execution_manager,
):

    with patch(
        "app.managers.execution_manager.subprocess.run",
        side_effect=OSError(
            "Executable unavailable"
        ),
    ):

        result = (
            execution_manager._execute_process(
                operation="test_failure",
                command=["node"],
                cwd=execution_manager.build_root,
            )
        )

    assert result.success is False

    assert result.exit_code is None

    assert result.error


def test_shell_is_disabled(
    execution_manager,
):

    with patch(
        "app.managers.execution_manager.subprocess.run"
    ) as mock_run:

        mock_run.return_value = (
            subprocess.CompletedProcess(
                args=["node"],
                returncode=0,
                stdout="",
                stderr="",
            )
        )

        execution_manager._execute_process(
            operation="check_node",
            command=["node", "--version"],
            cwd=execution_manager.build_root,
        )

        arguments = (
            mock_run.call_args.kwargs
        )

        assert arguments["shell"] is False

        assert arguments["timeout"] == 30

        assert (
            arguments["stdin"]
            == subprocess.DEVNULL
        )


def test_output_truncation(
    execution_manager,
):

    result = (
        execution_manager._normalize_output(
            "a" * 500
        )
    )

    assert result.startswith("a" * 100)

    assert "[Output truncated]" in result


def test_empty_output(
    execution_manager,
):

    assert (
        execution_manager._normalize_output(
            None
        )
        == ""
    )


def test_get_project_workspace(
    execution_manager,
):

    project_id = (
        f"project_{uuid4().hex}"
    )

    expected = (
        execution_manager
        .workspace_manager
        .create_workspace(project_id)
    )

    result = (
        execution_manager.get_project_workspace(
            project_id
        )
    )

    assert result == expected


def test_missing_project_workspace(
    execution_manager,
):

    project_id = (
        f"project_{uuid4().hex}"
    )

    with pytest.raises(
        BuildExecutionError
    ):

        execution_manager.get_project_workspace(
            project_id
        )


def test_invalid_project_id(
    execution_manager,
):

    with pytest.raises(
        WorkspaceAccessError
    ):

        execution_manager.get_project_workspace(
            "../../outside"
        )


def test_check_node(
    execution_manager,
):

    with patch(
        "app.managers.execution_manager.shutil.which",
        return_value="/usr/bin/node",
    ):

        with patch.object(
            execution_manager,
            "_execute_process",
        ) as mock_execute:

            execution_manager.check_node()

            mock_execute.assert_called_once_with(

                operation="check_node",

                command=[
                    "/usr/bin/node",
                    "--version",
                ],

                cwd=execution_manager.build_root,

            )


def test_check_tailwind(
    execution_manager,
):

    with patch.object(
        execution_manager,
        "validate_environment",
    ):

        with patch.object(
            execution_manager,
            "_execute_process",
        ) as mock_execute:

            execution_manager.check_tailwind()

            mock_execute.assert_called_once_with(

                operation="check_tailwind",

                command=[
                    str(
                        execution_manager.tailwind_cli
                    ),
                    "--help",
                ],

                cwd=execution_manager.build_root,

            )