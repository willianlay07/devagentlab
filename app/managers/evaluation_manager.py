import json
import logging
import re
import tempfile

from pathlib import Path
from time import monotonic

from app.core.config import AgentConfig

from app.core.schemas import (
    WebsitePlan,
    ExecutionResult,
    BrowserValidationResult,
    EvaluationIssue,
    EvaluationCheck,
    WebsiteEvaluationResult,
)

from app.core.exceptions import (
    DevAgentError,
    WebsiteEvaluationError,
)

from app.managers.workspace_manager import (
    WorkspaceManager,
)

from app.managers.execution_manager import (
    ExecutionManager,
)

from app.managers.browser_manager import (
    BrowserManager,
)


logger = logging.getLogger(__name__)


class EvaluationManager:

    SOURCE_SCORE = 20

    BUILD_SCORE = 25

    BROWSER_SCORE = 35

    LAYOUT_SCORE = 20

    REQUIRED_FILES = {
        "index.html",
        "assets/css/input.css",
        "README.md",
    }

    PRIORITY_ORDER = {
        "critical": 0,
        "high": 1,
        "medium": 2,
        "low": 3,
    }

    def __init__(
        self,
        config: AgentConfig,
        workspace_manager: WorkspaceManager,
        execution_manager: ExecutionManager,
        browser_manager: BrowserManager,
    ):

        self.config = config

        self.workspace_manager = workspace_manager

        self.execution_manager = execution_manager

        self.browser_manager = browser_manager

        self.artifact_root = (
            config.evaluation_artifact_path
        )

    # -----------------------------------------
    # Determine required source files
    # -----------------------------------------

    def get_required_files(
        self,
        plan: WebsitePlan | None = None,
    ) -> set[str]:

        required = set(
            self.REQUIRED_FILES
        )

        if plan is not None:

            required.update(plan.pages)

            for step in plan.steps:

                required.update(
                    step.target_files
                )

        # Compiled CSS is a build artifact,
        # not a required source file.

        required.discard(
            "assets/css/style.css"
        )

        return required

    # -----------------------------------------
    # Evaluate generated source files
    # -----------------------------------------

    def evaluate_source(
        self,
        project_id: str,
        plan: WebsitePlan | None = None,
    ) -> tuple[
        EvaluationCheck,
        list[EvaluationIssue],
    ]:

        issues = []

        files = set(
            self.workspace_manager.list_files(
                project_id
            )
        )

        required = self.get_required_files(
            plan
        )

        valid_count = 0

        for filename in sorted(required):

            if filename not in files:

                issues.append(
                    EvaluationIssue(

                        category="source",

                        priority="critical",

                        message=(
                            f"Required source file "
                            f"is missing: {filename}"
                        ),

                        target_file=filename,

                        suggestion=(
                            "Create the missing source "
                            "file according to the "
                            "website requirements."
                        ),

                    )
                )

                continue

            path = (
                self.workspace_manager.resolve_file_path(
                    project_id,
                    filename,
                )
            )

            if (
                not path.is_file()
                or path.stat().st_size == 0
            ):

                issues.append(
                    EvaluationIssue(

                        category="source",

                        priority="high",

                        message=(
                            f"Required source file "
                            f"is empty or invalid: "
                            f"{filename}"
                        ),

                        target_file=filename,

                        suggestion=(
                            "Generate valid content "
                            "for the required file."
                        ),

                    )
                )

                continue

            valid_count += 1

        html_files = {
            filename
            for filename in files
            if filename.lower().endswith(".html")
        }

        if len(html_files) > 5:

            issues.append(
                EvaluationIssue(

                    category="source",

                    priority="high",

                    message=(
                        "Website exceeds the maximum "
                        "of five HTML pages."
                    ),

                    suggestion=(
                        "Reduce the website to the "
                        "supported page limit."
                    ),

                    # Our current tools do not
                    # support deleting files.

                    correctable=False,

                )
            )

        if plan is not None:

            unexpected_pages = (
                html_files - set(plan.pages)
            )

            for filename in sorted(
                unexpected_pages
            ):

                issues.append(
                    EvaluationIssue(

                        category="source",

                        priority="high",

                        message=(
                            f"Unexpected HTML page: "
                            f"{filename}"
                        ),

                        target_file=filename,

                        suggestion=(
                            "Review the unexpected page "
                            "against the website plan."
                        ),

                        correctable=False,

                    )
                )

        score = round(

            valid_count
            / len(required)
            * self.SOURCE_SCORE,

            2,

        )

        passed = not any(
            issue.severity == "error"
            for issue in issues
        )

        check = EvaluationCheck(

            name="source_completeness",

            passed=passed,

            score=score,

            max_score=self.SOURCE_SCORE,

            details=(
                f"{valid_count}/{len(required)} "
                "required source files are valid."
            ),

        )

        return check, issues

    # -----------------------------------------
    # Evaluate Tailwind compilation
    # -----------------------------------------

    def evaluate_build(
        self,
        build_result: ExecutionResult,
    ) -> tuple[
        EvaluationCheck,
        list[EvaluationIssue],
    ]:

        issues = []

        passed = (

            build_result.success

            and build_result.output_file
            == "assets/css/style.css"

            and build_result.output_size_bytes > 0

        )

        if not passed:

            message = (

                build_result.error

                or "Tailwind compilation did not "
                   "produce a valid stylesheet."

            )

            # Infrastructure failures should not
            # trigger unnecessary LLM corrections.

            environment_markers = [

                "not installed",

                "not available",

                "not executable",

                "build environment directory",

                "unable to start build process",

                "unable to prepare or publish",

                "project file limit exceeded",

            ]

            infrastructure_failure = (

                build_result.timed_out

                or any(

                    marker in message.lower()

                    for marker in environment_markers

                )

            )

            diagnostics = (

                build_result.stderr.strip()

                or build_result.stdout.strip()

            )

            if diagnostics:

                message += (

                    "\nCompiler diagnostics:\n"

                    + diagnostics[:3000]

                )

            issues.append(
                EvaluationIssue(

                    category=(

                        "environment"

                        if infrastructure_failure

                        else "build"

                    ),

                    priority="critical",

                    message=message,

                    target_file=(

                        ""

                        if infrastructure_failure

                        else "assets/css/input.css"

                    ),

                    suggestion=(

                        "Inspect the build environment "
                        "and execution limits."

                        if infrastructure_failure

                        else

                        "Inspect input.css and the "
                        "compiler diagnostics. Fix "
                        "invalid Tailwind directives "
                        "or utility classes."

                    ),

                    correctable=(
                        not infrastructure_failure
                    ),

                )
            )

        check = EvaluationCheck(

            name="build_correctness",

            passed=passed,

            score=(
                self.BUILD_SCORE
                if passed
                else 0
            ),

            max_score=self.BUILD_SCORE,

            details=(

                "Tailwind compilation succeeded."

                if passed

                else "Tailwind compilation failed."

            ),

        )

        return check, issues

    # -----------------------------------------
    # Convert browser issue into evaluation issue
    # -----------------------------------------

    def convert_browser_issue(
        self,
        issue,
        page: str,
        viewport: str,
    ) -> EvaluationIssue:

        category = "browser"

        priority = "high"

        target_file = page

        correctable = True

        suggestion = (
            "Inspect the affected page and "
            "its related source files."
        )

        if issue.category == "layout":

            category = "layout"

            suggestion = (

                "Fix the responsive layout. "
                "Inspect container widths, "
                "flexbox, grid, images and "
                "the viewport meta tag."

            )

        elif issue.category == "broken_link":

            category = "navigation"

            suggestion = (

                "Correct the internal navigation "
                "target or create the required page "
                "if it belongs to the website plan."

            )

        elif issue.category == "javascript":

            target_file = ""

            suggestion = (

                "Inspect the page's JavaScript "
                "and associated scripts. Fix "
                "the reported runtime exception."

            )

        elif issue.category == "network":

            suggestion = (

                "Inspect the failed resource URL. "
                "Correct the asset path or "
                "provide a valid local asset."

            )

        elif issue.category == "stylesheet":

            priority = "critical"

            suggestion = (

                "Verify that the page references "
                "assets/css/style.css using "
                "the correct relative path."

            )

        elif issue.category == "security":

            category = "security"

            priority = "critical"

            suggestion = (

                "Remove disallowed external "
                "requests and use supported "
                "local website assets."

            )

        elif issue.category == "browser":

            category = "environment"

            priority = "critical"

            correctable = False

            suggestion = (

                "Inspect the browser execution "
                "environment before retrying."

            )

        elif issue.category == "screenshot":

            priority = "low"

            correctable = False

            suggestion = (

                "Inspect screenshot capture "
                "if visual evidence is required."

            )

        if issue.severity == "warning":

            priority = "low"

        message = issue.message

        if issue.url:

            message += f" URL: {issue.url}"

        return EvaluationIssue(

            category=category,

            severity=issue.severity,

            priority=priority,

            message=message[:4000],

            page=page,

            viewport=viewport,

            target_file=target_file,

            suggestion=suggestion,

            correctable=correctable,

        )

    # -----------------------------------------
    # Evaluate browser validation
    # -----------------------------------------

    def evaluate_browser(
        self,
        browser_result: BrowserValidationResult,
        expected_pages: list[str],
    ) -> tuple[
        list[EvaluationCheck],
        list[EvaluationIssue],
    ]:

        issues = []

        expected_pairs = {

            (page, viewport)

            for page in expected_pages

            for viewport in (
                "desktop",
                "mobile",
            )

        }

        observed_pairs = [

            (result.page, result.viewport)

            for result in browser_result.page_results

        ]

        complete = (

            bool(expected_pairs)

            and set(observed_pairs)
            == expected_pairs

            and len(observed_pairs)
            == len(expected_pairs)

            and not browser_result.error

        )

        if not complete:

            issues.append(
                EvaluationIssue(

                    category="environment",

                    priority="critical",

                    message=(

                        browser_result.error

                        or "Browser validation "
                           "evidence is incomplete."

                    ),

                    suggestion=(

                        "Inspect browser execution "
                        "and rerun validation."

                    ),

                    correctable=False,

                )
            )

        functional_passes = 0

        layout_passes = 0

        for page_result in (
            browser_result.page_results
        ):

            pair = (
                page_result.page,
                page_result.viewport,
            )

            functional_errors = [

                issue

                for issue in page_result.issues

                if (

                    issue.severity == "error"

                    and issue.category != "layout"

                )

            ]

            layout_errors = [

                issue

                for issue in page_result.issues

                if (

                    issue.severity == "error"

                    and issue.category == "layout"

                )

            ]

            functional_passed = (

                page_result.status_code == 200

                and page_result.stylesheet_loaded

                and not functional_errors

                and page_result.dropped_issue_count == 0

            )

            layout_passed = (

                not page_result.horizontal_overflow

                and not layout_errors

                and page_result.viewport_width > 0

                and page_result.document_width > 0

                and page_result.dropped_issue_count == 0

            )

            if (

                pair in expected_pairs

                and functional_passed

            ):

                functional_passes += 1

            if (

                pair in expected_pairs

                and layout_passed

            ):

                layout_passes += 1

            for browser_issue in page_result.issues:

                issues.append(

                    self.convert_browser_issue(

                        issue=browser_issue,

                        page=page_result.page,

                        viewport=page_result.viewport,

                    )

                )

            # Never silently pass incomplete
            # diagnostics caused by issue limits.

            if page_result.dropped_issue_count:

                issues.append(
                    EvaluationIssue(

                        category="environment",

                        priority="critical",

                        message=(

                            "Browser diagnostics "
                            "were truncated. "
                            f"Omitted issues: "
                            f"{page_result.dropped_issue_count}"

                        ),

                        page=page_result.page,

                        viewport=page_result.viewport,

                        suggestion=(

                            "Inspect the website and "
                            "rerun browser validation "
                            "with sufficient diagnostics."

                        ),

                        correctable=False,

                    )
                )

            if (

                not functional_passed

                and not functional_errors

                and not page_result.dropped_issue_count

            ):

                issues.append(
                    EvaluationIssue(

                        category="browser",

                        priority="high",

                        message=(

                            "Page did not satisfy "
                            "required HTTP or "
                            "stylesheet checks."

                        ),

                        page=page_result.page,

                        viewport=page_result.viewport,

                        target_file=page_result.page,

                        suggestion=(

                            "Inspect page loading "
                            "and stylesheet references."

                        ),

                    )
                )

            if (

                not layout_passed

                and not layout_errors

                and not page_result.dropped_issue_count

            ):

                issues.append(
                    EvaluationIssue(

                        category="layout",

                        priority="high",

                        message=(

                            "Page layout metrics "
                            "are invalid or indicate "
                            "horizontal overflow."

                        ),

                        page=page_result.page,

                        viewport=page_result.viewport,

                        target_file=page_result.page,

                        suggestion=(

                            "Inspect the responsive "
                            "layout and viewport setup."

                        ),

                    )
                )

            # A failed page with no retained
            # error must not become a passing check.

            if (

                not page_result.success

                and not functional_errors

                and not layout_errors

                and functional_passed

                and layout_passed

            ):

                functional_passes -= int(
                    pair in expected_pairs
                )

                issues.append(
                    EvaluationIssue(

                        category="environment",

                        priority="critical",

                        message=(

                            "Browser page reported "
                            "failure without sufficient "
                            "diagnostic evidence."

                        ),

                        page=page_result.page,

                        viewport=page_result.viewport,

                        correctable=False,

                    )
                )

        expected_count = len(
            expected_pairs
        )

        functional_score = 0

        layout_score = 0

        if complete and expected_count:

            functional_score = round(

                functional_passes
                / expected_count
                * self.BROWSER_SCORE,

                2,

            )

            layout_score = round(

                layout_passes
                / expected_count
                * self.LAYOUT_SCORE,

                2,

            )

        checks = [

            EvaluationCheck(

                name="browser_functionality",

                passed=(

                    complete

                    and functional_passes
                    == expected_count

                    and browser_result.total_errors == 0
                    or (

                        complete

                        and functional_passes
                        == expected_count

                        and all(

                            issue.category == "layout"

                            for result in
                            browser_result.page_results

                            for issue in result.issues

                            if issue.severity == "error"

                        )

                    )

                ),

                score=functional_score,

                max_score=self.BROWSER_SCORE,

                details=(

                    f"{functional_passes}/"
                    f"{expected_count} functional "
                    "browser checks passed."

                ),

            ),

            EvaluationCheck(

                name="responsive_layout",

                passed=(

                    complete

                    and layout_passes
                    == expected_count

                ),

                score=layout_score,

                max_score=self.LAYOUT_SCORE,

                details=(

                    f"{layout_passes}/"
                    f"{expected_count} responsive "
                    "layout checks passed."

                ),

            ),

        ]

        return checks, issues

    # -----------------------------------------
    # Sort and deduplicate evaluation issues
    # -----------------------------------------

    def prioritize_issues(
        self,
        issues: list[EvaluationIssue],
    ) -> list[EvaluationIssue]:

        unique = {}

        for issue in issues:

            # Remove temporary local server ports
            # from the deduplication key.

            normalized_message = re.sub(

                r"http://127\.0\.0\.1:\d+",

                "[local-site]",

                issue.message,

            )

            key = (

                issue.category,

                issue.severity,

                issue.priority,

                normalized_message,

                issue.page,

                issue.viewport,

                issue.target_file,

                issue.correctable,

            )

            unique.setdefault(
                key,
                issue,
            )

        return sorted(

            unique.values(),

            key=lambda issue: (

                0 if issue.severity == "error" else 1,

                self.PRIORITY_ORDER[
                    issue.priority
                ],

                issue.page,

                issue.viewport,

                issue.message,

            ),

        )

    # -----------------------------------------
    # Build final evaluation result
    # -----------------------------------------

    def build_result(
        self,
        project_id: str,
        checks: list[EvaluationCheck],
        issues: list[EvaluationIssue],
        generated_files: list[str],
        build_result: ExecutionResult | None = None,
        browser_result: BrowserValidationResult | None = None,
        execution_seconds: float = 0,
        error: str = "",
    ) -> WebsiteEvaluationResult:

        prioritized = (
            self.prioritize_issues(issues)
        )

        errors = [

            issue

            for issue in prioritized

            if issue.severity == "error"

        ]

        warnings = [

            issue

            for issue in prioritized

            if issue.severity == "warning"

        ]

        score = round(

            min(

                100,

                sum(
                    check.score
                    for check in checks
                ),

            ),

            2,

        )

        expected_checks = {

            "source_completeness",

            "build_correctness",

            "browser_functionality",

            "responsive_layout",

        }

        actual_checks = {
            check.name
            for check in checks
        }

        mandatory_passed = (

            actual_checks == expected_checks

            and len(checks) == 4

            and all(

                check.passed
                and not check.skipped

                for check in checks

                if check.mandatory

            )

        )

        passed = (

            not error

            and not errors

            and mandatory_passed

            and score
            >= self.config.evaluation_pass_score

        )

        requires_correction = (

            not passed

            and not error

            and bool(errors)

            and all(

                issue.correctable

                for issue in errors

            )

        )

        if passed:

            status = "passed"

        elif requires_correction:

            status = "needs_correction"

        else:

            status = "failed"

        retained = prioritized[
            :self.config.evaluation_max_issues
        ]

        return WebsiteEvaluationResult(

            project_id=project_id,

            passed=passed,

            score=score,

            pass_score=(
                self.config.evaluation_pass_score
            ),

            status=status,

            requires_correction=(
                requires_correction
            ),

            total_errors=len(errors),

            total_warnings=len(warnings),

            dropped_issue_count=(

                len(prioritized)
                - len(retained)

            ),

            checks=checks,

            issues=retained,

            generated_files=generated_files,

            build_result=build_result,

            browser_result=browser_result,

            execution_seconds=execution_seconds,

            error=error,

        )

    # -----------------------------------------
    # Create skipped evaluation checks
    # -----------------------------------------

    def skipped_check(
        self,
        name: str,
        max_score: int,
        reason: str,
    ) -> EvaluationCheck:

        return EvaluationCheck(

            name=name,

            passed=False,

            score=0,

            max_score=max_score,

            skipped=True,

            details=reason,

        )

    # -----------------------------------------
    # Save evaluation report
    # -----------------------------------------

    def save_report(
        self,
        result: WebsiteEvaluationResult,
    ) -> Path:

        # Validate project ID through the existing
        # workspace boundary before constructing
        # an artifact path.

        self.workspace_manager.get_workspace(
            result.project_id
        )

        project_root = (

            self.artifact_root

            / result.project_id

        )

        project_root.mkdir(

            parents=True,

            exist_ok=True,

        )

        report_directory = Path(

            tempfile.mkdtemp(

                prefix="evaluation_",

                dir=project_root,

            )

        )

        report_path = (

            report_directory

            / "evaluation.json"

        )

        payload = result.model_dump(
            mode="json"
        )

        payload["report_path"] = str(
            report_path
        )

        report_path.write_text(

            json.dumps(

                payload,

                indent=2,

                ensure_ascii=False,

            ),

            encoding="utf-8",

        )

        return report_path

    # -----------------------------------------
    # Evaluate complete website
    # -----------------------------------------

    def evaluate_website(
        self,
        project_id: str,
        plan: WebsitePlan | None = None,
        save_report: bool = True,
    ) -> WebsiteEvaluationResult:

        started_at = monotonic()

        checks = []

        issues = []

        generated_files = []

        build_result = None

        browser_result = None

        error_message = ""

        try:

            generated_files = (
                self.workspace_manager.list_files(
                    project_id
                )
            )

            source_check, source_issues = (
                self.evaluate_source(

                    project_id=project_id,

                    plan=plan,

                )
            )

            checks.append(source_check)

            issues.extend(source_issues)

            # Do not build incomplete source.

            if source_check.passed:

                build_result = (
                    self.execution_manager.compile_tailwind(
                        project_id
                    )
                )

                build_check, build_issues = (
                    self.evaluate_build(
                        build_result
                    )
                )

                checks.append(build_check)

                issues.extend(build_issues)

                # Refresh files after compilation.

                generated_files = (
                    self.workspace_manager.list_files(
                        project_id
                    )
                )

                # Never validate stale CSS
                # after a failed compilation.

                if build_check.passed:

                    expected_pages = (

                        sorted(plan.pages)

                        if plan is not None

                        else sorted(

                            filename

                            for filename
                            in generated_files

                            if filename.lower().endswith(
                                ".html"
                            )

                        )

                    )

                    browser_result = (
                        self.browser_manager.validate_website(
                            project_id
                        )
                    )

                    browser_checks, browser_issues = (
                        self.evaluate_browser(

                            browser_result=browser_result,

                            expected_pages=expected_pages,

                        )
                    )

                    checks.extend(browser_checks)

                    issues.extend(browser_issues)

        except DevAgentError as error:

            error_message = str(error)

        except OSError:

            logger.exception(
                "Website evaluation filesystem error."
            )

            error_message = (

                "Unable to access website "
                "evaluation files."

            )

        except Exception:

            logger.exception(
                "Unexpected website evaluation error."
            )

            error_message = (

                "Unexpected website "
                "evaluation failure."

            )

        # Include skipped checks in the result
        # so the report always explains which
        # stages were not executed.

        expected = {

            "source_completeness":
                self.SOURCE_SCORE,

            "build_correctness":
                self.BUILD_SCORE,

            "browser_functionality":
                self.BROWSER_SCORE,

            "responsive_layout":
                self.LAYOUT_SCORE,

        }

        completed = {
            check.name
            for check in checks
        }

        for name, max_score in expected.items():

            if name not in completed:

                checks.append(

                    self.skipped_check(

                        name=name,

                        max_score=max_score,

                        reason=(

                            "Skipped because a "
                            "previous evaluation "
                            "stage did not pass."

                        ),

                    )

                )

        result = self.build_result(

            project_id=project_id,

            checks=checks,

            issues=issues,

            generated_files=generated_files,

            build_result=build_result,

            browser_result=browser_result,

            execution_seconds=round(

                monotonic() - started_at,

                3,

            ),

            error=error_message,

        )

        if save_report and not error_message:

            try:

                report_path = (
                    self.save_report(result)
                )

                result.report_path = str(
                    report_path
                )

            except (OSError, DevAgentError):

                logger.exception(
                    "Unable to save evaluation report."
                )

                result.passed = False

                result.status = "failed"

                result.requires_correction = False

                result.error = (

                    "Unable to save website "
                    "evaluation report."

                )

        return result