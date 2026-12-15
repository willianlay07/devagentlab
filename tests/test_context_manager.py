import pytest

from langchain_core.messages import (
    SystemMessage,
    HumanMessage,
    AIMessage,
    ToolMessage,
)

from app.core.config import AgentConfig

from app.core.schemas import (
    WebsitePlan,
    PlanStep,
)

from app.core.exceptions import (
    PlanningError,
    ContextLimitExceededError,
)

from app.managers.task_manager import (
    TaskManager,
)

from app.managers.workspace_manager import (
    WorkspaceManager,
)

from app.managers.tool_manager import (
    ToolManager,
)

from app.managers.token_manager import (
    TokenManager,
)

from app.managers.context_manager import (
    ContextManager,
)


@pytest.fixture
def context_setup(tmp_path):

    config = AgentConfig(
        _env_file=None,
        openai_api_key="test-key",
        workspace_root=tmp_path / "workspaces",
        agent_max_input_tokens=24000,
    )

    task_manager = TaskManager(config)

    workspace_manager = WorkspaceManager(
        config
    )

    state = task_manager.create_task(
        "Create a responsive personal blog"
    )

    workspace = (
        workspace_manager.create_workspace(
            state["project_id"]
        )
    )

    state["workspace_path"] = str(workspace)

    state["plan"] = WebsitePlan(
        project_name="personal-blog",
        description="Responsive blog website",
        pages=["index.html"],
        design_requirements=[
            "Mobile-first design",
            "Tailwind CSS",
        ],
        steps=[
            PlanStep(
                step_id=1,
                title="Create website",
                description="Generate website files",
                target_files=[
                    "index.html",
                    "assets/css/input.css",
                    "README.md",
                ],
            )
        ],
    )

    tool_manager = ToolManager(
        workspace_manager=workspace_manager,
        project_id=state["project_id"],
    )

    token_manager = TokenManager(config)

    context_manager = ContextManager(
        token_manager=token_manager,
        tool_manager=tool_manager,
    )

    return {
        "state": state,
        "context_manager": context_manager,
        "tool_manager": tool_manager,
    }


def test_build_plan_context(context_setup):

    manager = context_setup["context_manager"]

    state = context_setup["state"]

    context = manager.build_plan_context(
        state
    )

    assert "personal-blog" in context

    assert "index.html" in context


def test_missing_plan(context_setup):

    manager = context_setup["context_manager"]

    state = context_setup["state"]

    state["plan"] = None

    with pytest.raises(PlanningError):

        manager.build_plan_context(
            state
        )


def test_empty_workspace_context(context_setup):

    manager = context_setup["context_manager"]

    context = manager.build_workspace_context()

    assert context == "[]"


def test_workspace_file_context(context_setup):

    manager = context_setup["context_manager"]

    tool_manager = context_setup["tool_manager"]

    tool_manager.file_tools.create_file(
        "index.html",
        "<h1>Hello</h1>",
    )

    context = manager.build_workspace_context()

    assert "index.html" in context


def test_build_task_context(context_setup):

    manager = context_setup["context_manager"]

    state = context_setup["state"]

    context = manager.build_task_context(
        state
    )

    assert "WEBSITE IMPLEMENTATION PLAN" in context

    assert "CURRENT PROJECT FILES" in context

    assert "Current iteration: 0" in context


def test_build_messages(context_setup):

    manager = context_setup["context_manager"]

    state = context_setup["state"]

    messages = manager.build_messages(
        state
    )

    assert len(messages) == 3

    assert isinstance(
        messages[0],
        SystemMessage,
    )

    assert isinstance(
        messages[1],
        SystemMessage,
    )

    assert isinstance(
        messages[2],
        HumanMessage,
    )


def test_original_instruction_preserved(
    context_setup,
):

    manager = context_setup["context_manager"]

    state = context_setup["state"]

    messages = manager.build_messages(
        state
    )

    assert messages[2].content == (
        state["instruction"]
    )


def test_state_messages_not_modified(
    context_setup,
):

    manager = context_setup["context_manager"]

    state = context_setup["state"]

    original_messages = list(
        state["messages"]
    )

    manager.build_messages(state)

    manager.build_messages(state)

    assert state["messages"] == (
        original_messages
    )


def test_empty_history_fallback(
    context_setup,
):

    manager = context_setup["context_manager"]

    state = context_setup["state"]

    state["messages"] = []

    messages = manager.build_messages(
        state
    )

    assert isinstance(
        messages[-1],
        HumanMessage,
    )

    assert messages[-1].content == (
        state["instruction"]
    )


def test_tool_history_preserved(
    context_setup,
):

    manager = context_setup["context_manager"]

    state = context_setup["state"]

    state["messages"].extend([
        AIMessage(
            content="",
            tool_calls=[
                {
                    "name": "list_files",
                    "args": {},
                    "id": "call_001",
                    "type": "tool_call",
                }
            ],
        ),
        ToolMessage(
            content="[]",
            tool_call_id="call_001",
            name="list_files",
        ),
    ])

    messages = manager.build_messages(
        state
    )

    assert isinstance(
        messages[-2],
        AIMessage,
    )

    assert isinstance(
        messages[-1],
        ToolMessage,
    )

    assert messages[-1].tool_call_id == (
        "call_001"
    )


def test_prepare_context(context_setup):

    manager = context_setup["context_manager"]

    state = context_setup["state"]

    result = manager.prepare_context(
        state
    )

    assert len(result["messages"]) == 3

    assert result["estimated_input_tokens"] > 0

    assert result["max_input_tokens"] == 24000

    assert result["remaining_input_tokens"] == (
        24000 - result["estimated_input_tokens"]
    )


def test_context_budget_exceeded(
    context_setup,
):

    manager = context_setup["context_manager"]

    state = context_setup["state"]

    manager.token_manager.max_input_tokens = 10

    with pytest.raises(
        ContextLimitExceededError
    ):

        manager.prepare_context(
            state
        )