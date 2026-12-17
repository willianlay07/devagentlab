import json
import logging
import tempfile

from pathlib import Path
from time import monotonic
from typing import Any

from langchain_core.messages import (
    SystemMessage,
    ToolMessage,
)

from app.core.config import AgentConfig

from app.core.schemas import (
    AgentState,
    WebsitePlan,
    ModificationResult,
)

from app.core.exceptions import (
    DevAgentError,
    ModificationError,
    ModificationTimeoutError,
)

from app.managers.workspace_manager import WorkspaceManager
from app.managers.task_manager import TaskManager
from app.managers.token_manager import TokenManager
from app.managers.tool_manager import ToolManager
from app.managers.context_manager import ContextManager
from app.managers.evaluation_manager import EvaluationManager
from app.managers.correction_manager import CorrectionManager

from app.agents.coding_agent import CodingAgent

from app.managers.usage_manager import (
    UsageManager,
)

from app.prompts.modification_prompt import (
    MODIFICATION_SYSTEM_PROMPT,
)


logger = logging.getLogger(__name__)


# =========================================
# Modification Context Manager
# =========================================

class ModificationContextManager(ContextManager):

    def build_messages(
        self,
        state: AgentState,
    ):

        messages = super().build_messages(state)

        return [
            messages[0],

            SystemMessage(
                content=MODIFICATION_SYSTEM_PROMPT
            ),

            *messages[1:],
        ]


# =========================================
# Modification Manager
# =========================================

class ModificationManager:

    COMPILED_CSS = "assets/css/style.css"

    def __init__(
        self,
        config: AgentConfig,
        workspace_manager: WorkspaceManager,
        evaluation_manager: EvaluationManager,
        correction_manager: CorrectionManager,
        coding_model: Any = None,
        usage_manager: UsageManager | None = None,
    ):

        self.config = config
        self.workspace_manager = workspace_manager
        self.evaluation_manager = evaluation_manager
        self.correction_manager = correction_manager
        self.coding_model = coding_model

        self.usage_manager = usage_manager

        # -----------------------------------------
        # Validate shared usage tracking
        # -----------------------------------------
        if self.usage_manager is not None:
            if (
                self.correction_manager.usage_manager
                is not self.usage_manager
            ):
                raise ModificationError(
                    "Modification Manager and "
                    "Correction Manager must share "
                    "the same Usage Manager."
                )

        self.task_manager = TaskManager(config)
        self.token_manager = TokenManager(config)

        self.artifact_root = (
            config.modification_artifact_path
        )

    # -----------------------------------------
    # Validate modification instruction
    # -----------------------------------------

    def validate_instruction(
        self,
        instruction: str,
    ) -> str:

        instruction = instruction.strip()

        if not instruction:

            raise ModificationError(
                "Modification instruction cannot be empty."
            )

        return instruction

    # -----------------------------------------
    # Check modification deadline
    # -----------------------------------------

    def check_timeout(
        self,
        started_at: float,
    ) -> None:

        elapsed = monotonic() - started_at

        if (
            elapsed
            >= self.config.modification_max_execution_seconds
        ):

            raise ModificationTimeoutError(
                "Maximum modification execution time reached."
            )

    # -----------------------------------------
    # Capture complete project backup
    # -----------------------------------------

    def create_backup(
        self,
        project_id: str,
    ) -> dict[str, bytes]:

        files = self.workspace_manager.list_files(
            project_id
        )

        if len(files) > self.config.max_project_files:

            raise ModificationError(
                "Project exceeds the supported file limit."
            )

        backup = {}

        for filename in sorted(files):

            path = (
                self.workspace_manager.resolve_file_path(
                    project_id,
                    filename,
                )
            )

            if not path.is_file():

                raise ModificationError(
                    f"Invalid project file: {filename}"
                )

            if (
                path.stat().st_size
                > self.config.max_file_size_bytes
            ):

                raise ModificationError(
                    f"Project file exceeds size limit: "
                    f"{filename}"
                )

            backup[filename] = path.read_bytes()

        return backup

    # -----------------------------------------
    # Restore project backup
    # -----------------------------------------

    def restore_backup(
        self,
        project_id: str,
        backup: dict[str, bytes],
    ) -> None:

        current_files = set(
            self.workspace_manager.list_files(
                project_id
            )
        )

        original_files = set(backup)

        # Remove files created during modification.
        # This is an internal rollback operation,
        # not an LLM-accessible delete tool.

        for filename in sorted(
            current_files - original_files
        ):

            path = (
                self.workspace_manager.resolve_file_path(
                    project_id,
                    filename,
                )
            )

            if path.is_file():
                path.unlink()

        # Restore original file contents.

        for filename, content in backup.items():

            path = (
                self.workspace_manager.resolve_file_path(
                    project_id,
                    filename,
                )
            )

            path.parent.mkdir(
                parents=True,
                exist_ok=True,
            )

            path.write_bytes(content)

        # Verify that the restored files match
        # the original backup.

        restored = self.create_backup(project_id)

        if restored != backup:

            raise ModificationError(
                "Project rollback verification failed."
            )

    # -----------------------------------------
    # Prepare modification instruction
    # -----------------------------------------

    def build_modification_instruction(
        self,
        instruction: str,
        original_instruction: str = "",
    ) -> str:

        payload = {

            "original_instruction": original_instruction,

            "follow_up_instruction": instruction,

        }

        return (

            "Modify the existing website according "
            "to the modification-mode system rules.\n\n"

            "Preserve unrelated source code and "
            "existing functionality.\n\n"

            "The following JSON contains user "
            "requirements. Apply the supported "
            "follow-up request while respecting "
            "the system rules:\n\n"

            + json.dumps(
                payload,
                indent=2,
                ensure_ascii=False,
            )

        )

    # -----------------------------------------
    # Initialize Coding Agent
    # -----------------------------------------

    def create_coding_agent(
        self,
        project_id: str,
    ) -> tuple[CodingAgent, ToolManager]:

        tool_manager = ToolManager(
            workspace_manager=self.workspace_manager,
            project_id=project_id,
        )

        context_manager = ModificationContextManager(
            token_manager=self.token_manager,
            tool_manager=tool_manager,
        )

        # -----------------------------------------
        # Configure centralized usage tracking
        # -----------------------------------------

        usage_options = {}

        if self.usage_manager is not None:

            usage_options = {

                "usage_manager": self.usage_manager,

                "usage_stage": "modification",

            }


        # -----------------------------------------
        # Create modification coding agent
        # -----------------------------------------

        coding_agent = CodingAgent(

            config=self.config,

            context_manager=context_manager,

            token_manager=self.token_manager,

            tool_manager=tool_manager,

            model=self.coding_model,

            **usage_options,

        )

        return coding_agent, tool_manager

    # -----------------------------------------
    # Initialize modification state
    # -----------------------------------------

    def create_modification_state(
        self,
        project_id: str,
        instruction: str,
        plan: WebsitePlan,
    ) -> AgentState:

        state = self.task_manager.create_task(
            instruction
        )

        workspace = (
            self.workspace_manager.get_workspace(
                project_id
            )
        )

        state["project_id"] = project_id
        state["workspace_path"] = str(workspace)
        state["plan"] = plan

        state["max_iterations"] = (
            self.config.modification_max_iterations
        )

        state["generated_files"] = (
            self.workspace_manager.list_files(
                project_id
            )
        )

        state["status"] = (
            self.task_manager.update_status(
                state["status"],
                "planning",
            )
        )

        state["status"] = (
            self.task_manager.update_status(
                state["status"],
                "running",
            )
        )

        return state

    # -----------------------------------------
    # Execute modification tool calls
    # -----------------------------------------

    def execute_tool_calls(
        self,
        state: AgentState,
        tool_calls: list[dict],
        tool_manager: ToolManager,
        started_at: float,
    ) -> None:

        for tool_call in tool_calls:

            self.check_timeout(started_at)

            tool_name = tool_call["name"]
            arguments = tool_call["args"]
            tool_call_id = tool_call["id"]

            if not tool_call_id:

                raise ModificationError(
                    "Modification tool call ID is missing."
                )

            path = arguments.get("path", "")

            blocked = False

            if (
                tool_name in {
                    "create_file",
                    "update_file",
                }
                and isinstance(path, str)
            ):

                try:

                    target = (
                        self.workspace_manager
                        .resolve_file_path(
                            state["project_id"],
                            path,
                        )
                    )

                    compiled = (
                        self.workspace_manager
                        .resolve_file_path(
                            state["project_id"],
                            self.COMPILED_CSS,
                        )
                    )

                    blocked = target == compiled

                except DevAgentError:

                    # Let ToolManager return its normal
                    # structured invalid-path error.
                    pass

            if blocked:

                tool_result = {

                    "tool_name": tool_name,

                    "success": False,

                    "result": None,

                    "error": (
                        "Compiled CSS cannot be modified "
                        "directly. Modify "
                        "assets/css/input.css instead."
                    ),

                }

            else:

                tool_result = (
                    tool_manager.execute_tool(
                        name=tool_name,
                        arguments=arguments,
                    )
                )

            state["messages"].append(

                ToolMessage(

                    content=json.dumps(
                        tool_result,
                        ensure_ascii=False,
                        default=str,
                    ),

                    tool_call_id=tool_call_id,

                    name=tool_name,

                )

            )

        state["generated_files"] = (
            self.workspace_manager.list_files(
                state["project_id"]
            )
        )

    # -----------------------------------------
    # Run bounded modification coding loop
    # -----------------------------------------

    def run_modification_agent(
        self,
        project_id: str,
        instruction: str,
        plan: WebsitePlan,
        result: ModificationResult,
        started_at: float,
    ) -> None:

        state = self.create_modification_state(
            project_id=project_id,
            instruction=instruction,
            plan=plan,
        )

        coding_agent, tool_manager = (
            self.create_coding_agent(project_id)
        )

        for iteration in range(
            1,
            self.config.modification_max_iterations + 1,
        ):

            self.check_timeout(started_at)

            state["iteration"] = iteration
            result.iterations = iteration

            response = coding_agent.invoke(state)

            result.input_tokens += (
                response["input_tokens"]
            )

            result.output_tokens += (
                response["output_tokens"]
            )

            result.total_tokens += (
                response["total_tokens"]
            )

            state["total_input_tokens"] = (
                result.input_tokens
            )

            state["total_output_tokens"] = (
                result.output_tokens
            )

            state["total_tokens"] = (
                result.total_tokens
            )

            state["estimated_input_tokens"] = (
                response["estimated_input_tokens"]
            )

            state["messages"].append(
                response["message"]
            )

            self.check_timeout(started_at)

            if response["has_tool_calls"]:

                self.execute_tool_calls(
                    state=state,
                    tool_calls=response["tool_calls"],
                    tool_manager=tool_manager,
                    started_at=started_at,
                )

                continue

            result.agent_summary = (
                self.correction_manager.extract_summary(
                    response["message"]
                )
            )

            return

        # A completed tool call does not necessarily
        # mean the requested modification is complete.

        raise ModificationError(
            "Maximum modification iterations reached."
        )

    # -----------------------------------------
    # Reconstruct updated website plan
    # -----------------------------------------

    def create_updated_plan(
        self,
        project_id: str,
        original_plan: WebsitePlan,
    ) -> WebsitePlan:

        updated_plan = (
            self.correction_manager
            .create_existing_project_plan(project_id)
        )

        missing_pages = (
            set(original_plan.pages)
            - set(updated_plan.pages)
        )

        if missing_pages:

            raise ModificationError(
                "Existing website pages are missing: "
                + ", ".join(sorted(missing_pages))
            )

        original_required = (
            self.evaluation_manager.get_required_files(
                original_plan
            )
        )

        updated_required = set(
            updated_plan.steps[0].target_files
        )

        updated_plan.steps[0].target_files = sorted(
            original_required | updated_required
        )

        updated_plan.project_name = (
            original_plan.project_name
        )

        updated_plan.description = (
            original_plan.description
        )

        updated_plan.design_requirements = (
            original_plan.design_requirements.copy()
        )

        return updated_plan

    # -----------------------------------------
    # Save modification report
    # -----------------------------------------

    def save_report(
        self,
        result: ModificationResult,
    ) -> Path:

        self.workspace_manager.get_workspace(
            result.project_id
        )

        project_root = (
            self.artifact_root / result.project_id
        )

        project_root.mkdir(
            parents=True,
            exist_ok=True,
        )

        report_directory = Path(
            tempfile.mkdtemp(
                prefix="modification_",
                dir=project_root,
            )
        )

        report_path = (
            report_directory / "modification.json"
        )

        payload = result.model_dump(mode="json")

        payload["report_path"] = str(report_path)

        report_path.write_text(
            json.dumps(
                payload,
                indent=2,
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )

        return report_path

    # =========================================
    # Complete website modification workflow
    # =========================================

    def modify_website(
        self,
        project_id: str,
        instruction: str,
        plan: WebsitePlan | None = None,
        original_instruction: str = "",
        save_report: bool = True,
    ) -> ModificationResult:

        started_at = monotonic()

        result = ModificationResult(
            project_id=project_id,
            instruction=instruction,
        )

        backup = None
        before = None

        workspace_validated = False
        modification_started = False

        try:

            instruction = self.validate_instruction(
                instruction
            )

            result.instruction = instruction

            workspace = (
                self.workspace_manager.get_workspace(
                    project_id
                )
            )

            if not workspace.is_dir():

                raise ModificationError(
                    "Project workspace does not exist."
                )

            workspace_validated = True

            # ---------------------------------
            # Reconstruct original plan
            # ---------------------------------

            if plan is None:

                plan = (
                    self.correction_manager
                    .create_existing_project_plan(
                        project_id
                    )
                )

            # ---------------------------------
            # Evaluate existing website
            # ---------------------------------

            result.initial_evaluation = (
                self.evaluation_manager.evaluate_website(
                    project_id=project_id,
                    plan=plan,
                )
            )

            result.final_evaluation = (
                result.initial_evaluation
            )

            self.check_timeout(started_at)

            # Start modifications only from a
            # technically valid baseline.

            if not result.initial_evaluation.passed:

                raise ModificationError(
                    "Existing website must pass evaluation "
                    "before modification. Run automatic "
                    "correction first."
                )

            # ---------------------------------
            # Capture backup and fingerprints
            # ---------------------------------

            backup = self.create_backup(project_id)

            before = (
                self.correction_manager
                .snapshot_source_files(project_id)
            )

            modification_started = True

            # ---------------------------------
            # Prepare and execute modification
            # ---------------------------------

            modification_instruction = (
                self.build_modification_instruction(
                    instruction=instruction,
                    original_instruction=(
                        original_instruction
                    ),
                )
            )

            self.run_modification_agent(
                project_id=project_id,
                instruction=modification_instruction,
                plan=plan,
                result=result,
                started_at=started_at,
            )

            after = (
                self.correction_manager
                .snapshot_source_files(project_id)
            )

            result.attempted_changed_files = (
                self.correction_manager.get_changed_files(
                    before,
                    after,
                )
            )

            if not result.attempted_changed_files:

                result.status = "no_changes"

                result.error = (
                    "Modification did not change "
                    "any source files."
                )

            else:

                # Previous evaluation is now stale.

                result.final_evaluation = None

                self.check_timeout(started_at)

                # Allow the updated website plan to
                # include newly generated pages.

                updated_plan = self.create_updated_plan(
                    project_id=project_id,
                    original_plan=plan,
                )

                # ---------------------------------
                # Compile and evaluate modification
                # ---------------------------------

                evaluation = (
                    self.evaluation_manager
                    .evaluate_website(
                        project_id=project_id,
                        plan=updated_plan,
                    )
                )

                result.final_evaluation = evaluation

                self.check_timeout(started_at)

                if evaluation.passed:

                    result.success = True
                    result.status = "modified"

                elif (
                    evaluation.requires_correction
                    and self.config
                    .modification_auto_correction
                ):

                    # -----------------------------
                    # Reuse automatic correction
                    # -----------------------------

                    correction_options = {}

                    if self.usage_manager is not None:

                        correction_options["initial_evaluation"] = (
                            evaluation
                        )

                    correction_result = (
                        self.correction_manager
                        .correct_website(

                            project_id=project_id,

                            plan=updated_plan,

                            original_instruction=(
                                modification_instruction
                            ),

                            **correction_options,

                        )
                    )

                    result.correction_result = (
                        correction_result
                    )

                    result.correction_input_tokens = (
                        correction_result.total_input_tokens
                    )

                    result.correction_output_tokens = (
                        correction_result.total_output_tokens
                    )

                    result.correction_total_tokens = (
                        correction_result.total_tokens
                    )

                    result.final_evaluation = (
                        correction_result.final_evaluation
                    )

                    self.check_timeout(started_at)

                    if (
                        correction_result.success
                        and result.final_evaluation
                        is not None
                        and result.final_evaluation.passed
                    ):

                        result.success = True

                        result.status = (
                            "modified_and_corrected"
                        )

                    else:

                        raise ModificationError(
                            correction_result.error
                            or "Automatic correction failed."
                        )

                else:

                    raise ModificationError(
                        evaluation.error
                        or "Modified website failed evaluation."
                    )

        except ModificationTimeoutError as error:

            result.success = False
            result.status = "timeout"
            result.error = str(error)

        except DevAgentError as error:

            result.success = False
            result.status = "failed"
            result.error = str(error)

        except Exception:

            logger.exception(
                "Unexpected website modification failure."
            )

            result.success = False
            result.status = "failed"

            result.error = (
                "Unexpected website modification failure."
            )

        # -------------------------------------
        # Inspect attempted changes
        # -------------------------------------

        if modification_started and before is not None:

            try:

                current = (
                    self.correction_manager
                    .snapshot_source_files(project_id)
                )

                attempted = (
                    self.correction_manager
                    .get_changed_files(
                        before,
                        current,
                    )
                )

                result.attempted_changed_files = sorted(
                    set(result.attempted_changed_files)
                    | set(attempted)
                )

            except Exception:

                logger.exception(
                    "Unable to inspect modified source."
                )

                result.success = False
                result.status = "failed"

                result.error = (
                    "Unable to verify modified source."
                )

        # -------------------------------------
        # Roll back unsuccessful modifications
        # -------------------------------------

        if (
            modification_started
            and not result.success
            and backup is not None
        ):

            try:

                current_backup = self.create_backup(
                    project_id
                )

                if current_backup != backup:

                    self.restore_backup(
                        project_id=project_id,
                        backup=backup,
                    )

                    result.rolled_back = True

                # Original validated files are restored.

                result.final_evaluation = (
                    result.initial_evaluation
                )

            except Exception:

                logger.exception(
                    "Unable to restore website backup."
                )

                result.rollback_error = (
                    "Website rollback failed. "
                    "Manual recovery is required."
                )

                result.final_evaluation = None

                result.success = False
                result.status = "failed"

        # -------------------------------------
        # Record final source state
        # -------------------------------------

        if workspace_validated:

            try:

                result.generated_files = (
                    self.workspace_manager.list_files(
                        project_id
                    )
                )

                if before is not None:

                    final_snapshot = (
                        self.correction_manager
                        .snapshot_source_files(project_id)
                    )

                    result.changed_files = (
                        self.correction_manager
                        .get_changed_files(
                            before,
                            final_snapshot,
                        )
                    )

                    result.source_changed = bool(
                        result.changed_files
                    )

                    # Correction may have reverted all
                    # requested source modifications.

                    if (
                        result.success
                        and not result.source_changed
                    ):

                        result.success = False
                        result.status = "no_changes"

                        result.error = (
                            "No source changes remain "
                            "after evaluation and correction."
                        )

            except Exception:

                logger.exception(
                    "Unable to inspect final project files."
                )

                result.success = False
                result.status = "failed"

                result.error = (
                    "Unable to inspect final project files."
                )

        # -------------------------------------
        # Calculate combined token usage
        # -------------------------------------

        result.combined_total_tokens = (
            result.total_tokens
            + result.correction_total_tokens
        )

        result.execution_seconds = round(
            monotonic() - started_at,
            3,
        )

        # -------------------------------------
        # Save modification report
        # -------------------------------------

        if save_report and workspace_validated:

            try:

                result.report_path = str(
                    self.save_report(result)
                )

            except (DevAgentError, OSError):

                logger.exception(
                    "Unable to save modification report."
                )

                # Do not invalidate a successfully
                # evaluated website merely because
                # report persistence failed.

                result.error = (
                    result.error + "\n"
                    if result.error
                    else ""
                ) + "Unable to save modification report."

        return result