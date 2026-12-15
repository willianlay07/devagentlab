import json

from langchain_core.messages import ToolMessage

from pydantic import ValidationError

from app.core.config import get_config

from app.core.exceptions import (
    DevAgentError,
    ConfigurationError,
    CodingAgentError,
    ExecutionLimitExceededError,
    ExecutionTimeoutError,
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

from app.agents.coding_agent import CodingAgent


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

        # ----------------------------------
        # Initialize managers
        # ----------------------------------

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

        # ----------------------------------
        # Step 1: Initialize task
        # ----------------------------------

        state = task_manager.create_task(
            instruction
        )

        print("\n[INFO] Task initialized.")

        # ----------------------------------
        # Step 2: Create workspace
        # ----------------------------------

        workspace = (
            workspace_manager.create_workspace(
                state["project_id"]
            )
        )

        state["workspace_path"] = str(workspace)

        print("[INFO] Workspace created.")

        # ----------------------------------
        # Step 3: Initialize project tools
        # ----------------------------------

        tool_manager = ToolManager(
            workspace_manager=workspace_manager,
            project_id=state["project_id"],
        )

        context_manager = ContextManager(
            token_manager=token_manager,
            tool_manager=tool_manager,
        )

        coding_agent = CodingAgent(
            config=config,
            context_manager=context_manager,
            token_manager=token_manager,
            tool_manager=tool_manager,
        )

        # ----------------------------------
        # Step 4: Generate website plan
        # ----------------------------------

        state["status"] = (
            task_manager.update_status(
                state["status"],
                "planning",
            )
        )

        print("[INFO] Generating website plan...")

        planning_result = planner.create_plan(
            state["instruction"]
        )

        state["plan"] = planning_result["plan"]

        state["total_input_tokens"] += (
            planning_result["input_tokens"]
        )

        state["total_output_tokens"] += (
            planning_result["output_tokens"]
        )

        state["total_tokens"] += (
            planning_result["total_tokens"]
        )

        print("[INFO] Website plan generated.")

        print(
            f"\nProject: "
            f"{state['plan'].project_name}"
        )

        print("\nImplementation plan:")

        for step in state["plan"].steps:

            print(
                f" {step.step_id}. "
                f"{step.title}"
            )

        # ----------------------------------
        # Step 5: Start coding
        # ----------------------------------

        state["status"] = (
            task_manager.update_status(
                state["status"],
                "running",
            )
        )

        print("\n[INFO] Starting coding agent...")

        # ----------------------------------
        # Temporary agent execution loop
        # ----------------------------------

        while state["status"] == "running":

            # Check iteration limit.

            if (
                state["iteration"]
                >= state["max_iterations"]
            ):

                raise ExecutionLimitExceededError(
                    "Maximum agent iterations reached."
                )

            # Check elapsed execution time.

            elapsed = (
                task_manager.get_elapsed_seconds(
                    state["started_at"]
                )
            )

            if (
                elapsed
                >= config.agent_max_execution_seconds
            ):

                raise ExecutionTimeoutError(
                    "Maximum execution time reached."
                )

            state["iteration"] += 1

            print("\n" + "-" * 55)

            print(
                f"[AGENT] Iteration "
                f"{state['iteration']}/"
                f"{state['max_iterations']}"
            )

            # Invoke the Coding Agent.

            result = coding_agent.invoke(state)

            # Record estimated input tokens.

            state["estimated_input_tokens"] = (
                result["estimated_input_tokens"]
            )

            # Record actual token usage.

            state["total_input_tokens"] += (
                result["input_tokens"]
            )

            state["total_output_tokens"] += (
                result["output_tokens"]
            )

            state["total_tokens"] += (
                result["total_tokens"]
            )

            # Preserve the original AIMessage.

            state["messages"].append(
                result["message"]
            )

            print(
                f"[TOKENS] Input: "
                f"{result['input_tokens']}"
            )

            print(
                f"[TOKENS] Output: "
                f"{result['output_tokens']}"
            )

            print(
                f"[TOKENS] Task total: "
                f"{state['total_tokens']}"
            )

            # Check timeout again after model call.

            if (
                task_manager.get_elapsed_seconds(
                    state["started_at"]
                )
                >= config.agent_max_execution_seconds
            ):

                raise ExecutionTimeoutError(
                    "Maximum execution time reached."
                )

            # ----------------------------------
            # Step 6: Execute requested tools
            # ----------------------------------

            if result["has_tool_calls"]:

                for tool_call in result["tool_calls"]:

                    tool_name = tool_call["name"]

                    arguments = tool_call["args"]

                    tool_call_id = tool_call["id"]

                    if not tool_call_id:

                        raise CodingAgentError(
                            "Missing tool call ID."
                        )

                    print(f"\n[TOOL] {tool_name}")

                    if "path" in arguments:

                        print(
                            f"[FILE] "
                            f"{arguments['path']}"
                        )

                    tool_result = (
                        tool_manager.execute_tool(
                            name=tool_name,
                            arguments=arguments,
                        )
                    )

                    if tool_result["success"]:

                        print(
                            "[SUCCESS] "
                            "Tool executed successfully."
                        )

                    else:

                        print(
                            f"[TOOL ERROR] "
                            f"{tool_result['error']}"
                        )

                    # Convert result into ToolMessage.

                    tool_message = ToolMessage(
                        content=json.dumps(
                            tool_result,
                            ensure_ascii=False,
                        ),
                        tool_call_id=tool_call_id,
                        name=tool_name,
                    )

                    state["messages"].append(
                        tool_message
                    )

                    state["logs"].append(
                        task_manager.create_log(
                            level=(
                                "TOOL"
                                if tool_result["success"]
                                else "WARNING"
                            ),
                            message=(
                                f"Executed tool: "
                                f"{tool_name}"
                            ),
                        )
                    )

                # Refresh generated file list.

                state["generated_files"] = (
                    workspace_manager.list_files(
                        state["project_id"]
                    )
                )

                # Continue to next iteration.

                continue

            # ----------------------------------
            # Step 7: Verify required files
            # ----------------------------------

            state["generated_files"] = (
                workspace_manager.list_files(
                    state["project_id"]
                )
            )

            required_files = {
                filename
                for step in state["plan"].steps
                for filename in step.target_files
            }

            required_files.update(
                state["plan"].pages
            )

            required_files.update({
                "index.html",
                "assets/css/input.css",
                "README.md",
            })

            existing_files = set(
                state["generated_files"]
            )

            missing_files = (
                required_files - existing_files
            )

            if missing_files:

                raise CodingAgentError(
                    "Coding agent stopped before "
                    "creating required files: "
                    + ", ".join(sorted(missing_files))
                )

            empty_files = []

            for filename in sorted(required_files):

                path = (
                    workspace_manager.resolve_file_path(
                        state["project_id"],
                        filename,
                    )
                )

                if path.stat().st_size == 0:

                    empty_files.append(filename)

            if empty_files:

                raise CodingAgentError(
                    "Required files are empty: "
                    + ", ".join(empty_files)
                )

            # ----------------------------------
            # Step 8: Finalize task
            # ----------------------------------

            response = result["message"]

            # Responses API may return content blocks
            # instead of a plain text string.

            if isinstance(response.content, str):

                final_answer = response.content

            else:

                final_answer = "\n".join(
                    block.get("text", "")
                    for block in response.content
                    if isinstance(block, dict)
                    and block.get("type") == "text"
                )

            state["final_answer"] = (
                final_answer.strip()
                or "Website source generation completed."
            )

            state["status"] = (
                task_manager.update_status(
                    state["status"],
                    "completed",
                )
            )

        # ----------------------------------
        # Step 9: Display final result
        # ----------------------------------

        print("\n" + "=" * 55)
        print("WEBSITE GENERATION RESULT")
        print("=" * 55)

        print(f"Task ID: {state['task_id']}")

        print(f"Project ID: {state['project_id']}")

        print(f"Status: {state['status']}")

        print(f"Iterations: {state['iteration']}")

        print(
            f"\nTotal input tokens: "
            f"{state['total_input_tokens']}"
        )

        print(
            f"Total output tokens: "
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

        print(f"Execution time: {elapsed}s")

        print("\nGenerated files:")

        for filename in state["generated_files"]:

            print(f" - {filename}")

        print(
            f"\nWorkspace: "
            f"{state['workspace_path']}"
        )

        print("\nAgent summary:")

        print(state["final_answer"])

        print(
            "\n[INFO] Source files generated."
        )

        print(
            "[INFO] Tailwind compilation and "
            "browser validation are not yet implemented."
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

        if state is not None:

            print(f"Status: {state['status']}")

            print(
                f"Iterations: "
                f"{state['iteration']}"
            )

            print(
                f"Total tokens recorded: "
                f"{state['total_tokens']}"
            )

            print(
                f"Workspace: "
                f"{state['workspace_path']}"
            )


if __name__ == "__main__":
    main()