from typing import Any, Callable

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

from app.runtime.graph import build_graph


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

    def create_graph(self):

        nodes = AgentNodes(
            config=self.config,
            task_manager=self.task_manager,
            workspace_manager=(
                self.workspace_manager
            ),
            token_manager=self.token_manager,
            planner=self.planner,
            coding_model=self.coding_model,
        )

        return build_graph(nodes)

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

    def run(
        self,
        instruction: str,
        on_update: Callable | None = None,
    ) -> OutputState:

        instruction = instruction.strip()

        if not instruction:

            raise TaskError(
                "Task instruction cannot be empty."
            )

        graph = self.create_graph()

        initial_input = {
            "instruction": instruction
        }

        graph_config = (
            self.get_graph_config()
        )

        # Standard execution.

        if on_update is None:

            return graph.invoke(
                initial_input,
                config=graph_config,
            )

        # Execution with live progress updates.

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

                        on_update(
                            node_name,
                            update,
                        )

            elif mode == "values":

                final_state = event

        # Return only the public OutputState fields.

        return {
            key: final_state[key]
            for key in OutputState.__annotations__
            if key in final_state
        }

    # -----------------------------------------
    # Generate graph architecture diagram
    # -----------------------------------------

    def get_graph_diagram(self) -> str:

        graph = self.create_graph()

        return (
            graph.get_graph()
            .draw_mermaid()
        )