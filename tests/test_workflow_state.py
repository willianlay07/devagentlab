from operator import add
from typing import Annotated, NotRequired, get_type_hints

from app.core.schemas import (
    InputState,
    OutputState,
    AgentState,
    WebsiteEvaluationResult,
    CorrectionResult,
    ModificationResult,
    TaskUsageResult,
)


def test_input_state_fields():

    assert InputState.__required_keys__ == {
        "instruction"
    }

    assert InputState.__optional_keys__ == {
        "existing_project_id",
        "original_instruction",
    }


def test_output_state_workflow_fields():

    annotations = get_type_hints(
        OutputState,
        include_extras=True,
    )

    assert annotations["evaluation_result"] == (
        NotRequired[WebsiteEvaluationResult | None]
    )

    assert annotations["correction_result"] == (
        NotRequired[CorrectionResult | None]
    )

    assert annotations["modification_result"] == (
        NotRequired[ModificationResult | None]
    )

    assert annotations["usage"] == (
        NotRequired[TaskUsageResult | None]
    )

    assert (
        "task_type"
        in OutputState.__optional_keys__
    )


def test_agent_state_inheritance():

    annotations = get_type_hints(
        AgentState,
        include_extras=True,
    )

    required_fields = {
        "instruction",
        "existing_project_id",
        "task_id",
        "project_id",
        "status",
        "plan",
        "messages",
        "logs",
        "evaluation_result",
        "correction_result",
        "modification_result",
        "usage",
        "timed_out",
    }

    assert required_fields.issubset(
        annotations.keys()
    )

    assert (
        "timed_out"
        in AgentState.__optional_keys__
    )


def test_token_reducers_preserved():

    annotations = get_type_hints(
        AgentState,
        include_extras=True,
    )

    assert annotations["total_input_tokens"] == (
        Annotated[int, add]
    )

    assert annotations["total_output_tokens"] == (
        Annotated[int, add]
    )

    assert annotations["total_tokens"] == (
        Annotated[int, add]
    )