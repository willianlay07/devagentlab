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
    EvaluationIssue,
    WebsiteEvaluationResult,
    CorrectionAttempt,
)

from app.core.exceptions import (
    CorrectionError,
    CorrectionTimeoutError,
)

from app.managers.workspace_manager import (
    WorkspaceManager,
)

from app.managers.correction_manager import (
    CorrectionManager,
    CorrectionContextManager,
)

from app.managers.context_manager import (
    ContextManager,
)

from app.prompts.correction_prompt import (
    CORRECTION_SYSTEM_PROMPT,
)


# =========================================
# Evaluation result helpers
# =========================================

def failed_evaluation(
    project_id,
    score=90,
):

    return WebsiteEvaluationResult(

        project_id=project_id,

        passed=False,

        score=score,

        status="needs_correction",

        requires_correction=True,

        total_errors=1,

        issues=[

            EvaluationIssue(

                category="layout",

                severity="error",

                priority="high",

                message="Horizontal overflow detected.",

                page="index.html",

                viewport="mobile",

                target_file="index.html",

                suggestion=(
                    "Fix the responsive container width."
                ),

                correctable=True,

            )

        ],

    )


def passed_evaluation(project_id):

    return WebsiteEvaluationResult(

        project_id=project_id,

        passed=True,

        score=100,

        status="passed",

        requires_correction=False,

        total_errors=0,

    )


def infrastructure_failure(project_id):

    return WebsiteEvaluationResult(

        project_id=project_id,

        passed=False,

        score=45,

        status="failed",

        requires_correction=False,

        total_errors=1,

        error="Chromium is unavailable.",

        issues=[

            EvaluationIssue(

                category="environment",

                severity="error",

                priority="critical",

                message="Chromium is unavailable.",

                correctable=False,

            )

        ],

    )


# =========================================
# Mock model response helpers
# =========================================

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


def final_message():

    return AIMessage(

        content="Correction completed.",

        usage_metadata={

            "input_tokens": 100,

            "output_tokens": 50,

            "total_tokens": 150,

        },

    )


def update_html_message(
    content="<html><body>Corrected</body></html>",
    call_id="call_update",
):

    return tool_message(

        tool_name="update_file",

        arguments={

            "path": "index.html",

            "content": content,

        },

        call_id=call_id,

    )


# =========================================
# Test fixture
# =========================================

@pytest.fixture
def setup(tmp_path):

    config = AgentConfig(

        _env_file=None,

        openai_api_key="test-key",

        workspace_root=(
            tmp_path / "workspaces"
        ),

        correction_artifact_root=(
            tmp_path / "correction_reports"
        ),

        agent_max_input_tokens=64000,

        correction_max_attempts=3,

        correction_max_iterations=8,

        correction_max_execution_seconds=300,

        correction_max_context_issues=20,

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

    original_html = (
        "<html><body>Original</body></html>"
    )

    (workspace / "index.html").write_text(

        original_html,

        encoding="utf-8",

    )

    (css_directory / "input.css").write_text(

        '@import "tailwindcss";',

        encoding="utf-8",

    )

    (css_directory / "style.css").write_text(

        "body{margin:0}",

        encoding="utf-8",

    )

    (workspace / "README.md").write_text(

        "# Test website",

        encoding="utf-8",

    )

    evaluation_manager = MagicMock()

    evaluation_manager.evaluate_website.return_value = (
        failed_evaluation(project_id)
    )

    coding_model = MagicMock()

    coding_model.bind_tools.return_value.invoke.return_value = (
        final_message()
    )

    manager = CorrectionManager(

        config=config,

        workspace_manager=workspace_manager,

        evaluation_manager=evaluation_manager,

        coding_model=coding_model,

    )

    return {

        "config": config,

        "manager": manager,

        "workspace_manager": workspace_manager,

        "project_id": project_id,

        "workspace": workspace,

        "evaluation_manager": evaluation_manager,

        "coding_model": coding_model,

        "original_html": original_html,

    }


# =========================================
# Source fingerprint tests
# =========================================

def test_snapshot_source_files(setup):

    manager = setup["manager"]

    snapshot = manager.snapshot_source_files(
        setup["project_id"]
    )

    assert "index.html" in snapshot

    assert "README.md" in snapshot

    assert "assets/css/input.css" in snapshot

    assert len(snapshot["index.html"]) == 64


def test_snapshot_excludes_compiled_css(setup):

    manager = setup["manager"]

    snapshot = manager.snapshot_source_files(
        setup["project_id"]
    )

    assert "assets/css/style.css" not in snapshot


def test_snapshot_detects_modified_file(setup):

    manager = setup["manager"]

    project_id = setup["project_id"]

    workspace = setup["workspace"]

    before = manager.snapshot_source_files(
        project_id
    )

    (workspace / "index.html").write_text(

        "<h1>Updated website</h1>",

        encoding="utf-8",

    )

    after = manager.snapshot_source_files(
        project_id
    )

    changed = manager.get_changed_files(

        before,

        after,

    )

    assert changed == ["index.html"]


def test_snapshot_detects_new_file(setup):

    manager = setup["manager"]

    project_id = setup["project_id"]

    workspace = setup["workspace"]

    before = manager.snapshot_source_files(
        project_id
    )

    (workspace / "about.html").write_text(

        "<h1>About</h1>",

        encoding="utf-8",

    )

    after = manager.snapshot_source_files(
        project_id
    )

    assert manager.get_changed_files(

        before,

        after,

    ) == ["about.html"]


def test_snapshot_detects_deleted_file(setup):

    manager = setup["manager"]

    project_id = setup["project_id"]

    workspace = setup["workspace"]

    before = manager.snapshot_source_files(
        project_id
    )

    (workspace / "README.md").unlink()

    after = manager.snapshot_source_files(
        project_id
    )

    assert manager.get_changed_files(

        before,

        after,

    ) == ["README.md"]


def test_unchanged_source_snapshot(setup):

    manager = setup["manager"]

    project_id = setup["project_id"]

    before = manager.snapshot_source_files(
        project_id
    )

    after = manager.snapshot_source_files(
        project_id
    )

    assert manager.get_changed_files(

        before,

        after,

    ) == []


def test_compiled_css_change_is_ignored(setup):

    manager = setup["manager"]

    project_id = setup["project_id"]

    workspace = setup["workspace"]

    before = manager.snapshot_source_files(
        project_id
    )

    (
        workspace / "assets/css/style.css"
    ).write_text(

        "body{color:red}",

        encoding="utf-8",

    )

    after = manager.snapshot_source_files(
        project_id
    )

    assert before == after


# =========================================
# Existing project plan tests
# =========================================

def test_create_existing_project_plan(setup):

    manager = setup["manager"]

    plan = manager.create_existing_project_plan(
        setup["project_id"]
    )

    assert plan.pages == ["index.html"]

    assert len(plan.steps) == 1

    assert "index.html" in (
        plan.steps[0].target_files
    )

    assert "assets/css/input.css" in (
        plan.steps[0].target_files
    )

    assert "assets/css/style.css" not in (
        plan.steps[0].target_files
    )


def test_existing_plan_includes_missing_homepage(
    setup,
):

    manager = setup["manager"]

    workspace = setup["workspace"]

    (workspace / "index.html").unlink()

    plan = manager.create_existing_project_plan(
        setup["project_id"]
    )

    assert "index.html" in plan.pages

    assert "index.html" in (
        plan.steps[0].target_files
    )


def test_existing_plan_page_limit(setup):

    manager = setup["manager"]

    workspace = setup["workspace"]

    for index in range(5):

        (
            workspace / f"page{index}.html"
        ).write_text(

            "<h1>Test page</h1>",

            encoding="utf-8",

        )

    with pytest.raises(CorrectionError):

        manager.create_existing_project_plan(
            setup["project_id"]
        )


# =========================================
# Correction instruction tests
# =========================================

def test_build_correction_instruction(setup):

    manager = setup["manager"]

    evaluation = failed_evaluation(
        setup["project_id"]
    )

    instruction = (
        manager.build_correction_instruction(

            evaluation=evaluation,

            attempt_number=1,

            original_instruction=(
                "Create a responsive portfolio."
            ),

        )
    )

    assert "Horizontal overflow" in instruction

    assert "index.html" in instruction

    assert "mobile" in instruction

    assert (
        "Create a responsive portfolio."
        in instruction
    )


def test_instruction_excludes_noncorrectable_issues(
    setup,
):

    manager = setup["manager"]

    evaluation = failed_evaluation(
        setup["project_id"]
    )

    evaluation.issues.append(

        EvaluationIssue(

            category="environment",

            message="Internal environment failure.",

            correctable=False,

        )

    )

    instruction = (
        manager.build_correction_instruction(

            evaluation=evaluation,

            attempt_number=1,

        )
    )

    assert (
        "Internal environment failure."
        not in instruction
    )


def test_instruction_excludes_warnings(setup):

    manager = setup["manager"]

    evaluation = failed_evaluation(
        setup["project_id"]
    )

    evaluation.issues.append(

        EvaluationIssue(

            category="browser",

            severity="warning",

            message="Optional screenshot warning.",

            correctable=True,

        )

    )

    instruction = (
        manager.build_correction_instruction(

            evaluation=evaluation,

            attempt_number=1,

        )
    )

    assert (
        "Optional screenshot warning."
        not in instruction
    )


def test_instruction_issue_limit(setup):

    manager = setup["manager"]

    manager.config = manager.config.model_copy(

        update={
            "correction_max_context_issues": 1
        }

    )

    evaluation = failed_evaluation(
        setup["project_id"]
    )

    evaluation.issues.append(

        EvaluationIssue(

            category="browser",

            message="Second correction issue.",

        )

    )

    evaluation.total_errors = 2

    instruction = (
        manager.build_correction_instruction(

            evaluation=evaluation,

            attempt_number=1,

        )
    )

    assert "Horizontal overflow" in instruction

    assert "Second correction issue." not in instruction

    assert (
        '"additional_errors_not_included": 1'
        in instruction
    )


# =========================================
# Correction context tests
# =========================================

def test_correction_context_system_prompt(setup):

    manager = setup["manager"]

    context_manager = CorrectionContextManager(

        token_manager=manager.token_manager,

        tool_manager=MagicMock(),

    )

    original_messages = [

        SystemMessage(
            content="Original coding prompt"
        ),

        SystemMessage(
            content="Runtime task context"
        ),

    ]

    with patch.object(

        ContextManager,

        "build_messages",

        return_value=original_messages,

    ):

        messages = context_manager.build_messages({})

    assert messages[0] is original_messages[0]

    assert messages[1].content == (
        CORRECTION_SYSTEM_PROMPT
    )

    assert messages[2] is original_messages[1]


# =========================================
# Correction state tests
# =========================================

def test_correction_state_reuses_workspace(setup):

    manager = setup["manager"]

    project_id = setup["project_id"]

    plan = manager.create_existing_project_plan(
        project_id
    )

    state = manager.create_correction_state(

        project_id=project_id,

        instruction="Fix mobile overflow.",

        plan=plan,

    )

    assert state["project_id"] == project_id

    assert state["workspace_path"] == str(
        setup["workspace"]
    )

    assert state["status"] == "running"

    assert state["iteration"] == 0

    assert state["max_iterations"] == 8

    assert state["plan"] == plan


# =========================================
# Tool execution tests
# =========================================

def test_compiled_css_modification_blocked(setup):

    manager = setup["manager"]

    project_id = setup["project_id"]

    plan = manager.create_existing_project_plan(
        project_id
    )

    state = manager.create_correction_state(

        project_id=project_id,

        instruction="Repair website.",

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

    result = json.loads(message.content)

    assert result["success"] is False

    assert "Compiled CSS cannot be" in result["error"]


def test_allowed_tool_execution(setup):

    manager = setup["manager"]

    project_id = setup["project_id"]

    plan = manager.create_existing_project_plan(
        project_id
    )

    state = manager.create_correction_state(

        project_id=project_id,

        instruction="Inspect website.",

        plan=plan,

    )

    tool_manager = MagicMock()

    tool_manager.execute_tool.return_value = {

        "tool_name": "read_file",

        "success": True,

        "result": "<h1>Website</h1>",

        "error": None,

    }

    manager.execute_tool_calls(

        state=state,

        tool_calls=[

            {

                "name": "read_file",

                "args": {
                    "path": "index.html"
                },

                "id": "call_read",

            }

        ],

        tool_manager=tool_manager,

        started_at=monotonic(),

    )

    tool_manager.execute_tool.assert_called_once_with(

        name="read_file",

        arguments={
            "path": "index.html"
        },

    )

    message = state["messages"][-1]

    assert isinstance(message, ToolMessage)

    assert message.tool_call_id == "call_read"

    assert json.loads(message.content)["success"]


# =========================================
# Timeout tests
# =========================================

def test_correction_timeout(setup):

    manager = setup["manager"]

    started_at = (

        monotonic()

        - manager.config.correction_max_execution_seconds

        - 1

    )

    with pytest.raises(CorrectionTimeoutError):

        manager.check_timeout(started_at)


# =========================================
# Complete correction workflow tests
# =========================================

def test_website_already_passed(setup):

    manager = setup["manager"]

    project_id = setup["project_id"]

    setup[
        "evaluation_manager"
    ].evaluate_website.return_value = (

        passed_evaluation(project_id)

    )

    result = manager.correct_website(
        project_id
    )

    assert result.success is True

    assert result.status == "already_passed"

    assert result.attempts_used == 0

    assert result.total_tokens == 0

    assert result.final_score == 100

    setup[
        "coding_model"
    ].bind_tools.assert_not_called()


def test_initial_infrastructure_failure(setup):

    manager = setup["manager"]

    project_id = setup["project_id"]

    setup[
        "evaluation_manager"
    ].evaluate_website.return_value = (

        infrastructure_failure(project_id)

    )

    result = manager.correct_website(
        project_id
    )

    assert result.success is False

    assert result.status == "failed"

    assert result.attempts_used == 0

    setup[
        "coding_model"
    ].bind_tools.assert_not_called()


def test_successful_correction(setup):

    manager = setup["manager"]

    project_id = setup["project_id"]

    setup[
        "evaluation_manager"
    ].evaluate_website.side_effect = [

        failed_evaluation(project_id),

        passed_evaluation(project_id),

    ]

    setup[
        "coding_model"
    ].bind_tools.return_value.invoke.side_effect = [

        update_html_message(),

        final_message(),

    ]

    result = manager.correct_website(
        project_id
    )

    assert result.success is True

    assert result.status == "corrected"

    assert result.initial_score == 90

    assert result.final_score == 100

    assert result.attempts_used == 1

    assert result.total_iterations == 2

    assert result.attempts[0].source_changed

    assert result.attempts[0].changed_files == [
        "index.html"
    ]

    assert "Corrected" in (

        setup["workspace"] / "index.html"

    ).read_text(encoding="utf-8")


def test_correction_token_accumulation(setup):

    manager = setup["manager"]

    project_id = setup["project_id"]

    setup[
        "evaluation_manager"
    ].evaluate_website.side_effect = [

        failed_evaluation(project_id),

        passed_evaluation(project_id),

    ]

    setup[
        "coding_model"
    ].bind_tools.return_value.invoke.side_effect = [

        update_html_message(),

        final_message(),

    ]

    result = manager.correct_website(
        project_id
    )

    assert result.success is True

    assert result.total_input_tokens == 200

    assert result.total_output_tokens == 100

    assert result.total_tokens == 300

    assert result.attempts[0].total_tokens == 300


def test_no_progress_stops_correction(setup):

    manager = setup["manager"]

    result = manager.correct_website(
        setup["project_id"]
    )

    assert result.success is False

    assert result.status == "no_progress"

    assert result.attempts_used == 1

    assert not result.attempts[0].source_changed

    assert result.attempts[0].changed_files == []

    assert result.final_score == 90

    assert (

        setup[
            "evaluation_manager"
        ].evaluate_website.call_count

        == 1

    )


def test_maximum_correction_attempts(setup):

    manager = setup["manager"]

    project_id = setup["project_id"]

    manager.config = manager.config.model_copy(

        update={
            "correction_max_attempts": 2
        }

    )

    setup[
        "coding_model"
    ].bind_tools.return_value.invoke.side_effect = [

        update_html_message(

            content="<h1>First correction</h1>",

            call_id="call_first",

        ),

        final_message(),

        update_html_message(

            content="<h1>Second correction</h1>",

            call_id="call_second",

        ),

        final_message(),

    ]

    result = manager.correct_website(
        project_id
    )

    assert result.success is False

    assert result.status == "max_attempts_reached"

    assert result.attempts_used == 2

    assert result.total_iterations == 4

    assert result.total_tokens == 600


def test_correction_iteration_limit(setup):

    manager = setup["manager"]

    project_id = setup["project_id"]

    manager.config = manager.config.model_copy(

        update={
            "correction_max_iterations": 1
        }

    )

    setup[
        "coding_model"
    ].bind_tools.return_value.invoke.return_value = (

        tool_message(

            tool_name="list_files",

            arguments={},

            call_id="call_list",

        )

    )

    result = manager.correct_website(
        project_id
    )

    assert result.success is False

    assert result.status == "no_progress"

    assert result.total_iterations == 1

    assert "iteration limit" in (

        result.attempts[0].agent_summary.lower()

    )


def test_repeated_source_state_detected(setup):

    manager = setup["manager"]

    project_id = setup["project_id"]

    original_html = setup["original_html"]

    setup[
        "coding_model"
    ].bind_tools.return_value.invoke.side_effect = [

        update_html_message(

            content="<h1>State B</h1>",

            call_id="call_b",

        ),

        final_message(),

        update_html_message(

            content=original_html,

            call_id="call_a",

        ),

        final_message(),

    ]

    result = manager.correct_website(
        project_id
    )

    assert result.success is False

    assert result.status == "no_progress"

    assert result.attempts_used == 2

    assert "previously evaluated" in result.error


def test_coding_model_failure(setup):

    manager = setup["manager"]

    setup[
        "coding_model"
    ].bind_tools.return_value.invoke.side_effect = (

        RuntimeError("API unavailable")

    )

    result = manager.correct_website(
        setup["project_id"]
    )

    assert result.success is False

    assert result.status == "failed"

    assert result.attempts_used == 1

    assert result.error


def test_noncorrectable_failure_after_attempt(setup):

    manager = setup["manager"]

    project_id = setup["project_id"]

    setup[
        "evaluation_manager"
    ].evaluate_website.side_effect = [

        failed_evaluation(project_id),

        infrastructure_failure(project_id),

    ]

    setup[
        "coding_model"
    ].bind_tools.return_value.invoke.side_effect = [

        update_html_message(),

        final_message(),

    ]

    result = manager.correct_website(
        project_id
    )

    assert result.success is False

    assert result.status == "failed"

    assert result.attempts_used == 1

    assert result.final_score == 45


def test_stale_evaluation_cleared(setup):

    manager = setup["manager"]

    attempt = CorrectionAttempt(

        attempt_number=1,

        status="failed",

        source_changed=True,

        changed_files=["index.html"],

        error="Correction failed after source update.",

    )

    with patch.object(

        manager,

        "run_attempt",

        return_value=attempt,

    ):

        result = manager.correct_website(
            setup["project_id"]
        )

    assert result.success is False

    assert result.status == "failed"

    assert result.final_evaluation is None

    assert result.final_score == 0


def test_workflow_timeout_status(setup):

    manager = setup["manager"]

    with patch.object(

        manager,

        "check_timeout",

        side_effect=CorrectionTimeoutError(

            "Maximum correction execution time reached."

        ),

    ):

        result = manager.correct_website(
            setup["project_id"]
        )

    assert result.success is False

    assert result.status == "timeout"


# =========================================
# Correction report tests
# =========================================

def test_correction_report_saved(setup):

    manager = setup["manager"]

    project_id = setup["project_id"]

    setup[
        "evaluation_manager"
    ].evaluate_website.return_value = (

        passed_evaluation(project_id)

    )

    result = manager.correct_website(
        project_id
    )

    report_path = Path(
        result.report_path
    )

    assert report_path.is_file()

    report = json.loads(

        report_path.read_text(
            encoding="utf-8"
        )

    )

    assert report["project_id"] == project_id

    assert report["status"] == "already_passed"

    assert report["report_path"] == str(
        report_path
    )


def test_correction_without_report(setup):

    manager = setup["manager"]

    result = manager.correct_website(

        project_id=setup["project_id"],

        save_report=False,

    )

    assert result.report_path == ""


def test_invalid_project_id(setup):

    manager = setup["manager"]

    result = manager.correct_website(
        "../../outside"
    )

    assert result.success is False

    assert result.status == "failed"

    assert result.report_path == ""