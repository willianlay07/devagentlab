from pathlib import Path
from unittest.mock import MagicMock
from uuid import uuid4

import pytest

from app.core.config import AgentConfig

from app.core.schemas import (
    WebsitePlan,
    PlanStep,
    ExecutionResult,
    BrowserIssue,
    BrowserPageResult,
    BrowserValidationResult,
    EvaluationIssue,
    EvaluationCheck,
)

from app.managers.workspace_manager import (
    WorkspaceManager,
)

from app.managers.evaluation_manager import (
    EvaluationManager,
)


# -----------------------------------------
# Test helpers
# -----------------------------------------

def successful_build():

    return ExecutionResult(

        operation="compile_tailwind",

        success=True,

        exit_code=0,

        output_file="assets/css/style.css",

        output_size_bytes=1500,

    )


def browser_page(
    viewport,
    success=True,
    issues=None,
    overflow=False,
):

    return BrowserPageResult(

        page="index.html",

        viewport=viewport,

        width=(
            1440
            if viewport == "desktop"
            else 390
        ),

        height=(
            900
            if viewport == "desktop"
            else 844
        ),

        success=success,

        status_code=200,

        stylesheet_loaded=True,

        viewport_width=(
            1440
            if viewport == "desktop"
            else 390
        ),

        document_width=(

            600

            if overflow

            else (

                1440

                if viewport == "desktop"

                else 390

            )

        ),

        horizontal_overflow=overflow,

        issues=issues or [],

    )


def successful_browser(project_id):

    return BrowserValidationResult(

        project_id=project_id,

        success=True,

        total_pages=1,

        total_checks=2,

        passed_checks=2,

        page_results=[

            browser_page("desktop"),

            browser_page("mobile"),

        ],

    )


# -----------------------------------------
# Test fixture
# -----------------------------------------

@pytest.fixture
def setup(tmp_path):

    config = AgentConfig(

        _env_file=None,

        openai_api_key="test-key",

        workspace_root=(
            tmp_path / "workspaces"
        ),

        evaluation_artifact_root=(
            tmp_path / "evaluation_reports"
        ),

    )

    workspace_manager = WorkspaceManager(
        config
    )

    project_id = (
        f"project_{uuid4().hex}"
    )

    workspace = (
        workspace_manager.create_workspace(
            project_id
        )
    )

    css_directory = (
        workspace / "assets/css"
    )

    css_directory.mkdir(

        parents=True,

        exist_ok=True,

    )

    (workspace / "index.html").write_text(

        "<html><body>Hello</body></html>",

        encoding="utf-8",

    )

    (css_directory / "input.css").write_text(

        '@import "tailwindcss";',

        encoding="utf-8",

    )

    (workspace / "README.md").write_text(

        "# Test website",

        encoding="utf-8",

    )

    execution_manager = MagicMock()

    execution_manager.compile_tailwind.return_value = (
        successful_build()
    )

    browser_manager = MagicMock()

    browser_manager.validate_website.return_value = (
        successful_browser(project_id)
    )

    manager = EvaluationManager(

        config=config,

        workspace_manager=workspace_manager,

        execution_manager=execution_manager,

        browser_manager=browser_manager,

    )

    return {

        "manager": manager,

        "project_id": project_id,

        "workspace": workspace,

        "execution_manager": execution_manager,

        "browser_manager": browser_manager,

    }


# -----------------------------------------
# Source evaluation tests
# -----------------------------------------

def test_required_files(setup):

    manager = setup["manager"]

    assert manager.get_required_files() == {

        "index.html",

        "assets/css/input.css",

        "README.md",

    }


def test_valid_source(setup):

    manager = setup["manager"]

    check, issues = manager.evaluate_source(
        setup["project_id"]
    )

    assert check.passed is True

    assert check.score == 20

    assert issues == []


def test_missing_source_file(setup):

    manager = setup["manager"]

    workspace = setup["workspace"]

    (workspace / "README.md").unlink()

    check, issues = manager.evaluate_source(
        setup["project_id"]
    )

    assert check.passed is False

    assert check.score < 20

    assert any(

        issue.target_file == "README.md"

        for issue in issues

    )


def test_empty_source_file(setup):

    manager = setup["manager"]

    workspace = setup["workspace"]

    (workspace / "index.html").write_text("")

    check, issues = manager.evaluate_source(
        setup["project_id"]
    )

    assert check.passed is False

    assert issues[0].target_file == "index.html"


def test_plan_required_pages(setup):

    manager = setup["manager"]

    plan = WebsitePlan(

        project_name="test",

        description="Test website",

        pages=[
            "index.html",
            "about.html",
        ],

        steps=[

            PlanStep(

                step_id=1,

                title="Create pages",

                description="Generate pages",

                target_files=[
                    "index.html",
                    "about.html",
                ],

            )

        ],

    )

    check, issues = manager.evaluate_source(

        project_id=setup["project_id"],

        plan=plan,

    )

    assert check.passed is False

    assert any(

        issue.target_file == "about.html"

        for issue in issues

    )


def test_unexpected_page_not_correctable(setup):

    manager = setup["manager"]

    workspace = setup["workspace"]

    (workspace / "extra.html").write_text(
        "<h1>Extra</h1>"
    )

    plan = WebsitePlan(

        project_name="test",

        description="Test website",

        pages=["index.html"],

        steps=[

            PlanStep(

                step_id=1,

                title="Create homepage",

                description="Generate homepage",

                target_files=["index.html"],

            )

        ],

    )

    check, issues = manager.evaluate_source(

        setup["project_id"],

        plan,

    )

    assert check.passed is False

    assert any(

        issue.target_file == "extra.html"

        and not issue.correctable

        for issue in issues

    )


# -----------------------------------------
# Build evaluation tests
# -----------------------------------------

def test_successful_build(setup):

    manager = setup["manager"]

    check, issues = manager.evaluate_build(
        successful_build()
    )

    assert check.passed is True

    assert check.score == 25

    assert issues == []


def test_build_failure(setup):

    manager = setup["manager"]

    check, issues = manager.evaluate_build(

        ExecutionResult(

            operation="compile_tailwind",

            success=False,

            exit_code=1,

            stderr="Unknown utility class",

            error="Process exited with code 1.",

        )

    )

    assert check.passed is False

    assert check.score == 0

    assert issues[0].category == "build"

    assert issues[0].correctable is True


def test_build_environment_failure(setup):

    manager = setup["manager"]

    check, issues = manager.evaluate_build(

        ExecutionResult(

            operation="compile_tailwind",

            success=False,

            error="Tailwind CSS CLI is not installed.",

        )

    )

    assert check.passed is False

    assert issues[0].category == "environment"

    assert issues[0].correctable is False


def test_build_timeout(setup):

    manager = setup["manager"]

    check, issues = manager.evaluate_build(

        ExecutionResult(

            operation="compile_tailwind",

            success=False,

            timed_out=True,

            error="Build execution timeout exceeded.",

        )

    )

    assert check.passed is False

    assert issues[0].correctable is False


def test_build_without_output(setup):

    manager = setup["manager"]

    check, issues = manager.evaluate_build(

        ExecutionResult(

            operation="compile_tailwind",

            success=True,

            exit_code=0,

        )

    )

    assert check.passed is False

    assert issues


# -----------------------------------------
# Browser evaluation tests
# -----------------------------------------

def test_successful_browser_evaluation(setup):

    manager = setup["manager"]

    checks, issues = manager.evaluate_browser(

        successful_browser(
            setup["project_id"]
        ),

        expected_pages=["index.html"],

    )

    assert checks[0].score == 35

    assert checks[1].score == 20

    assert all(
        check.passed
        for check in checks
    )

    assert issues == []


def test_mobile_overflow_evaluation(setup):

    manager = setup["manager"]

    browser = successful_browser(
        setup["project_id"]
    )

    browser.page_results[1] = browser_page(

        "mobile",

        success=False,

        overflow=True,

        issues=[

            BrowserIssue(

                category="layout",

                message="Horizontal overflow.",

            )

        ],

    )

    browser.success = False

    browser.total_errors = 1

    checks, issues = manager.evaluate_browser(

        browser,

        expected_pages=["index.html"],

    )

    assert checks[0].passed is True

    assert checks[0].score == 35

    assert checks[1].passed is False

    assert checks[1].score == 10

    assert issues[0].category == "layout"


def test_javascript_error_evaluation(setup):

    manager = setup["manager"]

    browser = successful_browser(
        setup["project_id"]
    )

    browser.page_results[0] = browser_page(

        "desktop",

        success=False,

        issues=[

            BrowserIssue(

                category="javascript",

                message="JavaScript runtime error.",

            )

        ],

    )

    browser.success = False

    browser.total_errors = 1

    checks, issues = manager.evaluate_browser(

        browser,

        expected_pages=["index.html"],

    )

    assert checks[0].passed is False

    assert checks[0].score == 17.5

    assert checks[1].passed is True

    assert issues[0].correctable is True


def test_browser_warning_does_not_fail(setup):

    manager = setup["manager"]

    browser = successful_browser(
        setup["project_id"]
    )

    browser.page_results[0].issues.append(

        BrowserIssue(

            category="screenshot",

            severity="warning",

            message="Screenshot unavailable.",

        )

    )

    checks, issues = manager.evaluate_browser(

        browser,

        expected_pages=["index.html"],

    )

    assert all(
        check.passed
        for check in checks
    )

    assert issues[0].severity == "warning"


def test_incomplete_browser_results(setup):

    manager = setup["manager"]

    browser = successful_browser(
        setup["project_id"]
    )

    browser.page_results.pop()

    checks, issues = manager.evaluate_browser(

        browser,

        expected_pages=["index.html"],

    )

    assert not any(
        check.passed
        for check in checks
    )

    assert issues[0].correctable is False


def test_duplicate_browser_results(setup):

    manager = setup["manager"]

    browser = successful_browser(
        setup["project_id"]
    )

    browser.page_results = [

        browser_page("desktop"),

        browser_page("desktop"),

    ]

    checks, issues = manager.evaluate_browser(

        browser,

        expected_pages=["index.html"],

    )

    assert not any(
        check.passed
        for check in checks
    )

    assert issues


def test_truncated_browser_diagnostics(setup):

    manager = setup["manager"]

    browser = successful_browser(
        setup["project_id"]
    )

    browser.page_results[0].dropped_issue_count = 5

    checks, issues = manager.evaluate_browser(

        browser,

        expected_pages=["index.html"],

    )

    assert not checks[0].passed

    assert any(

        not issue.correctable

        for issue in issues

    )


# -----------------------------------------
# Issue prioritization tests
# -----------------------------------------

def test_issue_priority_order(setup):

    manager = setup["manager"]

    issues = [

        EvaluationIssue(

            category="layout",

            priority="medium",

            message="Layout issue",

        ),

        EvaluationIssue(

            category="build",

            priority="critical",

            message="Build failure",

        ),

    ]

    prioritized = manager.prioritize_issues(
        issues
    )

    assert prioritized[0].priority == "critical"


def test_duplicate_issues_removed(setup):

    manager = setup["manager"]

    issue = EvaluationIssue(

        category="layout",

        message="Horizontal overflow.",

        page="index.html",

        viewport="mobile",

    )

    result = manager.prioritize_issues(
        [issue, issue.model_copy()]
    )

    assert len(result) == 1


# -----------------------------------------
# Complete evaluation workflow tests
# -----------------------------------------

def test_complete_successful_evaluation(setup):

    manager = setup["manager"]

    result = manager.evaluate_website(
        setup["project_id"]
    )

    assert result.passed is True

    assert result.status == "passed"

    assert result.score == 100

    assert result.requires_correction is False

    assert len(result.checks) == 4

    assert Path(result.report_path).is_file()


def test_source_failure_skips_build(setup):

    manager = setup["manager"]

    workspace = setup["workspace"]

    (workspace / "index.html").unlink()

    result = manager.evaluate_website(
        setup["project_id"]
    )

    assert result.passed is False

    assert result.status == "needs_correction"

    setup[
        "execution_manager"
    ].compile_tailwind.assert_not_called()

    setup[
        "browser_manager"
    ].validate_website.assert_not_called()

    assert sum(
        check.skipped
        for check in result.checks
    ) == 3


def test_build_failure_skips_browser(setup):

    manager = setup["manager"]

    setup[
        "execution_manager"
    ].compile_tailwind.return_value = (

        ExecutionResult(

            operation="compile_tailwind",

            success=False,

            error="Invalid CSS.",

        )

    )

    result = manager.evaluate_website(
        setup["project_id"]
    )

    assert result.status == "needs_correction"

    setup[
        "browser_manager"
    ].validate_website.assert_not_called()

    assert result.score == 20


def test_high_score_cannot_override_error(setup):

    manager = setup["manager"]

    browser = successful_browser(
        setup["project_id"]
    )

    browser.page_results[1] = browser_page(

        "mobile",

        success=False,

        overflow=True,

        issues=[

            BrowserIssue(

                category="layout",

                message="Horizontal overflow.",

            )

        ],

    )

    browser.success = False

    browser.total_errors = 1

    setup[
        "browser_manager"
    ].validate_website.return_value = browser

    result = manager.evaluate_website(
        setup["project_id"]
    )

    assert result.score == 90

    assert result.passed is False

    assert result.requires_correction is True


def test_infrastructure_failure_no_correction(setup):

    manager = setup["manager"]

    setup[
        "execution_manager"
    ].compile_tailwind.return_value = (

        ExecutionResult(

            operation="compile_tailwind",

            success=False,

            error="Node.js is not available.",

        )

    )

    result = manager.evaluate_website(
        setup["project_id"]
    )

    assert result.status == "failed"

    assert result.requires_correction is False


def test_browser_environment_failure(setup):

    manager = setup["manager"]

    setup[
        "browser_manager"
    ].validate_website.return_value = (

        BrowserValidationResult(

            project_id=setup["project_id"],

            success=False,

            error="Chromium installation missing.",

        )

    )

    result = manager.evaluate_website(
        setup["project_id"]
    )

    assert result.status == "failed"

    assert result.requires_correction is False


def test_evaluation_without_report(setup):

    manager = setup["manager"]

    result = manager.evaluate_website(

        setup["project_id"],

        save_report=False,

    )

    assert result.passed is True

    assert result.report_path == ""


def test_invalid_project_id(setup):

    manager = setup["manager"]

    result = manager.evaluate_website(
        "../../outside"
    )

    assert result.passed is False

    assert result.status == "failed"

    assert result.report_path == ""


def test_issue_limit_does_not_hide_blockers(setup):

    manager = setup["manager"]

    manager.config = manager.config.model_copy(

        update={
            "evaluation_max_issues": 1
        }

    )

    issues = [

        EvaluationIssue(

            category="layout",

            priority="critical",

            message="Correctable layout error.",

            correctable=True,

        ),

        EvaluationIssue(

            category="environment",

            priority="high",

            message="Browser unavailable.",

            correctable=False,

        ),

    ]

    result = manager.build_result(

        project_id=setup["project_id"],

        checks=[],

        issues=issues,

        generated_files=[],

    )

    assert len(result.issues) == 1

    assert result.total_errors == 2

    assert result.dropped_issue_count == 1

    assert result.requires_correction is False

    assert result.status == "failed"