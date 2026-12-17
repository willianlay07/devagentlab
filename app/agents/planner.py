from pathlib import PurePosixPath
from typing import Any

from langchain_core.messages import (
    HumanMessage,
    SystemMessage,
)

from langchain_openai import ChatOpenAI

from app.core.config import AgentConfig

from app.core.schemas import WebsitePlan

from app.core.exceptions import PlanningError

from app.managers.usage_manager import (
    UsageManager,
)

from app.prompts.planner_prompt import (
    PLANNER_SYSTEM_PROMPT,
)

from app.managers.token_manager import (
    TokenManager,
)


class TaskPlanner:

    ALLOWED_EXTENSIONS = {
        ".html",
        ".css",
        ".js",
        ".json",
        ".md",
        ".txt",
        ".svg",
    }

    def __init__(
        self,
        config: AgentConfig,
        model: Any = None,
    ):

        self.config = config

        self.token_manager = TokenManager(
            config
        )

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

        self.structured_model = (
            self.model.with_structured_output(
                WebsitePlan,
                method="function_calling",
                include_raw=True,
            )
        )

    def build_messages(
        self,
        instruction: str,
    ) -> list:

        instruction = instruction.strip()

        if not instruction:

            raise PlanningError(
                "Website instruction cannot be empty."
            )

        return [
            SystemMessage(
                content=PLANNER_SYSTEM_PROMPT
            ),
            HumanMessage(
                content=instruction
            ),
        ]

    def validate_target_path(
        self,
        filename: str,
    ) -> None:

        if (
            not filename.strip()
            or "\\" in filename
            or "\x00" in filename
        ):

            raise PlanningError(
                "Invalid target file path."
            )

        path = PurePosixPath(filename)

        if (
            path.is_absolute()
            or ".." in path.parts
            or any(
                part.startswith(".")
                for part in path.parts
            )
        ):

            raise PlanningError(
                "Unsafe target file path."
            )

        if (
            path.suffix.lower()
            not in self.ALLOWED_EXTENSIONS
        ):

            raise PlanningError(
                "Unsupported target file extension."
            )

    def validate_plan(
        self,
        plan: WebsitePlan,
    ) -> None:

        if not plan.project_name.strip():

            raise PlanningError(
                "Project name cannot be empty."
            )

        if "index.html" not in plan.pages:

            raise PlanningError(
                "Website plan must include index.html."
            )

        if len(plan.pages) > 5:

            raise PlanningError(
                "Website cannot exceed 5 pages."
            )

        if len(set(plan.pages)) != len(plan.pages):

            raise PlanningError(
                "Website plan contains duplicate pages."
            )

        for page in plan.pages:

            self.validate_target_path(page)

            if not page.endswith(".html"):

                raise PlanningError(
                    "Website pages must be HTML files."
                )

        expected_step_ids = list(
            range(1, len(plan.steps) + 1)
        )

        actual_step_ids = [
            step.step_id
            for step in plan.steps
        ]

        if actual_step_ids != expected_step_ids:

            raise PlanningError(
                "Plan step IDs must be sequential."
            )

        target_files = set()

        for step in plan.steps:

            if step.status != "pending":

                raise PlanningError(
                    "New plan steps must be pending."
                )

            if not step.target_files:

                raise PlanningError(
                    "Every plan step must have "
                    "target files."
                )

            for filename in step.target_files:

                self.validate_target_path(filename)

                target_files.add(filename)

        missing_pages = (
            set(plan.pages) - target_files
        )

        if missing_pages:

            raise PlanningError(
                "Some website pages are missing "
                "from implementation steps."
            )

        html_targets = {
            filename
            for filename in target_files
            if filename.lower().endswith(".html")
        }

        if html_targets != set(plan.pages):

            raise PlanningError(
                "HTML target files must match "
                "the declared website pages."
            )

        if "assets/css/style.css" in target_files:

            raise PlanningError(
                "Compiled CSS must be generated "
                "by the build environment."
            )

        required_files = {
            "assets/css/input.css",
            "README.md",
        }

        if not required_files.issubset(
            target_files
        ):

            raise PlanningError(
                "Required project files are missing."
            )

        # Reserve one file for compiled CSS.

        if (
            len(target_files) + 1
            > self.config.max_project_files
        ):

            raise PlanningError(
                "Website plan exceeds the "
                "maximum project file limit."
            )

    def create_plan(
        self,
        instruction: str,
        usage_manager: UsageManager | None = None,
    ) -> dict[str, Any]:

        messages = self.build_messages(
            instruction
        )

        estimated_input_tokens = (
            self.token_manager.validate(
                messages=messages,
                extra_schema=(
                    WebsitePlan.model_json_schema()
                ),
            )
        )

        # -----------------------------------------
        # Prepare the model invocation
        # -----------------------------------------

        def call_model() -> dict[str, Any]:

            try:

                response = (
                    self.structured_model.invoke(
                        messages
                    )
                )

            except Exception as error:

                raise PlanningError(
                    "Unable to generate website plan."
                ) from error

            if not isinstance(response, dict):

                raise PlanningError(
                    "Model returned an invalid website plan."
                )

            raw_message = response.get("raw")

            usage = self.token_manager.get_usage(
                raw_message
            )

            return {
                "response": response,
                **usage,
            }


        # -----------------------------------------
        # Execute with optional usage tracking
        # -----------------------------------------

        if usage_manager is None:

            tracked_result = call_model()

        else:

            tracked_result = usage_manager.invoke_model(

                stage="planning",

                operation="create_plan",

                estimated_input_tokens=(
                    estimated_input_tokens
                ),

                reserved_output_tokens=(
                    self.config.agent_max_output_tokens
                ),

                callback=call_model,

                require_known_usage=True,

            )

        response = tracked_result["response"]

        usage = tracked_result

        plan = response.get("parsed")

        parsing_error = response.get(
            "parsing_error"
        )

        if (
            parsing_error is not None
            or not isinstance(plan, WebsitePlan)
        ):

            raise PlanningError(
                "Model returned an invalid website plan."
            )

        self.validate_plan(plan)

        return {
            "plan": plan,

            "estimated_input_tokens": (
                estimated_input_tokens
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