from app.core.config import get_config

from app.core.exceptions import DevAgentError

from app.managers.workspace_manager import (
    WorkspaceManager,
)

from app.managers.execution_manager import (
    ExecutionManager,
)


def main():

    try:

        config = get_config()

        workspace_manager = WorkspaceManager(
            config
        )

        execution_manager = ExecutionManager(

            config=config,

            workspace_manager=workspace_manager,

        )

        print("=" * 60)

        print("DEVAGENT LAB - BUILD ENVIRONMENT")

        print("=" * 60)

        print(
            f"\nBuild directory: "
            f"{config.build_environment_path}"
        )

        print(
            f"Tailwind CLI: "
            f"{config.tailwind_cli_path}"
        )

        print(
            f"Build timeout: "
            f"{config.build_max_execution_seconds}s"
        )

        print("\n[INFO] Checking environment...")

        results = (
            execution_manager.check_environment()
        )

        all_passed = True

        for name, result in results.items():

            print("\n" + "-" * 60)

            print(f"Component: {name}")

            print(
                f"Status: "
                f"{'PASSED' if result.success else 'FAILED'}"
            )

            print(
                f"Exit code: "
                f"{result.exit_code}"
            )

            print(
                f"Execution time: "
                f"{result.execution_seconds}s"
            )

            if result.stdout:

                print("\nOutput:")

                print(result.stdout)

            if result.stderr:

                print("\nDiagnostics:")

                print(result.stderr)

            if result.error:

                print(
                    f"\nError: {result.error}"
                )

            if not result.success:

                all_passed = False

        print("\n" + "=" * 60)

        if all_passed:

            print(
                "[SUCCESS] Build environment "
                "is ready."
            )

        else:

            print(
                "[ERROR] Build environment "
                "validation failed."
            )

            raise SystemExit(1)

    except DevAgentError as error:

        print(f"\n[ERROR] {error}")

        raise SystemExit(1)


if __name__ == "__main__":

    main()