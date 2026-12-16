import json
import logging
import mimetypes
import tempfile

from contextlib import contextmanager
from http.server import (
    BaseHTTPRequestHandler,
    ThreadingHTTPServer,
)
from pathlib import Path, PurePosixPath
from threading import Thread
from time import monotonic
from urllib.parse import (
    quote,
    unquote,
    urljoin,
    urlsplit,
)

from playwright.sync_api import (
    Error as PlaywrightError,
    sync_playwright,
)

from app.core.config import AgentConfig

from app.core.schemas import (
    BrowserIssue,
    BrowserPageResult,
    BrowserValidationResult,
)

from app.core.exceptions import (
    DevAgentError,
    BrowserValidationError,
)

from app.managers.workspace_manager import (
    WorkspaceManager,
)


logger = logging.getLogger(__name__)


class BrowserManager:

    ALLOWED_ASSET_EXTENSIONS = {
        ".html",
        ".css",
        ".js",
        ".png",
        ".jpg",
        ".jpeg",
        ".webp",
        ".svg",
        ".ico",
        ".json",
    }

    COMPILED_CSS = "assets/css/style.css"

    def __init__(
        self,
        config: AgentConfig,
        workspace_manager: WorkspaceManager,
    ):

        self.config = config

        self.workspace_manager = workspace_manager

        self.artifact_root = (
            config.browser_artifact_path
        )

    # -----------------------------------------
    # Discover website pages
    # -----------------------------------------

    def discover_pages(
        self,
        project_id: str,
    ) -> list[str]:

        files = (
            self.workspace_manager.list_files(
                project_id
            )
        )

        pages = sorted(
            filename
            for filename in files
            if filename.lower().endswith(".html")
        )

        if "index.html" not in pages:

            raise BrowserValidationError(
                "Website homepage index.html is missing."
            )

        if (
            len(pages)
            > self.config.browser_max_pages
        ):

            raise BrowserValidationError(
                "Website exceeds the browser "
                "validation page limit."
            )

        # Always validate homepage first.

        return [
            "index.html",
            *[
                page
                for page in pages
                if page != "index.html"
            ],
        ]

    # -----------------------------------------
    # Validate compiled stylesheet
    # -----------------------------------------

    def validate_compiled_css(
        self,
        project_id: str,
    ) -> None:

        path = (
            self.workspace_manager.resolve_file_path(
                project_id,
                self.COMPILED_CSS,
            )
        )

        if not path.is_file():

            raise BrowserValidationError(
                "Compiled stylesheet is missing. "
                "Compile Tailwind CSS first."
            )

        if path.stat().st_size == 0:

            raise BrowserValidationError(
                "Compiled stylesheet is empty."
            )

    # -----------------------------------------
    # Prepare approved website files
    # -----------------------------------------

    def prepare_site_files(
        self,
        project_id: str,
    ) -> dict[str, bytes]:

        files = (
            self.workspace_manager.list_files(
                project_id
            )
        )

        if len(files) > self.config.max_project_files:

            raise BrowserValidationError(
                "Project file limit exceeded."
            )

        site_files = {}

        for filename in files:

            suffix = Path(filename).suffix.lower()

            if suffix not in self.ALLOWED_ASSET_EXTENSIONS:

                continue

            # Do not serve Tailwind source CSS.

            if filename == "assets/css/input.css":

                continue

            path = (
                self.workspace_manager.resolve_file_path(
                    project_id,
                    filename,
                )
            )

            if not path.is_file():

                continue

            if (
                path.stat().st_size
                > self.config.max_file_size_bytes
            ):

                raise BrowserValidationError(
                    f"Website file exceeds size limit: "
                    f"{filename}"
                )

            site_files[filename] = path.read_bytes()

        return site_files

    # -----------------------------------------
    # Temporary local website server
    # -----------------------------------------

    @contextmanager
    def start_local_server(
        self,
        site_files: dict[str, bytes],
    ):

        class WebsiteHandler(
            BaseHTTPRequestHandler
        ):

            def log_message(
                self,
                format,
                *args,
            ):

                # Suppress default HTTP server logs.

                pass

            def do_GET(self):

                self.serve_file(
                    include_body=True
                )

            def do_HEAD(self):

                self.serve_file(
                    include_body=False
                )

            def serve_file(
                self,
                include_body: bool,
            ):

                try:

                    request_path = unquote(
                        urlsplit(self.path).path
                    )

                except ValueError:

                    self.send_error(400)

                    return

                if request_path == "/":

                    filename = "index.html"

                else:

                    filename = (
                        request_path.lstrip("/")
                    )

                parts = PurePosixPath(
                    filename
                ).parts

                if (
                    "\\" in filename
                    or ".." in parts
                    or any(
                        part.startswith(".")
                        for part in parts
                    )
                ):

                    self.send_error(403)

                    return

                content = site_files.get(
                    filename
                )

                if content is None:

                    self.send_error(404)

                    return

                content_type = (
                    mimetypes.guess_type(
                        filename
                    )[0]
                    or "application/octet-stream"
                )

                self.send_response(200)

                self.send_header(
                    "Content-Type",
                    content_type,
                )

                self.send_header(
                    "Content-Length",
                    str(len(content)),
                )

                self.send_header(
                    "Cache-Control",
                    "no-store",
                )

                self.send_header(
                    "X-Content-Type-Options",
                    "nosniff",
                )

                self.send_header(
                    "Content-Security-Policy",
                    (
                        "default-src 'self'; "
                        "script-src 'self' 'unsafe-inline'; "
                        "style-src 'self' 'unsafe-inline'; "
                        "img-src 'self' data: blob:; "
                        "font-src 'self' data:; "
                        "connect-src 'none'; "
                        "object-src 'none'; "
                        "frame-src 'none'; "
                        "worker-src 'none'; "
                        "form-action 'none'; "
                        "base-uri 'self'"
                    ),
                )

                self.end_headers()

                if include_body:

                    self.wfile.write(content)

        server = ThreadingHTTPServer(
            ("127.0.0.1", 0),
            WebsiteHandler,
        )

        server.daemon_threads = True

        thread = Thread(
            target=server.serve_forever,
            daemon=True,
        )

        thread.start()

        host, port = server.server_address

        try:

            yield f"http://{host}:{port}"

        finally:

            server.shutdown()

            server.server_close()

            thread.join(timeout=5)

    # -----------------------------------------
    # URL origin validation
    # -----------------------------------------

    def is_local_url(
        self,
        url: str,
        base_url: str,
    ) -> bool:

        try:

            target = urlsplit(url)

            base = urlsplit(base_url)

            return (
                target.scheme == base.scheme
                and target.hostname == base.hostname
                and target.port == base.port
                and target.username is None
                and target.password is None
            )

        except ValueError:

            return False

    # -----------------------------------------
    # Get browser viewport definitions
    # -----------------------------------------

    def get_viewports(self) -> list[dict]:

        return [

            {
                "name": "desktop",
                "width": (
                    self.config.browser_desktop_width
                ),
                "height": (
                    self.config.browser_desktop_height
                ),
                "is_mobile": False,
                "has_touch": False,
            },

            {
                "name": "mobile",
                "width": (
                    self.config.browser_mobile_width
                ),
                "height": (
                    self.config.browser_mobile_height
                ),
                "is_mobile": True,
                "has_touch": True,
            },

        ]

    # -----------------------------------------
    # Check horizontal overflow
    # -----------------------------------------

    def has_horizontal_overflow(
        self,
        document_width: int,
        viewport_width: int,
    ) -> bool:

        # Allow a small rounding tolerance.

        return document_width > viewport_width + 2

    # -----------------------------------------
    # Check internal navigation links
    # -----------------------------------------

    def find_broken_links(
        self,
        links: list[str],
        page_url: str,
        base_url: str,
        site_files: dict[str, bytes],
    ) -> list[str]:

        broken_links = set()

        for href in links:

            href = href.strip()

            if not href:

                continue

            if href.startswith("#"):

                # Fragment target validation will
                # be added in a later iteration.

                continue

            try:

                target_url = urljoin(
                    page_url,
                    href,
                )

                target = urlsplit(
                    target_url
                )

            except ValueError:

                broken_links.add(href)

                continue

            # Email and telephone links are valid
            # static website links.

            if target.scheme in {
                "mailto",
                "tel",
            }:

                continue

            if target.scheme == "javascript":

                broken_links.add(href)

                continue

            # External navigation links are not
            # opened by our validation browser.

            if not self.is_local_url(
                target_url,
                base_url,
            ):

                continue

            filename = unquote(
                target.path
            ).lstrip("/")

            if not filename:

                filename = "index.html"

            if filename not in site_files:

                broken_links.add(href)

        return sorted(broken_links)

    # -----------------------------------------
    # Validate one page and viewport
    # -----------------------------------------

    def validate_page(
        self,
        browser,
        page_name: str,
        viewport: dict,
        base_url: str,
        site_files: dict[str, bytes],
        artifact_directory: Path,
    ) -> BrowserPageResult:

        started_at = monotonic()

        result = BrowserPageResult(

            page=page_name,

            viewport=viewport["name"],

            width=viewport["width"],

            height=viewport["height"],

        )

        context = None

        seen_issues = set()

        error_detected = False

        page_url = (
            base_url
            + "/"
            + quote(page_name, safe="/")
        )

        def add_issue(
            category: str,
            message: str,
            url: str = "",
            severity: str = "error",
        ):

            nonlocal error_detected

            if severity == "error":

                error_detected = True

            message = str(message)[:2000]

            url = str(url)[:2000]

            key = (
                category,
                message,
                url,
                severity,
            )

            if key in seen_issues:

                return

            if (
                len(result.issues)
                >= self.config.browser_max_issues_per_page
            ):

                result.dropped_issue_count += 1

                return

            seen_issues.add(key)

            result.issues.append(
                BrowserIssue(

                    category=category,

                    severity=severity,

                    message=message,

                    url=url,

                )
            )

        def handle_console(message):

            if message.type == "error":

                add_issue(
                    category="console",
                    message=message.text,
                )

            elif message.type == "warning":

                add_issue(
                    category="console",
                    message=message.text,
                    severity="warning",
                )

        def handle_page_error(error):

            add_issue(
                category="javascript",
                message=str(error),
            )

        def handle_response(response):

            if response.status >= 400:

                add_issue(

                    category="network",

                    message=(
                        f"HTTP {response.status}"
                    ),

                    url=response.url,

                )

        def handle_request_failed(request):

            add_issue(

                category="network",

                message=(
                    request.failure
                    or "Network request failed."
                ),

                url=request.url,

            )

        def handle_route(route):

            request = route.request

            if (
                request.method in {"GET", "HEAD"}
                and self.is_local_url(
                    request.url,
                    base_url,
                )
            ):

                route.continue_()

            else:

                add_issue(

                    category="security",

                    message=(
                        "Disallowed browser request blocked."
                    ),

                    url=request.url,

                )

                route.abort()

        try:

            context = browser.new_context(

                viewport={
                    "width": viewport["width"],
                    "height": viewport["height"],
                },

                is_mobile=viewport["is_mobile"],

                has_touch=viewport["has_touch"],

                device_scale_factor=1,

                service_workers="block",

                accept_downloads=False,

            )

            context.set_default_timeout(
                self.config.browser_navigation_timeout_ms
            )

            context.route(
                "**/*",
                handle_route,
            )

            page = context.new_page()

            page.on(
                "console",
                handle_console,
            )

            page.on(
                "pageerror",
                handle_page_error,
            )

            page.on(
                "response",
                handle_response,
            )

            page.on(
                "requestfailed",
                handle_request_failed,
            )

            # ---------------------------------
            # Navigate to generated website
            # ---------------------------------

            response = page.goto(

                page_url,

                wait_until="load",

                timeout=(
                    self.config
                    .browser_navigation_timeout_ms
                ),

            )

            if response is not None:

                result.status_code = (
                    response.status
                )

            if (
                response is None
                or response.status >= 400
            ):

                add_issue(

                    category="navigation",

                    message=(
                        "Website page failed to load."
                    ),

                    url=page_url,

                )

            # Small bounded settling period for
            # initial JavaScript and animations.

            if self.config.browser_settle_time_ms:

                page.wait_for_timeout(
                    self.config.browser_settle_time_ms
                )

            result.title = page.title()[:500]

            # ---------------------------------
            # Collect DOM and layout metrics
            # ---------------------------------

            metrics = page.evaluate(
                """
                () => {
                    const root = document.documentElement;
                    const body = document.body;

                    const stylesheets = Array.from(
                        document.styleSheets
                    );

                    const compiledStylesheet = stylesheets.some(
                        sheet => {
                            if (!sheet.href || sheet.disabled) {
                                return false;
                            }

                            try {
                                const url = new URL(sheet.href);

                                return (
                                    url.origin === location.origin
                                    && url.pathname ===
                                       '/assets/css/style.css'
                                    && sheet.cssRules.length > 0
                                );
                            } catch {
                                return false;
                            }
                        }
                    );

                    return {
                        documentWidth: Math.max(
                            root.scrollWidth,
                            body ? body.scrollWidth : 0
                        ),

                        viewportWidth: root.clientWidth,

                        stylesheetLoaded: compiledStylesheet,

                        links: Array.from(
                            document.querySelectorAll('a[href]')
                        )
                        .slice(0, 500)
                        .map(
                            link => link.getAttribute('href')
                        )
                    };
                }
                """
            )

            result.document_width = (
                metrics["documentWidth"]
            )

            result.viewport_width = (
                metrics["viewportWidth"]
            )

            result.stylesheet_loaded = (
                metrics["stylesheetLoaded"]
            )

            result.horizontal_overflow = (
                self.has_horizontal_overflow(

                    document_width=(
                        result.document_width
                    ),

                    viewport_width=(
                        result.viewport_width
                    ),

                )
            )

            if result.horizontal_overflow:

                add_issue(

                    category="layout",

                    message=(
                        "Horizontal overflow detected: "
                        f"document width "
                        f"{result.document_width}px, "
                        f"viewport width "
                        f"{result.viewport_width}px."
                    ),

                )

            if not result.stylesheet_loaded:

                add_issue(

                    category="stylesheet",

                    message=(
                        "Compiled Tailwind stylesheet "
                        "was not loaded correctly."
                    ),

                )

            # Detect missing mobile viewport setup.

            if viewport["is_mobile"]:

                if (
                    result.viewport_width
                    > viewport["width"] + 2
                ):

                    add_issue(

                        category="layout",

                        message=(
                            "Mobile layout viewport is "
                            "wider than the configured "
                            "device viewport. Check the "
                            "viewport meta tag."
                        ),

                    )

            # ---------------------------------
            # Check internal navigation links
            # ---------------------------------

            broken_links = self.find_broken_links(

                links=metrics["links"],

                page_url=page.url,

                base_url=base_url,

                site_files=site_files,

            )

            for link in broken_links:

                add_issue(

                    category="broken_link",

                    message=(
                        f"Broken internal link: {link}"
                    ),

                    url=link,

                )

            # ---------------------------------
            # Capture screenshot
            # ---------------------------------

            screenshot_path = (

                artifact_directory

                / viewport["name"]

                / Path(page_name).with_suffix(".png")

            )

            screenshot_path.parent.mkdir(
                parents=True,
                exist_ok=True,
            )

            try:

                page.screenshot(

                    path=str(screenshot_path),

                    full_page=False,

                    animations="disabled",

                    timeout=(
                        self.config
                        .browser_screenshot_timeout_ms
                    ),

                )

                result.screenshot_path = str(
                    screenshot_path
                )

            except PlaywrightError:

                add_issue(

                    category="screenshot",

                    message=(
                        "Unable to capture page screenshot."
                    ),

                    severity="warning",

                )

        except PlaywrightError as error:

            add_issue(

                category="browser",

                message=(
                    f"Browser operation failed: "
                    f"{str(error)[:1000]}"
                ),

                url=page_url,

            )

        finally:

            if context is not None:

                try:

                    context.close()

                except PlaywrightError:

                    add_issue(

                        category="browser",

                        message=(
                            "Unable to close browser context."
                        ),

                    )

            result.success = not error_detected

            result.execution_seconds = round(

                monotonic() - started_at,

                3,

            )

        return result

    # -----------------------------------------
    # Build overall validation result
    # -----------------------------------------

    def summarize_results(
        self,
        project_id: str,
        pages: list[str],
        page_results: list[BrowserPageResult],
        artifact_directory: str = "",
        execution_seconds: float = 0,
        error: str = "",
    ) -> BrowserValidationResult:

        passed_checks = sum(
            result.success
            for result in page_results
        )

        total_checks = len(page_results)

        total_errors = sum(

            issue.severity == "error"

            for result in page_results

            for issue in result.issues

        )

        total_warnings = sum(

            issue.severity == "warning"

            for result in page_results

            for issue in result.issues

        )

        expected_checks = len(pages) * 2

        success = (

            not error

            and expected_checks > 0

            and total_checks == expected_checks

            and passed_checks == expected_checks

        )

        return BrowserValidationResult(

            project_id=project_id,

            success=success,

            total_pages=len(pages),

            total_checks=total_checks,

            passed_checks=passed_checks,

            failed_checks=(
                total_checks - passed_checks
            ),

            total_errors=total_errors,

            total_warnings=total_warnings,

            page_results=page_results,

            artifact_directory=artifact_directory,

            execution_seconds=execution_seconds,

            error=error,

        )

    # -----------------------------------------
    # Validate complete generated website
    # -----------------------------------------

    def validate_website(
        self,
        project_id: str,
    ) -> BrowserValidationResult:

        started_at = monotonic()

        pages = []

        page_results = []

        artifact_directory = None

        error_message = ""

        try:

            pages = self.discover_pages(
                project_id
            )

            self.validate_compiled_css(
                project_id
            )

            site_files = self.prepare_site_files(
                project_id
            )

            project_artifacts = (
                self.artifact_root / project_id
            )

            project_artifacts.mkdir(
                parents=True,
                exist_ok=True,
            )

            artifact_directory = Path(
                tempfile.mkdtemp(
                    prefix="validation_",
                    dir=project_artifacts,
                )
            )

            with self.start_local_server(
                site_files
            ) as base_url:

                with sync_playwright() as playwright:

                    browser = (
                        playwright.chromium.launch(
                            headless=(
                                self.config.browser_headless
                            ),
                            timeout=(
                                self.config
                                .browser_navigation_timeout_ms
                            ),
                            chromium_sandbox=True,
                        )
                    )

                    try:

                        for page_name in pages:

                            for viewport in self.get_viewports():

                                result = self.validate_page(

                                    browser=browser,

                                    page_name=page_name,

                                    viewport=viewport,

                                    base_url=base_url,

                                    site_files=site_files,

                                    artifact_directory=(
                                        artifact_directory
                                    ),

                                )

                                page_results.append(
                                    result
                                )

                    finally:

                        browser.close()

        except DevAgentError as error:

            error_message = str(error)

        except PlaywrightError:

            logger.exception(
                "Browser validation failed."
            )

            error_message = (
                "Unable to execute browser validation. "
                "Check Chromium installation and "
                "browser environment."
            )

        except OSError:

            logger.exception(
                "Browser validation filesystem "
                "or server error."
            )

            error_message = (
                "Unable to prepare browser validation."
            )

        result = self.summarize_results(

            project_id=project_id,

            pages=pages,

            page_results=page_results,

            artifact_directory=(
                str(artifact_directory)
                if artifact_directory
                else ""
            ),

            execution_seconds=round(
                monotonic() - started_at,
                3,
            ),

            error=error_message,

        )

        if artifact_directory is not None:

            report_path = (
                artifact_directory
                / "validation.json"
            )

            try:

                report_path.write_text(

                    json.dumps(

                        result.model_dump(
                            mode="json"
                        ),

                        indent=2,

                        ensure_ascii=False,

                    ),

                    encoding="utf-8",

                )

            except OSError:

                logger.exception(
                    "Unable to save browser report."
                )

                result.success = False

                result.error = (
                    "Unable to save browser "
                    "validation report."
                )

        return result