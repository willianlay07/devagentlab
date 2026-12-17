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
    TaskError,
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

from app.managers.usage_manager import (
    UsageManager,
)

from app.managers.execution_manager import (
    ExecutionManager,
)

from app.managers.browser_manager import (
    BrowserManager,
)

from app.managers.tracked_evaluation_manager import (
    TrackedEvaluationManager,
)

from app.managers.correction_manager import (
    CorrectionManager,
)

from app.managers.modification_manager import (
    ModificationManager,
)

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
        usage_manager: UsageManager | None = None,
    ):

        self.config = config

        self.task_manager = task_manager

        self.workspace_manager = workspace_manager

        self.token_manager = token_manager

        self.planner = planner

        self.coding_model = coding_model

        self.usage_manager = usage_manager

        self.execution_manager: ExecutionManager | None = None

        self.browser_manager: BrowserManager | None = None

        self.evaluation_manager: TrackedEvaluationManager | None = None

        self.correction_manager: CorrectionManager | None = None

        self.modification_manager: ModificationManager | None = None

        # -----------------------------------------
        # Initialize Phase 2 workflow components
        # -----------------------------------------

        if self.usage_manager is not None:

            self.execution_manager = ExecutionManager(

                config=self.config,

                workspace_manager=self.workspace_manager,

            )

            self.browser_manager = BrowserManager(

                config=self.config,

                workspace_manager=self.workspace_manager,

            )

            self.evaluation_manager = TrackedEvaluationManager(

                config=self.config,

                workspace_manager=self.workspace_manager,

                execution_manager=self.execution_manager,

                browser_manager=self.browser_manager,

                usage_manager=self.usage_manager,

            )

            self.correction_manager = CorrectionManager(

                config=self.config,

                workspace_manager=self.workspace_manager,

                evaluation_manager=self.evaluation_manager,

                coding_model=self.coding_model,

                usage_manager=self.usage_manager,

            )

            self.modification_manager = ModificationManager(

                config=self.config,

                workspace_manager=self.workspace_manager,

                evaluation_manager=self.evaluation_manager,

                correction_manager=self.correction_manager,

                coding_model=self.coding_model,

                usage_manager=self.usage_manager,

            )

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

            "timed_out": isinstance(
                error,
                ExecutionTimeoutError,
            ),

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

            # -----------------------------------------
            # Determine task type
            # -----------------------------------------

            existing_project_id = state.get(
                "existing_project_id"
            )

            if existing_project_id is not None:

                if self.usage_manager is None:

                    raise TaskError(
                        "Modification requires "
                        "the integrated workflow."
                    )

                task_state["task_type"] = "modification"

                task_state["project_id"] = (
                    existing_project_id
                )

                workspace = (
                    self.workspace_manager.get_workspace(
                        existing_project_id
                    )
                )

                if not workspace.is_dir():

                    raise TaskError(
                        "Project workspace does not exist."
                    )

            else:

                task_state["task_type"] = "generation"

                workspace = (
                    self.workspace_manager.create_workspace(
                        task_state["project_id"]
                    )
                )

            task_state["workspace_path"] = str(
                workspace
            )

            # -----------------------------------------
            # Start centralized usage session
            # -----------------------------------------

            if self.usage_manager is not None:

                self.usage_manager.start_task(

                    task_id=task_state["task_id"],

                    project_id=task_state["project_id"],

                    task_type=task_state["task_type"],

                )

            # -----------------------------------------
            # Handle existing project modification
            # -----------------------------------------

            if task_state["task_type"] == "modification":

                task_state["generated_files"] = (
                    self.workspace_manager.list_files(
                        task_state["project_id"]
                    )
                )

                task_state["status"] = (
                    self.task_manager.update_status(
                        task_state["status"],
                        "planning",
                    )
                )

                task_state["status"] = (
                    self.task_manager.update_status(
                        task_state["status"],
                        "running",
                    )
                )

                task_state["logs"].append(
                    self.create_log(
                        level="INFO",
                        message=(
                            "Existing project loaded "
                            "for modification."
                        ),
                    )
                )

                return task_state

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

                context_manager=self.context_manager,

                token_manager=self.token_manager,

                tool_manager=self.tool_manager,

                model=self.coding_model,

                usage_manager=self.usage_manager,

                usage_stage="coding",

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
                state["instruction"],
                usage_manager=self.usage_manager,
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

    # -----------------------------------------
    # Node: Evaluate website
    # -----------------------------------------
    def evaluate_website(
        self,
        state: AgentState,
    ) -> dict[str, Any]:

        updates = {}

        try:

            self.check_timeout(state)

            if self.evaluation_manager is None:

                raise CodingAgentError(
                    "Evaluation Manager "
                    "is not initialized."
                )

            evaluation = (
                self.evaluation_manager.evaluate_website(

                    project_id=state["project_id"],

                    plan=state["plan"],

                )
            )

            updates["evaluation_result"] = (
                evaluation
            )

            updates["generated_files"] = (
                self.workspace_manager.list_files(
                    state["project_id"]
                )
            )

            self.check_timeout(state)

            # Non-correctable evaluation failure.

            if (
                not evaluation.passed
                and not evaluation.requires_correction
            ):

                updates.update(
                    self.failure_update(
                        CodingAgentError(
                            evaluation.error
                            or "Website evaluation failed."
                        )
                    )
                )

                if evaluation.build_result is not None:

                    updates["timed_out"] = (
                        evaluation.build_result.timed_out
                    )

                return updates

            # Passed or correctable evaluation.

            updates["logs"] = [
                self.create_log(

                    level=(
                        "INFO"
                        if evaluation.passed
                        else "WARNING"
                    ),

                    message=(
                        f"Website evaluation: "
                        f"{evaluation.status}. "
                        f"Score: {evaluation.score:.1f}/100."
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
    # Node: Automatic website correction
    # -----------------------------------------

    def correct_website(
        self,
        state: AgentState,
    ) -> dict[str, Any]:

        updates = {}

        try:

            self.check_timeout(state)

            if self.correction_manager is None:

                raise CodingAgentError(
                    "Correction Manager "
                    "is not initialized."
                )

            initial_evaluation = state.get(
                "evaluation_result"
            )

            if initial_evaluation is None:

                raise CodingAgentError(
                    "Initial evaluation is missing."
                )

            correction = (
                self.correction_manager.correct_website(

                    project_id=state["project_id"],

                    plan=state["plan"],

                    original_instruction=(
                        state["instruction"]
                    ),

                    initial_evaluation=(
                        initial_evaluation
                    ),

                )
            )

            updates["correction_result"] = (
                correction
            )

            updates["evaluation_result"] = (
                correction.final_evaluation
            )

            updates["generated_files"] = (
                self.workspace_manager.list_files(
                    state["project_id"]
                )
            )

            if not correction.success:

                updates.update(
                    self.failure_update(
                        CodingAgentError(
                            correction.error
                            or "Automatic correction failed."
                        )
                    )
                )

                updates["timed_out"] = (
                    correction.status == "timeout"
                )

                return updates

            updates["logs"] = [
                self.create_log(

                    level="INFO",

                    message=(
                        "Automatic correction completed. "
                        f"Attempts: "
                        f"{correction.attempts_used}."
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
    # Node: Modify existing website
    # -----------------------------------------

    def modify_website(
        self,
        state: AgentState,
    ) -> dict[str, Any]:

        updates = {}

        try:

            self.check_timeout(state)

            if self.modification_manager is None:

                raise CodingAgentError(
                    "Modification Manager "
                    "is not initialized."
                )

            modification = (
                self.modification_manager.modify_website(

                    project_id=state["project_id"],

                    instruction=state["instruction"],

                    original_instruction=state.get(
                        "original_instruction",
                        "",
                    ),

                )
            )

            updates["modification_result"] = (
                modification
            )

            updates["correction_result"] = (
                modification.correction_result
            )

            updates["evaluation_result"] = (
                modification.final_evaluation
            )

            updates["iteration"] = (
                modification.iterations
            )

            updates["generated_files"] = (
                modification.generated_files
            )

            if not modification.success:

                updates.update(
                    self.failure_update(
                        CodingAgentError(
                            modification.error
                            or "Website modification failed."
                        )
                    )
                )

                updates["timed_out"] = (
                    modification.status == "timeout"
                )

                return updates

            updates["logs"] = [
                self.create_log(

                    level="INFO",

                    message=(
                        "Website modification "
                        "completed successfully."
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
    # Node: Finalize validated task
    # -----------------------------------------

    def finalize_validated_task(
        self,
        state: AgentState,
    ) -> dict[str, Any]:

        try:

            if state["status"] != "running":

                raise CodingAgentError(
                    "Only a running task "
                    "can be finalized."
                )

            evaluation = state.get(
                "evaluation_result"
            )

            if (
                evaluation is None
                or not evaluation.passed
            ):

                raise CodingAgentError(
                    "Website has not passed evaluation."
                )

            task_type = state.get(
                "task_type",
                "generation",
            )

            # Website generation verification.

            if task_type == "generation":

                self.verify_required_files(

                    state,

                    state["generated_files"],

                )

                messages = state["messages"]

                if (
                    not messages
                    or not isinstance(
                        messages[-1],
                        AIMessage,
                    )
                ):

                    raise CodingAgentError(
                        "Final AIMessage is missing."
                    )

                if messages[-1].tool_calls:

                    raise CodingAgentError(
                        "Unprocessed tool calls remain."
                    )

            # Website modification verification.

            else:

                modification = state.get(
                    "modification_result"
                )

                if (
                    modification is None
                    or not modification.success
                ):

                    raise CodingAgentError(
                        "Website modification "
                        "was unsuccessful."
                    )

            # Verify centralized usage.

            if self.usage_manager is None:

                raise CodingAgentError(
                    "Usage Manager is not initialized."
                )

            session = (
                self.usage_manager.require_running()
            )

            if (
                session.budget_exceeded
                or session.unknown_usage_calls
            ):

                raise CodingAgentError(
                    "Task usage budget "
                    "could not be verified."
                )

            # Build deterministic final summary.

            summary = (

                "Website modification completed"

                if task_type == "modification"

                else "Website generation completed"

            )

            return {

                "status": (
                    self.task_manager.update_status(
                        state["status"],
                        "completed",
                    )
                ),

                "final_answer": (
                    f"{summary}. "
                    "Website technical evaluation passed "
                    f"with a score of "
                    f"{evaluation.score:.1f}/100."
                ),

                "error": "",

                "logs": [
                    self.create_log(
                        level="INFO",
                        message=(
                            "Website passed "
                            "technical evaluation."
                        ),
                    )
                ],

            }

        except Exception as error:

            return self.failure_update(error)

    # -----------------------------------------
    # Node: Finalize centralized task usage
    # -----------------------------------------

    def finalize_usage(
        self,
        state: AgentState,
    ) -> dict[str, Any]:

        if self.usage_manager is None:

            return {
                "usage": None,
            }

        session = self.usage_manager.session

        if session is None:

            return {
                "usage": None,
            }

        updates = {}

        # Prevent unfinished tasks from being
        # reported as successful.

        if state.get("status") not in {
            "completed",
            "failed",
            "cancelled",
        }:

            updates.update(
                self.failure_update(
                    CodingAgentError(
                        "Task ended without "
                        "a final outcome."
                    )
                )
            )

        # Prevent invalid usage from being
        # reported as a successful task.

        if (
            state.get("status") == "completed"
            and (
                session.budget_exceeded
                or session.unknown_usage_calls
            )
        ):

            updates.update(
                self.failure_update(
                    CodingAgentError(
                        "Task usage budget "
                        "could not be verified."
                    )
                )
            )

        final_status = updates.get(
            "status",
            state["status"],
        )

        if final_status == "completed":

            usage_status = "completed"

        elif state.get("timed_out"):

            usage_status = "timeout"

        else:

            usage_status = "failed"

        # -----------------------------------------
        # Finalize and persist usage report
        # -----------------------------------------

        try:

            session = self.usage_manager.finish_task(

                status=usage_status,

                error=updates.get(
                    "error",
                    state.get("error", ""),
                ),

            )

        except Exception:

            logger.exception(
                "Unable to finalize task usage."
            )

            updates.update(
                self.failure_update(
                    CodingAgentError(
                        "Unable to save task usage report."
                    )
                )
            )

            session.status = (

                "budget_exceeded"

                if session.budget_exceeded

                else "failed"

            )

            session.error = updates["error"]

        # -----------------------------------------
        # Reconcile LangGraph token counters
        # -----------------------------------------

        updates["usage"] = session

        updates["total_input_tokens"] = (

            session.total_input_tokens

            - state.get("total_input_tokens", 0)

        )

        updates["total_output_tokens"] = (

            session.total_output_tokens

            - state.get("total_output_tokens", 0)

        )

        updates["total_tokens"] = (

            session.total_tokens

            - state.get("total_tokens", 0)

        )

        return updates