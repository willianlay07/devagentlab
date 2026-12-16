from time import monotonic

from pydantic import ValidationError

from app.core.config import get_config

from app.core.exceptions import DevAgentError

from app.runtime.engine import AgentRuntime


def display_update(
    node_name: str,
    update: dict,
):

    print("\n" + "-" * 55)

    print(f"[NODE] {node_name}")

    if "iteration" in update:

        print(
            f"[AGENT] Iteration: "
            f"{update['iteration']}"
        )

    for log in update.get("logs", []):

        print(
            f"[{log['level']}] "
            f"{log['message']}"
        )

    if "plan" in update:

        plan = update["plan"]

        if plan is not None:

            print(
                f"\nProject: "
                f"{plan.project_name}"
            )

            print("\nImplementation plan:")

            for step in plan.steps:

                print(
                    f" {step.step_id}. "
                    f"{step.title}"
                )

    if "estimated_input_tokens" in update:

        print(
            f"[TOKENS] Estimated input: "
            f"{update['estimated_input_tokens']}"
        )

    if "total_input_tokens" in update:

        print(
            f"[TOKENS] Input: "
            f"{update['total_input_tokens']}"
        )

    if "total_output_tokens" in update:

        print(
            f"[TOKENS] Output: "
            f"{update['total_output_tokens']}"
        )

    if "generated_files" in update:

        print(
            f"[FILES] Generated files: "
            f"{len(update['generated_files'])}"
        )

    if "status" in update:

        print(
            f"[STATUS] {update['status']}"
        )


def main():

    try:

        config = get_config()

        runtime = AgentRuntime(
            config=config
        )

        print("=" * 55)
        print(f"{config.app_name} v{config.app_version}")
        print("Autonomous AI Website Coding Agent")
        print("=" * 55)

        print(
            f"Model: {config.openai_model}"
        )

        print(
            f"Input budget: "
            f"{config.agent_max_input_tokens:,}"
        )

        instruction = input(
            "\nEnter your website instruction:\n> "
        )

        started_at = monotonic()

        result = runtime.run(
            instruction=instruction,
            on_update=display_update,
        )

        elapsed = round(
            monotonic() - started_at,
            3,
        )

        print("\n" + "=" * 55)
        print("WEBSITE GENERATION RESULT")
        print("=" * 55)

        print(
            f"Task ID: "
            f"{result.get('task_id', '')}"
        )

        print(
            f"Project ID: "
            f"{result.get('project_id', '')}"
        )

        print(
            f"Status: "
            f"{result.get('status', 'unknown')}"
        )

        print(
            f"Iterations: "
            f"{result.get('iteration', 0)}"
        )

        print(
            f"Execution time: "
            f"{elapsed}s"
        )

        print("\nToken usage:")

        print(
            f" Input: "
            f"{result.get('total_input_tokens', 0):,}"
        )

        print(
            f" Output: "
            f"{result.get('total_output_tokens', 0):,}"
        )

        print(
            f" Total: "
            f"{result.get('total_tokens', 0):,}"
        )

        print("\nGenerated files:")

        for filename in result.get(
            "generated_files",
            [],
        ):

            print(f" - {filename}")

        print(
            f"\nWorkspace: "
            f"{result.get('workspace_path', '')}"
        )

        if result.get("status") == "completed":

            print("\nAgent summary:")

            print(
                result.get("final_answer", "")
            )

            print(
                "\n[SUCCESS] Website source "
                "generation completed."
            )

            print(
                "[INFO] Tailwind compilation and "
                "browser validation are not yet implemented."
            )

        else:

            print(
                f"\n[ERROR] "
                f"{result.get('error', '')}"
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