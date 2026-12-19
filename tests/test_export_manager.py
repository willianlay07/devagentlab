import io
import zipfile

import pytest

from app.managers.export_manager import (
    WebsiteExportError,
    WebsiteExportManager,
)


def test_exports_website_files(tmp_path):
    (tmp_path / "index.html").write_text(
        "<h1>Hello World</h1>"
    )

    (tmp_path / "README.md").write_text(
        "Example website"
    )

    css_directory = tmp_path / "assets" / "css"
    css_directory.mkdir(parents=True)

    (css_directory / "output.css").write_text(
        "body { color: blue; }"
    )

    manager = WebsiteExportManager()

    result = manager.build_zip(tmp_path)

    with zipfile.ZipFile(io.BytesIO(result)) as archive:
        assert set(archive.namelist()) == {
            "index.html",
            "README.md",
            "assets/css/output.css",
        }

        assert archive.read("index.html") == (
            b"<h1>Hello World</h1>"
        )


def test_excludes_private_files(tmp_path):
    (tmp_path / "index.html").write_text("Hello")
    (tmp_path / ".env").write_text("SECRET=test")
    (tmp_path / "config.json").write_text("{}")

    reports = tmp_path / "reports"
    reports.mkdir()

    (reports / "usage.json").write_text("{}")

    manager = WebsiteExportManager()

    result = manager.build_zip(tmp_path)

    with zipfile.ZipFile(io.BytesIO(result)) as archive:
        assert archive.namelist() == ["index.html"]


def test_excludes_symlink_files(tmp_path):
    workspace = tmp_path / "workspace"
    workspace.mkdir()

    (workspace / "index.html").write_text("Hello")

    external_file = tmp_path / "private.html"
    external_file.write_text("Private content")

    (workspace / "linked.html").symlink_to(
        external_file
    )

    manager = WebsiteExportManager()

    result = manager.build_zip(workspace)

    with zipfile.ZipFile(io.BytesIO(result)) as archive:
        assert "linked.html" not in archive.namelist()


def test_requires_index_html(tmp_path):
    manager = WebsiteExportManager()

    with pytest.raises(
        WebsiteExportError,
        match="index.html is missing",
    ):
        manager.build_zip(tmp_path)


def test_enforces_size_limit(tmp_path):
    (tmp_path / "index.html").write_text(
        "A" * 100
    )

    manager = WebsiteExportManager()
    manager.MAX_TOTAL_BYTES = 50

    with pytest.raises(
        WebsiteExportError,
        match="size limit",
    ):
        manager.build_zip(tmp_path)


def test_enforces_file_limit(tmp_path):
    (tmp_path / "index.html").write_text("Home")
    (tmp_path / "about.html").write_text("About")

    manager = WebsiteExportManager()
    manager.MAX_FILES = 1

    with pytest.raises(
        WebsiteExportError,
        match="file limit",
    ):
        manager.build_zip(tmp_path)


def test_builds_safe_filename():
    manager = WebsiteExportManager()

    assert (
        manager.build_filename("Studio North")
        == "studio-north.zip"
    )


def test_handles_empty_filename():
    manager = WebsiteExportManager()

    assert (
        manager.build_filename("!!!")
        == "website.zip"
    )