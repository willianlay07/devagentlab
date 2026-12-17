from unittest.mock import MagicMock

import pytest

from langchain_core.messages import (
    AIMessage,
    HumanMessage,
)

from app.core.config import AgentConfig

from app.core.schemas import (
    WebsitePlan,
    PlanStep,
)

from app.core.exceptions import (
    PlanningError,
    CodingAgentError,
    UsageError,
    UsageBudgetExceededError,
)

from app.agents.planner import TaskPlanner
from app.agents.coding_agent import CodingAgent

from app.managers.task_manager import TaskManager
from app.managers.workspace_manager import WorkspaceManager
from app.managers.token_manager import TokenManager
from app.managers.usage_manager import UsageManager

from app.managers.correction_manager import (
    CorrectionManager,
)

from app.managers.modification_manager import (
    ModificationManager,
)

from app.core.exceptions import (
    ModificationError,
)

# -----------------------------------------
# Fixtures
# -----------------------------------------

@pytest.fixture
def config(tmp_path):

    return AgentConfig(

        _env_file=None,

        openai_api_key="test-key",

        workspace_root=tmp_path / "workspaces",

        agent_max_input_tokens=64000,

    ).model_copy(

        update={
            "usage_max_task_tokens": 2000000,
            "usage_enforce_cost_limit": False,
        }

    )


@pytest.fixture
def usage_manager(config):

    task_manager = TaskManager(config)

    workspace_manager = WorkspaceManager(
        config
    )

    task = task_manager.create_task(
        "Create a personal website"
    )

    workspace_manager.create_workspace(
        task["project_id"]
    )

    manager = UsageManager(
        config=config,
        workspace_manager=workspace_manager,
    )

    manager.start_task(
        task_id=task["task_id"],
        project_id=task["project_id"],
        task_type="generation",
    )

    return manager


@pytest.fixture
def planner_model():

    plan = WebsitePlan(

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

    model = MagicMock()

    model.with_structured_output.return_value \
        .invoke.return_value = {

            "raw": AIMessage(
                content="",
                usage_metadata={
                    "input_tokens": 500,
                    "output_tokens": 300,
                    "total_tokens": 800,
                },
            ),

            "parsed": plan,

            "parsing_error": None,

        }

    return model


@pytest.fixture
def coding_model():

    model = MagicMock()

    model.bind_tools.return_value \
        .invoke.return_value = AIMessage(

            content="Website generated.",

            usage_metadata={
                "input_tokens": 100,
                "output_tokens": 50,
                "total_tokens": 150,
            },

        )

    return model


# -----------------------------------------
# Helper
# -----------------------------------------

def create_coding_agent(
    config,
    usage_manager,
    coding_model,
):

    context_manager = MagicMock()

    context_manager.prepare_context.return_value = {

        "messages": [
            HumanMessage(
                content="Create a website"
            )
        ],

        "estimated_input_tokens": 100,

    }

    tool_manager = MagicMock()

    tool_manager.get_tools.return_value = []

    return CodingAgent(

        config=config,

        context_manager=context_manager,

        token_manager=TokenManager(config),

        tool_manager=tool_manager,

        model=coding_model,

        usage_manager=usage_manager,

    )


# -----------------------------------------
# Test 1: Shared task usage
# -----------------------------------------

def test_shared_task_usage(
    config,
    usage_manager,
    planner_model,
    coding_model,
):

    planner = TaskPlanner(
        config=config,
        model=planner_model,
    )

    planner.create_plan(
        "Create a personal website",
        usage_manager=usage_manager,
    )

    coding_agent = create_coding_agent(
        config,
        usage_manager,
        coding_model,
    )

    coding_agent.invoke({})

    session = usage_manager.get_session()

    assert session.model_calls == 2

    assert session.total_input_tokens == 600

    assert session.total_output_tokens == 350

    assert session.total_tokens == 950

    stages = {
        stage.stage: stage
        for stage in session.stages
    }

    assert stages["planning"].total_tokens == 800

    assert stages["coding"].total_tokens == 150


# -----------------------------------------
# Test 2: Invalid plan still consumes tokens
# -----------------------------------------

def test_invalid_plan_tracks_usage(
    config,
    usage_manager,
    planner_model,
):

    response = (
        planner_model.with_structured_output
        .return_value.invoke.return_value
    )

    response["parsed"] = None

    planner = TaskPlanner(
        config=config,
        model=planner_model,
    )

    with pytest.raises(PlanningError):

        planner.create_plan(
            "Create a website",
            usage_manager=usage_manager,
        )

    session = usage_manager.get_session()

    assert session.model_calls == 1

    assert session.total_tokens == 800


# -----------------------------------------
# Test 3: Invalid tool calls consume tokens
# -----------------------------------------

def test_invalid_tool_calls_track_usage(
    config,
    usage_manager,
    coding_model,
):

    coding_model.bind_tools.return_value \
        .invoke.return_value = AIMessage(

            content="",

            invalid_tool_calls=[
                {
                    "name": "create_file",
                    "args": "{invalid json",
                    "id": "invalid_call",
                    "error": "Invalid JSON",
                    "type": "invalid_tool_call",
                }
            ],

            usage_metadata={
                "input_tokens": 100,
                "output_tokens": 50,
                "total_tokens": 150,
            },

        )

    agent = create_coding_agent(
        config,
        usage_manager,
        coding_model,
    )

    with pytest.raises(CodingAgentError):

        agent.invoke({})

    session = usage_manager.get_session()

    assert session.model_calls == 1

    assert session.total_tokens == 150


# -----------------------------------------
# Test 4: Budget rejected before invocation
# -----------------------------------------

def test_planner_budget_rejected(
    config,
    usage_manager,
    planner_model,
):

    session = usage_manager.get_session()

    session.max_task_tokens = 1

    planner = TaskPlanner(
        config=config,
        model=planner_model,
    )

    with pytest.raises(UsageBudgetExceededError):

        planner.create_plan(
            "Create a website",
            usage_manager=usage_manager,
        )

    planner_model.with_structured_output \
        .return_value.invoke.assert_not_called()

    assert session.model_calls == 0

    assert session.budget_exceeded is True

    usage_manager.refresh_budget()

    assert session.budget_exceeded is True

    result = usage_manager.finish_task(
        status="failed",
        save_report=False,
    )

    assert result.status == "budget_exceeded"


# -----------------------------------------
# Test 5: Actual usage exceeds estimate
# -----------------------------------------

def test_actual_usage_exceeds_budget(
    config,
    usage_manager,
    coding_model,
):

    session = usage_manager.get_session()

    session.max_task_tokens = 1000000

    coding_model.bind_tools.return_value \
        .invoke.return_value = AIMessage(

            content="Website generated.",

            usage_metadata={
                "input_tokens": 1000000,
                "output_tokens": 1,
                "total_tokens": 1000001,
            },

        )

    agent = create_coding_agent(
        config,
        usage_manager,
        coding_model,
    )

    with pytest.raises(UsageBudgetExceededError):

        agent.invoke({})

    assert session.total_tokens == 1000001

    assert session.budget_exceeded is True


# -----------------------------------------
# Test 6: Unknown model usage
# -----------------------------------------

def test_unknown_model_usage_stops_execution(
    config,
    usage_manager,
    coding_model,
):

    coding_model.bind_tools.return_value \
        .invoke.return_value = AIMessage(
            content="Website generated."
        )

    agent = create_coding_agent(
        config,
        usage_manager,
        coding_model,
    )

    with pytest.raises(UsageError):

        agent.invoke({})

    session = usage_manager.get_session()

    assert session.model_calls == 1

    assert session.unknown_usage_calls == 1


# -----------------------------------------
# Test 7: Failed model invocation
# -----------------------------------------

def test_failed_model_invocation_tracks_failure(
    config,
    usage_manager,
    coding_model,
):

    coding_model.bind_tools.return_value \
        .invoke.side_effect = RuntimeError(
            "API unavailable"
        )

    agent = create_coding_agent(
        config,
        usage_manager,
        coding_model,
    )

    with pytest.raises(CodingAgentError):

        agent.invoke({})

    session = usage_manager.get_session()

    assert session.model_calls == 1

    assert session.failed_model_calls == 1

    assert session.unknown_usage_calls == 1

# -----------------------------------------
# Phase 2.8.3 Helpers
# -----------------------------------------

def create_workflow_managers(
    config,
    usage_manager,
    coding_model,
    track_usage=True,
):

    evaluation_manager = MagicMock()

    shared_usage = (

        usage_manager

        if track_usage

        else None

    )

    workspace_manager = (
        usage_manager.workspace_manager
    )

    correction_manager = CorrectionManager(

        config=config,

        workspace_manager=workspace_manager,

        evaluation_manager=evaluation_manager,

        coding_model=coding_model,

        usage_manager=shared_usage,

    )

    modification_manager = ModificationManager(

        config=config,

        workspace_manager=workspace_manager,

        evaluation_manager=evaluation_manager,

        correction_manager=correction_manager,

        coding_model=coding_model,

        usage_manager=shared_usage,

    )

    return correction_manager, modification_manager


def mock_agent_context(agent):

    agent.context_manager.prepare_context = (
        MagicMock(
            return_value={
                "messages": [
                    HumanMessage(
                        content="Update website"
                    )
                ],
                "estimated_input_tokens": 100,
            }
        )
    )


def start_modification_session(
    config,
    usage_manager,
):

    generation_session = (
        usage_manager.finish_task(
            status="completed",
            save_report=False,
        )
    )

    task_manager = TaskManager(config)

    new_task = task_manager.create_task(
        "Modify existing website"
    )

    modification_session = (
        usage_manager.start_task(

            task_id=new_task["task_id"],

            project_id=(
                generation_session.project_id
            ),

            task_type="modification",

        )
    )

    return modification_session

# -----------------------------------------
# Test 8: Correction shares generation usage
# -----------------------------------------

def test_correction_shares_generation_usage(
    config,
    usage_manager,
    planner_model,
    coding_model,
):

    planner = TaskPlanner(
        config=config,
        model=planner_model,
    )

    planner.create_plan(
        "Create a personal website",
        usage_manager=usage_manager,
    )

    coding_agent = create_coding_agent(
        config,
        usage_manager,
        coding_model,
    )

    coding_agent.invoke({})

    correction_manager, _ = (
        create_workflow_managers(
            config,
            usage_manager,
            coding_model,
        )
    )

    session = usage_manager.get_session()

    correction_agent, _ = (
        correction_manager.create_coding_agent(
            session.project_id
        )
    )

    mock_agent_context(correction_agent)

    correction_agent.invoke({})

    assert (
        correction_agent.usage_manager
        is usage_manager
    )

    assert session.model_calls == 3

    assert session.total_tokens == 1100

    stages = {
        stage.stage: stage
        for stage in session.stages
    }

    assert stages["planning"].total_tokens == 800

    assert stages["coding"].total_tokens == 150

    assert stages["correction"].total_tokens == 150

# -----------------------------------------
# Test 9: Modification usage stage
# -----------------------------------------

def test_modification_usage_stage(
    config,
    usage_manager,
    coding_model,
):

    previous_task_id = (
        usage_manager.get_session().task_id
    )

    previous_project_id = (
        usage_manager.get_session().project_id
    )

    session = start_modification_session(
        config,
        usage_manager,
    )

    _, modification_manager = (
        create_workflow_managers(
            config,
            usage_manager,
            coding_model,
        )
    )

    agent, _ = (
        modification_manager.create_coding_agent(
            session.project_id
        )
    )

    mock_agent_context(agent)

    agent.invoke({})

    assert session.task_type == "modification"

    assert session.task_id != previous_task_id

    assert session.project_id == previous_project_id

    assert session.model_calls == 1

    assert session.total_tokens == 150

    assert session.stages[0].stage == "modification"

# -----------------------------------------
# Test 10: Shared modification and correction
# -----------------------------------------

def test_modification_and_correction_share_usage(
    config,
    usage_manager,
    coding_model,
):

    session = start_modification_session(
        config,
        usage_manager,
    )

    correction_manager, modification_manager = (
        create_workflow_managers(
            config,
            usage_manager,
            coding_model,
        )
    )

    modification_agent, _ = (
        modification_manager.create_coding_agent(
            session.project_id
        )
    )

    correction_agent, _ = (
        correction_manager.create_coding_agent(
            session.project_id
        )
    )

    mock_agent_context(modification_agent)

    mock_agent_context(correction_agent)

    modification_agent.invoke({})

    correction_agent.invoke({})

    assert (
        modification_agent.usage_manager
        is correction_agent.usage_manager
    )

    assert session.model_calls == 2

    assert session.total_tokens == 300

    stages = {
        stage.stage: stage
        for stage in session.stages
    }

    assert stages["modification"].total_tokens == 150

    assert stages["correction"].total_tokens == 150

# -----------------------------------------
# Test 11: Correction budget enforcement
# -----------------------------------------

def test_correction_cannot_reset_task_budget(
    config,
    usage_manager,
    coding_model,
):

    coding_agent = create_coding_agent(
        config,
        usage_manager,
        coding_model,
    )

    coding_agent.invoke({})

    session = usage_manager.get_session()

    # Simulate a completely consumed task budget.

    session.max_task_tokens = (
        session.total_tokens
    )

    correction_manager, _ = (
        create_workflow_managers(
            config,
            usage_manager,
            coding_model,
        )
    )

    correction_agent, _ = (
        correction_manager.create_coding_agent(
            session.project_id
        )
    )

    mock_agent_context(correction_agent)

    with pytest.raises(UsageBudgetExceededError):

        correction_agent.invoke({})

    assert session.budget_exceeded is True

    assert session.model_calls == 1

    assert session.total_tokens == 150

    assert (
        coding_model.bind_tools
        .return_value.invoke.call_count
        == 1
    )

# -----------------------------------------
# Test 12: Reject different usage managers
# -----------------------------------------

def test_modification_rejects_unshared_usage(
    config,
    usage_manager,
    coding_model,
):

    evaluation_manager = MagicMock()

    workspace_manager = (
        usage_manager.workspace_manager
    )

    correction_manager = CorrectionManager(

        config=config,

        workspace_manager=workspace_manager,

        evaluation_manager=evaluation_manager,

        coding_model=coding_model,

    )

    with pytest.raises(
        ModificationError,
        match="same Usage Manager",
    ):

        ModificationManager(

            config=config,

            workspace_manager=workspace_manager,

            evaluation_manager=evaluation_manager,

            correction_manager=correction_manager,

            coding_model=coding_model,

            usage_manager=usage_manager,

        )

# -----------------------------------------
# Test 13: Standalone manager compatibility
# -----------------------------------------

def test_standalone_managers_without_usage(
    config,
    usage_manager,
    coding_model,
):

    correction_manager, modification_manager = (
        create_workflow_managers(

            config,

            usage_manager,

            coding_model,

            track_usage=False,

        )
    )

    project_id = (
        usage_manager.get_session().project_id
    )

    correction_agent, _ = (
        correction_manager.create_coding_agent(
            project_id
        )
    )

    modification_agent, _ = (
        modification_manager.create_coding_agent(
            project_id
        )
    )

    assert correction_manager.usage_manager is None

    assert modification_manager.usage_manager is None

    assert correction_agent.usage_manager is None

    assert modification_agent.usage_manager is None