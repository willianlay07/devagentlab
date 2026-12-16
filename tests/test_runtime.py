from unittest.mock import MagicMock

import pytest

from langchain_core.messages import (
    AIMessage,
    ToolMessage,
)

from app.core.config import AgentConfig

from app.core.schemas import (
    WebsitePlan,
    PlanStep,
)

from app.core.exceptions import TaskError

from app.runtime.engine import AgentRuntime

from app.runtime.graph import (
    route_after_initialize,
    route_after_planning,
    route_after_coding,
    route_after_tools,
)


# -----------------------------------------
# Test fixtures
# -----------------------------------------

@pytest.fixture
def config(tmp_path):

    return AgentConfig(
        _env_file=None,
        openai_api_key="test-key",
        workspace_root=tmp_path / "workspaces",
        agent_max_iterations=10,
        agent_max_input_tokens=64000,
        agent_max_execution_seconds=180,
    )


@pytest.fixture
def website_plan():

    return WebsitePlan(
        project_name="personal-website",
        description="A responsive personal website",
        pages=["index.html"],
        steps=[
            PlanStep(
                step_id=1,
                title="Create website files",
                description="Generate website source",
                target_files=[
                    "index.html",
                    "assets/css/input.css",
                    "README.md",
                ],
            )
        ],
    )


@pytest.fixture
def planner_model(website_plan):

    model = MagicMock()

    model.with_structured_output.return_value.invoke.return_value = {
        "raw": AIMessage(
            content="",
            usage_metadata={
                "input_tokens": 500,
                "output_tokens": 300,
                "total_tokens": 800,
            },
        ),
        "parsed": website_plan,
        "parsing_error": None,
    }

    return model


def create_file_message(
    path: str,
    content: str,
    call_id: str,
):

    return AIMessage(
        content="",
        tool_calls=[
            {
                "name": "create_file",
                "args": {
                    "path": path,
                    "content": content,
                },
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
        content="Website source generated successfully.",
        usage_metadata={
            "input_tokens": 100,
            "output_tokens": 50,
            "total_tokens": 150,
        },
    )


def successful_responses():

    return [
        create_file_message(
            "index.html",
            "<html><body>Hello</body></html>",
            "call_001",
        ),

        create_file_message(
            "assets/css/input.css",
            '@import "tailwindcss";',
            "call_002",
        ),

        create_file_message(
            "README.md",
            "# Personal Website",
            "call_003",
        ),

        final_message(),
    ]


@pytest.fixture
def coding_model():

    model = MagicMock()

    model.bind_tools.return_value.invoke.side_effect = (
        successful_responses()
    )

    return model


@pytest.fixture
def runtime(
    config,
    planner_model,
    coding_model,
):

    return AgentRuntime(
        config=config,
        planner_model=planner_model,
        coding_model=coding_model,
    )


# -----------------------------------------
# Routing tests
# -----------------------------------------

def test_route_after_initialize():

    assert route_after_initialize({
        "status": "planning"
    }) == "plan_website"

    assert route_after_initialize({
        "status": "failed"
    }) == "end"


def test_route_after_planning():

    assert route_after_planning({
        "status": "running"
    }) == "invoke_coding_agent"

    assert route_after_planning({
        "status": "failed"
    }) == "end"


def test_route_after_coding_with_tools():

    state = {
        "status": "running",
        "messages": [
            create_file_message(
                "index.html",
                "Hello",
                "call_001",
            )
        ],
    }

    assert (
        route_after_coding(state)
        == "execute_tools"
    )


def test_route_after_coding_without_tools():

    state = {
        "status": "running",
        "messages": [
            final_message()
        ],
    }

    assert (
        route_after_coding(state)
        == "finalize_task"
    )


def test_route_after_coding_failed():

    assert route_after_coding({
        "status": "failed"
    }) == "end"


def test_route_after_tools():

    assert route_after_tools({
        "status": "running"
    }) == "invoke_coding_agent"

    assert route_after_tools({
        "status": "failed"
    }) == "end"


# -----------------------------------------
# Runtime integration tests
# -----------------------------------------

def test_successful_execution(runtime):

    result = runtime.run(
        "Create a personal website"
    )

    assert result["status"] == "completed"

    assert result["iteration"] == 4

    assert result["error"] == ""

    assert set(result["generated_files"]) == {
        "index.html",
        "assets/css/input.css",
        "README.md",
    }


def test_token_accumulation(runtime):

    result = runtime.run(
        "Create a personal website"
    )

    # Planning: 500 input + 300 output.
    # Coding: 4 * (100 input + 50 output).

    assert result["total_input_tokens"] == 900

    assert result["total_output_tokens"] == 500

    assert result["total_tokens"] == 1400


def test_generated_files_exist(runtime):

    result = runtime.run(
        "Create a personal website"
    )

    workspace = (
        runtime.workspace_manager.get_workspace(
            result["project_id"]
        )
    )

    assert (
        workspace / "index.html"
    ).is_file()

    assert (
        workspace / "assets/css/input.css"
    ).is_file()

    assert (
        workspace / "README.md"
    ).is_file()


def test_tool_message_history(
    runtime,
    coding_model,
):

    runtime.run(
        "Create a personal website"
    )

    invocations = (
        coding_model.bind_tools
        .return_value.invoke.call_args_list
    )

    second_invocation_messages = (
        invocations[1].args[0]
    )

    assert any(
        isinstance(message, ToolMessage)
        and message.tool_call_id == "call_001"
        for message in second_invocation_messages
    )


def test_missing_required_files(
    runtime,
    coding_model,
):

    coding_model.bind_tools.return_value.invoke.side_effect = [
        final_message()
    ]

    result = runtime.run(
        "Create a personal website"
    )

    assert result["status"] == "failed"

    assert (
        "Required files are missing"
        in result["error"]
    )


def test_planning_failure(
    runtime,
    planner_model,
):

    planner_model.with_structured_output.return_value.invoke.side_effect = (
        RuntimeError("API unavailable")
    )

    result = runtime.run(
        "Create a personal website"
    )

    assert result["status"] == "failed"

    assert result["iteration"] == 0

    assert (
        "Unable to generate website plan"
        in result["error"]
    )


def test_coding_failure(
    runtime,
    coding_model,
):

    coding_model.bind_tools.return_value.invoke.side_effect = (
        RuntimeError("API unavailable")
    )

    result = runtime.run(
        "Create a personal website"
    )

    assert result["status"] == "failed"

    assert (
        "Unable to invoke coding agent"
        in result["error"]
    )


def test_iteration_limit(
    config,
    planner_model,
    coding_model,
):

    limited_config = config.model_copy(
        update={
            "agent_max_iterations": 1
        }
    )

    runtime = AgentRuntime(
        config=limited_config,
        planner_model=planner_model,
        coding_model=coding_model,
    )

    result = runtime.run(
        "Create a personal website"
    )

    assert result["status"] == "failed"

    assert result["iteration"] == 1

    assert (
        "Maximum agent iterations reached"
        in result["error"]
    )


def test_empty_instruction(runtime):

    with pytest.raises(TaskError):

        runtime.run("   ")


def test_live_updates(runtime):

    events = []

    def on_update(node_name, update):

        events.append(
            (node_name, update)
        )

    result = runtime.run(
        "Create a personal website",
        on_update=on_update,
    )

    assert result["status"] == "completed"

    node_names = [
        event[0]
        for event in events
    ]

    assert "initialize_task" in node_names

    assert "plan_website" in node_names

    assert "invoke_coding_agent" in node_names

    assert "execute_tools" in node_names

    assert "finalize_task" in node_names

    assert "messages" not in result


def test_separate_project_workspaces(
    runtime,
    coding_model,
):

    first = runtime.run(
        "Create a personal website"
    )

    coding_model.bind_tools.return_value.invoke.side_effect = (
        successful_responses()
    )

    second = runtime.run(
        "Create another personal website"
    )

    assert first["status"] == "completed"

    assert second["status"] == "completed"

    assert (
        first["task_id"]
        != second["task_id"]
    )

    assert (
        first["project_id"]
        != second["project_id"]
    )

    assert (
        first["workspace_path"]
        != second["workspace_path"]
    )


def test_graph_recursion_limit(runtime):

    graph_config = runtime.get_graph_config()

    assert graph_config["recursion_limit"] == 30


def test_graph_diagram(runtime):

    diagram = runtime.get_graph_diagram()

    assert "initialize_task" in diagram

    assert "plan_website" in diagram

    assert "invoke_coding_agent" in diagram

    assert "execute_tools" in diagram

    assert "finalize_task" in diagram