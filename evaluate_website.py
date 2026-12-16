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


def main():

    parser = argparse.ArgumentParser(
        description=(
            "Evaluate a generated DevAgent Lab website."
        )
    )

    parser.add_argument(

        "project_id",

        help="Generated website project ID.",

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

        print("=" * 65)

        print(
            "DEVAGENT LAB - WEBSITE EVALUATION"
        )

        print("=" * 65)

        print(
            f"\nProject ID: "
            f"{args.project_id}"
        )

        print(
            f"Passing score: "
            f"{config.evaluation_pass_score}"
        )

        print(
            "\n[INFO] Evaluating website..."
        )

        result = (
            evaluation_manager.evaluate_website(
                args.project_id
            )
        )

        print("\n" + "=" * 65)

        print("EVALUATION CHECKS")

        print("=" * 65)

        for check in result.checks:

            if check.skipped:

                status = "SKIPPED"

            elif check.passed:

                status = "PASSED"

            else:

                status = "FAILED"

            print(
                f"\n[{status}] {check.name}"
            )

            print(
                f"Score: "
                f"{check.score}/{check.max_score}"
            )

            print(check.details)

        print("\n" + "=" * 65)

        print("EVALUATION ISSUES")

        print("=" * 65)

        if not result.issues:

            print("\nNo recorded issues.")

        for index, issue in enumerate(

            result.issues,

            start=1,

        ):

            print(
                f"\n{index}. "
                f"[{issue.priority.upper()}] "
                f"{issue.category}"
            )

            print(
                f"Severity: {issue.severity}"
            )

            print(
                f"Message: {issue.message}"
            )

            if issue.page:

                print(
                    f"Page: {issue.page}"
                )

            if issue.viewport:

                print(
                    f"Viewport: {issue.viewport}"
                )

            if issue.target_file:

                print(
                    f"Target file: "
                    f"{issue.target_file}"
                )

            print(
                f"Correctable: "
                f"{issue.correctable}"
            )

            if issue.suggestion:

                print(
                    f"Suggestion: "
                    f"{issue.suggestion}"
                )

        print("\n" + "=" * 65)

        print("EVALUATION SUMMARY")

        print("=" * 65)

        print(
            f"Status: {result.status}"
        )

        print(
            f"Score: {result.score}/100"
        )

        print(
            f"Passed: {result.passed}"
        )

        print(
            f"Errors: {result.total_errors}"
        )

        print(
            f"Warnings: {result.total_warnings}"
        )

        print(
            f"Omitted issues: "
            f"{result.dropped_issue_count}"
        )

        print(
            f"Requires correction: "
            f"{result.requires_correction}"
        )

        print(
            f"Execution time: "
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

        if result.passed:

            print(
                "\n[SUCCESS] Website passed "
                "technical evaluation."
            )

        elif result.requires_correction:

            print(
                "\n[INFO] Website requires "
                "source code correction."
            )

            raise SystemExit(1)

        else:

            print(
                "\n[ERROR] Website evaluation "
                "could not pass."
            )

            raise SystemExit(2)

    except DevAgentError as error:

        print(f"\n[ERROR] {error}")

        raise SystemExit(2)


if __name__ == "__main__":

    main()