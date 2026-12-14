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


def main():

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

        print("=" * 55)
        print(f"{config.app_name} v{config.app_version}")
        print("Autonomous AI Website Coding Agent")
        print("=" * 55)

        instruction = input(
            "\nEnter your website instruction:\n> "
        )

        # Step 1: Create task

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

        state["logs"].append(
            task_manager.create_log(
                level="INFO",
                message="Project workspace created.",
            )
        )

        print("[INFO] Workspace created.")

        # Step 3: Update task status

        state["status"] = (
            task_manager.update_status(
                state["status"],
                "planning",
            )
        )

        state["logs"].append(
            task_manager.create_log(
                level="INFO",
                message="Task is ready for planning.",
            )
        )

        # Step 4: List existing files

        state["generated_files"] = (
            workspace_manager.list_files(
                state["project_id"]
            )
        )

        # Step 5: Display result

        print("\n" + "=" * 55)
        print("TASK INFORMATION")
        print("=" * 55)

        print(f"Task ID: {state['task_id']}")

        print(
            f"Project ID: "
            f"{state['project_id']}"
        )

        print(
            f"Instruction: "
            f"{state['instruction']}"
        )

        print(f"Status: {state['status']}")

        print(
            f"Workspace: "
            f"{state['workspace_path']}"
        )

        print(
            f"Generated files: "
            f"{state['generated_files']}"
        )

        print(
            f"Max iterations: "
            f"{state['max_iterations']}"
        )

        print("\nExecution logs:")

        pprint(state["logs"])

        print("\n[INFO] Task setup completed.")

        print(
            "[INFO] Ready for Task Planner."
        )

    except ValidationError as error:

        print("Invalid configuration.")

        for item in error.errors(
            include_input=False
        ):

            print(
                f"{item['loc']}: "
                f"{item['msg']}"
            )

    except DevAgentError as error:

        print(f"\n[ERROR] {error}")


if __name__ == "__main__":
    main()