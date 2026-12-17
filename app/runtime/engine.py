from typing import Any, Callable
import logging

from app.core.config import (
    AgentConfig,
    get_config,
)

from app.core.schemas import OutputState

from app.core.exceptions import (
    ConfigurationError,
    TaskError,
)

from app.managers.task_manager import (
    TaskManager,
)

from app.managers.workspace_manager import (
    WorkspaceManager,
)

from app.managers.token_manager import (
    TokenManager,
)

from app.agents.planner import TaskPlanner

from app.runtime.nodes import AgentNodes

from app.runtime.graph import (
    build_integrated_graph,
)

from app.managers.usage_manager import (
    UsageManager,
)


logger = logging.getLogger(__name__)


class AgentRuntime:

    def __init__(
        self,
        config: AgentConfig | None = None,
        planner_model: Any = None,
        coding_model: Any = None,
    ):

        self.config = (
            config
            if config is not None
            else get_config()
        )

        self.validate_configuration()

        self.task_manager = TaskManager(
            self.config
        )

        self.workspace_manager = WorkspaceManager(
            self.config
        )

        self.token_manager = TokenManager(
            self.config
        )

        self.planner = TaskPlanner(
            config=self.config,
            model=planner_model,
        )

        self.coding_model = coding_model

    # -----------------------------------------
    # Validate configuration
    # -----------------------------------------

    def validate_configuration(self) -> None:

        api_key = (
            self.config.openai_api_key
            .get_secret_value()
        )

        if (
            not api_key.strip()
            or api_key == "your_openai_api_key"
        ):

            raise ConfigurationError(
                "OpenAI API key is not configured."
            )
    # -----------------------------------------
    # Create a graph for an individual task
    # -----------------------------------------

    def create_graph(
        self,
        usage_manager: UsageManager | None = None,
    ):

        # Create a task-specific Usage Manager
        # if one has not been provided.

        if usage_manager is None:

            usage_manager = UsageManager(

                config=self.config,

                workspace_manager=(
                    self.workspace_manager
                ),

            )

        # Initialize task-specific execution nodes.

        nodes = AgentNodes(

            config=self.config,

            task_manager=self.task_manager,

            workspace_manager=(
                self.workspace_manager
            ),

            token_manager=self.token_manager,

            planner=self.planner,

            coding_model=self.coding_model,

            usage_manager=usage_manager,

        )

        # Build the integrated Phase 2 workflow.

        return build_integrated_graph(nodes)

    # -----------------------------------------
    # Graph execution configuration
    # -----------------------------------------

    def get_graph_config(self) -> dict:

        return {
            "recursion_limit": (
                self.config.agent_max_iterations
                * 2
                + 10
            )
        }

    # -----------------------------------------
    # Execute the agent
    # -----------------------------------------

    # -----------------------------------------
    # Execute integrated agent workflow
    # -----------------------------------------

    def run(
        self,
        instruction: str,
        on_update: Callable | None = None,
        *,
        project_id: str | None = None,
        original_instruction: str = "",
    ) -> OutputState:

        # -------------------------------------
        # Validate user instruction
        # -------------------------------------

        instruction = instruction.strip()

        if not instruction:

            raise TaskError(
                "Task instruction cannot be empty."
            )

        # -------------------------------------
        # Prepare graph input
        # -------------------------------------

        initial_input = {
            "instruction": instruction
        }

        # Existing project modification.

        if project_id is not None:

            project_id = project_id.strip()

            if not project_id:

                raise TaskError(
                    "Existing project ID cannot be empty."
                )

            initial_input["existing_project_id"] = (
                project_id
            )

            initial_input["original_instruction"] = (
                original_instruction.strip()
            )

        # -------------------------------------
        # Create task-specific Usage Manager
        # -------------------------------------

        usage_manager = UsageManager(

            config=self.config,

            workspace_manager=self.workspace_manager,

        )

        try:

            graph = self.create_graph(
                usage_manager=usage_manager
            )

            graph_config = (
                self.get_graph_config()
            )

            # ---------------------------------
            # Standard graph execution
            # ---------------------------------

            if on_update is None:

                return graph.invoke(

                    initial_input,

                    config=graph_config,

                )

            # ---------------------------------
            # Execution with live updates
            # ---------------------------------

            final_state = {}

            for mode, event in graph.stream(

                initial_input,

                config=graph_config,

                stream_mode=[
                    "updates",
                    "values",
                ],

            ):

                if mode == "updates":

                    for node_name, update in event.items():

                        if isinstance(update, dict):

                            try:

                                on_update(
                                    node_name,
                                    update,
                                )

                            except Exception:

                                logger.exception(
                                    "Progress callback failed."
                                )

                elif mode == "values":

                    final_state = event

            # ---------------------------------
            # Return public output fields
            # ---------------------------------

            return {

                key: final_state[key]

                for key in OutputState.__annotations__

                if key in final_state

            }

        except Exception as error:

            logger.exception(
                "Unexpected agent runtime failure."
            )

            # If the graph unexpectedly terminates,
            # attempt to save an unfinished usage
            # session before propagating the error.

            session = usage_manager.session

            if (
                session is not None
                and session.status == "running"
            ):

                try:

                    usage_manager.finish_task(

                        status="failed",

                        error=(
                            "Unexpected runtime "
                            "execution error."
                        ),

                    )

                except Exception:

                    logger.exception(
                        "Unable to finalize usage "
                        "after runtime failure."
                    )

            raise TaskError(
                "Unexpected runtime execution error."
            ) from error

    # -----------------------------------------
    # Generate graph architecture diagram
    # -----------------------------------------

    def get_graph_diagram(self) -> str:

        graph = self.create_graph()

        return (
            graph.get_graph()
            .draw_mermaid()
        )