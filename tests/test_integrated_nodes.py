from pathlib import Path
from unittest.mock import MagicMock

import pytest

from langchain_core.messages import AIMessage

from app.core.config import AgentConfig

from app.core.schemas import (
    WebsitePlan,
    PlanStep,
    WebsiteEvaluationResult,
    CorrectionResult,
    ModificationResult,
)

from app.core.exceptions import (
    UsageBudgetExceededError,
)

from app.managers.task_manager import TaskManager
from app.managers.workspace_manager import WorkspaceManager
from app.managers.token_manager import TokenManager
from app.managers.usage_manager import UsageManager

from app.runtime.nodes import AgentNodes


@pytest.fixture
def config(tmp_path):

    return AgentConfig(
        _env_file=None,
        openai_api_key="test-key",
        workspace_root=tmp_path / "workspaces",
        agent_max_input_tokens=64000,
        agent_max_execution_seconds=180,
    ).model_copy(
        update={
            "usage_max_task_tokens": 2000000,
            "usage_enforce_cost_limit": False,
        }
    )


@pytest.fixture
def nodes(config):

    workspace_manager = WorkspaceManager(
        config
    )

    usage_manager = UsageManager(
        config=config,
        workspace_manager=workspace_manager,
    )

    return AgentNodes(

        config=config,

        task_manager=TaskManager(config),

        workspace_manager=workspace_manager,

        token_manager=TokenManager(config),

        planner=MagicMock(),

        coding_model=MagicMock(),

        usage_manager=usage_manager,

    )


@pytest.fixture
def website_plan():

    return WebsitePlan(

        project_name="personal-website",

        description="A personal website",

        pages=["index.html"],

        steps=[
            PlanStep(
                step_id=1,
                title="Generate website",
                description="Create website files",
                target_files=[
                    "index.html",
                    "assets/css/input.css",
                    "README.md",
                ],
            )
        ],

    )


@pytest.fixture
def running_state(
    nodes,
    website_plan,
):

    state = nodes.initialize_task({
        "instruction": "Create a personal website"
    })

    assert state["status"] == "planning"

    state["status"] = "running"

    state["plan"] = website_plan

    return state

def test_initialize_generation_starts_usage(nodes):

    state = nodes.initialize_task({
        "instruction": "Create a website"
    })

    session = nodes.usage_manager.get_session()

    assert state["status"] == "planning"

    assert state["task_type"] == "generation"

    assert session.task_id == state["task_id"]

    assert session.project_id == state["project_id"]

    assert session.task_type == "generation"

    assert session.status == "running"

    assert (
        nodes.coding_agent.usage_manager
        is nodes.usage_manager
    )

    assert (
        nodes.correction_manager.usage_manager
        is nodes.usage_manager
    )

    assert (
        nodes.modification_manager.usage_manager
        is nodes.usage_manager
    )

    assert (
        nodes.evaluation_manager.usage_manager
        is nodes.usage_manager
    )

def test_initialize_modification_reuses_workspace(
    nodes,
):

    previous_task = nodes.task_manager.create_task(
        "Create a website"
    )

    project_id = previous_task["project_id"]

    workspace = (
        nodes.workspace_manager.create_workspace(
            project_id
        )
    )

    state = nodes.initialize_task({

        "instruction": "Change the navigation menu",

        "existing_project_id": project_id,

    })

    session = nodes.usage_manager.get_session()

    assert state["status"] == "running"

    assert state["task_type"] == "modification"

    assert state["project_id"] == project_id

    assert state["workspace_path"] == str(
        workspace
    )

    assert (
        state["task_id"]
        != previous_task["task_id"]
    )

    assert session.task_type == "modification"

    assert session.project_id == project_id

    assert nodes.coding_agent is None

def test_planner_receives_shared_usage(
    nodes,
    website_plan,
):

    state = nodes.initialize_task({
        "instruction": "Create a website"
    })

    nodes.planner.create_plan.return_value = {

        "plan": website_plan,

        "estimated_input_tokens": 100,

        "input_tokens": 500,

        "output_tokens": 300,

        "total_tokens": 800,

    }

    result = nodes.plan_website(state)

    nodes.planner.create_plan.assert_called_once_with(

        state["instruction"],

        usage_manager=nodes.usage_manager,

    )

    assert result["status"] == "running"

    assert result["total_tokens"] == 800

@pytest.mark.parametrize(
    "correctable, expected_status",
    [
        (True, "running"),
        (False, "failed"),
    ],
)
def test_evaluation_failure_handling(
    nodes,
    running_state,
    correctable,
    expected_status,
):

    evaluation = WebsiteEvaluationResult(

        project_id=running_state["project_id"],

        passed=False,

        status=(
            "needs_correction"
            if correctable
            else "failed"
        ),

        requires_correction=correctable,

        error="Website evaluation failed.",

    )

    nodes.evaluation_manager.evaluate_website = (
        MagicMock(
            return_value=evaluation
        )
    )

    result = nodes.evaluate_website(
        running_state
    )

    assert result["evaluation_result"] == evaluation

    assert result.get(
        "status",
        running_state["status"],
    ) == expected_status

def test_correction_reuses_evaluation(
    nodes,
    running_state,
):

    project_id = running_state["project_id"]

    initial = WebsiteEvaluationResult(

        project_id=project_id,

        passed=False,

        status="needs_correction",

        requires_correction=True,

    )

    final = WebsiteEvaluationResult(

        project_id=project_id,

        passed=True,

        status="passed",

        score=100,

    )

    correction = CorrectionResult(

        project_id=project_id,

        success=True,

        status="corrected",

        attempts_used=1,

        final_evaluation=final,

    )

    running_state["evaluation_result"] = (
        initial
    )

    nodes.correction_manager.correct_website = (
        MagicMock(
            return_value=correction
        )
    )

    result = nodes.correct_website(
        running_state
    )

    nodes.correction_manager \
        .correct_website.assert_called_once_with(

            project_id=project_id,

            plan=running_state["plan"],

            original_instruction=(
                running_state["instruction"]
            ),

            initial_evaluation=initial,

        )

    assert result["correction_result"].success

    assert result["evaluation_result"].passed

def test_failed_modification_after_rollback(
    nodes,
):

    previous_task = nodes.task_manager.create_task(
        "Create a website"
    )

    project_id = previous_task["project_id"]

    nodes.workspace_manager.create_workspace(
        project_id
    )

    state = nodes.initialize_task({

        "instruction": "Change the website",

        "existing_project_id": project_id,

    })

    evaluation = WebsiteEvaluationResult(

        project_id=project_id,

        passed=True,

        status="passed",

        score=100,

    )

    modification = ModificationResult(

        project_id=project_id,

        instruction=state["instruction"],

        success=False,

        status="failed",

        rolled_back=True,

        final_evaluation=evaluation,

        error="Website modification failed.",

    )

    nodes.modification_manager.modify_website = (
        MagicMock(
            return_value=modification
        )
    )

    result = nodes.modify_website(state)

    assert result["status"] == "failed"

    assert result["modification_result"].rolled_back

    assert result["evaluation_result"].passed

def test_finalization_requires_evaluation(
    nodes,
    running_state,
):

    result = nodes.finalize_validated_task(
        running_state
    )

    assert result["status"] == "failed"

    assert (
        "has not passed evaluation"
        in result["error"]
    )

def test_successful_validated_finalization(
    nodes,
    running_state,
):

    workspace = Path(
        running_state["workspace_path"]
    )

    required_files = [

        "index.html",

        "assets/css/input.css",

        "README.md",

    ]

    for filename in required_files:

        path = workspace / filename

        path.parent.mkdir(
            parents=True,
            exist_ok=True,
        )

        path.write_text(
            "Test content",
            encoding="utf-8",
        )

    running_state["generated_files"] = (
        required_files
    )

    running_state["messages"] = [
        AIMessage(
            content="Website generated."
        )
    ]

    running_state["evaluation_result"] = (
        WebsiteEvaluationResult(

            project_id=running_state["project_id"],

            passed=True,

            status="passed",

            score=100,

        )
    )

    result = nodes.finalize_validated_task(
        running_state
    )

    assert result["status"] == "completed"

    assert result["error"] == ""

    assert (
        "evaluation passed"
        in result["final_answer"]
    )

def test_finalize_usage_reconciles_tokens(
    nodes,
    running_state,
    tmp_path,
):

    usage_manager = nodes.usage_manager

    usage_manager.record_model_usage(

        stage="planning",

        operation="create_plan",

        input_tokens=500,

        output_tokens=300,

        total_tokens=800,

    )

    usage_manager.record_model_usage(

        stage="correction",

        operation="invoke_coding_agent",

        input_tokens=100,

        output_tokens=50,

        total_tokens=150,

    )

    usage_manager.save_report = MagicMock(
        return_value=tmp_path / "usage.json"
    )

    running_state["status"] = "completed"

    running_state["total_input_tokens"] = 500

    running_state["total_output_tokens"] = 300

    running_state["total_tokens"] = 800

    result = nodes.finalize_usage(
        running_state
    )

    assert result["usage"].total_tokens == 950

    assert result["total_input_tokens"] == 100

    assert result["total_output_tokens"] == 50

    assert result["total_tokens"] == 150

    assert result["usage"].status == "completed"

    usage_manager.save_report.assert_called_once()

def test_finalize_usage_preserves_budget_failure(
    nodes,
    running_state,
    tmp_path,
):

    usage_manager = nodes.usage_manager

    session = usage_manager.get_session()

    with pytest.raises(
        UsageBudgetExceededError
    ):

        usage_manager.validate_budget(

            estimated_input_tokens=(
                session.max_task_tokens + 1
            ),

            reserved_output_tokens=0,

        )

    usage_manager.save_report = MagicMock(
        return_value=tmp_path / "usage.json"
    )

    running_state["status"] = "failed"

    running_state["error"] = "Budget exceeded."

    result = nodes.finalize_usage(
        running_state
    )

    assert (
        result["usage"].status
        == "budget_exceeded"
    )

    assert result["usage"].budget_exceeded

    usage_manager.save_report.assert_called_once()

