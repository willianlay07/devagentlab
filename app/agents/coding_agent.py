from typing import Any

from langchain_core.messages import AIMessage

from langchain_openai import ChatOpenAI

from app.core.config import AgentConfig

from app.core.schemas import AgentState

from app.core.exceptions import CodingAgentError

from app.managers.context_manager import (
    ContextManager,
)

from app.managers.token_manager import (
    TokenManager,
)

from app.managers.tool_manager import (
    ToolManager,
)


class CodingAgent:

    def __init__(
        self,
        config: AgentConfig,
        context_manager: ContextManager,
        token_manager: TokenManager,
        tool_manager: ToolManager,
        model: Any = None,
    ):

        self.config = config

        self.context_manager = context_manager

        self.token_manager = token_manager

        self.tool_manager = tool_manager

        # Initialize the model.

        self.model = (
            model
            if model is not None
            else ChatOpenAI(
                model=config.openai_model,
                api_key=(
                    config.openai_api_key
                    .get_secret_value()
                ),
                use_responses_api=True,
                max_tokens=(
                    config.agent_max_output_tokens
                ),
                timeout=(
                    config.agent_max_execution_seconds
                ),
                max_retries=0,
            )
        )

        # Bind the available project tools.

        self.model_with_tools = (
            self.model.bind_tools(
                self.tool_manager.get_tools(),
                parallel_tool_calls=False,
            )
        )

    def invoke(
        self,
        state: AgentState,
    ) -> dict[str, Any]:

        # Step 1: Prepare and validate context.

        context = (
            self.context_manager.prepare_context(
                state
            )
        )

        messages = context["messages"]

        # Step 2: Invoke the model.

        try:

            response = (
                self.model_with_tools.invoke(
                    messages
                )
            )

        except Exception as error:

            raise CodingAgentError(
                "Unable to invoke coding agent."
            ) from error

        # Step 3: Validate the response.

        if not isinstance(response, AIMessage):

            raise CodingAgentError(
                "Coding agent returned "
                "an invalid response."
            )

        if response.invalid_tool_calls:

            raise CodingAgentError(
                "Coding agent returned "
                "invalid tool calls."
            )

        # Step 4: Extract actual token usage.

        usage = self.token_manager.get_usage(
            response
        )

        # Step 5: Return the execution result.

        return {
            "message": response,

            "tool_calls": response.tool_calls,

            "has_tool_calls": bool(
                response.tool_calls
            ),

            "estimated_input_tokens": (
                context["estimated_input_tokens"]
            ),

            "input_tokens": (
                usage["input_tokens"]
            ),

            "output_tokens": (
                usage["output_tokens"]
            ),

            "total_tokens": (
                usage["total_tokens"]
            ),
        }