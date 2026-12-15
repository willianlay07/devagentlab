from pydantic import ValidationError

from app.core.config import get_config

from app.core.exceptions import (
    DevAgentError,
    ConfigurationError,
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


def main():

    state = None
    task_manager = None

    try:

        config = get_config()

        api_key = (
            config.openai_api_key
            .get_secret_value()
        )

        if (
            not api_key.strip()
            or api_key == "your_openai_api_key"
        ):

            raise ConfigurationError(
                "OpenAI API key is not configured."
            )

        # Initialize managers

        task_manager = TaskManager(config)

        workspace_manager = WorkspaceManager(
            config
        )

        token_manager = TokenManager(config)

        planner = TaskPlanner(config)

        print("=" * 55)
        print(f"{config.app_name} v{config.app_version}")
        print("Autonomous AI Website Coding Agent")
        print("=" * 55)

        instruction = input(
            "\nEnter your website instruction:\n> "
        )

        # Step 1: Initialize task

        state = task_manager.create_task(
            instruction
        )

        print("\n[INFO] Task initialized.")

        # Step 2: Initialize workspace

        workspace = (
            workspace_manager.create_workspace(
                state["project_id"]
            )
        )

        state["workspace_path"] = str(workspace)

        print("[INFO] Workspace created.")

        # Step 3: Initialize project tools

        tool_manager = ToolManager(
            workspace_manager=workspace_manager,
            project_id=state["project_id"],
        )

        # Step 4: Initialize Context Manager

        context_manager = ContextManager(
            token_manager=token_manager,
            tool_manager=tool_manager,
        )

        # Step 5: Generate website plan

        state["status"] = (
            task_manager.update_status(
                state["status"],
                "planning",
            )
        )

        print("[INFO] Generating website plan...")

        result = planner.create_plan(
            state["instruction"]
        )

        state["plan"] = result["plan"]

        state["total_input_tokens"] += (
            result["input_tokens"]
        )

        state["total_output_tokens"] += (
            result["output_tokens"]
        )

        state["total_tokens"] += (
            result["total_tokens"]
        )

        print("[INFO] Website plan generated.")

        print(
            f"[INFO] Planning estimated input: "
            f"{result['estimated_input_tokens']}"
        )

        # Step 6: Update task status

        state["status"] = (
            task_manager.update_status(
                state["status"],
                "running",
            )
        )

        # Step 7: Prepare coding context

        print("[INFO] Preparing coding context...")

        context = context_manager.prepare_context(
            state
        )

        state["estimated_input_tokens"] = (
            context["estimated_input_tokens"]
        )

        state["logs"].append(
            task_manager.create_log(
                level="INFO",
                message="Coding context prepared.",
            )
        )

        # Step 8: Display website plan

        plan = state["plan"]

        print("\n" + "=" * 55)
        print("WEBSITE PLAN")
        print("=" * 55)

        print(
            f"Project name: "
            f"{plan.project_name}"
        )

        print("\nPages:")

        for page in plan.pages:

            print(f" - {page}")

        print("\nImplementation steps:")

        for step in plan.steps:

            print(
                f" {step.step_id}. "
                f"{step.title}"
            )

        # Step 9: Display prepared messages

        print("\n" + "=" * 55)
        print("PREPARED CODING CONTEXT")
        print("=" * 55)

        for index, message in enumerate(
            context["messages"],
            start=1,
        ):

            message_tokens = (
                token_manager.count_message_tokens(
                    message
                )
            )

            print(
                f"\nMessage {index}: "
                f"{type(message).__name__}"
            )

            print(
                f"Estimated tokens: "
                f"{message_tokens}"
            )

            print(
                f"Preview: "
                f"{str(message.content)[:150]}..."
            )

        # Step 10: Display tool information

        print("\nAvailable tools:")

        for name in (
            tool_manager.get_tool_names()
        ):

            print(f" - {name}")

        tool_tokens = (
            token_manager.count_tools_tokens(
                tool_manager.get_tools()
            )
        )

        print(
            f"\nEstimated tool schema tokens: "
            f"{tool_tokens}"
        )

        # Step 11: Display token information

        print("\n" + "=" * 55)
        print("TOKEN INFORMATION")
        print("=" * 55)

        print(
            f"Actual planning input tokens: "
            f"{state['total_input_tokens']}"
        )

        print(
            f"Actual planning output tokens: "
            f"{state['total_output_tokens']}"
        )

        print(
            f"Actual total tokens used: "
            f"{state['total_tokens']}"
        )

        print(
            f"\nEstimated coding input tokens: "
            f"{context['estimated_input_tokens']}"
        )

        print(
            f"Maximum input tokens: "
            f"{context['max_input_tokens']}"
        )

        print(
            f"Remaining input budget: "
            f"{context['remaining_input_tokens']}"
        )

        print(
            f"Maximum output tokens: "
            f"{config.agent_max_output_tokens}"
        )

        print("\n[INFO] Context validation passed.")

        print(
            "[INFO] Ready for Coding Agent."
        )

    except ValidationError as error:

        print("Invalid configuration or data.")

        for item in error.errors(
            include_input=False
        ):

            print(
                f"{item['loc']}: "
                f"{item['msg']}"
            )

    except DevAgentError as error:

        if (
            state is not None
            and task_manager is not None
            and state["status"] in {
                "pending",
                "planning",
                "running",
            }
        ):

            state["status"] = (
                task_manager.update_status(
                    state["status"],
                    "failed",
                )
            )

            state["error"] = str(error)

        print(f"\n[ERROR] {error}")


if __name__ == "__main__":
    main()