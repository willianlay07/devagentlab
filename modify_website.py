import argparse

from app.core.config import get_config

from app.core.exceptions import DevAgentError

from app.managers.workspace_manager import WorkspaceManager
from app.managers.execution_manager import ExecutionManager
from app.managers.browser_manager import BrowserManager
from app.managers.evaluation_manager import EvaluationManager
from app.managers.correction_manager import CorrectionManager
from app.managers.modification_manager import ModificationManager


def main():

    parser = argparse.ArgumentParser(
        description=(
            "Modify an existing DevAgent Lab website."
        )
    )

    parser.add_argument(
        "project_id",
        help="Existing website project ID.",
    )

    parser.add_argument(
        "--instruction",
        help="Website modification instruction.",
    )

    parser.add_argument(
        "--original-instruction",
        default="",
        help="Optional original website instruction.",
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

        modification_manager = ModificationManager(
            config=config,
            workspace_manager=workspace_manager,
            evaluation_manager=evaluation_manager,
            correction_manager=correction_manager,
        )

        print("=" * 65)
        print("DEVAGENT LAB - WEBSITE MODIFICATION")
        print("=" * 65)

        print(f"\nProject ID: {args.project_id}")

        instruction = args.instruction

        if instruction is None:

            instruction = input(
                "\nEnter follow-up instruction:\n> "
            )

        print("\n[INFO] Evaluating existing website...")
        print("[INFO] Starting modification workflow...")

        result = modification_manager.modify_website(
            project_id=args.project_id,
            instruction=instruction,
            original_instruction=(
                args.original_instruction
            ),
        )

        print("\n" + "=" * 65)
        print("MODIFICATION RESULT")
        print("=" * 65)

        print(f"Status: {result.status}")
        print(f"Success: {result.success}")
        print(f"Iterations: {result.iterations}")

        print(
            f"Execution time: "
            f"{result.execution_seconds}s"
        )

        if result.initial_evaluation:

            print(
                f"Initial score: "
                f"{result.initial_evaluation.score}/100"
            )

        if result.final_evaluation:

            print(
                f"Final website score: "
                f"{result.final_evaluation.score}/100"
            )

        print("\nToken usage:")

        print(
            f" Modification input: "
            f"{result.input_tokens:,}"
        )

        print(
            f" Modification output: "
            f"{result.output_tokens:,}"
        )

        print(
            f" Modification total: "
            f"{result.total_tokens:,}"
        )

        print(
            f" Correction total: "
            f"{result.correction_total_tokens:,}"
        )

        print(
            f" Combined total: "
            f"{result.combined_total_tokens:,}"
        )

        print("\nChanged files:")

        if not result.changed_files:

            print(" None")

        for filename in result.changed_files:

            print(f" - {filename}")

        print(
            f"\nRolled back: {result.rolled_back}"
        )

        if result.agent_summary:

            print("\nAgent summary:")
            print(result.agent_summary)

        if result.report_path:

            print(f"\nReport: {result.report_path}")

        if result.error:

            print(f"\n[INFO] {result.error}")

        if result.rollback_error:

            print(
                f"\n[ERROR] {result.rollback_error}"
            )

        if result.success:

            print(
                "\n[SUCCESS] Website modification "
                "completed successfully."
            )

        else:

            print(
                "\n[ERROR] Website modification "
                "did not complete successfully."
            )

            raise SystemExit(1)

    except DevAgentError as error:

        print(f"\n[ERROR] {error}")

        raise SystemExit(1)


if __name__ == "__main__":

    main()