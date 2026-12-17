import argparse

from uuid import uuid4

from app.core.config import get_config

from app.core.exceptions import (
    DevAgentError,
    UsageBudgetExceededError,
)

from app.managers.workspace_manager import (
    WorkspaceManager,
)

from app.managers.usage_manager import (
    UsageManager,
)


def format_cost(value):

    if value is None:

        return "Unavailable"

    return f"${value:.6f}"


def run_simulation(manager):

    task_id = f"task_{uuid4().hex}"

    project_id = f"project_{uuid4().hex}"

    manager.workspace_manager.create_workspace(
        project_id
    )

    manager.start_task(

        task_id=task_id,

        project_id=project_id,

        task_type="generation",

    )

    simulated_calls = [

        {
            "stage": "planning",
            "input": 1500,
            "output": 1000,
        },

        {
            "stage": "coding",
            "input": 5000,
            "output": 3000,
        },

        {
            "stage": "coding",
            "input": 10000,
            "output": 2500,
        },

        {
            "stage": "coding",
            "input": 15000,
            "output": 2000,
        },

        {
            "stage": "correction",
            "input": 8000,
            "output": 1500,
        },

    ]

    status = "completed"

    error_message = ""

    try:

        for call in simulated_calls:

            def simulated_response():

                return {

                    "input_tokens": call["input"],

                    "output_tokens": call["output"],

                    "total_tokens": (
                        call["input"]
                        + call["output"]
                    ),

                }

            manager.invoke_model(

                stage=call["stage"],

                operation="simulated_invocation",

                estimated_input_tokens=(
                    call["input"]
                ),

                reserved_output_tokens=(
                    manager.config
                    .agent_max_output_tokens
                ),

                callback=simulated_response,

            )

            session = manager.get_session()

            print(
                f"[USAGE] {call['stage']}: "
                f"{session.total_tokens:,} "
                "cumulative tokens"
            )

        manager.record_execution(

            stage="build",

            operation="simulated_compilation",

            execution_seconds=0.4,

        )

        manager.record_execution(

            stage="browser",

            operation="simulated_validation",

            execution_seconds=3.2,

        )

    except UsageBudgetExceededError as error:

        status = "budget_exceeded"

        error_message = str(error)

    # Do not persist simulated usage into real
    # project consumption history.

    result = manager.finish_task(

        status=status,

        error=error_message,

        save_report=False,

    )

    print("\n" + "=" * 60)
    print("SIMULATED TASK USAGE")
    print("=" * 60)

    print(f"Status: {result.status}")

    print(
        f"Input tokens: "
        f"{result.total_input_tokens:,}"
    )

    print(
        f"Output tokens: "
        f"{result.total_output_tokens:,}"
    )

    print(
        f"Total tokens: "
        f"{result.total_tokens:,}"
    )

    print(
        f"Remaining tokens: "
        f"{result.remaining_tokens:,}"
    )

    print(
        f"Estimated cost: "
        f"{format_cost(result.estimated_cost_usd)}"
    )

    print(f"Model calls: {result.model_calls}")

    print("\nStage usage:")

    for stage in result.stages:

        print(

            f" - {stage.stage}: "

            f"{stage.total_tokens:,} tokens, "

            f"{stage.calls} operations"

        )

    if result.error:

        print(f"\n[ERROR] {result.error}")

    print(
        "\n[INFO] Simulation only. "
        "No OpenAI API requests were made."
    )

    print(
        "[INFO] No usage report was saved."
    )

    if status != "completed":

        raise SystemExit(1)


def main():

    parser = argparse.ArgumentParser(
        description="DevAgent Lab usage tracking."
    )

    parser.add_argument(
        "--simulate",
        action="store_true",
    )

    parser.add_argument(
        "--project",
        help="Read existing project usage history.",
    )

    args = parser.parse_args()

    if bool(args.simulate) == bool(args.project):

        parser.error(
            "Choose either --simulate or --project."
        )

    try:

        config = get_config()

        workspace_manager = WorkspaceManager(
            config
        )

        manager = UsageManager(

            config=config,

            workspace_manager=workspace_manager,

        )

        if args.simulate:

            run_simulation(manager)

        else:

            result = manager.get_project_usage(
                args.project
            )

            print(
                result.model_dump_json(
                    indent=2
                )
            )

    except DevAgentError as error:

        print(f"[ERROR] {error}")

        raise SystemExit(1)


if __name__ == "__main__":

    main()