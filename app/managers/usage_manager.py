import json
import os
import re
import tempfile

from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from time import monotonic
from typing import Any, Callable
from uuid import uuid4

from app.core.config import AgentConfig

from app.core.schemas import (
    ModelPricing,
    UsageEvent,
    UsageStage,
    StageUsage,
    TaskUsageResult,
    ProjectUsageResult,
)

from app.core.exceptions import (
    UsageError,
    UsageBudgetExceededError,
)

from app.managers.workspace_manager import (
    WorkspaceManager,
)


class UsageManager:

    TOKENS_PER_MILLION = Decimal("1000000")

    MODEL_STAGES = {
        "planning",
        "coding",
        "correction",
        "modification",
    }

    def __init__(
        self,
        config: AgentConfig,
        workspace_manager: WorkspaceManager,
    ):

        self.config = config
        self.workspace_manager = workspace_manager

        self.artifact_root = (
            config.usage_artifact_path
        )

        self.pricing = self.create_pricing()

        self.session: TaskUsageResult | None = None

        self.started_monotonic: float | None = None

    # -----------------------------------------
    # Timestamp helper
    # -----------------------------------------

    @staticmethod
    def utc_now() -> str:

        return datetime.now(
            timezone.utc
        ).isoformat()

    # -----------------------------------------
    # Configure model pricing
    # -----------------------------------------

    def create_pricing(self) -> ModelPricing:

        input_price = (
            self.config
            .usage_input_price_per_million
        )

        output_price = (
            self.config
            .usage_output_price_per_million
        )

        configured = (
            input_price > 0
            and output_price > 0
        )

        if (
            self.config.usage_enforce_cost_limit
            and not configured
        ):

            raise UsageError(
                "Cost enforcement requires "
                "configured model pricing."
            )

        return ModelPricing(
            model=self.config.openai_model,
            input_price_per_million=input_price,
            output_price_per_million=output_price,
            configured=configured,
        )

    # -----------------------------------------
    # Validate task ID
    # -----------------------------------------

    @staticmethod
    def validate_task_id(task_id: str) -> None:

        if not re.fullmatch(
            r"[A-Za-z0-9_-]{1,128}",
            task_id,
        ):

            raise UsageError(
                "Invalid usage task ID."
            )

    # -----------------------------------------
    # Start task usage session
    # -----------------------------------------

    def start_task(
        self,
        task_id: str,
        project_id: str,
        task_type: str = "generation",
    ) -> TaskUsageResult:

        if (
            self.session is not None
            and self.session.status == "running"
        ):

            raise UsageError(
                "A usage session is already running."
            )

        self.validate_task_id(task_id)

        # Validate project ID using the existing
        # workspace boundary.

        self.workspace_manager.get_workspace(
            project_id
        )

        self.started_monotonic = monotonic()

        self.session = TaskUsageResult(

            task_id=task_id,

            project_id=project_id,

            task_type=task_type,

            model=self.config.openai_model,

            pricing=self.pricing.model_copy(
                deep=True
            ),

            max_task_tokens=(
                self.config.usage_max_task_tokens
            ),

            max_task_cost_usd=(
                self.config.usage_max_task_cost_usd
            ),

            cost_limit_enabled=(
                self.config.usage_enforce_cost_limit
            ),

            remaining_tokens=(
                self.config.usage_max_task_tokens
            ),

            estimated_cost_usd=(
                Decimal("0")
                if self.pricing.configured
                else None
            ),

            remaining_cost_usd=(
                self.config.usage_max_task_cost_usd
                if self.pricing.configured
                else None
            ),

            started_at=self.utc_now(),

        )

        return self.session

    # -----------------------------------------
    # Retrieve active session
    # -----------------------------------------

    def get_session(self) -> TaskUsageResult:

        if self.session is None:

            raise UsageError(
                "No usage session has been initialized."
            )

        return self.session

    def require_running(self) -> TaskUsageResult:

        session = self.get_session()

        if session.status != "running":

            raise UsageError(
                "Usage session is not running."
            )

        return session

    # -----------------------------------------
    # Calculate estimated model cost
    # -----------------------------------------

    def calculate_cost(
        self,
        input_tokens: int,
        output_tokens: int,
    ) -> Decimal | None:

        if input_tokens < 0 or output_tokens < 0:

            raise UsageError(
                "Token counts cannot be negative."
            )

        if not self.pricing.configured:

            return None

        input_cost = (

            Decimal(input_tokens)

            * self.pricing.input_price_per_million

        ) / self.TOKENS_PER_MILLION

        output_cost = (

            Decimal(output_tokens)

            * self.pricing.output_price_per_million

        ) / self.TOKENS_PER_MILLION

        return input_cost + output_cost

    # -----------------------------------------
    # Check cumulative execution budget
    # -----------------------------------------

    def validate_budget(
        self,
        estimated_input_tokens: int,
        reserved_output_tokens: int,
    ) -> None:

        session = self.require_running()

        if (
            estimated_input_tokens < 0
            or reserved_output_tokens < 0
        ):

            raise UsageError(
                "Estimated token counts cannot "
                "be negative."
            )

        if session.budget_exceeded:
            raise UsageBudgetExceededError(
                "Task budget has already been exceeded."
            )

        # Unknown previous usage prevents reliable
        # enforcement of a cumulative budget.

        if session.unknown_usage_calls:

            raise UsageBudgetExceededError(
                "Previous model usage is unknown. "
                "Cannot safely authorize another call."
            )

        projected_tokens = (

            session.total_tokens

            + estimated_input_tokens

            + reserved_output_tokens

        )

        if projected_tokens > session.max_task_tokens:

            session.budget_exceeded = True

            raise UsageBudgetExceededError(

                "Projected task token usage "
                f"({projected_tokens:,}) exceeds "
                "the cumulative task token budget "
                f"({session.max_task_tokens:,})."

            )

        if session.cost_limit_enabled:

            projected_cost = self.calculate_cost(

                input_tokens=estimated_input_tokens,

                output_tokens=reserved_output_tokens,

            )

            if (
                projected_cost is None
                or session.estimated_cost_usd is None
            ):

                raise UsageError(
                    "Model pricing is unavailable."
                )

            total_projected_cost = (

                session.estimated_cost_usd

                + projected_cost

            )

            if (
                total_projected_cost
                > session.max_task_cost_usd
            ):

                session.budget_exceeded = True

                raise UsageBudgetExceededError(

                    "Projected task cost "
                    f"(${total_projected_cost:.6f}) "
                    "exceeds the configured cost "
                    f"budget (${session.max_task_cost_usd})."

                )

    # -----------------------------------------
    # Retrieve stage usage
    # -----------------------------------------

    def get_stage(
        self,
        stage: UsageStage,
    ) -> StageUsage:

        session = self.get_session()

        for item in session.stages:

            if item.stage == stage:

                return item

        item = StageUsage(

            stage=stage,

            estimated_cost_usd=(

                Decimal("0")

                if self.pricing.configured

                else None

            ),

        )

        session.stages.append(item)

        return item

    # -----------------------------------------
    # Record model invocation
    # -----------------------------------------

    def record_model_usage(
        self,
        stage: UsageStage,
        operation: str,
        input_tokens: int,
        output_tokens: int,
        total_tokens: int | None = None,
        execution_seconds: float = 0,
        success: bool = True,
        usage_known: bool = True,
        error: str = "",
    ) -> UsageEvent:

        session = self.require_running()

        if stage not in self.MODEL_STAGES:

            raise UsageError(
                "Invalid model usage stage."
            )

        if total_tokens is None:

            total_tokens = (
                input_tokens + output_tokens
            )

        if (
            input_tokens < 0
            or output_tokens < 0
            or total_tokens < 0
        ):

            raise UsageError(
                "Token counts cannot be negative."
            )

        if total_tokens < (
            input_tokens + output_tokens
        ):

            raise UsageError(
                "Invalid total token count."
            )

        cost = (

            self.calculate_cost(
                input_tokens,
                output_tokens,
            )

            if usage_known

            else None

        )

        event = UsageEvent(

            event_id=uuid4().hex,

            stage=stage,

            operation=operation,

            model=session.model,

            input_tokens=input_tokens,

            output_tokens=output_tokens,

            total_tokens=total_tokens,

            estimated_cost_usd=cost,

            execution_seconds=execution_seconds,

            success=success,

            usage_known=usage_known,

            error=error[:2000],

            created_at=self.utc_now(),

        )

        session.events.append(event)

        stage_usage = self.get_stage(stage)

        stage_usage.calls += 1

        stage_usage.input_tokens += input_tokens

        stage_usage.output_tokens += output_tokens

        stage_usage.total_tokens += total_tokens

        stage_usage.execution_seconds += (
            execution_seconds
        )

        session.model_calls += 1

        session.total_input_tokens += input_tokens

        session.total_output_tokens += output_tokens

        session.total_tokens += total_tokens

        if not success:

            stage_usage.failed_calls += 1

            session.failed_model_calls += 1

        if not usage_known:

            stage_usage.unknown_usage_calls += 1

            session.unknown_usage_calls += 1

        if (
            cost is not None
            and stage_usage.estimated_cost_usd
            is not None
        ):

            stage_usage.estimated_cost_usd += cost

        else:

            stage_usage.estimated_cost_usd = None

        if (
            cost is not None
            and session.estimated_cost_usd
            is not None
        ):

            session.estimated_cost_usd += cost

        else:

            session.estimated_cost_usd = None

        self.refresh_budget()

        return event

    # -----------------------------------------
    # Record non-model execution duration
    # -----------------------------------------

    def record_execution(
        self,
        stage: UsageStage,
        operation: str,
        execution_seconds: float,
        success: bool = True,
        error: str = "",
    ) -> UsageEvent:

        session = self.require_running()

        if stage in self.MODEL_STAGES:

            raise UsageError(
                "Use record_model_usage for model stages."
            )

        event = UsageEvent(

            event_id=uuid4().hex,

            stage=stage,

            operation=operation,

            execution_seconds=execution_seconds,

            success=success,

            estimated_cost_usd=Decimal("0"),

            error=error[:2000],

            created_at=self.utc_now(),

        )

        session.events.append(event)

        stage_usage = self.get_stage(stage)

        stage_usage.calls += 1

        stage_usage.execution_seconds += (
            execution_seconds
        )

        if not success:

            stage_usage.failed_calls += 1

        return event

    # -----------------------------------------
    # Refresh remaining task budget
    # -----------------------------------------

    def refresh_budget(self) -> None:

        session = self.get_session()

        session.remaining_tokens = max(

            0,

            session.max_task_tokens
            - session.total_tokens,

        )

        if session.estimated_cost_usd is not None:

            session.remaining_cost_usd = max(

                Decimal("0"),

                session.max_task_cost_usd
                - session.estimated_cost_usd,

            )

        else:

            session.remaining_cost_usd = None

        token_limit_exceeded = (

            session.total_tokens
            > session.max_task_tokens

        )

        cost_limit_exceeded = (

            session.cost_limit_enabled

            and session.estimated_cost_usd is not None

            and session.estimated_cost_usd
            > session.max_task_cost_usd

        )

        session.budget_exceeded = (
            session.budget_exceeded
            or token_limit_exceeded
            or cost_limit_exceeded
        )

    # -----------------------------------------
    # Execute budget-controlled model call
    # -----------------------------------------

    def invoke_model(
        self,
        stage: UsageStage,
        operation: str,
        estimated_input_tokens: int,
        reserved_output_tokens: int,
        callback: Callable[[], dict[str, Any]],
        require_known_usage: bool = False,
    ) -> dict[str, Any]:

        if stage not in self.MODEL_STAGES:

            raise UsageError(
                "Invalid model invocation stage."
            )

        self.validate_budget(

            estimated_input_tokens=(
                estimated_input_tokens
            ),

            reserved_output_tokens=(
                reserved_output_tokens
            ),

        )

        started_at = monotonic()

        try:

            response = callback()

        except Exception as error:

            # Failed requests may still have incurred
            # provider-side token consumption.

            self.record_model_usage(

                stage=stage,

                operation=operation,

                input_tokens=0,

                output_tokens=0,

                total_tokens=0,

                execution_seconds=(
                    monotonic() - started_at
                ),

                success=False,

                usage_known=False,

                error=type(error).__name__,

            )

            raise

        input_tokens = response.get(
            "input_tokens", 0
        )

        output_tokens = response.get(
            "output_tokens", 0
        )

        total_tokens = response.get(

            "total_tokens",

            input_tokens + output_tokens,

        )

        usage_known = (

            "input_tokens" in response

            and "output_tokens" in response

            and total_tokens > 0

        )

        self.record_model_usage(

            stage=stage,

            operation=operation,

            input_tokens=input_tokens,

            output_tokens=output_tokens,

            total_tokens=total_tokens,

            execution_seconds=(
                monotonic() - started_at
            ),

            usage_known=usage_known,

        )

        # Actual usage may exceed our estimate.
        # Record it before stopping execution.

        if self.get_session().budget_exceeded:

            raise UsageBudgetExceededError(
                "Actual model usage exceeded "
                "the cumulative task budget."
            )

        if require_known_usage and not usage_known:

            raise UsageError(
                "Model usage is unknown. "
                "Cannot verify the task budget."
            )

        return response

    # -----------------------------------------
    # Complete task usage session
    # -----------------------------------------

    def finish_task(
        self,
        status: str = "completed",
        error: str = "",
        save_report: bool = True,
    ) -> TaskUsageResult:

        session = self.require_running()

        allowed_statuses = {
            "completed",
            "failed",
            "budget_exceeded",
            "timeout",
        }

        if status not in allowed_statuses:

            raise UsageError(
                "Invalid final usage status."
            )

        self.refresh_budget()

        if session.budget_exceeded:

            status = "budget_exceeded"

        session.status = status

        session.error = error[:2000]

        session.completed_at = self.utc_now()

        if self.started_monotonic is not None:

            session.execution_seconds = round(

                monotonic()
                - self.started_monotonic,

                3,

            )

        if save_report:

            session.report_path = str(
                self.save_report(session)
            )

        return session

    # -----------------------------------------
    # Persist task usage report
    # -----------------------------------------

    def save_report(
        self,
        session: TaskUsageResult,
    ) -> Path:

        self.validate_task_id(
            session.task_id
        )

        self.workspace_manager.get_workspace(
            session.project_id
        )

        project_root = (

            self.artifact_root

            / session.project_id

        )

        project_root.mkdir(
            parents=True,
            exist_ok=True,
        )

        report_path = (

            project_root

            / f"{session.task_id}.json"

        )

        payload = session.model_dump(
            mode="json"
        )

        payload["report_path"] = str(
            report_path
        )

        temporary_path = None

        try:

            with tempfile.NamedTemporaryFile(

                mode="w",

                encoding="utf-8",

                dir=project_root,

                prefix=".usage_",

                suffix=".tmp",

                delete=False,

            ) as temporary_file:

                temporary_path = Path(
                    temporary_file.name
                )

                json.dump(

                    payload,

                    temporary_file,

                    indent=2,

                    ensure_ascii=False,

                )

            os.replace(
                temporary_path,
                report_path,
            )

        finally:

            if (
                temporary_path is not None
                and temporary_path.exists()
            ):

                temporary_path.unlink()

        return report_path

    # -----------------------------------------
    # Load project usage history
    # -----------------------------------------

    def get_project_usage(
        self,
        project_id: str,
    ) -> ProjectUsageResult:

        self.workspace_manager.get_workspace(
            project_id
        )

        project_root = (

            self.artifact_root

            / project_id

        )

        tasks = []

        if project_root.is_dir():

            for report_path in sorted(
                project_root.glob("*.json")
            ):

                try:

                    task = (
                        TaskUsageResult
                        .model_validate_json(

                            report_path.read_text(
                                encoding="utf-8"
                            )

                        )
                    )

                except (OSError, ValueError) as error:

                    raise UsageError(
                        "Unable to load project "
                        "usage report."
                    ) from error

                if task.project_id != project_id:

                    raise UsageError(
                        "Usage report project mismatch."
                    )

                tasks.append(task)

        tasks.sort(
            key=lambda task: task.started_at
        )

        known_cost = all(

            task.estimated_cost_usd is not None

            for task in tasks

        )

        total_cost = (

            sum(

                (
                    task.estimated_cost_usd
                    for task in tasks
                ),

                Decimal("0"),

            )

            if known_cost

            else None

        )

        return ProjectUsageResult(

            project_id=project_id,

            total_tasks=len(tasks),

            completed_tasks=sum(

                task.status == "completed"

                for task in tasks

            ),

            failed_tasks=sum(

                task.status in {
                    "failed",
                    "timeout",
                    "budget_exceeded",
                }

                for task in tasks

            ),

            total_input_tokens=sum(

                task.total_input_tokens

                for task in tasks

            ),

            total_output_tokens=sum(

                task.total_output_tokens

                for task in tasks

            ),

            total_tokens=sum(

                task.total_tokens

                for task in tasks

            ),

            estimated_cost_usd=total_cost,

            model_calls=sum(

                task.model_calls

                for task in tasks

            ),

            unknown_usage_calls=sum(

                task.unknown_usage_calls

                for task in tasks

            ),

            total_execution_seconds=round(

                sum(

                    task.execution_seconds

                    for task in tasks

                ),

                3,

            ),

            tasks=tasks,

        )