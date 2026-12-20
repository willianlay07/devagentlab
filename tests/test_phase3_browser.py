import os
import re

from getpass import getpass
from uuid import uuid4

import pytest

from playwright.sync_api import (
    expect,
    sync_playwright,
)


@pytest.mark.skipif(
    os.getenv("DEVAGENT_BROWSER_E2E") != "1",
    reason="Requires running frontend and backend.",
)
def test_browser_project_management():

    username = os.getenv(
        "DEVAGENT_E2E_USERNAME",
        "admin",
    )

    password = getpass("Admin password: ")

    base_url = "http://127.0.0.1:5173"

    project_name = (
        f"E2E Smoke {uuid4().hex[:8]}"
    )

    renamed_project = (
        f"{project_name} Updated"
    )

    with sync_playwright() as playwright:

        browser = playwright.chromium.launch(
            headless=False,
        )

        try:

            page = browser.new_page(
                viewport={
                    "width": 1440,
                    "height": 900,
                },
            )

            # 1. Verify protected route
            page.goto(f"{base_url}/dashboard")

            expect(page).to_have_url(
                re.compile(r".*/login$")
            )

            # 2. Login
            page.get_by_label(
                "Username",
                exact=True,
            ).fill(username)

            page.get_by_label(
                "Password",
                exact=True,
            ).fill(password)

            page.get_by_role(
                "button",
                name="Sign in",
                exact=True,
            ).click()

            expect(page).to_have_url(
                re.compile(r".*/dashboard$")
            )

            # 3. Open New Project
            page.get_by_role(
                "link",
                name="New Project",
                exact=True,
            ).first.click()

            # 4. Verify Try Example button
            page.get_by_role(
                "button",
                name="Try Example",
            ).click()

            expect(
                page.get_by_label(
                    "Project Name",
                    exact=True,
                )
            ).to_have_value("Studio North")

            # 5. Create a draft project
            page.get_by_label(
                "Project Name",
                exact=True,
            ).fill(project_name)

            page.get_by_label(
                "Website Instructions",
                exact=True,
            ).fill(
                "Create a simple responsive static website."
            )

            page.get_by_role(
                "button",
                name="Create Project",
                exact=True,
            ).click()

            generate_button = page.get_by_role(
                "button",
                name="Generate Website",
                exact=True,
            )

            expect(generate_button).to_be_visible()

            # Do not execute the AI agent.

            # 6. Verify session restoration
            page.reload()

            expect(generate_button).to_be_visible()

            # 7. Find the saved project
            page.get_by_role(
                "link",
                name="My Projects",
                exact=True,
            ).first.click()

            card = page.locator("article").filter(
                has_text=project_name
            )

            expect(card).to_be_visible()

            # 8. Rename project
            card.get_by_role(
                "button",
                name="Rename",
            ).click()

            card.get_by_role(
                "textbox",
                name="Project name",
            ).fill(renamed_project)

            card.get_by_role(
                "button",
                name="Save",
                exact=True,
            ).click()

            renamed_card = page.locator(
                "article"
            ).filter(
                has_text=renamed_project
            )

            expect(renamed_card).to_be_visible()

            # 9. Archive project
            page.once(
                "dialog",
                lambda dialog: dialog.accept(),
            )

            renamed_card.get_by_role(
                "button",
                name="Archive",
            ).click()

            expect(renamed_card).to_have_count(0)

            # 10. Logout
            page.get_by_role(
                "button",
                name="Logout",
                exact=True,
            ).click()

            expect(page).to_have_url(
                re.compile(r".*/login$")
            )

            # 11. Verify projects remain protected
            page.goto(f"{base_url}/projects")

            expect(page).to_have_url(
                re.compile(r".*/login$")
            )

        finally:

            browser.close()