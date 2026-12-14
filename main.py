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

from app.managers.tool_manager import ToolManager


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

        # Step 1: Initialize task

        state = task_manager.create_task(
            instruction
        )

        # Step 2: Create workspace

        workspace = (
            workspace_manager.create_workspace(
                state["project_id"]
            )
        )

        state["workspace_path"] = str(workspace)

        state["status"] = (
            task_manager.update_status(
                state["status"],
                "planning",
            )
        )

        # Step 3: Initialize Tool Manager

        tool_manager = ToolManager(
            workspace_manager=workspace_manager,
            project_id=state["project_id"],
        )

        print("\nAvailable tools:")

        pprint(
            tool_manager.get_tool_names()
        )

        # Step 4: Create file

        html_content = """<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport"
          content="width=device-width, initial-scale=1.0">
    <title>DevAgent Lab</title>
</head>
<body>
    <h1>Hello from DevAgent Lab</h1>
</body>
</html>
"""

        result = tool_manager.execute_tool(
            name="create_file",
            arguments={
                "path": "index.html",
                "content": html_content,
            },
        )

        print("\nCreate file result:")

        pprint(result)

        # Step 5: Read file

        result = tool_manager.execute_tool(
            name="read_file",
            arguments={
                "path": "index.html",
            },
        )

        print("\nRead file result:")

        pprint(result)

        # Step 6: Update file

        updated_content = html_content.replace(
            "Hello from DevAgent Lab",
            "Welcome to my personal website",
        )

        result = tool_manager.execute_tool(
            name="update_file",
            arguments={
                "path": "index.html",
                "content": updated_content,
            },
        )

        print("\nUpdate file result:")

        pprint(result)

        # Step 7: List files

        result = tool_manager.execute_tool(
            name="list_files",
            arguments={},
        )

        print("\nList files result:")

        pprint(result)

        if result["success"]:

            state["generated_files"] = (
                result["result"]
            )

        # Step 8: Test blocked file access

        result = tool_manager.execute_tool(
            name="read_file",
            arguments={
                "path": "../../.env",
            },
        )

        print("\nSecurity validation result:")

        pprint(result)

        print("\n" + "=" * 55)

        print(f"Task ID: {state['task_id']}")

        print(f"Project ID: {state['project_id']}")

        print(f"Status: {state['status']}")

        print(f"Workspace: {state['workspace_path']}")

        print(f"Files: {state['generated_files']}")

        print("=" * 55)

        print("Tool Manager demonstration finished.")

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