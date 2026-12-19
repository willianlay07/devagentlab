from unittest.mock import MagicMock

import pytest

from langchain_core.messages import (
    AIMessage,
    ToolMessage,
)

from app.core.config import AgentConfig

from app.core.schemas import (
    WebsitePlan,
    PlanStep,
    ExecutionResult,
    BrowserValidationResult,
    WebsiteEvaluationResult,
    ModificationResult,
    EvaluationIssue,
)

from app.core.exceptions import TaskError

from app.managers.evaluation_manager import (
    EvaluationManager,
)

from app.managers.modification_manager import (
    ModificationManager,
)

from app.runtime.engine import AgentRuntime

from app.runtime.graph import (
    route_after_initialize,
    route_after_planning,
    route_after_coding,
    route_after_tools,
)


# -----------------------------------------
# Test fixtures
# -----------------------------------------

@pytest.fixture
def config(tmp_path):

    return AgentConfig(

        _env_file=None,

        openai_api_key="test-key",

        workspace_root=tmp_path / "workspaces",

        agent_max_iterations=10,

        agent_max_input_tokens=64000,

        agent_max_execution_seconds=180,

    ).model_copy(

        update={
            "usage_max_task_tokens": 2000000,
            "usage_enforce_cost_limit": False,
            "modification_auto_correction": True,
        }

    )

# -----------------------------------------
# Mock technical website evaluation
# -----------------------------------------

@pytest.fixture(autouse=True)
def mock_website_evaluation(
    monkeypatch,
):

    def evaluate(
        self,
        project_id,
        plan=None,
        save_report=True,
    ):

        workspace = (
            self.workspace_manager.get_workspace(
                project_id
            )
        )

        required_files = {
            "index.html",
            "assets/css/input.css",
            "README.md",
        }

        if plan is not None:

            required_files.update(
                plan.pages
            )

            required_files.update(
                filename
                for step in plan.steps
                for filename in step.target_files
            )

        missing = sorted(
            filename
            for filename in required_files
            if not (
                workspace / filename
            ).is_file()
        )

        if missing:

            return WebsiteEvaluationResult(

                project_id=project_id,

                passed=False,

                status="failed",

                requires_correction=False,

                error=(
                    "Required files are missing: "
                    + ", ".join(missing)
                ),

            )

        # Simulate compiled Tailwind CSS.

        css_path = (
            workspace
            / "assets/css/style.css"
        )

        css_path.parent.mkdir(
            parents=True,
            exist_ok=True,
        )

        css_path.write_text(
            "body { color: black; }",
            encoding="utf-8",
        )

        return WebsiteEvaluationResult(

            project_id=project_id,

            passed=True,

            status="passed",

            score=100,

            build_result=ExecutionResult(

                operation="compile_tailwind",

                success=True,

            ),

            browser_result=BrowserValidationResult(

                project_id=project_id,

                success=True,

            ),

            generated_files=(
                self.workspace_manager.list_files(
                    project_id
                )
            ),

        )

    monkeypatch.setattr(

        EvaluationManager,

        "evaluate_website",

        evaluate,

    )


@pytest.fixture
def website_plan():

    return WebsitePlan(
        project_name="personal-website",
        description="A responsive personal website",
        pages=["index.html"],
        steps=[
            PlanStep(
                step_id=1,
                title="Create website files",
                description="Generate website source",
                target_files=[
                    "index.html",
                    "assets/css/input.css",
                    "README.md",
                ],
            )
        ],
    )


@pytest.fixture
def planner_model(website_plan):

    model = MagicMock()

    model.with_structured_output.return_value.invoke.return_value = {
        "raw": AIMessage(
            content="",
            usage_metadata={
                "input_tokens": 500,
                "output_tokens": 300,
                "total_tokens": 800,
            },
        ),
        "parsed": website_plan,
        "parsing_error": None,
    }

    return model


def create_file_message(
    path: str,
    content: str,
    call_id: str,
):

    return AIMessage(
        content="",
        tool_calls=[
            {
                "name": "create_file",
                "args": {
                    "path": path,
                    "content": content,
                },
                "id": call_id,
                "type": "tool_call",
            }
        ],
        usage_metadata={
            "input_tokens": 100,
            "output_tokens": 50,
            "total_tokens": 150,
        },
    )


def final_message():

    return AIMessage(
        content="Website source generated successfully.",
        usage_metadata={
            "input_tokens": 100,
            "output_tokens": 50,
            "total_tokens": 150,
        },
    )


def successful_responses():

    return [
        create_file_message(
            "index.html",
            "<html><body>Hello</body></html>",
            "call_001",
        ),

        create_file_message(
            "assets/css/input.css",
            '@import "tailwindcss";',
            "call_002",
        ),

        create_file_message(
            "README.md",
            "# Personal Website",
            "call_003",
        ),

        final_message(),
    ]


@pytest.fixture
def coding_model():

    model = MagicMock()

    model.bind_tools.return_value.invoke.side_effect = (
        successful_responses()
    )

    return model


@pytest.fixture
def runtime(
    config,
    planner_model,
    coding_model,
):

    return AgentRuntime(
        config=config,
        planner_model=planner_model,
        coding_model=coding_model,
    )


# -----------------------------------------
# Routing tests
# -----------------------------------------

def test_route_after_initialize():

    assert route_after_initialize({
        "status": "planning"
    }) == "plan_website"

    assert route_after_initialize({
        "status": "failed"
    }) == "end"


def test_route_after_planning():

    assert route_after_planning({
        "status": "running"
    }) == "invoke_coding_agent"

    assert route_after_planning({
        "status": "failed"
    }) == "end"


def test_route_after_coding_with_tools():

    state = {
        "status": "running",
        "messages": [
            create_file_message(
                "index.html",
                "Hello",
                "call_001",
            )
        ],
    }

    assert (
        route_after_coding(state)
        == "execute_tools"
    )


def test_route_after_coding_without_tools():

    state = {
        "status": "running",
        "messages": [
            final_message()
        ],
    }

    assert (
        route_after_coding(state)
        == "finalize_task"
    )


def test_route_after_coding_failed():

    assert route_after_coding({
        "status": "failed"
    }) == "end"


def test_route_after_tools():

    assert route_after_tools({
        "status": "running"
    }) == "invoke_coding_agent"

    assert route_after_tools({
        "status": "failed"
    }) == "end"


# -----------------------------------------
# Runtime integration tests
# -----------------------------------------

def test_successful_execution(runtime):

    result = runtime.run(
        "Create a personal website"
    )

    assert result["status"] == "completed"

    assert result["iteration"] == 4

    assert result["error"] == ""

    assert set(result["generated_files"]) == {
        "index.html",
        "assets/css/input.css",
        "assets/css/style.css",
        "README.md",
    }

    assert result["evaluation_result"].passed

    assert result["usage"].status == "completed"


def test_token_accumulation(runtime):

    result = runtime.run(
        "Create a personal website"
    )

    # Planning: 500 input + 300 output.
    # Coding: 4 * (100 input + 50 output).

    assert result["total_input_tokens"] == 900

    assert result["total_output_tokens"] == 500

    assert result["total_tokens"] == 1400


def test_generated_files_exist(runtime):

    result = runtime.run(
        "Create a personal website"
    )

    workspace = (
        runtime.workspace_manager.get_workspace(
            result["project_id"]
        )
    )

    assert (
        workspace / "index.html"
    ).is_file()

    assert (
        workspace / "assets/css/input.css"
    ).is_file()

    assert (
        workspace / "README.md"
    ).is_file()

    assert (
        workspace / "assets/css/style.css"
    ).is_file()


def test_tool_message_history(
    runtime,
    coding_model,
):

    runtime.run(
        "Create a personal website"
    )

    invocations = (
        coding_model.bind_tools
        .return_value.invoke.call_args_list
    )

    second_invocation_messages = (
        invocations[1].args[0]
    )

    assert any(
        isinstance(message, ToolMessage)
        and message.tool_call_id == "call_001"
        for message in second_invocation_messages
    )


def test_missing_required_files(
    runtime,
    coding_model,
):

    coding_model.bind_tools.return_value.invoke.side_effect = [
        final_message()
    ]

    result = runtime.run(
        "Create a personal website"
    )

    assert result["status"] == "failed"

    assert (
        "Required files are missing"
        in result["error"]
    )


def test_planning_failure(
    runtime,
    planner_model,
):

    planner_model.with_structured_output.return_value.invoke.side_effect = (
        RuntimeError("API unavailable")
    )

    result = runtime.run(
        "Create a personal website"
    )

    assert result["status"] == "failed"

    assert result["iteration"] == 0

    assert (
        "Unable to generate website plan"
        in result["error"]
    )


def test_coding_failure(
    runtime,
    coding_model,
):

    coding_model.bind_tools.return_value.invoke.side_effect = (
        RuntimeError("API unavailable")
    )

    result = runtime.run(
        "Create a personal website"
    )

    assert result["status"] == "failed"

    assert (
        "Unable to invoke coding agent"
        in result["error"]
    )


def test_iteration_limit(
    config,
    planner_model,
    coding_model,
):

    limited_config = config.model_copy(
        update={
            "agent_max_iterations": 1
        }
    )

    runtime = AgentRuntime(
        config=limited_config,
        planner_model=planner_model,
        coding_model=coding_model,
    )

    result = runtime.run(
        "Create a personal website"
    )

    assert result["status"] == "failed"

    assert result["iteration"] == 1

    assert (
        "Maximum agent iterations reached"
        in result["error"]
    )


def test_empty_instruction(runtime):

    with pytest.raises(TaskError):

        runtime.run("   ")


def test_live_updates(runtime):

    events = []

    def on_update(node_name, update):

        events.append(
            (node_name, update)
        )

    result = runtime.run(
        "Create a personal website",
        on_update=on_update,
    )

    assert result["status"] == "completed"

    node_names = [
        event[0]
        for event in events
    ]

    assert "initialize_task" in node_names

    assert "plan_website" in node_names

    assert "invoke_coding_agent" in node_names

    assert "execute_tools" in node_names

    assert "evaluate_website" in node_names

    assert "finalize_validated_task" in node_names

    assert "finalize_usage" in node_names

    assert "messages" not in result


def test_separate_project_workspaces(
    runtime,
    coding_model,
):

    first = runtime.run(
        "Create a personal website"
    )

    coding_model.bind_tools.return_value.invoke.side_effect = (
        successful_responses()
    )

    second = runtime.run(
        "Create another personal website"
    )

    assert first["status"] == "completed"

    assert second["status"] == "completed"

    assert (
        first["task_id"]
        != second["task_id"]
    )

    assert (
        first["project_id"]
        != second["project_id"]
    )

    assert (
        first["workspace_path"]
        != second["workspace_path"]
    )


def test_graph_recursion_limit(runtime):

    graph_config = runtime.get_graph_config()

    assert graph_config["recursion_limit"] == 30


def test_graph_diagram(runtime):

    diagram = runtime.get_graph_diagram()

    assert "initialize_task" in diagram

    assert "plan_website" in diagram

    assert "invoke_coding_agent" in diagram

    assert "execute_tools" in diagram

    assert "evaluate_website" in diagram

    assert "correct_website" in diagram

    assert "modify_website" in diagram

    assert "finalize_validated_task" in diagram

    assert "finalize_usage" in diagram

# -----------------------------------------
# Integrated runtime usage report
# -----------------------------------------

def test_runtime_generation_usage_report(
    runtime,
):

    from pathlib import Path

    result = runtime.run(
        "Create a personal website"
    )

    usage = result["usage"]

    assert result["status"] == "completed"

    assert usage.status == "completed"

    assert usage.task_type == "generation"

    assert usage.task_id == result["task_id"]

    assert usage.project_id == result["project_id"]

    assert usage.model_calls == 5

    assert usage.total_tokens == 1400

    assert (
        result["total_tokens"]
        == usage.total_tokens
    )

    stages = {
        stage.stage: stage
        for stage in usage.stages
    }

    assert stages["planning"].calls == 1

    assert stages["coding"].calls == 4

    assert stages["build"].calls == 1

    assert stages["browser"].calls == 1

    assert stages["evaluation"].calls == 1

    assert Path(
        usage.report_path
    ).is_file()

# -----------------------------------------
# Follow-up task usage isolation
# -----------------------------------------

def test_runtime_follow_up_usage_session(
    runtime,
    monkeypatch,
):

    first = runtime.run(
        "Create a personal website"
    )

    assert first["status"] == "completed"

    def mock_modify(
        self,
        project_id,
        instruction,
        original_instruction="",
    ):

        session = (
            self.usage_manager.get_session()
        )

        assert session.task_type == "modification"

        assert session.project_id == project_id

        assert original_instruction == (
            "Create a personal website"
        )

        self.usage_manager.record_model_usage(

            stage="modification",

            operation="invoke_coding_agent",

            input_tokens=100,

            output_tokens=50,

            total_tokens=150,

        )

        return ModificationResult(

            project_id=project_id,

            instruction=instruction,

            success=True,

            status="modified",

            iterations=1,

            input_tokens=100,

            output_tokens=50,

            total_tokens=150,

            generated_files=(
                self.workspace_manager.list_files(
                    project_id
                )
            ),

            final_evaluation=(
                first["evaluation_result"]
            ),

        )

    monkeypatch.setattr(

        ModificationManager,

        "modify_website",

        mock_modify,

    )

    second = runtime.run(

        instruction="Change the hero section",

        project_id=first["project_id"],

        original_instruction=(
            "Create a personal website"
        ),

    )

    assert second["status"] == "completed"

    assert (
        second["project_id"]
        == first["project_id"]
    )

    assert (
        second["task_id"]
        != first["task_id"]
    )

    assert (
        second["workspace_path"]
        == first["workspace_path"]
    )

    assert second["usage"].task_type == "modification"

    assert first["usage"].total_tokens == 1400

    assert second["usage"].total_tokens == 150

    assert second["total_tokens"] == 150

    assert (
        first["usage"].report_path
        != second["usage"].report_path
    )

def test_runtime_rejects_empty_project_id(
    runtime,
):

    with pytest.raises(
        TaskError,
        match="Existing project ID cannot be empty",
    ):

        runtime.run(

            instruction="Modify website",

            project_id="   ",

        )

def test_runtime_budget_rejection(
    config,
    planner_model,
    coding_model,
):

    limited_config = config.model_copy(

        update={
            "usage_max_task_tokens": 1,
        }

    )

    runtime = AgentRuntime(

        config=limited_config,

        planner_model=planner_model,

        coding_model=coding_model,

    )

    result = runtime.run(
        "Create a website"
    )

    assert result["status"] == "failed"

    assert (
        result["usage"].status
        == "budget_exceeded"
    )

    assert result["usage"].budget_exceeded

    assert result["usage"].model_calls == 0

    assert result["total_tokens"] == 0

    planner_model.with_structured_output \
        .return_value.invoke.assert_not_called()

def test_runtime_callback_failure(
    runtime,
):

    def broken_callback(
        node_name,
        update,
    ):

        raise RuntimeError(
            "Display update failed."
        )

    result = runtime.run(

        "Create a personal website",

        on_update=broken_callback,

    )

    assert result["status"] == "completed"

    assert result["usage"].status == "completed"

    assert result["total_tokens"] == 1400

def test_runtime_nonexistent_project(
    runtime,
):

    task = runtime.task_manager.create_task(
        "Create a website"
    )

    # Intentionally do not create the workspace.

    result = runtime.run(

        instruction="Change the website",

        project_id=task["project_id"],

    )

    assert result["status"] == "failed"

    assert result.get("usage") is None

def test_runtime_unexpected_failure_saves_usage(
    runtime,
    monkeypatch,
):

    from pathlib import Path

    captured = {}

    def failing_create_graph(
        usage_manager=None,
    ):

        task = runtime.task_manager.create_task(
            "Create a website"
        )

        runtime.workspace_manager.create_workspace(
            task["project_id"]
        )

        usage_manager.start_task(

            task_id=task["task_id"],

            project_id=task["project_id"],

            task_type="generation",

        )

        usage_manager.record_model_usage(

            stage="planning",

            operation="create_plan",

            input_tokens=500,

            output_tokens=300,

            total_tokens=800,

        )

        captured["usage_manager"] = (
            usage_manager
        )

        graph = MagicMock()

        graph.invoke.side_effect = RuntimeError(
            "Unexpected graph failure."
        )

        return graph

    monkeypatch.setattr(

        runtime,

        "create_graph",

        failing_create_graph,

    )

    with pytest.raises(
        TaskError,
        match="Unexpected runtime execution error",
    ):

        runtime.run(
            "Create a website"
        )

    session = (
        captured["usage_manager"].get_session()
    )

    assert session.status == "failed"

    assert session.total_tokens == 800

    assert Path(
        session.report_path
    ).is_file()


# -----------------------------------------
# Phase 2.8.9 — Integration test helpers
# -----------------------------------------

def enable_missing_file_correction(
    monkeypatch,
):

    original_evaluate = (
        EvaluationManager.evaluate_website
    )

    def evaluate(
        self,
        project_id,
        plan=None,
        save_report=True,
    ):

        result = original_evaluate(

            self,

            project_id=project_id,

            plan=plan,

            save_report=save_report,

        )

        if (
            not result.passed
            and result.error.startswith(
                "Required files are missing"
            )
        ):

            return result.model_copy(

                update={

                    "status": "needs_correction",

                    "requires_correction": True,

                    "total_errors": 1,

                    "issues": [

                        EvaluationIssue(

                            category="source",

                            priority="high",

                            message=result.error,

                            correctable=True,

                        )

                    ],

                }

            )

        return result

    monkeypatch.setattr(

        EvaluationManager,

        "evaluate_website",

        evaluate,

    )


def get_usage_stages(result):

    return {

        stage.stage: stage

        for stage in result["usage"].stages

    }

# -----------------------------------------
# Test 1: Generation with automatic correction
# -----------------------------------------

def test_end_to_end_generation_with_correction(
    runtime,
    coding_model,
    monkeypatch,
):

    enable_missing_file_correction(
        monkeypatch
    )

    responses = successful_responses()

    coding_model.bind_tools.return_value \
        .invoke.side_effect = [

            # Initial website generation.

            responses[0],

            responses[1],

            final_message(),

            # Automatic correction creates README.md.

            responses[2],

            final_message(),

        ]

    result = runtime.run(
        "Create a personal website"
    )

    assert result["status"] == "completed"

    assert result["evaluation_result"].passed

    correction = result["correction_result"]

    assert correction.success

    assert correction.attempts_used == 1

    assert correction.final_evaluation.passed

    workspace = (
        runtime.workspace_manager.get_workspace(
            result["project_id"]
        )
    )

    assert (workspace / "README.md").is_file()

    assert (
        workspace / "assets/css/style.css"
    ).is_file()

    usage = result["usage"]

    stages = get_usage_stages(result)

    assert stages["planning"].calls == 1

    assert stages["coding"].calls == 3

    assert stages["correction"].calls == 2

    assert stages["evaluation"].calls == 2

    assert usage.total_tokens == 1550

    assert result["total_tokens"] == 1550

    assert usage.status == "completed"

# -----------------------------------------
# Test 2: Correction without progress
# -----------------------------------------

def test_end_to_end_correction_no_progress(
    runtime,
    coding_model,
    monkeypatch,
):

    enable_missing_file_correction(
        monkeypatch
    )

    responses = successful_responses()

    coding_model.bind_tools.return_value \
        .invoke.side_effect = [

            responses[0],

            responses[1],

            final_message(),

            # Correction agent returns without
            # making any source changes.

            final_message(),

        ]

    result = runtime.run(
        "Create a personal website"
    )

    assert result["status"] == "failed"

    correction = result["correction_result"]

    assert correction.success is False

    assert correction.status == "no_progress"

    assert correction.attempts_used == 1

    assert result["usage"].status == "failed"

    assert result["total_tokens"] == 1400

    stages = get_usage_stages(result)

    assert stages["correction"].calls == 1

    assert stages["evaluation"].calls == 1

# -----------------------------------------
# Test 3: Successful website modification
# -----------------------------------------

def test_end_to_end_website_modification(
    runtime,
    planner_model,
    coding_model,
):

    first = runtime.run(
        "Create a personal website"
    )

    assert first["status"] == "completed"

    project_id = first["project_id"]

    workspace = (
        runtime.workspace_manager.get_workspace(
            project_id
        )
    )

    original_index = (
        workspace / "index.html"
    ).read_bytes()

    planner_calls = (
        planner_model.with_structured_output
        .return_value.invoke.call_count
    )

    coding_model.bind_tools.return_value \
        .invoke.side_effect = [

            create_file_message(

                "about.html",

                "<html><body>About Us</body></html>",

                "modification_001",

            ),

            final_message(),

        ]

    second = runtime.run(

        instruction="Add an about page",

        project_id=project_id,

        original_instruction=(
            "Create a personal website"
        ),

    )

    assert second["status"] == "completed"

    assert first["project_id"] == second["project_id"]

    assert first["task_id"] != second["task_id"]

    assert (
        first["workspace_path"]
        == second["workspace_path"]
    )

    assert second["modification_result"].success

    assert (
        second["modification_result"].status
        == "modified"
    )

    assert "about.html" in (
        second["modification_result"].changed_files
    )

    assert (workspace / "about.html").is_file()

    # Existing website content is preserved.

    assert (
        workspace / "index.html"
    ).read_bytes() == original_index

    # No new website planning invocation.

    assert (
        planner_model.with_structured_output
        .return_value.invoke.call_count
        == planner_calls
    )

    assert first["usage"].total_tokens == 1400

    assert second["usage"].total_tokens == 300

    assert second["usage"].task_type == "modification"

    assert second["evaluation_result"].passed

# -----------------------------------------
# Test 4: Modification followed by correction
# -----------------------------------------

def test_end_to_end_modification_with_correction(
    runtime,
    coding_model,
    monkeypatch,
):

    first = runtime.run(
        "Create a personal website"
    )

    assert first["status"] == "completed"

    original_evaluate = (
        EvaluationManager.evaluate_website
    )

    def evaluate(
        self,
        project_id,
        plan=None,
        save_report=True,
    ):

        workspace = (
            self.workspace_manager.get_workspace(
                project_id
            )
        )

        about_exists = (
            workspace / "about.html"
        ).is_file()

        script_exists = (
            workspace / "assets/js/main.js"
        ).is_file()

        if about_exists and not script_exists:

            return WebsiteEvaluationResult(

                project_id=project_id,

                passed=False,

                status="needs_correction",

                requires_correction=True,

                total_errors=1,

                issues=[

                    EvaluationIssue(

                        category="source",

                        priority="high",

                        message=(
                            "Required page script is missing."
                        ),

                        target_file="assets/js/main.js",

                        correctable=True,

                    )

                ],

            )

        return original_evaluate(

            self,

            project_id=project_id,

            plan=plan,

            save_report=save_report,

        )

    monkeypatch.setattr(

        EvaluationManager,

        "evaluate_website",

        evaluate,

    )

    coding_model.bind_tools.return_value \
        .invoke.side_effect = [

            # Website modification.

            create_file_message(

                "about.html",

                "<html><body>About</body></html>",

                "modify_001",

            ),

            final_message(),

            # Automatic correction.

            create_file_message(

                "assets/js/main.js",

                "console.log('Website ready');",

                "correct_001",

            ),

            final_message(),

        ]

    second = runtime.run(

        instruction="Add an about page",

        project_id=first["project_id"],

    )

    assert second["status"] == "completed"

    modification = second["modification_result"]

    assert modification.success

    assert (
        modification.status
        == "modified_and_corrected"
    )

    assert second["correction_result"].success

    assert second["evaluation_result"].passed

    stages = get_usage_stages(second)

    assert stages["modification"].calls == 2

    assert stages["correction"].calls == 2

    # Baseline evaluation, modified website
    # evaluation, and post-correction evaluation.

    assert stages["evaluation"].calls == 3

    assert second["usage"].total_tokens == 600

    assert second["total_tokens"] == 600

    assert second["usage"].task_type == "modification"

# -----------------------------------------
# Test 5: Correction exceeds task budget
# -----------------------------------------

def test_end_to_end_correction_budget_exceeded(
    config,
    planner_model,
    coding_model,
    monkeypatch,
):

    enable_missing_file_correction(
        monkeypatch
    )

    limited_config = config.model_copy(

        update={
            "usage_max_task_tokens": 1000000,
        }

    )

    runtime = AgentRuntime(

        config=limited_config,

        planner_model=planner_model,

        coding_model=coding_model,

    )

    responses = successful_responses()

    correction_response = responses[2]

    # Simulate provider-reported usage exceeding
    # our cumulative task budget.

    correction_response.usage_metadata = {

        "input_tokens": 1000000,

        "output_tokens": 1,

        "total_tokens": 1000001,

    }

    coding_model.bind_tools.return_value \
        .invoke.side_effect = [

            responses[0],

            responses[1],

            final_message(),

            correction_response,

        ]

    result = runtime.run(
        "Create a personal website"
    )

    assert result["status"] == "failed"

    assert result["usage"].budget_exceeded

    assert (
        result["usage"].status
        == "budget_exceeded"
    )

    assert result["usage"].total_tokens == (

        800

        + 450

        + 1000001

    )

    assert (
        result["total_tokens"]
        == result["usage"].total_tokens
    )

    workspace = (
        runtime.workspace_manager.get_workspace(
            result["project_id"]
        )
    )

    # The rejected model response must not
    # result in execution of its tool call.

    assert not (
        workspace / "README.md"
    ).exists()

# -----------------------------------------
# Test 6: Modification failure rolls back
# -----------------------------------------

def test_end_to_end_modification_budget_rollback(
    config,
    planner_model,
    coding_model,
):

    limited_config = config.model_copy(

        update={
            "usage_max_task_tokens": 1000000,
        }

    )

    runtime = AgentRuntime(

        config=limited_config,

        planner_model=planner_model,

        coding_model=coding_model,

    )

    first = runtime.run(
        "Create a personal website"
    )

    assert first["status"] == "completed"

    project_id = first["project_id"]

    workspace = (
        runtime.workspace_manager.get_workspace(
            project_id
        )
    )

    original_files = {

        filename: (
            workspace / filename
        ).read_bytes()

        for filename in (
            runtime.workspace_manager.list_files(
                project_id
            )
        )

    }

    overspend = final_message()

    overspend.usage_metadata = {

        "input_tokens": 1000000,

        "output_tokens": 1,

        "total_tokens": 1000001,

    }

    coding_model.bind_tools.return_value \
        .invoke.side_effect = [

            create_file_message(

                "about.html",

                "<html><body>About</body></html>",

                "modify_rollback_001",

            ),

            overspend,

        ]

    second = runtime.run(

        instruction="Add an about page",

        project_id=project_id,

    )

    assert second["status"] == "failed"

    assert (
        second["usage"].status
        == "budget_exceeded"
    )

    modification = second["modification_result"]

    assert modification.success is False

    assert modification.rolled_back

    assert not (
        workspace / "about.html"
    ).exists()

    restored_files = {

        filename: (
            workspace / filename
        ).read_bytes()

        for filename in (
            runtime.workspace_manager.list_files(
                project_id
            )
        )

    }

    # Verify exact restoration of original files.

    assert restored_files == original_files

    assert second["usage"].total_tokens == (

        150 + 1000001

    )

    assert (
        second["total_tokens"]
        == second["usage"].total_tokens
    )

