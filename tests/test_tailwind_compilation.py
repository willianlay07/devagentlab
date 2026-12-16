from pathlib import Path

from unittest.mock import patch

from uuid import uuid4

import pytest

from app.core.config import AgentConfig

from app.core.schemas import ExecutionResult

from app.core.exceptions import (
    BuildExecutionError,
)

from app.managers.workspace_manager import (
    WorkspaceManager,
)

from app.managers.execution_manager import (
    ExecutionManager,
)


# -----------------------------------------
# Test fixtures
# -----------------------------------------

@pytest.fixture
def compilation_setup(tmp_path):

    build_root = (
        tmp_path / "build_environment"
    )

    build_root.mkdir()

    config = AgentConfig(

        _env_file=None,

        openai_api_key="test-key",

        workspace_root=(
            tmp_path / "workspaces"
        ),

        build_environment_root=build_root,

        build_max_execution_seconds=30,

    )

    workspace_manager = WorkspaceManager(
        config
    )

    project_id = (
        f"project_{uuid4().hex}"
    )

    workspace = (
        workspace_manager.create_workspace(
            project_id
        )
    )

    css_directory = (
        workspace / "assets/css"
    )

    css_directory.mkdir(
        parents=True,
        exist_ok=True,
    )

    (workspace / "index.html").write_text(

        '<html><body class="p-8">'
        'Hello</body></html>',

        encoding="utf-8",

    )

    (css_directory / "input.css").write_text(

        '@import "tailwindcss";\n'
        'body { color: black; }',

        encoding="utf-8",

    )

    (workspace / "README.md").write_text(

        "# Test website",

        encoding="utf-8",

    )

    manager = ExecutionManager(

        config=config,

        workspace_manager=workspace_manager,

    )

    return {

        "manager": manager,

        "project_id": project_id,

        "workspace": workspace,

        "build_root": build_root,

    }


# -----------------------------------------
# Mock successful Tailwind compilation
# -----------------------------------------

def successful_compilation(
    operation,
    command,
    cwd,
):

    output_index = (
        command.index("-o") + 1
    )

    output_path = Path(
        command[output_index]
    )

    output_path.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    output_path.write_text(

        ".p-8{padding:2rem}"
        "body{color:black}",

        encoding="utf-8",

    )

    return ExecutionResult(

        operation=operation,

        success=True,

        exit_code=0,

        stderr="Done in 100ms",

        execution_seconds=0.1,

    )


# -----------------------------------------
# CSS source validation tests
# -----------------------------------------

def test_valid_css_source(
    compilation_setup,
):

    manager = compilation_setup["manager"]

    manager.validate_css_source(
        '@import "tailwindcss";'
        'body { color: black; }'
    )


def test_empty_css_source(
    compilation_setup,
):

    manager = compilation_setup["manager"]

    with pytest.raises(BuildExecutionError):

        manager.validate_css_source("")


def test_missing_tailwind_import(
    compilation_setup,
):

    manager = compilation_setup["manager"]

    with pytest.raises(BuildExecutionError):

        manager.validate_css_source(
            "body { color: black; }"
        )


def test_external_css_import_rejected(
    compilation_setup,
):

    manager = compilation_setup["manager"]

    with pytest.raises(BuildExecutionError):

        manager.validate_css_source(

            '@import "tailwindcss";'
            '@import "https://example.com/style.css";'

        )


def test_local_css_import_rejected(
    compilation_setup,
):

    manager = compilation_setup["manager"]

    with pytest.raises(BuildExecutionError):

        manager.validate_css_source(

            '@import "tailwindcss";'
            '@import "../../private.css";'

        )


@pytest.mark.parametrize(
    "directive",
    [
        '@plugin "custom-plugin";',
        '@config "../../config.js";',
        '@source "../../";',
        '@reference "../../other.css";',
    ],
)
def test_unsupported_directives(
    compilation_setup,
    directive,
):

    manager = compilation_setup["manager"]

    with pytest.raises(BuildExecutionError):

        manager.validate_css_source(

            '@import "tailwindcss";\n'
            + directive

        )


def test_prepare_css_source(
    compilation_setup,
):

    manager = compilation_setup["manager"]

    prepared = manager.prepare_css_source(

        '@import "tailwindcss";\n'
        'body { color: black; }'

    )

    assert (
        '@import "tailwindcss" source(none);'
        in prepared
    )

    assert '@source "../../";' in prepared

    assert "body { color: black; }" in prepared


# -----------------------------------------
# Workspace preparation tests
# -----------------------------------------

def test_missing_input_css(
    compilation_setup,
):

    manager = compilation_setup["manager"]

    workspace = compilation_setup["workspace"]

    project_id = compilation_setup["project_id"]

    (
        workspace / "assets/css/input.css"
    ).unlink()

    with pytest.raises(BuildExecutionError):

        manager.read_input_css(
            project_id
        )


def test_prepare_build_workspace(
    compilation_setup,
    tmp_path,
):

    manager = compilation_setup["manager"]

    project_id = compilation_setup["project_id"]

    temporary_workspace = (
        tmp_path / "temporary_build"
    )

    temporary_workspace.mkdir()

    input_path = (
        manager.prepare_build_workspace(

            project_id=project_id,

            build_workspace=temporary_workspace,

        )
    )

    assert input_path.is_file()

    assert (
        temporary_workspace / "index.html"
    ).is_file()

    assert not (
        temporary_workspace / "README.md"
    ).exists()


def test_original_css_unchanged(
    compilation_setup,
    tmp_path,
):

    manager = compilation_setup["manager"]

    workspace = compilation_setup["workspace"]

    project_id = compilation_setup["project_id"]

    original_path = (
        workspace / "assets/css/input.css"
    )

    original_content = (
        original_path.read_text(
            encoding="utf-8"
        )
    )

    temporary_workspace = (
        tmp_path / "temporary_build"
    )

    temporary_workspace.mkdir()

    manager.prepare_build_workspace(

        project_id=project_id,

        build_workspace=temporary_workspace,

    )

    assert original_path.read_text(
        encoding="utf-8"
    ) == original_content


# -----------------------------------------
# Compiled output verification tests
# -----------------------------------------

def test_missing_compiled_css(
    compilation_setup,
    tmp_path,
):

    manager = compilation_setup["manager"]

    with pytest.raises(BuildExecutionError):

        manager.verify_compiled_css(
            tmp_path / "missing.css"
        )


def test_empty_compiled_css(
    compilation_setup,
    tmp_path,
):

    manager = compilation_setup["manager"]

    output = tmp_path / "style.css"

    output.touch()

    with pytest.raises(BuildExecutionError):

        manager.verify_compiled_css(output)


# -----------------------------------------
# Compilation integration tests
# -----------------------------------------

def test_successful_compilation(
    compilation_setup,
):

    manager = compilation_setup["manager"]

    project_id = compilation_setup["project_id"]

    workspace = compilation_setup["workspace"]

    with patch.object(
        manager,
        "validate_environment",
    ):

        with patch.object(

            manager,

            "_execute_process",

            side_effect=successful_compilation,

        ):

            result = manager.compile_tailwind(
                project_id
            )

    assert result.success is True

    assert result.output_file == (
        "assets/css/style.css"
    )

    assert result.output_size_bytes > 0

    assert (
        workspace / "assets/css/style.css"
    ).is_file()


def test_compilation_failure(
    compilation_setup,
):

    manager = compilation_setup["manager"]

    project_id = compilation_setup["project_id"]

    workspace = compilation_setup["workspace"]

    with patch.object(
        manager,
        "validate_environment",
    ):

        with patch.object(

            manager,

            "_execute_process",

            return_value=ExecutionResult(

                operation="compile_tailwind",

                success=False,

                exit_code=1,

                stderr="Invalid CSS",

                error="Compilation failed.",

            ),

        ):

            result = manager.compile_tailwind(
                project_id
            )

    assert result.success is False

    assert result.stderr == "Invalid CSS"

    assert not (
        workspace / "assets/css/style.css"
    ).exists()


def test_compilation_timeout(
    compilation_setup,
):

    manager = compilation_setup["manager"]

    project_id = compilation_setup["project_id"]

    with patch.object(
        manager,
        "validate_environment",
    ):

        with patch.object(

            manager,

            "_execute_process",

            return_value=ExecutionResult(

                operation="compile_tailwind",

                success=False,

                timed_out=True,

                error="Build execution timeout exceeded.",

            ),

        ):

            result = manager.compile_tailwind(
                project_id
            )

    assert result.success is False

    assert result.timed_out is True


def test_temporary_workspace_cleanup(
    compilation_setup,
):

    manager = compilation_setup["manager"]

    project_id = compilation_setup["project_id"]

    build_root = compilation_setup["build_root"]

    with patch.object(
        manager,
        "validate_environment",
    ):

        with patch.object(

            manager,

            "_execute_process",

            side_effect=successful_compilation,

        ):

            manager.compile_tailwind(
                project_id
            )

    assert list(
        build_root.glob("build_tmp_*")
    ) == []


def test_previous_css_preserved_on_failure(
    compilation_setup,
):

    manager = compilation_setup["manager"]

    project_id = compilation_setup["project_id"]

    workspace = compilation_setup["workspace"]

    output = (
        workspace / "assets/css/style.css"
    )

    output.write_text(

        "body{color:blue}",

        encoding="utf-8",

    )

    with patch.object(
        manager,
        "validate_environment",
    ):

        with patch.object(

            manager,

            "_execute_process",

            return_value=ExecutionResult(

                operation="compile_tailwind",

                success=False,

                exit_code=1,

                error="Compilation failed.",

            ),

        ):

            result = manager.compile_tailwind(
                project_id
            )

    assert result.success is False

    assert output.read_text(
        encoding="utf-8"
    ) == "body{color:blue}"


def test_invalid_project_id(
    compilation_setup,
):

    manager = compilation_setup["manager"]

    with patch.object(
        manager,
        "validate_environment",
    ):

        result = manager.compile_tailwind(
            "../../outside"
        )

    assert result.success is False

    assert result.error


def test_success_without_output_file(
    compilation_setup,
):

    manager = compilation_setup["manager"]

    project_id = compilation_setup["project_id"]

    with patch.object(
        manager,
        "validate_environment",
    ):

        with patch.object(

            manager,

            "_execute_process",

            return_value=ExecutionResult(

                operation="compile_tailwind",

                success=True,

                exit_code=0,

            ),

        ):

            result = manager.compile_tailwind(
                project_id
            )

    assert result.success is False

    assert "style.css" in result.error