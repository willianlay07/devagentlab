import argparse

from app.core.config import get_config

from app.core.exceptions import DevAgentError

from app.managers.workspace_manager import (
    WorkspaceManager,
)

from app.managers.execution_manager import (
    ExecutionManager,
)


def main():

    parser = argparse.ArgumentParser(
        description=(
            "Compile a DevAgent Lab website."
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

        print("=" * 60)

        print("DEVAGENT LAB - WEBSITE COMPILATION")

        print("=" * 60)

        print(
            f"\nProject ID: "
            f"{args.project_id}"
        )

        print(
            f"Build environment: "
            f"{config.build_environment_path}"
        )

        print(
            f"Build timeout: "
            f"{config.build_max_execution_seconds}s"
        )

        print(
            "\n[INFO] Compiling Tailwind CSS..."
        )

        result = (
            execution_manager.compile_tailwind(
                args.project_id
            )
        )

        print("\n" + "=" * 60)

        print("COMPILATION RESULT")

        print("=" * 60)

        print(
            f"Status: "
            f"{'SUCCESS' if result.success else 'FAILED'}"
        )

        print(
            f"Exit code: "
            f"{result.exit_code}"
        )

        print(
            f"Execution time: "
            f"{result.execution_seconds}s"
        )

        print(
            f"Timed out: "
            f"{result.timed_out}"
        )

        if result.stdout:

            print("\nOutput:")

            print(result.stdout)

        if result.stderr:

            print("\nDiagnostics:")

            print(result.stderr)

        if not result.success:

            print(
                f"\n[ERROR] {result.error}"
            )

            raise SystemExit(1)

        workspace = (
            workspace_manager.get_workspace(
                args.project_id
            )
        )

        print(
            f"\nOutput file: "
            f"{result.output_file}"
        )

        print(
            f"Output size: "
            f"{result.output_size_bytes:,} bytes"
        )

        print(
            f"\nWorkspace: {workspace}"
        )

        print(
            "\n[SUCCESS] Tailwind CSS "
            "compilation completed."
        )

        print(
            "\nTo preview the website:"
        )

        print(
            f'cd "{workspace}"'
        )

        print(
            "python3 -m http.server "
            "8080 --bind 127.0.0.1"
        )

        print(
            "\nOpen http://localhost:8080"
        )

    except DevAgentError as error:

        print(
            f"\n[ERROR] {error}"
        )

        raise SystemExit(1)


if __name__ == "__main__":

    main()