import re

from collections.abc import Mapping
from typing import Any, Callable
from pathlib import PurePosixPath

from pydantic import BaseModel

from app.runtime.engine import AgentRuntime

from app.api.background_task_manager import (
    BackgroundTaskManager,
    JobConflictError,
    JobExecutionError,
    ProgressCallback,
)

from app.api.project_manager import ProjectManager

from app.api.schemas import (
    JobOperation,
    JobRecord,
    JobResult,
    JobUsageSummary,
    JobEvaluationSummary,
    ProjectRecord,
)


RuntimeFactory = Callable[[], AgentRuntime]


WORKSPACE_ID_PATTERN = re.compile(
    r"project_[a-f0-9]{32}"
)


NODE_PROGRESS = {

    "initialize_task": (
        "initializing",
        "Initializing agent task.",
    ),

    "plan_website": (
        "planning",
        "Creating website implementation plan.",
    ),

    "invoke_coding_agent": (
        "coding",
        "Generating website source code.",
    ),

    "execute_tools": (
        "tools",
        "Executing website file operations.",
    ),

    "evaluate_website": (
        "evaluating",
        "Building and evaluating the website.",
    ),

    "correct_website": (
        "correcting",
        "Automatically correcting website issues.",
    ),

    "modify_website": (
        "modifying",
        "Applying follow-up instructions.",
    ),

    "finalize_task": (
        "finalizing",
        "Finalizing agent execution.",
    ),

    "finalize_validated_task": (
        "finalizing",
        "Finalizing validated website.",
    ),

    "finalize_usage": (
        "usage",
        "Finalizing token and cost report.",
    ),
}


class AgentExecutionService:

    def __init__(
        self,
        project_manager: ProjectManager,
        background_task_manager: BackgroundTaskManager,
        operation_lock,
        runtime_factory: RuntimeFactory | None = None,
    ):

        self.project_manager = project_manager

        self.background_task_manager = (
            background_task_manager
        )

        self.operation_lock = operation_lock

        self.runtime_factory = (
            runtime_factory
            if runtime_factory is not None
            else AgentRuntime
        )

    @staticmethod
    def _as_mapping(
        value: Any,
    ) -> dict:

        if isinstance(value, BaseModel):

            return value.model_dump()

        if isinstance(value, Mapping):

            return dict(value)

        return {}

    @staticmethod
    def _public_filenames(
        filenames: Any,
    ) -> tuple[str, ...]:

        if not isinstance(filenames, (list, tuple)):
            return ()

        safe_filenames = []

        for filename in filenames:

            if not isinstance(filename, str):
                continue

            normalized = filename.replace(
                "\\",
                "/",
            )

            path = PurePosixPath(normalized)

            if (
                not normalized
                or path.is_absolute()
                or ":" in normalized
                or not path.parts
                or any(
                    part.startswith(".")
                    for part in path.parts
                )
            ):
                continue

            safe_filenames.append(str(path))

        return tuple(safe_filenames[:500])

    def submit_generation(
        self,
        project_id: str,
        owner: str,
    ) -> JobRecord:

        with self.operation_lock:

            project = self.project_manager.get_project(
                project_id=project_id,
                owner=owner,
            )

            if project.workspace_id is not None:
                raise JobConflictError(
                    "Website already exists. "
                    "Use the modification endpoint."
                )

            return self.background_task_manager.submit(
                owner=owner,
                project_id=project_id,
                operation="generate",
                runner=lambda on_progress: self._execute(
                    project=project,
                    operation="generate",
                    instruction=project.original_instruction,
                    on_progress=on_progress,
                ),
            )

    def submit_modification(
        self,
        project_id: str,
        owner: str,
        instruction: str,
    ) -> JobRecord:

        with self.operation_lock:

            project = self.project_manager.get_project(
                project_id=project_id,
                owner=owner,
            )

            if project.workspace_id is None:
                raise JobConflictError(
                    "Generate a website first."
                )

            return self.background_task_manager.submit(
                owner=owner,
                project_id=project_id,
                operation="modify",
                runner=lambda on_progress: self._execute(
                    project=project,
                    operation="modify",
                    instruction=instruction,
                    on_progress=on_progress,
                ),
            )

    def _make_job_result(
        self,
        output: Mapping,
    ) -> JobResult:

        # Use centralized usage tracking whenever available
        usage_data = {
            key: output[key]
            for key in (
                "total_input_tokens",
                "total_output_tokens",
                "total_tokens",
            )
            if key in output
        }

        usage_data.update(
            self._as_mapping(output.get("usage"))
        )

        usage = (
            JobUsageSummary.model_validate(usage_data)
            if usage_data
            else None
        )

        evaluation_data = self._as_mapping(
            output.get("evaluation_result")
        )

        evaluation = (
            JobEvaluationSummary.model_validate(
                evaluation_data
            )
            if evaluation_data
            else None
        )

        correction = self._as_mapping(
            output.get("correction_result")
        )

        modification = self._as_mapping(
            output.get("modification_result")
        )

        workspace_id = output.get("project_id")

        runtime_task_id = output.get("task_id")

        # Never treat an arbitrary value as a workspace ID
        if (
            not isinstance(workspace_id, str)
            or not WORKSPACE_ID_PATTERN.fullmatch(
                workspace_id
            )
        ):
            workspace_id = None

        if not isinstance(runtime_task_id, str):
            runtime_task_id = None

        return JobResult(
            workspace_id=workspace_id,
            runtime_task_id=runtime_task_id,
            summary=(
                "Website execution completed."
                if output.get("status") == "completed"
                else "Website execution unsuccessful."
            ),
            generated_files=self._public_filenames(
                output.get("generated_files", [])
            ),
            usage=usage,
            evaluation=evaluation,
            correction_status=correction.get(
                "status"
            ),
            modification_status=modification.get(
                "status"
            ),
            rolled_back=modification.get(
                "rolled_back"
            ),
        )

    def _get_failure_message(
        self,
        result: JobResult,
    ) -> str:

        if result.usage is not None:

            if (
                result.usage.budget_exceeded
                or result.usage.status == "budget_exceeded"
            ):
                return "Task usage budget exceeded."

            if result.usage.status == "timeout":
                return "Agent execution timed out."

        return "Agent execution did not complete successfully."

    def _execute(
        self,
        project: ProjectRecord,
        operation: JobOperation,
        instruction: str,
        on_progress: ProgressCallback,
    ) -> JobResult:

        on_progress(
            "initializing",
            "Initializing Agent Runtime.",
        )

        # Create a fresh runtime for each job
        runtime = self.runtime_factory()

        if operation == "modify":

            self.project_manager.mark_needs_review(
                project_id=project.project_id,
                owner=project.owner,
            )

        def on_update(
            node_name: str,
            update: dict,
        ) -> None:

            stage, message = NODE_PROGRESS.get(
                node_name,
                (
                    "processing",
                    "Agent workflow processing.",
                ),
            )

            # Only expose controlled progress messages
            on_progress(stage, message)

        # Connect to the existing Phase 2 Agent Runtime
        output = runtime.run(
            instruction=instruction,
            on_update=on_update,
            project_id=(
                project.workspace_id
                if operation == "modify"
                else None
            ),
            original_instruction=(
                project.original_instruction
                if operation == "modify"
                else ""
            ),
        )

        if not isinstance(output, Mapping):
            raise TypeError(
                "Unexpected Agent Runtime result."
            )

        result = self._make_job_result(output)

        # A returned failure is still a failed job
        if output.get("status") != "completed":

            raise JobExecutionError(
                message=self._get_failure_message(
                    result
                ),
                result=result,
            )

        # Completed generation must provide valid IDs
        if (
            result.workspace_id is None
            or not result.runtime_task_id
        ):

            raise JobExecutionError(
                message=(
                    "Agent returned an invalid execution result."
                ),
                result=result,
            )

        # Modification must reuse the original workspace
        if (
            operation == "modify"
            and result.workspace_id != project.workspace_id
        ):

            raise JobExecutionError(
                message=(
                    "Agent returned an unexpected workspace."
                ),
                result=result,
            )

        on_progress(
            "saving",
            "Saving project information.",
        )

        self.project_manager.link_workspace(
            project_id=project.project_id,
            owner=project.owner,
            workspace_id=result.workspace_id,
            task_id=result.runtime_task_id,
        )

        return result