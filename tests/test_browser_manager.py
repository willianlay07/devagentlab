from pathlib import Path
from unittest.mock import MagicMock, patch
from urllib.error import HTTPError
from urllib.request import urlopen
from uuid import uuid4

import pytest

from app.core.config import AgentConfig

from app.core.schemas import (
    BrowserIssue,
    BrowserPageResult,
)

from app.core.exceptions import (
    BrowserValidationError,
)

from app.managers.workspace_manager import (
    WorkspaceManager,
)

from app.managers.browser_manager import (
    BrowserManager,
)


# -----------------------------------------
# Test fixtures
# -----------------------------------------

@pytest.fixture
def browser_setup(tmp_path):

    config = AgentConfig(

        _env_file=None,

        openai_api_key="test-key",

        workspace_root=(
            tmp_path / "workspaces"
        ),

        browser_artifact_root=(
            tmp_path / "browser_reports"
        ),

        browser_settle_time_ms=0,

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

        '<html><head>'
        '<link rel="stylesheet" '
        'href="assets/css/style.css">'
        '</head><body>Hello</body></html>',

        encoding="utf-8",

    )

    (css_directory / "input.css").write_text(

        '@import "tailwindcss";',

        encoding="utf-8",

    )

    (css_directory / "style.css").write_text(

        "body{color:black}",

        encoding="utf-8",

    )

    (workspace / "README.md").write_text(

        "# Test website",

        encoding="utf-8",

    )

    manager = BrowserManager(

        config=config,

        workspace_manager=workspace_manager,

    )

    return {

        "manager": manager,

        "project_id": project_id,

        "workspace": workspace,

    }


# -----------------------------------------
# Page discovery tests
# -----------------------------------------

def test_discover_single_page(
    browser_setup,
):

    manager = browser_setup["manager"]

    pages = manager.discover_pages(
        browser_setup["project_id"]
    )

    assert pages == ["index.html"]


def test_discover_multiple_pages(
    browser_setup,
):

    manager = browser_setup["manager"]

    workspace = browser_setup["workspace"]

    (workspace / "about.html").write_text(
        "<h1>About</h1>",
        encoding="utf-8",
    )

    (workspace / "blog.html").write_text(
        "<h1>Blog</h1>",
        encoding="utf-8",
    )

    pages = manager.discover_pages(
        browser_setup["project_id"]
    )

    assert pages == [
        "index.html",
        "about.html",
        "blog.html",
    ]


def test_missing_homepage(
    browser_setup,
):

    manager = browser_setup["manager"]

    workspace = browser_setup["workspace"]

    (workspace / "index.html").unlink()

    with pytest.raises(
        BrowserValidationError
    ):

        manager.discover_pages(
            browser_setup["project_id"]
        )


def test_page_limit(
    browser_setup,
):

    manager = browser_setup["manager"]

    workspace = browser_setup["workspace"]

    for index in range(5):

        (
            workspace / f"page{index}.html"
        ).write_text(
            "<h1>Test</h1>",
            encoding="utf-8",
        )

    with pytest.raises(
        BrowserValidationError
    ):

        manager.discover_pages(
            browser_setup["project_id"]
        )


# -----------------------------------------
# Compiled CSS validation
# -----------------------------------------

def test_compiled_css_exists(
    browser_setup,
):

    manager = browser_setup["manager"]

    manager.validate_compiled_css(
        browser_setup["project_id"]
    )


def test_missing_compiled_css(
    browser_setup,
):

    manager = browser_setup["manager"]

    workspace = browser_setup["workspace"]

    (
        workspace / "assets/css/style.css"
    ).unlink()

    with pytest.raises(
        BrowserValidationError
    ):

        manager.validate_compiled_css(
            browser_setup["project_id"]
        )


def test_empty_compiled_css(
    browser_setup,
):

    manager = browser_setup["manager"]

    workspace = browser_setup["workspace"]

    (
        workspace / "assets/css/style.css"
    ).write_text(
        "",
        encoding="utf-8",
    )

    with pytest.raises(
        BrowserValidationError
    ):

        manager.validate_compiled_css(
            browser_setup["project_id"]
        )


# -----------------------------------------
# Website snapshot tests
# -----------------------------------------

def test_prepare_site_files(
    browser_setup,
):

    manager = browser_setup["manager"]

    files = manager.prepare_site_files(
        browser_setup["project_id"]
    )

    assert "index.html" in files

    assert "assets/css/style.css" in files

    assert isinstance(
        files["index.html"],
        bytes,
    )


def test_internal_files_not_served(
    browser_setup,
):

    manager = browser_setup["manager"]

    files = manager.prepare_site_files(
        browser_setup["project_id"]
    )

    assert "README.md" not in files

    assert "assets/css/input.css" not in files


# -----------------------------------------
# Local HTTP server tests
# -----------------------------------------

def test_local_server_serves_homepage(
    browser_setup,
):

    manager = browser_setup["manager"]

    files = manager.prepare_site_files(
        browser_setup["project_id"]
    )

    with manager.start_local_server(
        files
    ) as base_url:

        with urlopen(
            base_url + "/",
            timeout=3,
        ) as response:

            assert response.status == 200

            assert b"Hello" in response.read()


def test_local_server_rejects_unknown_file(
    browser_setup,
):

    manager = browser_setup["manager"]

    files = manager.prepare_site_files(
        browser_setup["project_id"]
    )

    with manager.start_local_server(
        files
    ) as base_url:

        with pytest.raises(HTTPError) as error:

            urlopen(
                base_url + "/README.md",
                timeout=3,
            )

        assert error.value.code == 404


# -----------------------------------------
# URL validation tests
# -----------------------------------------

@pytest.mark.parametrize(

    "url, expected",

    [

        (
            "http://127.0.0.1:5000/index.html",
            True,
        ),

        (
            "http://127.0.0.1:5001/index.html",
            False,
        ),

        (
            "https://example.com/style.css",
            False,
        ),

        (
            "file:///etc/passwd",
            False,
        ),

    ],

)
def test_local_url_validation(
    browser_setup,
    url,
    expected,
):

    manager = browser_setup["manager"]

    assert manager.is_local_url(

        url=url,

        base_url="http://127.0.0.1:5000",

    ) is expected


# -----------------------------------------
# Viewport tests
# -----------------------------------------

def test_viewport_configuration(
    browser_setup,
):

    manager = browser_setup["manager"]

    viewports = manager.get_viewports()

    assert len(viewports) == 2

    assert viewports[0]["name"] == "desktop"

    assert viewports[0]["width"] == 1440

    assert viewports[1]["name"] == "mobile"

    assert viewports[1]["width"] == 390


@pytest.mark.parametrize(

    "document_width, viewport_width, expected",

    [

        (390, 390, False),

        (392, 390, False),

        (480, 390, True),

    ],

)
def test_horizontal_overflow(
    browser_setup,
    document_width,
    viewport_width,
    expected,
):

    manager = browser_setup["manager"]

    assert manager.has_horizontal_overflow(

        document_width,

        viewport_width,

    ) is expected


# -----------------------------------------
# Navigation link tests
# -----------------------------------------

def test_broken_internal_links(
    browser_setup,
):

    manager = browser_setup["manager"]

    broken_links = manager.find_broken_links(

        links=[
            "index.html",
            "about.html",
            "missing.html",
            "#contact",
            "mailto:hello@example.com",
            "https://example.com",
        ],

        page_url=(
            "http://127.0.0.1:5000/index.html"
        ),

        base_url=(
            "http://127.0.0.1:5000"
        ),

        site_files={
            "index.html": b"homepage",
            "about.html": b"about",
        },

    )

    assert broken_links == [
        "missing.html"
    ]


# -----------------------------------------
# Browser result helpers
# -----------------------------------------

def create_page_result(
    viewport,
    success=True,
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

        issues=(

            []

            if success

            else [

                BrowserIssue(

                    category="layout",

                    severity="error",

                    message="Horizontal overflow.",

                )

            ]

        ),

    )


# -----------------------------------------
# Summary tests
# -----------------------------------------

def test_successful_summary(
    browser_setup,
):

    manager = browser_setup["manager"]

    result = manager.summarize_results(

        project_id=(
            browser_setup["project_id"]
        ),

        pages=["index.html"],

        page_results=[

            create_page_result("desktop"),

            create_page_result("mobile"),

        ],

    )

    assert result.success is True

    assert result.total_pages == 1

    assert result.total_checks == 2

    assert result.passed_checks == 2

    assert result.total_errors == 0


def test_failed_summary(
    browser_setup,
):

    manager = browser_setup["manager"]

    result = manager.summarize_results(

        project_id=(
            browser_setup["project_id"]
        ),

        pages=["index.html"],

        page_results=[

            create_page_result("desktop"),

            create_page_result(
                "mobile",
                success=False,
            ),

        ],

    )

    assert result.success is False

    assert result.passed_checks == 1

    assert result.failed_checks == 1

    assert result.total_errors == 1


def test_incomplete_summary(
    browser_setup,
):

    manager = browser_setup["manager"]

    result = manager.summarize_results(

        project_id=(
            browser_setup["project_id"]
        ),

        pages=["index.html"],

        page_results=[

            create_page_result("desktop"),

        ],

    )

    assert result.success is False


# -----------------------------------------
# Mocked browser workflow test
# -----------------------------------------

def test_complete_browser_workflow(
    browser_setup,
):

    manager = browser_setup["manager"]

    project_id = browser_setup["project_id"]

    with patch(

        "app.managers.browser_manager.sync_playwright"

    ) as mock_playwright:

        browser = MagicMock()

        playwright = (
            mock_playwright.return_value
            .__enter__.return_value
        )

        playwright.chromium.launch.return_value = (
            browser
        )

        with patch.object(

            manager,

            "validate_page",

            side_effect=[

                create_page_result("desktop"),

                create_page_result("mobile"),

            ],

        ) as mock_validate:

            result = manager.validate_website(
                project_id
            )

    assert result.success is True

    assert result.total_checks == 2

    assert mock_validate.call_count == 2

    browser.close.assert_called_once()

    report_path = (

        Path(result.artifact_directory)

        / "validation.json"

    )

    assert report_path.is_file()