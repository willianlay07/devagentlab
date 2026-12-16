import argparse

from app.core.config import get_config

from app.core.exceptions import DevAgentError

from app.managers.workspace_manager import (
    WorkspaceManager,
)

from app.managers.execution_manager import (
    ExecutionManager,
)

from app.managers.browser_manager import (
    BrowserManager,
)

from app.managers.evaluation_manager import (
    EvaluationManager,
)

from app.managers.correction_manager import (
    CorrectionManager,
)


def main():

    parser = argparse.ArgumentParser(

        description=(
            "Automatically correct a "
            "DevAgent Lab website."
        ),

    )

    parser.add_argument(

        "project_id",

        help="Existing website project ID.",

    )

    parser.add_argument(

        "--instruction",

        default="",

        help=(
            "Optional original website "
            "generation instruction."
        ),

    )

    args = parser.parse_args()

    try:

        config = get_config()

        workspace_manager = WorkspaceManager(
            config
        )

        execution_manager = ExecutionManager(

            config=config,

            workspace_manager=workspace_manager,

        )

        browser_manager = BrowserManager(

            config=config,

            workspace_manager=workspace_manager,

        )

        evaluation_manager = EvaluationManager(

            config=config,

            workspace_manager=workspace_manager,

            execution_manager=execution_manager,

            browser_manager=browser_manager,

        )

        correction_manager = CorrectionManager(

            config=config,

            workspace_manager=workspace_manager,

            evaluation_manager=evaluation_manager,

        )

        print("=" * 65)

        print(
            "DEVAGENT LAB - AUTOMATIC WEBSITE CORRECTION"
        )

        print("=" * 65)

        print(
            f"\nProject ID: {args.project_id}"
        )

        print(
            f"Maximum attempts: "
            f"{config.correction_max_attempts}"
        )

        print(
            f"Iterations per attempt: "
            f"{config.correction_max_iterations}"
        )

        print(
            f"Correction timeout: "
            f"{config.correction_max_execution_seconds}s"
        )

        print(
            "\n[INFO] Evaluating and correcting website...",
            flush=True,
        )

        result = correction_manager.correct_website(

            project_id=args.project_id,

            original_instruction=args.instruction,

        )

        print("\n" + "=" * 65)

        print("CORRECTION HISTORY")

        print("=" * 65)

        if not result.attempts:

            print(
                "\nNo correction attempts executed."
            )

        for attempt in result.attempts:

            print("\n" + "-" * 65)

            print(
                f"Attempt: "
                f"{attempt.attempt_number}"
            )

            print(
                f"Status: {attempt.status}"
            )

            print(
                f"Score before: "
                f"{attempt.score_before}"
            )

            print(
                f"Score after: "
                f"{attempt.score_after}"
            )

            print(
                f"Errors before: "
                f"{attempt.errors_before}"
            )

            print(
                f"Errors after: "
                f"{attempt.errors_after}"
            )

            print(
                f"Iterations: "
                f"{attempt.iterations}"
            )

            print(
                f"Total tokens: "
                f"{attempt.total_tokens:,}"
            )

            print(
                f"Execution time: "
                f"{attempt.execution_seconds}s"
            )

            print("\nChanged files:")

            for filename in attempt.changed_files:

                print(f" - {filename}")

            if attempt.agent_summary:

                print(
                    f"\nAgent summary:\n"
                    f"{attempt.agent_summary}"
                )

            if attempt.error:

                print(
                    f"\nError: {attempt.error}"
                )

        print("\n" + "=" * 65)

        print("CORRECTION SUMMARY")

        print("=" * 65)

        print(
            f"Status: {result.status}"
        )

        print(
            f"Success: {result.success}"
        )

        print(
            f"Initial score: "
            f"{result.initial_score}/100"
        )

        if result.final_evaluation is not None:

            print(
                f"Final score: "
                f"{result.final_score}/100"
            )

            print(
                f"Score improvement: "
                f"{result.final_score - result.initial_score:+.2f}"
            )

        else:

            print(
                "Final score: unavailable"
            )

        print(
            f"Attempts used: "
            f"{result.attempts_used}"
        )

        print(
            f"Total iterations: "
            f"{result.total_iterations}"
        )

        print("\nCorrection token usage:")

        print(
            f" Input: "
            f"{result.total_input_tokens:,}"
        )

        print(
            f" Output: "
            f"{result.total_output_tokens:,}"
        )

        print(
            f" Total: "
            f"{result.total_tokens:,}"
        )

        print(
            f"\nExecution time: "
            f"{result.execution_seconds}s"
        )

        if result.report_path:

            print(
                f"\nReport: "
                f"{result.report_path}"
            )

        if result.error:

            print(
                f"\n[ERROR] {result.error}"
            )

        if result.success:

            if result.status == "already_passed":

                print(
                    "\n[SUCCESS] Website already "
                    "passed evaluation. "
                    "No correction required."
                )

            else:

                print(
                    "\n[SUCCESS] Website corrected "
                    "and passed technical evaluation."
                )

        else:

            print(
                "\n[ERROR] Website correction "
                "did not complete successfully."
            )

            raise SystemExit(1)

    except DevAgentError as error:

        print(f"\n[ERROR] {error}")

        raise SystemExit(1)


if __name__ == "__main__":

    main()