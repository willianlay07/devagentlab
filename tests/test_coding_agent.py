from unittest.mock import MagicMock

import pytest

from langchain_core.messages import (
    AIMessage,
    HumanMessage,
)

from app.core.config import AgentConfig

from app.core.exceptions import (
    CodingAgentError,
    ContextLimitExceededError,
)

from app.agents.coding_agent import CodingAgent


@pytest.fixture
def config():

    return AgentConfig(
        _env_file=None,
        openai_api_key="test-key",
        agent_max_iterations=10,
    )


@pytest.fixture
def context_manager():

    manager = MagicMock()

    manager.prepare_context.return_value = {
        "messages": [
            HumanMessage(
                content="Create a personal website"
            )
        ],
        "estimated_input_tokens": 1200,
        "max_input_tokens": 24000,
        "remaining_input_tokens": 22800,
    }

    return manager


@pytest.fixture
def token_manager():

    manager = MagicMock()

    manager.get_usage.return_value = {
        "input_tokens": 1000,
        "output_tokens": 500,
        "total_tokens": 1500,
    }

    return manager


@pytest.fixture
def tool_manager():

    manager = MagicMock()

    manager.get_tools.return_value = []

    return manager


@pytest.fixture
def mock_model():

    model = MagicMock()

    model.bind_tools.return_value.invoke.return_value = (
        AIMessage(
            content="Website source generated.",
            usage_metadata={
                "input_tokens": 1000,
                "output_tokens": 500,
                "total_tokens": 1500,
            },
        )
    )

    return model


@pytest.fixture
def agent(
    config,
    context_manager,
    token_manager,
    tool_manager,
    mock_model,
):

    return CodingAgent(
        config=config,
        context_manager=context_manager,
        token_manager=token_manager,
        tool_manager=tool_manager,
        model=mock_model,
    )


@pytest.fixture
def state():

    return {
        "instruction": "Create a personal website",
        "iteration": 0,
        "max_iterations": 10,
    }


def test_tools_bound(
    agent,
    mock_model,
    tool_manager,
):

    mock_model.bind_tools.assert_called_once_with(
        tool_manager.get_tools.return_value,
        parallel_tool_calls=False,
    )


def test_context_prepared(
    agent,
    state,
    context_manager,
):

    agent.invoke(state)

    context_manager.prepare_context.assert_called_once_with(
        state
    )


def test_model_invoked(
    agent,
    state,
    mock_model,
    context_manager,
):

    agent.invoke(state)

    bound_model = (
        mock_model.bind_tools.return_value
    )

    bound_model.invoke.assert_called_once_with(
        context_manager
        .prepare_context
        .return_value["messages"]
    )


def test_final_response(
    agent,
    state,
):

    result = agent.invoke(state)

    assert isinstance(
        result["message"],
        AIMessage,
    )

    assert result["has_tool_calls"] is False

    assert result["tool_calls"] == []


def test_token_usage(
    agent,
    state,
):

    result = agent.invoke(state)

    assert result["input_tokens"] == 1000

    assert result["output_tokens"] == 500

    assert result["total_tokens"] == 1500


def test_estimated_input_tokens(
    agent,
    state,
):

    result = agent.invoke(state)

    assert (
        result["estimated_input_tokens"]
        == 1200
    )


def test_tool_call_response(
    agent,
    state,
    mock_model,
):

    mock_model.bind_tools.return_value.invoke.return_value = (
        AIMessage(
            content="",
            tool_calls=[
                {
                    "name": "create_file",
                    "args": {
                        "path": "index.html",
                        "content": "<h1>Hello</h1>",
                    },
                    "id": "call_001",
                    "type": "tool_call",
                }
            ],
        )
    )

    result = agent.invoke(state)

    assert result["has_tool_calls"] is True

    assert len(result["tool_calls"]) == 1

    assert (
        result["tool_calls"][0]["name"]
        == "create_file"
    )


def test_tool_call_id_preserved(
    agent,
    state,
    mock_model,
):

    mock_model.bind_tools.return_value.invoke.return_value = (
        AIMessage(
            content="",
            tool_calls=[
                {
                    "name": "list_files",
                    "args": {},
                    "id": "call_002",
                    "type": "tool_call",
                }
            ],
        )
    )

    result = agent.invoke(state)

    assert (
        result["tool_calls"][0]["id"]
        == "call_002"
    )


def test_model_invocation_failure(
    agent,
    state,
    mock_model,
):

    mock_model.bind_tools.return_value.invoke.side_effect = (
        RuntimeError("API unavailable")
    )

    with pytest.raises(CodingAgentError):

        agent.invoke(state)


def test_invalid_model_response(
    agent,
    state,
    mock_model,
):

    mock_model.bind_tools.return_value.invoke.return_value = (
        "Invalid response"
    )

    with pytest.raises(CodingAgentError):

        agent.invoke(state)


def test_invalid_tool_calls(
    agent,
    state,
    mock_model,
):

    mock_model.bind_tools.return_value.invoke.return_value = (
        AIMessage(
            content="",
            invalid_tool_calls=[
                {
                    "name": "create_file",
                    "args": "invalid-json",
                    "id": "call_invalid",
                    "error": "Invalid arguments",
                    "type": "invalid_tool_call",
                }
            ],
        )
    )

    with pytest.raises(CodingAgentError):

        agent.invoke(state)


def test_context_limit_exceeded(
    agent,
    state,
    context_manager,
    mock_model,
):

    context_manager.prepare_context.side_effect = (
        ContextLimitExceededError(
            "Context limit exceeded."
        )
    )

    with pytest.raises(
        ContextLimitExceededError
    ):

        agent.invoke(state)

    mock_model.bind_tools.return_value.invoke.assert_not_called()


def test_original_message_preserved(
    agent,
    state,
    mock_model,
):

    original_message = (
        mock_model
        .bind_tools
        .return_value
        .invoke
        .return_value
    )

    result = agent.invoke(state)

    assert result["message"] is original_message


def test_agent_does_not_execute_tools(
    agent,
    state,
    mock_model,
    tool_manager,
):

    mock_model.bind_tools.return_value.invoke.return_value = (
        AIMessage(
            content="",
            tool_calls=[
                {
                    "name": "list_files",
                    "args": {},
                    "id": "call_003",
                    "type": "tool_call",
                }
            ],
        )
    )

    agent.invoke(state)

    tool_manager.execute_tool.assert_not_called()