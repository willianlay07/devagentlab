import argparse

from time import monotonic

from pydantic import ValidationError

from app.core.config import get_config

from app.core.exceptions import DevAgentError

from app.runtime.engine import AgentRuntime


def display_update(
    node_name: str,
    update: dict,
):

    print("\n" + "-" * 60)

    print(f"[NODE] {node_name}")

    # -----------------------------------------
    # Agent iteration
    # -----------------------------------------

    if "iteration" in update:

        print(
            f"[AGENT] Iteration: "
            f"{update['iteration']}"
        )

    # -----------------------------------------
    # Execution logs
    # -----------------------------------------

    for log in update.get("logs", []):

        print(
            f"[{log['level']}] "
            f"{log['message']}"
        )

    # -----------------------------------------
    # Website implementation plan
    # -----------------------------------------

    plan = update.get("plan")

    if plan is not None:

        print(
            f"\nProject: {plan.project_name}"
        )

        print("\nImplementation plan:")

        for step in plan.steps:

            print(
                f" {step.step_id}. "
                f"{step.title}"
            )

    # -----------------------------------------
    # Current model invocation
    # -----------------------------------------

    if "estimated_input_tokens" in update:

        print(
            f"[TOKENS] Estimated input: "
            f"{update['estimated_input_tokens']:,}"
        )

    if node_name in {
        "plan_website",
        "invoke_coding_agent",
    }:

        if "total_input_tokens" in update:

            print(
                f"[TOKENS] Input: "
                f"{update['total_input_tokens']:,}"
            )

        if "total_output_tokens" in update:

            print(
                f"[TOKENS] Output: "
                f"{update['total_output_tokens']:,}"
            )

        if "total_tokens" in update:

            print(
                f"[TOKENS] Current invocation: "
                f"{update['total_tokens']:,}"
            )

    # -----------------------------------------
    # Generated files
    # -----------------------------------------

    if "generated_files" in update:

        print(
            f"[FILES] Generated files: "
            f"{len(update['generated_files'])}"
        )

    # -----------------------------------------
    # Website evaluation
    # -----------------------------------------

    evaluation = update.get(
        "evaluation_result"
    )

    if evaluation is not None:

        print(
            f"[EVALUATION] Status: "
            f"{evaluation.status}"
        )

        print(
            f"[EVALUATION] Score: "
            f"{evaluation.score:.1f}/100"
        )

        print(
            f"[EVALUATION] Errors: "
            f"{evaluation.total_errors}"
        )

        print(
            f"[EVALUATION] Warnings: "
            f"{evaluation.total_warnings}"
        )

    # -----------------------------------------
    # Automatic correction
    # -----------------------------------------

    correction = update.get(
        "correction_result"
    )

    if correction is not None:

        print(
            f"[CORRECTION] Status: "
            f"{correction.status}"
        )

        print(
            f"[CORRECTION] Attempts: "
            f"{correction.attempts_used}"
        )

    # -----------------------------------------
    # Website modification
    # -----------------------------------------

    modification = update.get(
        "modification_result"
    )

    if modification is not None:

        print(
            f"[MODIFICATION] Status: "
            f"{modification.status}"
        )

        print(
            f"[MODIFICATION] Changed files: "
            f"{len(modification.changed_files)}"
        )

        if modification.rolled_back:

            print(
                "[ROLLBACK] Original website restored."
            )

    # -----------------------------------------
    # Centralized usage
    # -----------------------------------------

    usage = update.get("usage")

    if usage is not None:

        print(
            f"[USAGE] Status: "
            f"{usage.status}"
        )

        print(
            f"[USAGE] Cumulative tokens: "
            f"{usage.total_tokens:,}"
        )

    # -----------------------------------------
    # Task status
    # -----------------------------------------

    if "status" in update:

        print(
            f"[STATUS] {update['status']}"
        )

# -----------------------------------------
# Display final task result
# -----------------------------------------

def display_result(
    result: dict,
    elapsed: float,
):

    print("\n" + "=" * 60)

    print("WEBSITE TASK RESULT")

    print("=" * 60)

    # -----------------------------------------
    # Task information
    # -----------------------------------------

    print(
        f"Task ID: "
        f"{result.get('task_id', '')}"
    )

    print(
        f"Project ID: "
        f"{result.get('project_id', '')}"
    )

    print(
        f"Task type: "
        f"{result.get('task_type', 'unknown')}"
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
        f"{elapsed:.3f}s"
    )

    # -----------------------------------------
    # Token usage
    # -----------------------------------------

    print("\nTOKEN USAGE")
    print("-" * 60)

    print(
        f"Input tokens: "
        f"{result.get('total_input_tokens', 0):,}"
    )

    print(
        f"Output tokens: "
        f"{result.get('total_output_tokens', 0):,}"
    )

    print(
        f"Total tokens: "
        f"{result.get('total_tokens', 0):,}"
    )

    # -----------------------------------------
    # Website evaluation
    # -----------------------------------------

    evaluation = result.get(
        "evaluation_result"
    )

    if evaluation is not None:

        print("\nWEBSITE EVALUATION")
        print("-" * 60)

        print(
            f"Evaluation status: "
            f"{evaluation.status}"
        )

        print(
            f"Evaluation score: "
            f"{evaluation.score:.1f}/100"
        )

        print(
            f"Errors: "
            f"{evaluation.total_errors}"
        )

        print(
            f"Warnings: "
            f"{evaluation.total_warnings}"
        )

        print(
            f"Report: "
            f"{evaluation.report_path or 'Not available'}"
        )

    # -----------------------------------------
    # Automatic correction
    # -----------------------------------------

    correction = result.get(
        "correction_result"
    )

    if correction is not None:

        print("\nAUTOMATIC CORRECTION")
        print("-" * 60)

        print(
            f"Correction status: "
            f"{correction.status}"
        )

        print(
            f"Attempts: "
            f"{correction.attempts_used}"
        )

        print(
            f"Initial score: "
            f"{correction.initial_score:.1f}"
        )

        print(
            f"Final score: "
            f"{correction.final_score:.1f}"
        )

        print(
            f"Report: "
            f"{correction.report_path or 'Not available'}"
        )

    # -----------------------------------------
    # Website modification
    # -----------------------------------------

    modification = result.get(
        "modification_result"
    )

    if modification is not None:

        print("\nWEBSITE MODIFICATION")
        print("-" * 60)

        print(
            f"Modification status: "
            f"{modification.status}"
        )

        print(
            f"Changed files: "
            f"{len(modification.changed_files)}"
        )

        for filename in modification.changed_files:

            print(f" - {filename}")

        print(
            "Rollback: "
            + (
                "Yes"
                if modification.rolled_back
                else "No"
            )
        )

        if modification.rolled_back:

            print(
                "The previous website "
                "has been restored."
            )

        if modification.rollback_error:

            print(
                f"[ERROR] "
                f"{modification.rollback_error}"
            )

        print(
            f"Report: "
            f"{modification.report_path or 'Not available'}"
        )

    # -----------------------------------------
    # Centralized usage report
    # -----------------------------------------

    usage = result.get("usage")

    if usage is not None:

        print("\nTASK USAGE REPORT")
        print("-" * 60)

        print(
            f"Usage status: "
            f"{usage.status}"
        )

        print(
            f"Model: "
            f"{usage.model}"
        )

        print(
            f"Model calls: "
            f"{usage.model_calls}"
        )

        print(
            f"Failed model calls: "
            f"{usage.failed_model_calls}"
        )

        print(
            f"Unknown usage calls: "
            f"{usage.unknown_usage_calls}"
        )

        print(
            f"Task token budget: "
            f"{usage.max_task_tokens:,}"
        )

        print(
            f"Remaining tokens: "
            f"{usage.remaining_tokens:,}"
        )

        print(
            "Budget exceeded: "
            + (
                "Yes"
                if usage.budget_exceeded
                else "No"
            )
        )

        # Estimated API cost.

        if usage.estimated_cost_usd is not None:

            print(
                f"Estimated cost: "
                f"${usage.estimated_cost_usd:.6f}"
            )

        else:

            print(
                "Estimated cost: Unavailable"
            )

        if usage.cost_limit_enabled:

            print(
                f"Cost budget: "
                f"${usage.max_task_cost_usd:.6f}"
            )

            if usage.remaining_cost_usd is not None:

                print(
                    f"Remaining cost budget: "
                    f"${usage.remaining_cost_usd:.6f}"
                )

        print(
            f"Tracked execution time: "
            f"{usage.execution_seconds:.3f}s"
        )

        # Stage usage breakdown.

        print("\nUSAGE BY STAGE")
        print("-" * 60)

        print(
            f"{'Stage':<16}"
            f"{'Calls':>7}"
            f"{'Failed':>8}"
            f"{'Tokens':>12}"
            f"{'Time':>12}"
        )

        print("-" * 60)

        for stage in usage.stages:

            print(
                f"{stage.stage:<16}"
                f"{stage.calls:>7}"
                f"{stage.failed_calls:>8}"
                f"{stage.total_tokens:>12,}"
                f"{stage.execution_seconds:>11.2f}s"
            )

        print("-" * 60)

        print(
            "Note: Evaluation time includes "
            "build and browser execution."
        )

        print(
            f"\nUsage report: "
            f"{usage.report_path or 'Not available'}"
        )

    # -----------------------------------------
    # Generated files and workspace
    # -----------------------------------------

    print("\nGENERATED FILES")
    print("-" * 60)

    for filename in result.get(
        "generated_files",
        [],
    ):

        print(f" - {filename}")

    print(
        f"\nWorkspace: "
        f"{result.get('workspace_path', '')}"
    )

    # -----------------------------------------
    # Final task outcome
    # -----------------------------------------

    if result.get("status") == "completed":

        print("\nAGENT SUMMARY")
        print("-" * 60)

        print(
            result.get("final_answer", "")
        )

        print(
            "\n[SUCCESS] Website task "
            "completed and validated."
        )

    else:

        print(
            "\n[ERROR] "
            + (
                result.get("error")
                or "Website task did not complete."
            )
        )

    print("=" * 60)


# -----------------------------------------
# Terminal application entry point
# -----------------------------------------

def main(
    argv: list[str] | None = None,
) -> int:

    parser = argparse.ArgumentParser(

        description=(
            "DevAgent Lab — "
            "Autonomous AI Website Coding Agent"
        ),

    )

    parser.add_argument(

        "--instruction",

        type=str,

        help=(
            "Website generation or "
            "modification instruction"
        ),

    )

    parser.add_argument(

        "--project",

        type=str,

        help="Existing project ID to modify",

    )

    parser.add_argument(

        "--original-instruction",

        type=str,

        default="",

        help="Original website requirements",

    )

    args = parser.parse_args(argv)

    try:

        config = get_config()

        runtime = AgentRuntime(
            config=config
        )

        # -------------------------------------
        # Display application information
        # -------------------------------------

        print("=" * 60)

        print(
            f"{config.app_name} "
            f"v{config.app_version}"
        )

        print(
            "Autonomous AI Website Coding Agent"
        )

        print("=" * 60)

        print(
            f"Model: "
            f"{config.openai_model}"
        )

        print(
            f"Context input budget: "
            f"{config.agent_max_input_tokens:,}"
        )

        print(
            f"Cumulative task token budget: "
            f"{config.usage_max_task_tokens:,}"
        )

        # -------------------------------------
        # Determine execution mode
        # -------------------------------------

        if args.project is not None:

            print(
                "\nMode: Website Modification"
            )

            print(
                f"Project ID: {args.project}"
            )

        else:

            print(
                "\nMode: Website Generation"
            )

        # -------------------------------------
        # Collect user instruction
        # -------------------------------------

        instruction = args.instruction

        if instruction is None:

            if args.project is not None:

                prompt = (
                    "\nEnter your modification "
                    "instruction:\n> "
                )

            else:

                prompt = (
                    "\nEnter your website "
                    "instruction:\n> "
                )

            instruction = input(prompt)

        # -------------------------------------
        # Execute integrated runtime
        # -------------------------------------

        started_at = monotonic()

        result = runtime.run(

            instruction=instruction,

            on_update=display_update,

            project_id=args.project,

            original_instruction=(
                args.original_instruction
            ),

        )

        elapsed = (
            monotonic() - started_at
        )

        # -------------------------------------
        # Display execution result
        # -------------------------------------

        display_result(
            result=result,
            elapsed=elapsed,
        )

        return (
            0
            if result.get("status") == "completed"
            else 1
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

        return 1

    except DevAgentError as error:

        print(f"\n[ERROR] {error}")

        return 1

    except KeyboardInterrupt:

        print(
            "\n[INFO] Execution interrupted."
        )

        return 130

    except EOFError:

        print(
            "\n[ERROR] Input was not provided."
        )

        return 1


if __name__ == "__main__":
    raise SystemExit(main())