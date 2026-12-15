from pprint import pprint

from pydantic import ValidationError

from app.core.config import get_config

from app.core.exceptions import (
    DevAgentError,
    ConfigurationError,
)

from app.managers.task_manager import TaskManager

from app.managers.workspace_manager import (
    WorkspaceManager,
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

        task_manager = TaskManager(config)

        workspace_manager = WorkspaceManager(
            config
        )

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

        # Step 2: Create workspace

        workspace = (
            workspace_manager.create_workspace(
                state["project_id"]
            )
        )

        state["workspace_path"] = str(workspace)

        print("[INFO] Workspace created.")

        # Step 3: Change status to planning

        state["status"] = (
            task_manager.update_status(
                state["status"],
                "planning",
            )
        )

        state["logs"].append(
            task_manager.create_log(
                level="INFO",
                message="Website planning started.",
            )
        )

        print("[INFO] Generating website plan...")

        # Step 4: Invoke Task Planner

        result = planner.create_plan(
            state["instruction"]
        )

        # Step 5: Store plan in state

        state["plan"] = result["plan"]

        # Step 6: Record token usage

        state["total_input_tokens"] += (
            result["input_tokens"]
        )

        state["total_output_tokens"] += (
            result["output_tokens"]
        )

        state["total_tokens"] += (
            result["total_tokens"]
        )

        state["logs"].append(
            task_manager.create_log(
                level="INFO",
                message=(
                    "Website plan generated successfully."
                ),
            )
        )

        # Step 7: Ready for coding

        state["status"] = (
            task_manager.update_status(
                state["status"],
                "running",
            )
        )

        plan = state["plan"]

        print("\n" + "=" * 55)
        print("WEBSITE IMPLEMENTATION PLAN")
        print("=" * 55)

        print(
            f"\nProject Name: "
            f"{plan.project_name}"
        )

        print(
            f"Description: "
            f"{plan.description}"
        )

        print("\nWebsite Pages:")

        for page in plan.pages:

            print(f" - {page}")

        print("\nDesign Requirements:")

        for requirement in (
            plan.design_requirements
        ):

            print(f" - {requirement}")

        print("\nImplementation Steps:")

        for step in plan.steps:

            print(
                f"\nStep {step.step_id}: "
                f"{step.title}"
            )

            print(
                f"Description: "
                f"{step.description}"
            )

            print("Target Files:")

            for filename in step.target_files:

                print(f" - {filename}")

            print(f"Status: {step.status}")

        print("\n" + "=" * 55)
        print("EXECUTION INFORMATION")
        print("=" * 55)

        print(f"Task ID: {state['task_id']}")

        print(
            f"Project ID: "
            f"{state['project_id']}"
        )

        print(f"Status: {state['status']}")

        print(
            f"Input tokens: "
            f"{state['total_input_tokens']}"
        )

        print(
            f"Output tokens: "
            f"{state['total_output_tokens']}"
        )

        print(
            f"Total tokens: "
            f"{state['total_tokens']}"
        )

        elapsed = (
            task_manager.get_elapsed_seconds(
                state["started_at"]
            )
        )

        print(f"Elapsed time: {elapsed}s")

        print(
            f"Workspace: "
            f"{state['workspace_path']}"
        )

        print("\nExecution Logs:")

        pprint(state["logs"])

        print("\n[INFO] Website planning completed.")

        print("[INFO] Ready for Coding Agent.")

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