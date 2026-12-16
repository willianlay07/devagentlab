import argparse
import json

from datetime import datetime, timezone
from pathlib import Path
from time import monotonic

from app.core.config import get_config
from app.runtime.engine import AgentRuntime
from evaluations.test_cases import TEST_CASES

REPORT_ROOT = (Path(__file__).resolve().parents[1]/ "reports")

def display_update(
    node_name: str,
    update: dict,
):
    print(f"\n[NODE] {node_name}")

    for log in update.get("logs", []):
        print(
            f"[{log['level']}] "
            f"{log['message']}"
        )

    if "iteration" in update:
        print(
            f"[AGENT] Iteration: "
            f"{update['iteration']}"
        )

    if "estimated_input_tokens" in update:
        print(
            f"[TOKENS] Estimated input: "
            f"{update['estimated_input_tokens']}"
        )


def evaluate_source_files(
    result: dict,
    expected_pages: list[str],
) -> dict:

    generated_files = set(
        result.get("generated_files", [])
    )

    required_files = set(expected_pages)

    required_files.update({
        "assets/css/input.css",
        "README.md",
    })

    missing_files = sorted(
        required_files - generated_files
    )

    html_files = sorted(
        filename
        for filename in generated_files
        if filename.lower().endswith(".html")
    )

    unexpected_pages = sorted(
        set(html_files) - set(expected_pages)
    )

    empty_files = []

    workspace_path = result.get(
        "workspace_path",
        "",
    )

    if workspace_path:

        workspace = Path(
            workspace_path
        ).resolve()

        for filename in sorted(required_files):

            target = (
                workspace / filename
            ).resolve()

            if not target.is_relative_to(
                workspace
            ):

                missing_files.append(filename)

                continue

            if not target.is_file():

                if filename not in missing_files:

                    missing_files.append(filename)

            elif target.stat().st_size == 0:

                empty_files.append(filename)

    else:

        missing_files = sorted(required_files)

    page_limit_passed = len(html_files) <= 5

    source_validation_passed = (

        not missing_files

        and not empty_files

        and not unexpected_pages

        and page_limit_passed

    )

    return {

        "passed": source_validation_passed,

        "expected_pages": expected_pages,

        "generated_pages": html_files,

        "missing_files": sorted(
            set(missing_files)
        ),

        "empty_files": empty_files,

        "unexpected_pages": unexpected_pages,

        "page_limit_passed": page_limit_passed,

    }


def run_test_case(
    runtime: AgentRuntime,
    test_case: dict,
    verbose: bool = False,
) -> dict:

    print("\n" + "=" * 65)
    print(
        f"TEST CASE: {test_case['id']} "
        f"- {test_case['name']}"
    )

    print("=" * 65)
    print(
        f"Difficulty: "
        f"{test_case['difficulty']}"
    )

    started_at = monotonic()

    try:

        result = runtime.run(

            instruction=(
                test_case["instruction"]
            ),

            on_update=(
                display_update
                if verbose
                else None
            ),

        )

        elapsed = round(
            monotonic() - started_at,
            3,
        )

        source_validation = (
            evaluate_source_files(
                result=result,
                expected_pages=(
                    test_case["expected_pages"]
                ),
            )
        )

        task_completed = (
            result.get("status")
            == "completed"
        )

        passed = (

            task_completed

            and source_validation["passed"]

        )

        report = {

            "test_id": test_case["id"],

            "test_name": test_case["name"],

            "difficulty": (
                test_case["difficulty"]
            ),

            "instruction": (
                test_case["instruction"]
            ),

            "passed": passed,

            "task_status": result.get(
                "status",
                "unknown",
            ),

            "task_id": result.get(
                "task_id",
                "",
            ),

            "project_id": result.get(
                "project_id",
                "",
            ),

            "iterations": result.get(
                "iteration",
                0,
            ),

            "input_tokens": result.get(
                "total_input_tokens",
                0,
            ),

            "output_tokens": result.get(
                "total_output_tokens",
                0,
            ),

            "total_tokens": result.get(
                "total_tokens",
                0,
            ),

            "execution_seconds": elapsed,

            "generated_files": result.get(
                "generated_files",
                [],
            ),

            "workspace_path": result.get(
                "workspace_path",
                "",
            ),

            "source_validation": (
                source_validation
            ),

            "error": result.get(
                "error",
                "",
            ),

        }

    except Exception as error:

        report = {

            "test_id": test_case["id"],

            "test_name": test_case["name"],

            "difficulty": (
                test_case["difficulty"]
            ),

            "passed": False,

            "task_status": "failed",

            "iterations": 0,

            "input_tokens": 0,

            "output_tokens": 0,

            "total_tokens": 0,

            "execution_seconds": round(
                monotonic() - started_at,
                3,
            ),

            "generated_files": [],

            "source_validation": {
                "passed": False,
            },

            "error": (
                f"{type(error).__name__}: "
                "Evaluation execution failed."
            ),

        }

    print(
        f"\nResult: "
        f"{'PASSED' if report['passed'] else 'FAILED'}"
    )

    print(
        f"Task status: "
        f"{report['task_status']}"
    )

    print(
        f"Iterations: "
        f"{report['iterations']}"
    )

    print(
        f"Execution time: "
        f"{report['execution_seconds']}s"
    )

    print(
        f"Total tokens: "
        f"{report['total_tokens']:,}"
    )

    print(
        f"Generated files: "
        f"{len(report['generated_files'])}"
    )

    if report["error"]:

        print(
            f"Error: {report['error']}"
        )

    validation = report["source_validation"]

    if validation.get("missing_files"):

        print(
            "Missing files:",
            validation["missing_files"],
        )

    if validation.get("unexpected_pages"):

        print(
            "Unexpected pages:",
            validation["unexpected_pages"],
        )

    if validation.get("empty_files"):

        print(
            "Empty files:",
            validation["empty_files"],
        )

    return report


def build_summary(
    results: list[dict],
) -> dict:

    total_tests = len(results)

    passed_tests = sum(
        1
        for result in results
        if result["passed"]
    )

    failed_tests = (
        total_tests - passed_tests
    )

    completed_tasks = sum(
        1
        for result in results
        if result["task_status"] == "completed"
    )

    total_tokens = sum(
        result["total_tokens"]
        for result in results
    )

    total_execution_seconds = sum(
        result["execution_seconds"]
        for result in results
    )

    return {

        "total_tests": total_tests,

        "passed_tests": passed_tests,

        "failed_tests": failed_tests,

        "completed_tasks": completed_tasks,

        "success_rate": round(
            passed_tests / total_tests * 100,
            2,
        ) if total_tests else 0,

        "task_completion_rate": round(
            completed_tasks / total_tests * 100,
            2,
        ) if total_tests else 0,

        "total_tokens": total_tokens,

        "average_tokens": round(
            total_tokens / total_tests,
            2,
        ) if total_tests else 0,

        "average_execution_seconds": round(
            total_execution_seconds / total_tests,
            2,
        ) if total_tests else 0,

    }


def save_report(
    results: list[dict],
    summary: dict,
    config,
) -> Path:

    REPORT_ROOT.mkdir(
        parents=True,
        exist_ok=True,
    )

    timestamp = datetime.now(
        timezone.utc
    )

    report = {

        "evaluation": (
            "DevAgent Lab Phase 1"
        ),

        "created_at": (
            timestamp.isoformat()
        ),

        "model": config.openai_model,

        "configuration": {

            "max_iterations": (
                config.agent_max_iterations
            ),

            "max_input_tokens": (
                config.agent_max_input_tokens
            ),

            "max_output_tokens": (
                config.agent_max_output_tokens
            ),

            "max_execution_seconds": (
                config.agent_max_execution_seconds
            ),

        },

        "summary": summary,

        "results": results,

    }

    filename = (
        "phase1_evaluation_"
        + timestamp.strftime(
            "%Y%m%d_%H%M%S_%f"
        )
        + ".json"
    )

    report_path = REPORT_ROOT / filename

    report_path.write_text(

        json.dumps(
            report,
            indent=2,
            ensure_ascii=False,
        ),

        encoding="utf-8",

    )

    return report_path


def main():

    parser = argparse.ArgumentParser(
        description=(
            "DevAgent Lab Phase 1 evaluation"
        )
    )

    parser.add_argument(

        "--case",

        choices=[
            case["id"]
            for case in TEST_CASES
        ],

        help="Run one evaluation case.",

    )

    parser.add_argument(

        "--all",

        action="store_true",

        help="Run all evaluation cases.",

    )

    parser.add_argument(

        "--verbose",

        action="store_true",

        help="Display live graph updates.",

    )

    args = parser.parse_args()

    if args.case and args.all:

        parser.error(
            "Use either --case or --all."
        )

    if not args.case and not args.all:

        parser.print_help()

        return

    config = get_config()

    runtime = AgentRuntime(
        config=config
    )

    selected_cases = [

        case

        for case in TEST_CASES

        if args.all or case["id"] == args.case

    ]

    print("=" * 65)

    print("DEVAGENT LAB - PHASE 1 EVALUATION")

    print("=" * 65)

    print(
        f"Model: {config.openai_model}"
    )

    print(
        f"Input budget: "
        f"{config.agent_max_input_tokens:,}"
    )

    print(
        f"Selected test cases: "
        f"{len(selected_cases)}"
    )

    results = []

    for test_case in selected_cases:

        result = run_test_case(

            runtime=runtime,

            test_case=test_case,

            verbose=args.verbose,

        )

        results.append(result)

    summary = build_summary(results)

    report_path = save_report(

        results=results,

        summary=summary,

        config=config,

    )

    print("\n" + "=" * 65)

    print("EVALUATION SUMMARY")

    print("=" * 65)

    print(
        f"Total tests: "
        f"{summary['total_tests']}"
    )

    print(
        f"Passed: "
        f"{summary['passed_tests']}"
    )

    print(
        f"Failed: "
        f"{summary['failed_tests']}"
    )

    print(
        f"Success rate: "
        f"{summary['success_rate']}%"
    )

    print(
        f"Task completion rate: "
        f"{summary['task_completion_rate']}%"
    )

    print(
        f"Total recorded tokens: "
        f"{summary['total_tokens']:,}"
    )

    print(
        f"Average recorded tokens: "
        f"{summary['average_tokens']:,.0f}"
    )

    print(
        f"Average execution time: "
        f"{summary['average_execution_seconds']}s"
    )

    print(
        f"\nReport saved to:\n{report_path}"
    )

    if summary["failed_tests"]:

        raise SystemExit(1)


if __name__ == "__main__":

    main()