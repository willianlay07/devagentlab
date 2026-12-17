from unittest.mock import MagicMock

import pytest

from app.core.config import AgentConfig

from app.core.schemas import (
    WebsitePlan,
    PlanStep,
    ExecutionResult,
    BrowserValidationResult,
    WebsiteEvaluationResult,
)

from app.core.exceptions import UsageError

from app.managers.task_manager import TaskManager
from app.managers.workspace_manager import WorkspaceManager
from app.managers.usage_manager import UsageManager
from app.managers.correction_manager import CorrectionManager
from app.managers.evaluation_manager import EvaluationManager

from app.managers.tracked_evaluation_manager import (
    TrackedEvaluationManager,
)


# -----------------------------------------
# Fixtures
# -----------------------------------------

@pytest.fixture
def config(tmp_path):

    return AgentConfig(

        _env_file=None,

        openai_api_key="test-key",

        workspace_root=tmp_path / "workspaces",

    ).model_copy(
        update={
            "usage_enforce_cost_limit": False,
        }
    )


@pytest.fixture
def usage_manager(config):

    task_manager = TaskManager(config)

    workspace_manager = WorkspaceManager(
        config
    )

    task = task_manager.create_task(
        "Create a personal website"
    )

    workspace_manager.create_workspace(
        task["project_id"]
    )

    manager = UsageManager(
        config=config,
        workspace_manager=workspace_manager,
    )

    manager.start_task(
        task_id=task["task_id"],
        project_id=task["project_id"],
        task_type="generation",
    )

    return manager


@pytest.fixture
def tracked_evaluator(
    config,
    usage_manager,
    monkeypatch,
):

    mock_evaluation = MagicMock()

    mock_execution_manager = MagicMock()

    mock_browser_manager = MagicMock()

    monkeypatch.setattr(
        EvaluationManager,
        "evaluate_website",
        mock_evaluation,
    )

    manager = TrackedEvaluationManager(

        config=config,

        workspace_manager=(
            usage_manager.workspace_manager
        ),

        usage_manager=usage_manager,

        execution_manager=mock_execution_manager,

        browser_manager=mock_browser_manager,

    )

    return manager, mock_evaluation


@pytest.fixture
def website_plan():

    return WebsitePlan(

        project_name="personal-website",

        description="A personal website",

        pages=["index.html"],

        steps=[
            PlanStep(
                step_id=1,
                title="Generate website",
                description="Create website files",
                target_files=[
                    "index.html",
                    "assets/css/input.css",
                    "README.md",
                ],
            )
        ],

    )

def test_successful_evaluation_tracks_all_stages(
    tracked_evaluator,
    usage_manager,
):

    manager, mock_evaluation = tracked_evaluator

    session = usage_manager.get_session()

    mock_evaluation.return_value = (
        WebsiteEvaluationResult(

            project_id=session.project_id,

            passed=True,

            status="passed",

            score=100,

            execution_seconds=4.0,

            build_result=ExecutionResult(

                operation="compile_tailwind",

                success=True,

                execution_seconds=1.0,

            ),

            browser_result=BrowserValidationResult(

                project_id=session.project_id,

                success=True,

                execution_seconds=2.0,

            ),

        )
    )

    result = manager.evaluate_website(
        project_id=session.project_id
    )

    assert result.passed is True

    stages = {
        stage.stage: stage
        for stage in session.stages
    }

    assert stages["build"].calls == 1

    assert stages["browser"].calls == 1

    assert stages["evaluation"].calls == 1

    assert stages["build"].execution_seconds == 1.0

    assert stages["browser"].execution_seconds == 2.0

    assert stages["evaluation"].execution_seconds == 4.0

    assert session.total_tokens == 0

    assert session.model_calls == 0

def test_source_failure_skips_build_and_browser(
    tracked_evaluator,
    usage_manager,
):

    manager, mock_evaluation = tracked_evaluator

    session = usage_manager.get_session()

    mock_evaluation.return_value = (
        WebsiteEvaluationResult(

            project_id=session.project_id,

            passed=False,

            status="needs_correction",

            requires_correction=True,

            error="Required source files are missing.",

        )
    )

    result = manager.evaluate_website(
        project_id=session.project_id
    )

    assert result.passed is False

    stages = {
        stage.stage: stage
        for stage in session.stages
    }

    assert "build" not in stages

    assert "browser" not in stages

    assert stages["evaluation"].calls == 1

    assert stages["evaluation"].failed_calls == 1

    assert session.total_tokens == 0

def test_build_failure_tracks_failed_execution(
    tracked_evaluator,
    usage_manager,
):

    manager, mock_evaluation = tracked_evaluator

    session = usage_manager.get_session()

    mock_evaluation.return_value = (
        WebsiteEvaluationResult(

            project_id=session.project_id,

            passed=False,

            status="needs_correction",

            requires_correction=True,

            build_result=ExecutionResult(

                operation="compile_tailwind",

                success=False,

                execution_seconds=1.0,

                error="Tailwind compilation failed.",

            ),

        )
    )

    manager.evaluate_website(
        project_id=session.project_id
    )

    stages = {
        stage.stage: stage
        for stage in session.stages
    }

    assert stages["build"].calls == 1

    assert stages["build"].failed_calls == 1

    assert "browser" not in stages

    assert stages["evaluation"].failed_calls == 1

def test_browser_failure_tracks_failed_execution(
    tracked_evaluator,
    usage_manager,
):

    manager, mock_evaluation = tracked_evaluator

    session = usage_manager.get_session()

    mock_evaluation.return_value = (
        WebsiteEvaluationResult(

            project_id=session.project_id,

            passed=False,

            status="needs_correction",

            requires_correction=True,

            build_result=ExecutionResult(
                operation="compile_tailwind",
                success=True,
            ),

            browser_result=BrowserValidationResult(
                project_id=session.project_id,
                success=False,
                error="Horizontal overflow detected.",
            ),

        )
    )

    manager.evaluate_website(
        project_id=session.project_id
    )

    stages = {
        stage.stage: stage
        for stage in session.stages
    }

    assert stages["build"].failed_calls == 0

    assert stages["browser"].failed_calls == 1

    assert stages["evaluation"].failed_calls == 1

    assert session.model_calls == 0

def test_evaluation_exception_tracks_failure(
    tracked_evaluator,
    usage_manager,
):

    manager, mock_evaluation = tracked_evaluator

    session = usage_manager.get_session()

    mock_evaluation.side_effect = RuntimeError(
        "Unexpected evaluation failure"
    )

    with pytest.raises(RuntimeError):

        manager.evaluate_website(
            project_id=session.project_id
        )

    stages = {
        stage.stage: stage
        for stage in session.stages
    }

    assert stages["evaluation"].calls == 1

    assert stages["evaluation"].failed_calls == 1

    assert session.total_tokens == 0

def test_evaluation_rejects_wrong_project(
    tracked_evaluator,
    usage_manager,
):

    manager, mock_evaluation = tracked_evaluator

    with pytest.raises(
        UsageError,
        match="active usage session",
    ):

        manager.evaluate_website(
            project_id="project_another"
        )

    mock_evaluation.assert_not_called()

    session = usage_manager.get_session()

    assert len(session.events) == 0

def test_evaluation_requires_running_session(
    tracked_evaluator,
    usage_manager,
):

    manager, mock_evaluation = tracked_evaluator

    session = usage_manager.finish_task(
        status="completed",
        save_report=False,
    )

    with pytest.raises(UsageError):

        manager.evaluate_website(
            project_id=session.project_id
        )

    mock_evaluation.assert_not_called()

def test_correction_reuses_initial_evaluation(
    config,
    usage_manager,
    website_plan,
):

    session = usage_manager.get_session()

    evaluation_manager = MagicMock()

    correction_manager = CorrectionManager(

        config=config,

        workspace_manager=(
            usage_manager.workspace_manager
        ),

        evaluation_manager=evaluation_manager,

        usage_manager=usage_manager,

    )

    initial_evaluation = WebsiteEvaluationResult(

        project_id=session.project_id,

        passed=True,

        status="passed",

        score=100,

    )

    result = correction_manager.correct_website(

        project_id=session.project_id,

        plan=website_plan,

        initial_evaluation=initial_evaluation,

        save_report=False,

    )

    assert result.success is True

    assert result.status == "already_passed"

    assert result.attempts_used == 0

    evaluation_manager.evaluate_website \
        .assert_not_called()

def test_correction_rejects_wrong_initial_evaluation(
    config,
    usage_manager,
    website_plan,
):

    session = usage_manager.get_session()

    evaluation_manager = MagicMock()

    correction_manager = CorrectionManager(

        config=config,

        workspace_manager=(
            usage_manager.workspace_manager
        ),

        evaluation_manager=evaluation_manager,

        usage_manager=usage_manager,

    )

    initial_evaluation = WebsiteEvaluationResult(

        project_id="project_another",

        passed=True,

        status="passed",

        score=100,

    )

    result = correction_manager.correct_website(

        project_id=session.project_id,

        plan=website_plan,

        initial_evaluation=initial_evaluation,

        save_report=False,

    )

    assert result.success is False

    assert result.status == "failed"

    assert "another project" in result.error

    evaluation_manager.evaluate_website \
        .assert_not_called()