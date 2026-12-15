import pytest

from langchain_core.messages import (
    HumanMessage,
    SystemMessage,
    AIMessage,
)

from langchain_core.tools import (
    StructuredTool,
)

from app.core.config import AgentConfig

from app.core.exceptions import (
    ContextLimitExceededError,
)

from app.managers.token_manager import (
    TokenManager,
)


@pytest.fixture
def token_manager():

    config = AgentConfig(
        _env_file=None,
        openai_api_key="test-key",
        openai_model="gpt-4.1-mini",
        agent_max_input_tokens=24000,
        agent_max_output_tokens=8192,
    )

    return TokenManager(config)


def test_count_text_tokens(token_manager):

    tokens = token_manager.count_text_tokens(
        "Create a responsive website."
    )

    assert tokens > 0


def test_empty_text(token_manager):

    assert (
        token_manager.count_text_tokens("")
        == 0
    )


def test_count_message_tokens(token_manager):

    message = HumanMessage(
        content="Create a website"
    )

    tokens = (
        token_manager.count_message_tokens(
            message
        )
    )

    assert tokens > 0


def test_count_multiple_messages(token_manager):

    messages = [
        SystemMessage(
            content="You are a coding agent."
        ),
        HumanMessage(
            content="Create a website."
        ),
    ]

    tokens = (
        token_manager.count_messages_tokens(
            messages
        )
    )

    expected = sum(
        token_manager.count_message_tokens(
            message
        )
        for message in messages
    )

    assert tokens == expected


def test_count_tool_tokens(token_manager):

    def sample_tool(path: str) -> str:
        """Read a project file."""
        return path

    tool = StructuredTool.from_function(
        func=sample_tool
    )

    tokens = token_manager.count_tools_tokens(
        [tool]
    )

    assert tokens > 0


def test_empty_tools(token_manager):

    assert (
        token_manager.count_tools_tokens([])
        == 0
    )


def test_estimate_input_tokens(token_manager):

    messages = [
        HumanMessage(
            content="Create a website"
        )
    ]

    tokens = (
        token_manager.estimate_input_tokens(
            messages
        )
    )

    assert tokens > 0


def test_extra_schema_tokens(token_manager):

    messages = [
        HumanMessage(
            content="Create a website"
        )
    ]

    without_schema = (
        token_manager.estimate_input_tokens(
            messages
        )
    )

    with_schema = (
        token_manager.estimate_input_tokens(
            messages=messages,
            extra_schema={
                "type": "object",
                "properties": {
                    "name": {
                        "type": "string"
                    }
                },
            },
        )
    )

    assert with_schema > without_schema


def test_context_fits(token_manager):

    messages = [
        HumanMessage(
            content="Create a website"
        )
    ]

    assert token_manager.fits(messages)


def test_validate_context(token_manager):

    messages = [
        HumanMessage(
            content="Create a website"
        )
    ]

    estimated = token_manager.validate(
        messages
    )

    assert estimated > 0

    assert (
        estimated
        <= token_manager.max_input_tokens
    )


def test_context_limit_exceeded():

    config = AgentConfig(
        _env_file=None,
        openai_api_key="test-key",
        agent_max_input_tokens=10,
    )

    manager = TokenManager(config)

    messages = [
        HumanMessage(
            content="website " * 100
        )
    ]

    assert not manager.fits(messages)

    with pytest.raises(
        ContextLimitExceededError
    ):

        manager.validate(messages)


def test_actual_token_usage(token_manager):

    message = AIMessage(
        content="Website plan generated.",
        usage_metadata={
            "input_tokens": 500,
            "output_tokens": 300,
            "total_tokens": 800,
        },
    )

    usage = token_manager.get_usage(
        message
    )

    assert usage == {
        "input_tokens": 500,
        "output_tokens": 300,
        "total_tokens": 800,
    }


def test_missing_usage_metadata(token_manager):

    message = AIMessage(
        content="Hello"
    )

    usage = token_manager.get_usage(
        message
    )

    assert usage == {
        "input_tokens": 0,
        "output_tokens": 0,
        "total_tokens": 0,
    }


def test_unknown_model_encoding():

    config = AgentConfig(
        _env_file=None,
        openai_api_key="test-key",
        openai_model="unknown-test-model",
    )

    manager = TokenManager(config)

    assert manager.encoding.name == (
        "o200k_base"
    )

    assert (
        manager.count_text_tokens("Hello")
        > 0
    )