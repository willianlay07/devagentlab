from decimal import Decimal
from unittest.mock import MagicMock

import pytest

import main as terminal

from app.core.exceptions import TaskError

from app.core.schemas import (
    WebsiteEvaluationResult,
    ModificationResult,
    ModelPricing,
    StageUsage,
    TaskUsageResult,
)


# -----------------------------------------
# Terminal test fixture
# -----------------------------------------

@pytest.fixture
def terminal_runtime(monkeypatch):

    config = MagicMock()

    config.app_name = "DevAgent Lab"

    config.app_version = "1.0"

    config.openai_model = "test-model"

    config.agent_max_input_tokens = 64000

    config.usage_max_task_tokens = 100000

    runtime = MagicMock()

    result = {

        "task_id": "task_test",

        "project_id": "project_test",

        "task_type": "generation",

        "status": "completed",

        "workspace_path": "workspaces/project_test",

        "generated_files": [
            "index.html",
            "assets/css/style.css",
        ],

        "iteration": 4,

        "total_input_tokens": 900,

        "total_output_tokens": 500,

        "total_tokens": 1400,

        "final_answer": (
            "Website technical evaluation passed."
        ),

        "error": "",

    }

    runtime.run.return_value = result

    monkeypatch.setattr(

        terminal,

        "get_config",

        MagicMock(
            return_value=config
        ),

    )

    monkeypatch.setattr(

        terminal,

        "AgentRuntime",

        MagicMock(
            return_value=runtime
        ),

    )

    return runtime, result

def test_terminal_generation(
    terminal_runtime,
    capsys,
):

    runtime, result = terminal_runtime

    exit_code = terminal.main([

        "--instruction",

        "Create a personal website",

    ])

    runtime.run.assert_called_once_with(

        instruction="Create a personal website",

        on_update=terminal.display_update,

        project_id=None,

        original_instruction="",

    )

    output = capsys.readouterr().out

    assert exit_code == 0

    assert "Website Generation" in output

    assert "[SUCCESS]" in output

def test_terminal_interactive_generation(
    terminal_runtime,
    monkeypatch,
):

    runtime, result = terminal_runtime

    mock_input = MagicMock(
        return_value="Create a restaurant website"
    )

    monkeypatch.setattr(

        "builtins.input",

        mock_input,

    )

    exit_code = terminal.main([])

    mock_input.assert_called_once()

    runtime.run.assert_called_once_with(

        instruction="Create a restaurant website",

        on_update=terminal.display_update,

        project_id=None,

        original_instruction="",

    )

    assert exit_code == 0

def test_terminal_modification(
    terminal_runtime,
    capsys,
):

    runtime, result = terminal_runtime

    result["task_type"] = "modification"

    exit_code = terminal.main([

        "--project",

        "project_test",

        "--instruction",

        "Change the hero section",

        "--original-instruction",

        "Create a personal website",

    ])

    runtime.run.assert_called_once_with(

        instruction="Change the hero section",

        on_update=terminal.display_update,

        project_id="project_test",

        original_instruction=(
            "Create a personal website"
        ),

    )

    output = capsys.readouterr().out

    assert exit_code == 0

    assert "Website Modification" in output

def test_terminal_failed_modification(
    terminal_runtime,
    capsys,
):

    runtime, result = terminal_runtime

    result["task_type"] = "modification"

    result["status"] = "failed"

    result["error"] = (
        "Website modification failed."
    )

    result["evaluation_result"] = (
        WebsiteEvaluationResult(

            project_id="project_test",

            passed=True,

            status="passed",

            score=100,

        )
    )

    result["modification_result"] = (
        ModificationResult(

            project_id="project_test",

            instruction="Modify website",

            success=False,

            status="failed",

            rolled_back=True,

        )
    )

    exit_code = terminal.main([

        "--project",

        "project_test",

        "--instruction",

        "Modify website",

    ])

    output = capsys.readouterr().out

    assert exit_code == 1

    assert "Rollback: Yes" in output

    assert "Website modification failed." in output

    assert "[SUCCESS]" not in output


@pytest.mark.parametrize(
    "estimated_cost, expected_output",
    [

        (
            Decimal("0.012345"),
            "Estimated cost: $0.012345",
        ),

        (
            None,
            "Estimated cost: Unavailable",
        ),

    ],
)
def test_terminal_usage_report(
    terminal_runtime,
    capsys,
    estimated_cost,
    expected_output,
):

    runtime, result = terminal_runtime

    result["usage"] = TaskUsageResult(

        task_id="task_test",

        project_id="project_test",

        task_type="generation",

        model="test-model",

        status="completed",

        pricing=ModelPricing(
            model="test-model",
            configured=True,
        ),

        total_input_tokens=900,

        total_output_tokens=500,

        total_tokens=1400,

        estimated_cost_usd=estimated_cost,

        max_task_tokens=100000,

        max_task_cost_usd=Decimal("1.00"),

        remaining_tokens=98600,

        model_calls=5,

        execution_seconds=10,

        started_at="2026-12-17T00:00:00Z",

        report_path="artifacts/usage/task_test.json",

        stages=[
            StageUsage(
                stage="planning",
                calls=1,
                total_tokens=800,
            ),
            StageUsage(
                stage="coding",
                calls=4,
                total_tokens=600,
            ),
        ],

    )

    terminal.display_result(

        result=result,

        elapsed=10,

    )

    output = capsys.readouterr().out

    assert "TASK USAGE REPORT" in output

    assert "USAGE BY STAGE" in output

    assert "98,600" in output

    assert expected_output in output

    assert "planning" in output

    assert "coding" in output

def test_terminal_evaluation_update(
    capsys,
):

    evaluation = WebsiteEvaluationResult(

        project_id="project_test",

        passed=True,

        status="passed",

        score=100,

    )

    terminal.display_update(

        node_name="evaluate_website",

        update={
            "evaluation_result": evaluation,
        },

    )

    output = capsys.readouterr().out

    assert "[NODE] evaluate_website" in output

    assert "[EVALUATION] Status: passed" in output

    assert "100.0/100" in output

def test_terminal_runtime_error(
    terminal_runtime,
    capsys,
):

    runtime, result = terminal_runtime

    runtime.run.side_effect = TaskError(
        "Unexpected runtime execution error."
    )

    exit_code = terminal.main([

        "--instruction",

        "Create a website",

    ])

    output = capsys.readouterr().out

    assert exit_code == 1

    assert "[ERROR]" in output

    assert (
        "Unexpected runtime execution error."
        in output
    )

