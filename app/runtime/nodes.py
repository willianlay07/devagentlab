import json
import logging

from time import monotonic
from typing import Any

from langchain_core.messages import (
    AIMessage,
    ToolMessage,
)

from app.core.config import AgentConfig

from app.core.schemas import AgentState

from app.core.exceptions import (
    DevAgentError,
    CodingAgentError,
    ExecutionLimitExceededError,
    ExecutionTimeoutError,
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

from app.agents.planner import TaskPlanner

from app.agents.coding_agent import CodingAgent


logger = logging.getLogger(__name__)


class AgentNodes:

    def __init__(
        self,
        config: AgentConfig,
        task_manager: TaskManager,
        workspace_manager: WorkspaceManager,
        token_manager: TokenManager,
        planner: TaskPlanner,
        coding_model: Any = None,
    ):

        self.config = config

        self.task_manager = task_manager

        self.workspace_manager = workspace_manager

        self.token_manager = token_manager

        self.planner = planner

        self.coding_model = coding_model

        self.tool_manager: ToolManager | None = None

        self.context_manager: ContextManager | None = None

        self.coding_agent: CodingAgent | None = None

    # -----------------------------------------
    # Helper: Create execution log
    # -----------------------------------------

    def create_log(
        self,
        level: str,
        message: str,
    ) -> dict:

        log = self.task_manager.create_log(
            level=level,
            message=message,
        )

        log["component"] = "AgentRuntime"

        return log

    # -----------------------------------------
    # Helper: Handle execution failure
    # -----------------------------------------

    def failure_update(
        self,
        error: Exception,
    ) -> dict[str, Any]:

        if isinstance(error, DevAgentError):

            message = str(error)

        else:

            message = "Unexpected agent execution error."

        # Detailed errors remain in private logs.

        logger.error(
            "Agent execution failed: %s",
            type(error).__name__,
        )

        return {
            "status": "failed",

            "error": message,

            "final_answer": "",

            "logs": [
                self.create_log(
                    level="ERROR",
                    message=message,
                )
            ],
        }

    # -----------------------------------------
    # Helper: Check execution timeout
    # -----------------------------------------

    def check_timeout(
        self,
        state: AgentState,
    ) -> None:

        elapsed = (
            monotonic() - state["started_at"]
        )

        if (
            elapsed
            >= self.config.agent_max_execution_seconds
        ):

            raise ExecutionTimeoutError(
                "Maximum execution time reached."
            )

    # -----------------------------------------
    # Helper: Check iteration limit
    # -----------------------------------------

    def check_iteration_limit(
        self,
        state: AgentState,
    ) -> None:

        if (
            state["iteration"]
            >= state["max_iterations"]
        ):

            raise ExecutionLimitExceededError(
                "Maximum agent iterations reached."
            )

    # -----------------------------------------
    # Node 1: Initialize task
    # -----------------------------------------

    def initialize_task(
        self,
        state: AgentState,
    ) -> dict[str, Any]:

        task_state = {}

        try:

            task_state = (
                self.task_manager.create_task(
                    state["instruction"]
                )
            )

            workspace = (
                self.workspace_manager.create_workspace(
                    task_state["project_id"]
                )
            )

            task_state["workspace_path"] = str(
                workspace
            )

            self.tool_manager = ToolManager(
                workspace_manager=(
                    self.workspace_manager
                ),
                project_id=(
                    task_state["project_id"]
                ),
            )

            self.context_manager = ContextManager(
                token_manager=self.token_manager,
                tool_manager=self.tool_manager,
            )

            self.coding_agent = CodingAgent(
                config=self.config,
                context_manager=(
                    self.context_manager
                ),
                token_manager=self.token_manager,
                tool_manager=self.tool_manager,
                model=self.coding_model,
            )

            task_state["status"] = (
                self.task_manager.update_status(
                    task_state["status"],
                    "planning",
                )
            )

            task_state["logs"].append(
                self.create_log(
                    level="INFO",
                    message=(
                        "Task and workspace initialized."
                    ),
                )
            )

            return task_state

        except Exception as error:

            failure = self.failure_update(error)

            failure["logs"] = (
                task_state.get("logs", [])
                + failure["logs"]
            )

            return {
                **task_state,
                **failure,
            }

    # -----------------------------------------
    # Node 2: Generate website plan
    # -----------------------------------------

    def plan_website(
        self,
        state: AgentState,
    ) -> dict[str, Any]:

        updates = {}

        try:

            self.check_timeout(state)

            result = self.planner.create_plan(
                state["instruction"]
            )

            updates = {
                "plan": result["plan"],

                "estimated_input_tokens": (
                    result["estimated_input_tokens"]
                ),

                "total_input_tokens": (
                    result["input_tokens"]
                ),

                "total_output_tokens": (
                    result["output_tokens"]
                ),

                "total_tokens": (
                    result["total_tokens"]
                ),
            }

            self.check_timeout(state)

            updates["status"] = (
                self.task_manager.update_status(
                    state["status"],
                    "running",
                )
            )

            updates["logs"] = [
                self.create_log(
                    level="INFO",
                    message=(
                        "Website implementation plan "
                        "generated successfully."
                    ),
                )
            ]

            return updates

        except Exception as error:

            return {
                **updates,
                **self.failure_update(error),
            }

    # -----------------------------------------
    # Node 3: Invoke coding agent
    # -----------------------------------------

    def invoke_coding_agent(
        self,
        state: AgentState,
    ) -> dict[str, Any]:

        updates = {}

        try:

            self.check_timeout(state)

            self.check_iteration_limit(state)

            if self.coding_agent is None:

                raise CodingAgentError(
                    "Coding agent is not initialized."
                )

            iteration = state["iteration"] + 1

            updates["iteration"] = iteration

            # Provide the current iteration to the
            # ContextManager without mutating state.

            invocation_state = {
                **state,
                "iteration": iteration,
            }

            result = self.coding_agent.invoke(
                invocation_state
            )

            updates.update({

                "messages": [
                    result["message"]
                ],

                "estimated_input_tokens": (
                    result["estimated_input_tokens"]
                ),

                "total_input_tokens": (
                    result["input_tokens"]
                ),

                "total_output_tokens": (
                    result["output_tokens"]
                ),

                "total_tokens": (
                    result["total_tokens"]
                ),
            })

            self.check_timeout(state)

            updates["logs"] = [
                self.create_log(
                    level="INFO",
                    message=(
                        f"Coding iteration {iteration} "
                        f"completed. "
                        f"Tokens used: "
                        f"{result['total_tokens']}."
                    ),
                )
            ]

            return updates

        except Exception as error:

            return {
                **updates,
                **self.failure_update(error),
            }

    # -----------------------------------------
    # Node 4: Execute requested tools
    # -----------------------------------------

    def execute_tools(
        self,
        state: AgentState,
    ) -> dict[str, Any]:

        tool_messages = []

        logs = []

        generated_files = state["generated_files"]

        try:

            self.check_timeout(state)

            if self.tool_manager is None:

                raise CodingAgentError(
                    "Tool manager is not initialized."
                )

            last_message = state["messages"][-1]

            if not isinstance(
                last_message,
                AIMessage,
            ):

                raise CodingAgentError(
                    "Expected AIMessage before "
                    "tool execution."
                )

            for tool_call in last_message.tool_calls:

                self.check_timeout(state)

                tool_name = tool_call["name"]

                arguments = tool_call["args"]

                tool_call_id = tool_call["id"]

                if not tool_call_id:

                    raise CodingAgentError(
                        "Missing tool call ID."
                    )

                result = (
                    self.tool_manager.execute_tool(
                        name=tool_name,
                        arguments=arguments,
                    )
                )

                tool_message = ToolMessage(
                    content=json.dumps(
                        result,
                        ensure_ascii=False,
                    ),
                    tool_call_id=tool_call_id,
                    name=tool_name,
                )

                tool_messages.append(
                    tool_message
                )

                filename = arguments.get(
                    "path",
                    "",
                )

                log_message = (
                    f"Executed {tool_name}"
                )

                if filename:

                    log_message += f": {filename}"

                if result["success"]:

                    log_message += " — success."

                else:

                    log_message += (
                        f" — failed: "
                        f"{result['error']}"
                    )

                logs.append(
                    self.create_log(
                        level=(
                            "TOOL"
                            if result["success"]
                            else "WARNING"
                        ),
                        message=log_message,
                    )
                )

            generated_files = (
                self.workspace_manager.list_files(
                    state["project_id"]
                )
            )

            self.check_timeout(state)

            return {
                "messages": tool_messages,

                "generated_files": generated_files,

                "logs": logs,
            }

        except Exception as error:

            failure = self.failure_update(error)

            return {
                **failure,

                "messages": tool_messages,

                "generated_files": generated_files,

                "logs": logs + failure["logs"],
            }

    # -----------------------------------------
    # Helper: Verify generated source files
    # -----------------------------------------

    def verify_required_files(
        self,
        state: AgentState,
        generated_files: list[str],
    ) -> None:

        plan = state["plan"]

        if plan is None:

            raise CodingAgentError(
                "Website plan is missing."
            )

        required_files = {
            filename
            for step in plan.steps
            for filename in step.target_files
        }

        required_files.update(
            plan.pages
        )

        required_files.update({
            "index.html",
            "assets/css/input.css",
            "README.md",
        })

        existing_files = set(
            generated_files
        )

        missing_files = (
            required_files - existing_files
        )

        if missing_files:

            raise CodingAgentError(
                "Required files are missing: "
                + ", ".join(sorted(missing_files))
            )

        empty_files = []

        for filename in sorted(required_files):

            path = (
                self.workspace_manager.resolve_file_path(
                    state["project_id"],
                    filename,
                )
            )

            if (
                not path.is_file()
                or path.stat().st_size == 0
            ):

                empty_files.append(filename)

        if empty_files:

            raise CodingAgentError(
                "Required files are empty or invalid: "
                + ", ".join(empty_files)
            )

    # -----------------------------------------
    # Helper: Extract final model response
    # -----------------------------------------

    def extract_final_answer(
        self,
        message: AIMessage,
    ) -> str:

        if isinstance(message.content, str):

            return message.content.strip()

        return "\n".join(
            block.get("text", "")
            for block in message.content
            if isinstance(block, dict)
            and block.get("type") == "text"
        ).strip()

    # -----------------------------------------
    # Node 5: Finalize task
    # -----------------------------------------

    def finalize_task(
        self,
        state: AgentState,
    ) -> dict[str, Any]:

        updates = {}

        try:

            self.check_timeout(state)

            generated_files = (
                self.workspace_manager.list_files(
                    state["project_id"]
                )
            )

            updates["generated_files"] = (
                generated_files
            )

            self.verify_required_files(
                state,
                generated_files,
            )

            last_message = state["messages"][-1]

            if not isinstance(
                last_message,
                AIMessage,
            ):

                raise CodingAgentError(
                    "Final AIMessage is missing."
                )

            if last_message.tool_calls:

                raise CodingAgentError(
                    "Unprocessed tool calls remain."
                )

            final_answer = (
                self.extract_final_answer(
                    last_message
                )
            )

            self.check_timeout(state)

            updates.update({

                "status": (
                    self.task_manager.update_status(
                        state["status"],
                        "completed",
                    )
                ),

                "final_answer": (
                    final_answer
                    or "Website source generation completed."
                ),

                "error": "",

                "logs": [
                    self.create_log(
                        level="INFO",
                        message=(
                            "Required website source files "
                            "verified successfully."
                        ),
                    )
                ],
            })

            return updates

        except Exception as error:

            return {
                **updates,
                **self.failure_update(error),
            }