import argparse

from app.core.config import get_config

from app.core.exceptions import DevAgentError

from app.managers.workspace_manager import (
    WorkspaceManager,
)

from app.managers.browser_manager import (
    BrowserManager,
)


def main():

    parser = argparse.ArgumentParser(
        description=(
            "Validate a generated DevAgent Lab website."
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

        browser_manager = BrowserManager(

            config=config,

            workspace_manager=workspace_manager,

        )

        print("=" * 65)

        print(
            "DEVAGENT LAB - BROWSER VALIDATION"
        )

        print("=" * 65)

        print(
            f"\nProject ID: "
            f"{args.project_id}"
        )

        print(
            f"Headless mode: "
            f"{config.browser_headless}"
        )

        print(
            f"Desktop viewport: "
            f"{config.browser_desktop_width}x"
            f"{config.browser_desktop_height}"
        )

        print(
            f"Mobile viewport: "
            f"{config.browser_mobile_width}x"
            f"{config.browser_mobile_height}"
        )

        print(
            "\n[INFO] Starting browser validation..."
        )

        result = browser_manager.validate_website(
            args.project_id
        )

        for page_result in result.page_results:

            print("\n" + "-" * 65)

            print(
                f"Page: {page_result.page}"
            )

            print(
                f"Viewport: {page_result.viewport}"
            )

            print(
                f"Status: "
                f"{'PASSED' if page_result.success else 'FAILED'}"
            )

            print(
                f"HTTP status: "
                f"{page_result.status_code}"
            )

            print(
                f"Title: "
                f"{page_result.title}"
            )

            print(
                f"Stylesheet loaded: "
                f"{page_result.stylesheet_loaded}"
            )

            print(
                f"Horizontal overflow: "
                f"{page_result.horizontal_overflow}"
            )

            print(
                f"Execution time: "
                f"{page_result.execution_seconds}s"
            )

            if page_result.screenshot_path:

                print(
                    f"Screenshot: "
                    f"{page_result.screenshot_path}"
                )

            for issue in page_result.issues:

                print(

                    f"[{issue.severity.upper()}] "

                    f"{issue.category}: "

                    f"{issue.message}"

                )

                if issue.url:

                    print(
                        f" URL: {issue.url}"
                    )

            if page_result.dropped_issue_count:

                print(
                    "[WARNING] Additional issues omitted: "
                    f"{page_result.dropped_issue_count}"
                )

        print("\n" + "=" * 65)

        print("BROWSER VALIDATION SUMMARY")

        print("=" * 65)

        print(
            f"Status: "
            f"{'SUCCESS' if result.success else 'FAILED'}"
        )

        print(
            f"Total pages: "
            f"{result.total_pages}"
        )

        print(
            f"Total checks: "
            f"{result.total_checks}"
        )

        print(
            f"Passed checks: "
            f"{result.passed_checks}"
        )

        print(
            f"Failed checks: "
            f"{result.failed_checks}"
        )

        print(
            f"Recorded errors: "
            f"{result.total_errors}"
        )

        print(
            f"Recorded warnings: "
            f"{result.total_warnings}"
        )

        print(
            f"Execution time: "
            f"{result.execution_seconds}s"
        )

        if result.artifact_directory:

            print(
                f"\nArtifacts: "
                f"{result.artifact_directory}"
            )

        if result.error:

            print(
                f"\n[ERROR] {result.error}"
            )

        if result.success:

            print(
                "\n[SUCCESS] Browser validation passed."
            )

        else:

            print(
                "\n[ERROR] Browser validation failed."
            )

            raise SystemExit(1)

    except DevAgentError as error:

        print(
            f"\n[ERROR] {error}"
        )

        raise SystemExit(1)


if __name__ == "__main__":

    main()