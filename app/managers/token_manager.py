import json
from typing import Any

import tiktoken

from langchain_core.messages import (
    BaseMessage,
    message_to_dict,
)

from langchain_core.tools import BaseTool

from app.core.config import AgentConfig

from app.core.exceptions import (
    ContextLimitExceededError,
)


class TokenManager:

    def __init__(
        self,
        config: AgentConfig,
    ):

        self.config = config

        self.max_input_tokens = (
            config.agent_max_input_tokens
        )

        self.max_output_tokens = (
            config.agent_max_output_tokens
        )

        self.encoding = self._get_encoding(
            config.openai_model
        )

    def _get_encoding(
        self,
        model_name: str,
    ):

        try:

            return tiktoken.encoding_for_model(
                model_name
            )

        except KeyError:

            return tiktoken.get_encoding(
                "o200k_base"
            )

    def count_text_tokens(
        self,
        text: str,
    ) -> int:

        if not text:
            return 0

        return len(
            self.encoding.encode(
                text,
                disallowed_special=(),
            )
        )

    def count_message_tokens(
        self,
        message: BaseMessage,
    ) -> int:

        message_data = message_to_dict(
            message
        )

        serialized = json.dumps(
            message_data,
            ensure_ascii=False,
            default=str,
        )

        return self.count_text_tokens(
            serialized
        )

    def count_messages_tokens(
        self,
        messages: list[BaseMessage],
    ) -> int:

        return sum(
            self.count_message_tokens(message)
            for message in messages
        )

    def count_tools_tokens(
        self,
        tools: list[BaseTool],
    ) -> int:

        tool_schemas = []

        for tool in tools:

            tool_schemas.append({
                "name": tool.name,
                "description": tool.description,
                "parameters": (
                    tool.get_input_schema()
                    .model_json_schema()
                ),
            })

        if not tool_schemas:
            return 0

        serialized = json.dumps(
            tool_schemas,
            ensure_ascii=False,
        )

        return self.count_text_tokens(
            serialized
        )

    def estimate_input_tokens(
        self,
        messages: list[BaseMessage],
        tools: list[BaseTool] | None = None,
        extra_schema: dict[str, Any] | None = None,
    ) -> int:

        message_tokens = (
            self.count_messages_tokens(
                messages
            )
        )

        tool_tokens = (
            self.count_tools_tokens(
                tools or []
            )
        )

        schema_tokens = 0

        if extra_schema is not None:

            schema_tokens = (
                self.count_text_tokens(
                    json.dumps(
                        extra_schema,
                        ensure_ascii=False,
                    )
                )
            )

        return (
            message_tokens
            + tool_tokens
            + schema_tokens
        )

    def fits(
        self,
        messages: list[BaseMessage],
        tools: list[BaseTool] | None = None,
        extra_schema: dict[str, Any] | None = None,
    ) -> bool:

        estimated_tokens = (
            self.estimate_input_tokens(
                messages=messages,
                tools=tools,
                extra_schema=extra_schema,
            )
        )

        return (
            estimated_tokens
            <= self.max_input_tokens
        )

    def validate(
        self,
        messages: list[BaseMessage],
        tools: list[BaseTool] | None = None,
        extra_schema: dict[str, Any] | None = None,
    ) -> int:

        estimated_tokens = (
            self.estimate_input_tokens(
                messages=messages,
                tools=tools,
                extra_schema=extra_schema,
            )
        )

        if (
            estimated_tokens
            > self.max_input_tokens
        ):

            raise ContextLimitExceededError(
                f"Estimated input tokens "
                f"({estimated_tokens}) exceed "
                f"the configured input budget "
                f"({self.max_input_tokens})."
            )

        return estimated_tokens

    def get_usage(
        self,
        message: BaseMessage,
    ) -> dict[str, int]:

        usage = (
            getattr(
                message,
                "usage_metadata",
                None,
            )
            or {}
        )

        input_tokens = usage.get(
            "input_tokens",
            0,
        )

        output_tokens = usage.get(
            "output_tokens",
            0,
        )

        total_tokens = usage.get(
            "total_tokens",
            input_tokens + output_tokens,
        )

        return {
            "input_tokens": input_tokens,
            "output_tokens": output_tokens,
            "total_tokens": total_tokens,
        }