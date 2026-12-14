import pytest
from pydantic import ValidationError

from app.core.schemas import (
    PlanStep,
    WebsitePlan,
)

def test_create_plan_step():

    step = PlanStep(
        step_id=1,
        title="Create homepage",
        description="Generate index.html",
        target_files=["index.html"],
    )

    assert step.step_id == 1

    assert step.status == "pending"


def test_create_website_plan():

    plan = WebsitePlan(
        project_name="personal-blog",
        description="Responsive blog website",
        pages=["index.html"],
        steps=[
            PlanStep(
                step_id=1,
                title="Create homepage",
                description="Generate homepage",
            )
        ],
    )

    assert plan.project_name == "personal-blog"

    assert len(plan.steps) == 1

    assert len(plan.pages) == 1


def test_invalid_step_id():

    with pytest.raises(ValidationError):

        PlanStep(
            step_id=0,
            title="Invalid step",
            description="Invalid step ID",
        )


def test_empty_website_pages():

    with pytest.raises(ValidationError):

        WebsitePlan(
            project_name="invalid-project",
            description="Invalid website",
            pages=[],
            steps=[
                PlanStep(
                    step_id=1,
                    title="Create website",
                    description="Generate website",
                )
            ],
        )


def test_maximum_website_pages():

    with pytest.raises(ValidationError):

        WebsitePlan(
            project_name="large-project",
            description="Too many pages",
            pages=[
                "index.html",
                "about.html",
                "blog.html",
                "contact.html",
                "services.html",
                "products.html",
            ],
            steps=[
                PlanStep(
                    step_id=1,
                    title="Create website",
                    description="Generate website",
                )
            ],
        )