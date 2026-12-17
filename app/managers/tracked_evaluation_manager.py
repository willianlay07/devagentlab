from time import monotonic

from app.core.config import AgentConfig

from app.core.schemas import (
    WebsitePlan,
    WebsiteEvaluationResult,
)

from app.core.exceptions import UsageError

from app.managers.workspace_manager import (
    WorkspaceManager,
)

from app.managers.evaluation_manager import (
    EvaluationManager,
)

from app.managers.usage_manager import (
    UsageManager,
)

from app.managers.execution_manager import (
    ExecutionManager,
)

from app.managers.browser_manager import (
    BrowserManager,
)

class TrackedEvaluationManager(EvaluationManager):

    def __init__(
        self,
        config: AgentConfig,
        workspace_manager: WorkspaceManager,
        usage_manager: UsageManager,
        execution_manager: ExecutionManager,
        browser_manager: BrowserManager,
    ):

        super().__init__(
            config=config,
            workspace_manager=workspace_manager,
            execution_manager=execution_manager,
            browser_manager=browser_manager,
        )

        self.usage_manager = usage_manager

    # -----------------------------------------
    # Execute evaluation with usage tracking
    # -----------------------------------------

    def evaluate_website(
        self,
        project_id: str,
        plan: WebsitePlan | None = None,
        save_report: bool = True,
    ) -> WebsiteEvaluationResult:

        # Validate the active task usage session.

        session = (
            self.usage_manager.require_running()
        )

        if session.project_id != project_id:

            raise UsageError(
                "Evaluation project does not match "
                "the active usage session."
            )

        started_at = monotonic()

        # -------------------------------------
        # Execute existing website evaluation
        # -------------------------------------

        try:

            result = super().evaluate_website(

                project_id=project_id,

                plan=plan,

                save_report=save_report,

            )

        except Exception as error:

            self.usage_manager.record_execution(

                stage="evaluation",

                operation="evaluate_website",

                execution_seconds=(
                    monotonic() - started_at
                ),

                success=False,

                error=type(error).__name__,

            )

            raise

        # -------------------------------------
        # Record Tailwind compilation
        # -------------------------------------

        if result.build_result is not None:

            build = result.build_result

            self.usage_manager.record_execution(

                stage="build",

                operation=(
                    build.operation
                    or "compile_tailwind"
                ),

                execution_seconds=(
                    build.execution_seconds
                ),

                success=build.success,

                error=build.error,

            )

        # -------------------------------------
        # Record browser validation
        # -------------------------------------

        if result.browser_result is not None:

            browser = result.browser_result

            self.usage_manager.record_execution(

                stage="browser",

                operation="validate_website",

                execution_seconds=(
                    browser.execution_seconds
                ),

                success=browser.success,

                error=browser.error,

            )

        # -------------------------------------
        # Record website evaluation
        # -------------------------------------

        self.usage_manager.record_execution(

            stage="evaluation",

            operation="evaluate_website",

            execution_seconds=(
                result.execution_seconds
            ),

            success=result.passed,

            error=(

                result.error

                or (
                    ""
                    if result.passed
                    else "Website evaluation did not pass."
                )

            ),

        )

        return result