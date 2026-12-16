import json

from pathlib import Path
from time import monotonic
from unittest.mock import MagicMock, patch
from uuid import uuid4

import pytest

from langchain_core.messages import (
    AIMessage,
    SystemMessage,
    ToolMessage,
)

from app.core.config import AgentConfig

from app.core.schemas import (
    WebsiteEvaluationResult,
    EvaluationIssue,
    CorrectionResult,
)

from app.core.exceptions import (
    ModificationError,
    ModificationTimeoutError,
)

from app.managers.workspace_manager import WorkspaceManager
from app.managers.context_manager import ContextManager
from app.managers.correction_manager import CorrectionManager

from app.managers.modification_manager import (
    ModificationManager,
    ModificationContextManager,
)

from app.prompts.modification_prompt import (
    MODIFICATION_SYSTEM_PROMPT,
)


# =========================================
# Test helpers
# =========================================

def passed_evaluation(project_id):

    return WebsiteEvaluationResult(
        project_id=project_id,
        passed=True,
        score=100,
        status="passed",
        requires_correction=False,
    )


def correctable_evaluation(project_id):

    return WebsiteEvaluationResult(
        project_id=project_id,
        passed=False,
        score=90,
        status="needs_correction",
        requires_correction=True,
        total_errors=1,
        issues=[
            EvaluationIssue(
                category="layout",
                message="Horizontal overflow.",
                correctable=True,
            )
        ],
    )


def failed_evaluation(project_id):

    return WebsiteEvaluationResult(
        project_id=project_id,
        passed=False,
        score=45,
        status="failed",
        requires_correction=False,
        error="Browser validation unavailable.",
    )


def tool_message(
    tool_name,
    arguments,
    call_id="call_001",
):

    return AIMessage(
        content="",
        tool_calls=[
            {
                "name": tool_name,
                "args": arguments,
                "id": call_id,
                "type": "tool_call",
            }
        ],
        usage_metadata={
            "input_tokens": 100,
            "output_tokens": 50,
            "total_tokens": 150,
        },
    )


def update_message(
    content="<html><body>Modified</body></html>",
):

    return tool_message(
        tool_name="update_file",
        arguments={
            "path": "index.html",
            "content": content,
        },
    )


def final_message():

    return AIMessage(
        content="Website modification completed.",
        usage_metadata={
            "input_tokens": 100,
            "output_tokens": 50,
            "total_tokens": 150,
        },
    )


# =========================================
# Test fixture
# =========================================

@pytest.fixture
def setup(tmp_path):

    config = AgentConfig(
        _env_file=None,
        openai_api_key="test-key",
        workspace_root=tmp_path / "workspaces",
        modification_artifact_root=(
            tmp_path / "modification_reports"
        ),
        correction_artifact_root=(
            tmp_path / "correction_reports"
        ),
        agent_max_input_tokens=64000,
        modification_max_iterations=10,
        modification_max_execution_seconds=300,
        modification_auto_correction=True,
    )

    workspace_manager = WorkspaceManager(config)

    project_id = f"project_{uuid4().hex}"

    workspace = (
        workspace_manager.create_workspace(
            project_id
        )
    )

    css = workspace / "assets/css"

    css.mkdir(
        parents=True,
        exist_ok=True,
    )

    original_html = (
        "<html><body>Original</body></html>"
    )

    (workspace / "index.html").write_text(
        original_html,
        encoding="utf-8",
    )

    (css / "input.css").write_text(
        '@import "tailwindcss";',
        encoding="utf-8",
    )

    (css / "style.css").write_text(
        "body{margin:0}",
        encoding="utf-8",
    )

    (workspace / "README.md").write_text(
        "# Test website",
        encoding="utf-8",
    )

    evaluation_manager = MagicMock()

    evaluation_manager.evaluate_website.return_value = (
        passed_evaluation(project_id)
    )

    def get_required_files(plan):

        required = {
            "index.html",
            "assets/css/input.css",
            "README.md",
        }

        required.update(plan.pages)

        for step in plan.steps:
            required.update(step.target_files)

        required.discard("assets/css/style.css")

        return required

    evaluation_manager.get_required_files.side_effect = (
        get_required_files
    )

    coding_model = MagicMock()

    coding_model.bind_tools.return_value.invoke.side_effect = [
        update_message(),
        final_message(),
    ]

    correction_manager = CorrectionManager(
        config=config,
        workspace_manager=workspace_manager,
        evaluation_manager=evaluation_manager,
        coding_model=coding_model,
    )

    manager = ModificationManager(
        config=config,
        workspace_manager=workspace_manager,
        evaluation_manager=evaluation_manager,
        correction_manager=correction_manager,
        coding_model=coding_model,
    )

    return {
        "manager": manager,
        "config": config,
        "project_id": project_id,
        "workspace": workspace,
        "workspace_manager": workspace_manager,
        "evaluation_manager": evaluation_manager,
        "correction_manager": correction_manager,
        "coding_model": coding_model,
        "original_html": original_html,
    }


# =========================================
# Instruction tests
# =========================================

def test_valid_instruction(setup):

    manager = setup["manager"]

    assert manager.validate_instruction(
        "  Change the theme.  "
    ) == "Change the theme."


def test_empty_instruction(setup):

    manager = setup["manager"]

    with pytest.raises(ModificationError):

        manager.validate_instruction("   ")


def test_build_modification_instruction(setup):

    manager = setup["manager"]

    instruction = (
        manager.build_modification_instruction(
            instruction="Change the theme to gold.",
            original_instruction="Create a restaurant website.",
        )
    )

    assert "Change the theme to gold." in instruction

    assert "Create a restaurant website." in instruction


# =========================================
# Context tests
# =========================================

def test_modification_context_prompt(setup):

    manager = setup["manager"]

    context_manager = ModificationContextManager(
        token_manager=manager.token_manager,
        tool_manager=MagicMock(),
    )

    original_messages = [
        SystemMessage(content="Coding prompt"),
        SystemMessage(content="Runtime context"),
    ]

    with patch.object(
        ContextManager,
        "build_messages",
        return_value=original_messages,
    ):

        messages = context_manager.build_messages({})

    assert messages[0] is original_messages[0]

    assert messages[1].content == (
        MODIFICATION_SYSTEM_PROMPT
    )

    assert messages[2] is original_messages[1]


# =========================================
# Backup and rollback tests
# =========================================

def test_create_backup(setup):

    manager = setup["manager"]

    backup = manager.create_backup(
        setup["project_id"]
    )

    assert "index.html" in backup

    assert "assets/css/input.css" in backup

    assert "assets/css/style.css" in backup

    assert isinstance(
        backup["index.html"],
        bytes,
    )


def test_restore_modified_file(setup):

    manager = setup["manager"]

    project_id = setup["project_id"]

    workspace = setup["workspace"]

    backup = manager.create_backup(project_id)

    (workspace / "index.html").write_text(
        "<h1>Changed</h1>"
    )

    manager.restore_backup(
        project_id,
        backup,
    )

    assert (
        workspace / "index.html"
    ).read_text() == setup["original_html"]


def test_restore_removes_new_file(setup):

    manager = setup["manager"]

    project_id = setup["project_id"]

    workspace = setup["workspace"]

    backup = manager.create_backup(project_id)

    (workspace / "about.html").write_text(
        "<h1>About</h1>"
    )

    manager.restore_backup(
        project_id,
        backup,
    )

    assert not (
        workspace / "about.html"
    ).exists()


def test_restore_compiled_css(setup):

    manager = setup["manager"]

    project_id = setup["project_id"]

    workspace = setup["workspace"]

    backup = manager.create_backup(project_id)

    output = workspace / "assets/css/style.css"

    output.write_text("body{color:red}")

    manager.restore_backup(
        project_id,
        backup,
    )

    assert output.read_text() == "body{margin:0}"


def test_restore_missing_original_file(setup):

    manager = setup["manager"]

    project_id = setup["project_id"]

    workspace = setup["workspace"]

    backup = manager.create_backup(project_id)

    (workspace / "README.md").unlink()

    manager.restore_backup(
        project_id,
        backup,
    )

    assert (
        workspace / "README.md"
    ).is_file()


# =========================================
# Modification state tests
# =========================================

def test_reuse_existing_project(setup):

    manager = setup["manager"]

    project_id = setup["project_id"]

    plan = (
        setup["correction_manager"]
        .create_existing_project_plan(project_id)
    )

    state = manager.create_modification_state(
        project_id=project_id,
        instruction="Change the theme.",
        plan=plan,
    )

    assert state["project_id"] == project_id

    assert state["workspace_path"] == str(
        setup["workspace"]
    )

    assert state["status"] == "running"

    assert state["max_iterations"] == 10


def test_updated_plan_includes_new_page(setup):

    manager = setup["manager"]

    project_id = setup["project_id"]

    original_plan = (
        setup["correction_manager"]
        .create_existing_project_plan(project_id)
    )

    (
        setup["workspace"] / "about.html"
    ).write_text("<h1>About</h1>")

    updated_plan = manager.create_updated_plan(
        project_id,
        original_plan,
    )

    assert set(updated_plan.pages) == {
        "index.html",
        "about.html",
    }


# =========================================
# Tool protection tests
# =========================================

def test_compiled_css_modification_blocked(setup):

    manager = setup["manager"]

    project_id = setup["project_id"]

    plan = (
        setup["correction_manager"]
        .create_existing_project_plan(project_id)
    )

    state = manager.create_modification_state(
        project_id=project_id,
        instruction="Change CSS.",
        plan=plan,
    )

    tool_manager = MagicMock()

    manager.execute_tool_calls(
        state=state,
        tool_calls=[
            {
                "name": "update_file",
                "args": {
                    "path": "assets/css/style.css",
                    "content": "body{color:red}",
                },
                "id": "call_blocked",
            }
        ],
        tool_manager=tool_manager,
        started_at=monotonic(),
    )

    tool_manager.execute_tool.assert_not_called()

    message = state["messages"][-1]

    assert isinstance(message, ToolMessage)

    assert message.tool_call_id == "call_blocked"

    assert not json.loads(message.content)["success"]


# =========================================
# Workflow tests
# =========================================

def test_successful_modification(setup):

    manager = setup["manager"]

    result = manager.modify_website(
        setup["project_id"],
        "Update the homepage.",
    )

    assert result.success is True

    assert result.status == "modified"

    assert result.changed_files == ["index.html"]

    assert result.source_changed

    assert not result.rolled_back

    assert result.iterations == 2

    assert result.final_evaluation.passed


def test_modification_token_tracking(setup):

    manager = setup["manager"]

    result = manager.modify_website(
        setup["project_id"],
        "Update the homepage.",
    )

    assert result.input_tokens == 200

    assert result.output_tokens == 100

    assert result.total_tokens == 300

    assert result.combined_total_tokens == 300


def test_no_changes(setup):

    manager = setup["manager"]

    setup[
        "coding_model"
    ].bind_tools.return_value.invoke.side_effect = [
        final_message()
    ]

    result = manager.modify_website(
        setup["project_id"],
        "Update the homepage.",
    )

    assert result.success is False

    assert result.status == "no_changes"

    assert result.changed_files == []

    assert not result.source_changed


def test_invalid_initial_website(setup):

    manager = setup["manager"]

    setup[
        "evaluation_manager"
    ].evaluate_website.return_value = (
        correctable_evaluation(
            setup["project_id"]
        )
    )

    result = manager.modify_website(
        setup["project_id"],
        "Change the theme.",
    )

    assert result.success is False

    assert result.status == "failed"

    assert result.iterations == 0

    setup[
        "coding_model"
    ].bind_tools.assert_not_called()


def test_failed_evaluation_rolls_back(setup):

    manager = setup["manager"]

    project_id = setup["project_id"]

    setup[
        "evaluation_manager"
    ].evaluate_website.side_effect = [
        passed_evaluation(project_id),
        failed_evaluation(project_id),
    ]

    result = manager.modify_website(
        project_id,
        "Update the homepage.",
    )

    assert result.success is False

    assert result.status == "failed"

    assert result.rolled_back

    assert result.changed_files == []

    assert result.attempted_changed_files == [
        "index.html"
    ]

    assert (
        setup["workspace"] / "index.html"
    ).read_text() == setup["original_html"]


def test_successful_automatic_correction(setup):

    manager = setup["manager"]

    project_id = setup["project_id"]

    setup[
        "evaluation_manager"
    ].evaluate_website.side_effect = [
        passed_evaluation(project_id),
        correctable_evaluation(project_id),
    ]

    correction = CorrectionResult(
        project_id=project_id,
        success=True,
        status="corrected",
        final_score=100,
        total_input_tokens=200,
        total_output_tokens=100,
        total_tokens=300,
        final_evaluation=passed_evaluation(
            project_id
        ),
    )

    with patch.object(
        setup["correction_manager"],
        "correct_website",
        return_value=correction,
    ) as mock_correct:

        result = manager.modify_website(
            project_id,
            "Update the homepage.",
        )

    assert result.success is True

    assert result.status == (
        "modified_and_corrected"
    )

    assert result.correction_total_tokens == 300

    assert result.combined_total_tokens == 600

    mock_correct.assert_called_once()


def test_failed_automatic_correction(setup):

    manager = setup["manager"]

    project_id = setup["project_id"]

    setup[
        "evaluation_manager"
    ].evaluate_website.side_effect = [
        passed_evaluation(project_id),
        correctable_evaluation(project_id),
    ]

    correction = CorrectionResult(
        project_id=project_id,
        success=False,
        status="max_attempts_reached",
        error="Correction attempts exhausted.",
    )

    with patch.object(
        setup["correction_manager"],
        "correct_website",
        return_value=correction,
    ):

        result = manager.modify_website(
            project_id,
            "Update the homepage.",
        )

    assert result.success is False

    assert result.rolled_back

    assert result.changed_files == []


def test_auto_correction_disabled(setup):

    manager = setup["manager"]

    project_id = setup["project_id"]

    manager.config = manager.config.model_copy(
        update={
            "modification_auto_correction": False
        }
    )

    setup[
        "evaluation_manager"
    ].evaluate_website.side_effect = [
        passed_evaluation(project_id),
        correctable_evaluation(project_id),
    ]

    with patch.object(
        setup["correction_manager"],
        "correct_website",
    ) as mock_correct:

        result = manager.modify_website(
            project_id,
            "Update the homepage.",
        )

    mock_correct.assert_not_called()

    assert result.success is False

    assert result.rolled_back


def test_model_failure_after_source_change(setup):

    manager = setup["manager"]

    setup[
        "coding_model"
    ].bind_tools.return_value.invoke.side_effect = [
        update_message(),
        RuntimeError("API unavailable"),
    ]

    result = manager.modify_website(
        setup["project_id"],
        "Update the homepage.",
    )

    assert result.success is False

    assert result.rolled_back

    assert result.changed_files == []


def test_iteration_limit_rolls_back(setup):

    manager = setup["manager"]

    manager.config = manager.config.model_copy(
        update={
            "modification_max_iterations": 1
        }
    )

    result = manager.modify_website(
        setup["project_id"],
        "Update the homepage.",
    )

    assert result.success is False

    assert result.iterations == 1

    assert result.rolled_back

    assert "iterations reached" in result.error


def test_modification_timeout(setup):

    manager = setup["manager"]

    started_at = (
        monotonic()
        - manager.config.modification_max_execution_seconds
        - 1
    )

    with pytest.raises(ModificationTimeoutError):

        manager.check_timeout(started_at)


def test_workflow_timeout_status(setup):

    manager = setup["manager"]

    with patch.object(
        manager,
        "check_timeout",
        side_effect=ModificationTimeoutError(
            "Modification timed out."
        ),
    ):

        result = manager.modify_website(
            setup["project_id"],
            "Update the homepage.",
        )

    assert result.success is False

    assert result.status == "timeout"


def test_invalid_project_id(setup):

    manager = setup["manager"]

    result = manager.modify_website(
        "../../outside",
        "Update the homepage.",
    )

    assert result.success is False

    assert result.status == "failed"

    assert result.report_path == ""


# =========================================
# Report tests
# =========================================

def test_modification_report_saved(setup):

    manager = setup["manager"]

    result = manager.modify_website(
        setup["project_id"],
        "Update the homepage.",
    )

    report_path = Path(result.report_path)

    assert report_path.is_file()

    report = json.loads(
        report_path.read_text()
    )

    assert report["status"] == "modified"

    assert report["project_id"] == (
        setup["project_id"]
    )

    assert report["combined_total_tokens"] == 300


def test_modification_without_report(setup):

    manager = setup["manager"]

    result = manager.modify_website(
        setup["project_id"],
        "Update the homepage.",
        save_report=False,
    )

    assert result.success is True

    assert result.report_path == ""