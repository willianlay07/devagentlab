from unittest.mock import MagicMock

import pytest

from langchain_core.messages import (
    AIMessage,
    HumanMessage,
    SystemMessage,
)

from app.core.config import AgentConfig

from app.core.schemas import (
    WebsitePlan,
    PlanStep,
)

from app.core.exceptions import PlanningError

from app.agents.planner import TaskPlanner


@pytest.fixture
def config():

    return AgentConfig(
        _env_file=None,
        openai_api_key="test-key",
        max_project_files=30,
    )


@pytest.fixture
def valid_plan():

    return WebsitePlan(
        project_name="personal-blog",
        description="Responsive personal blog",
        pages=[
            "index.html",
            "about.html",
        ],
        design_requirements=[
            "Mobile-first design",
            "Tailwind CSS",
        ],
        steps=[
            PlanStep(
                step_id=1,
                title="Create shared styling",
                description="Prepare Tailwind CSS",
                target_files=[
                    "assets/css/input.css",
                ],
            ),
            PlanStep(
                step_id=2,
                title="Create website pages",
                description="Generate HTML pages",
                target_files=[
                    "index.html",
                    "about.html",
                ],
            ),
            PlanStep(
                step_id=3,
                title="Create documentation",
                description="Generate README",
                target_files=[
                    "README.md",
                ],
            ),
        ],
    )


@pytest.fixture
def mock_model(valid_plan):

    model = MagicMock()

    structured_model = (
        model.with_structured_output.return_value
    )

    structured_model.invoke.return_value = {
        "raw": AIMessage(
            content="",
            usage_metadata={
                "input_tokens": 500,
                "output_tokens": 300,
                "total_tokens": 800,
            },
        ),
        "parsed": valid_plan,
        "parsing_error": None,
    }

    return model


@pytest.fixture
def planner(config, mock_model):

    return TaskPlanner(
        config=config,
        model=mock_model,
    )


def test_build_messages(planner):

    messages = planner.build_messages(
        "Create a personal blog"
    )

    assert len(messages) == 2

    assert isinstance(
        messages[0],
        SystemMessage,
    )

    assert isinstance(
        messages[1],
        HumanMessage,
    )

    assert messages[1].content == (
        "Create a personal blog"
    )


def test_empty_instruction(planner):

    with pytest.raises(PlanningError):

        planner.build_messages("   ")


def test_create_plan(planner):

    result = planner.create_plan(
        "Create a personal blog"
    )

    assert isinstance(
        result["plan"],
        WebsitePlan,
    )

    assert result["plan"].project_name == (
        "personal-blog"
    )


def test_token_usage(planner):

    result = planner.create_plan(
        "Create a personal blog"
    )

    assert result["input_tokens"] == 500

    assert result["output_tokens"] == 300

    assert result["total_tokens"] == 800


def test_missing_homepage(
    planner,
    valid_plan,
):

    valid_plan.pages = [
        "about.html",
    ]

    with pytest.raises(PlanningError):

        planner.validate_plan(valid_plan)


def test_duplicate_pages(
    planner,
    valid_plan,
):

    valid_plan.pages = [
        "index.html",
        "index.html",
    ]

    with pytest.raises(PlanningError):

        planner.validate_plan(valid_plan)


def test_invalid_step_sequence(
    planner,
    valid_plan,
):

    valid_plan.steps[0].step_id = 5

    with pytest.raises(PlanningError):

        planner.validate_plan(valid_plan)


def test_invalid_step_status(
    planner,
    valid_plan,
):

    valid_plan.steps[0].status = "completed"

    with pytest.raises(PlanningError):

        planner.validate_plan(valid_plan)


def test_missing_target_page(
    planner,
    valid_plan,
):

    valid_plan.steps[1].target_files = [
        "index.html",
    ]

    with pytest.raises(PlanningError):

        planner.validate_plan(valid_plan)


def test_unsafe_target_path(
    planner,
    valid_plan,
):

    valid_plan.steps[0].target_files.append(
        "../../outside.html"
    )

    with pytest.raises(PlanningError):

        planner.validate_plan(valid_plan)


def test_unsupported_extension(
    planner,
    valid_plan,
):

    valid_plan.steps[0].target_files.append(
        "server.py"
    )

    with pytest.raises(PlanningError):

        planner.validate_plan(valid_plan)


def test_invalid_model_response(
    planner,
    mock_model,
):

    structured_model = (
        mock_model
        .with_structured_output
        .return_value
    )

    structured_model.invoke.return_value = {
        "raw": AIMessage(content=""),
        "parsed": None,
        "parsing_error": ValueError(
            "Invalid response"
        ),
    }

    with pytest.raises(PlanningError):

        planner.create_plan(
            "Create a personal blog"
        )


def test_model_invocation_failure(
    planner,
    mock_model,
):

    structured_model = (
        mock_model
        .with_structured_output
        .return_value
    )

    structured_model.invoke.side_effect = (
        RuntimeError("API unavailable")
    )

    with pytest.raises(PlanningError):

        planner.create_plan(
            "Create a personal blog"
        )


def test_undeclared_html_page(
    planner,
    valid_plan,
):

    valid_plan.steps[1].target_files.append(
        "extra.html"
    )

    with pytest.raises(PlanningError):

        planner.validate_plan(valid_plan)


def test_missing_required_file(
    planner,
    valid_plan,
):

    valid_plan.steps[2].target_files = [
        "notes.md",
    ]

    with pytest.raises(PlanningError):

        planner.validate_plan(valid_plan)


def test_compiled_css_target_rejected(
    planner,
    valid_plan,
):

    valid_plan.steps[0].target_files.append(
        "assets/css/style.css"
    )

    with pytest.raises(PlanningError):

        planner.validate_plan(valid_plan)


def test_empty_target_files(
    planner,
    valid_plan,
):

    valid_plan.steps[0].target_files = []

    with pytest.raises(PlanningError):

        planner.validate_plan(valid_plan)


def test_valid_plan(
    planner,
    valid_plan,
):

    planner.validate_plan(valid_plan)