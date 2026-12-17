from decimal import Decimal
from pathlib import Path
from unittest.mock import MagicMock
from uuid import uuid4

import pytest

from app.core.config import AgentConfig

from app.core.exceptions import (
    UsageError,
    UsageBudgetExceededError,
)

from app.managers.workspace_manager import (
    WorkspaceManager,
)

from app.managers.usage_manager import (
    UsageManager,
)


# =========================================
# Test fixture
# =========================================

@pytest.fixture
def setup(tmp_path):

    config = AgentConfig(

        _env_file=None,

        openai_api_key="test-key",

        workspace_root=(
            tmp_path / "workspaces"
        ),

        usage_artifact_root=(
            tmp_path / "usage_reports"
        ),

        usage_max_task_tokens=300000,

        usage_max_task_cost_usd=Decimal("2"),

        usage_input_price_per_million=Decimal("2"),

        usage_output_price_per_million=Decimal("10"),

        usage_enforce_cost_limit=True,

    )

    workspace_manager = WorkspaceManager(
        config
    )

    project_id = f"project_{uuid4().hex}"

    workspace_manager.create_workspace(
        project_id
    )

    manager = UsageManager(

        config=config,

        workspace_manager=workspace_manager,

    )

    manager.start_task(

        task_id=f"task_{uuid4().hex}",

        project_id=project_id,

        task_type="generation",

    )

    return {

        "manager": manager,

        "config": config,

        "workspace_manager": workspace_manager,

        "project_id": project_id,

    }


# =========================================
# Pricing tests
# =========================================

def test_model_pricing(setup):

    manager = setup["manager"]

    assert manager.pricing.configured

    assert (
        manager.pricing.input_price_per_million
        == Decimal("2")
    )


def test_calculate_cost(setup):

    manager = setup["manager"]

    cost = manager.calculate_cost(
        50000,
        10000,
    )

    assert cost == Decimal("0.20")


def test_zero_token_cost(setup):

    assert (
        setup["manager"].calculate_cost(0, 0)
        == Decimal("0")
    )


def test_negative_tokens_rejected(setup):

    with pytest.raises(UsageError):

        setup["manager"].calculate_cost(
            -100,
            50,
        )


def test_unconfigured_pricing(setup):

    config = setup["config"].model_copy(

        update={

            "usage_input_price_per_million":
                Decimal("0"),

            "usage_output_price_per_million":
                Decimal("0"),

            "usage_enforce_cost_limit": False,

        }

    )

    manager = UsageManager(

        config=config,

        workspace_manager=(
            setup["workspace_manager"]
        ),

    )

    assert not manager.pricing.configured

    assert manager.calculate_cost(
        1000, 1000
    ) is None


def test_cost_enforcement_requires_pricing(setup):

    config = setup["config"].model_copy(

        update={

            "usage_input_price_per_million":
                Decimal("0"),

            "usage_enforce_cost_limit": True,

        }

    )

    with pytest.raises(UsageError):

        UsageManager(

            config=config,

            workspace_manager=(
                setup["workspace_manager"]
            ),

        )


# =========================================
# Session tests
# =========================================

def test_initial_usage_session(setup):

    session = setup["manager"].get_session()

    assert session.status == "running"

    assert session.total_tokens == 0

    assert session.remaining_tokens == 300000


def test_duplicate_running_session(setup):

    with pytest.raises(UsageError):

        setup["manager"].start_task(

            task_id="another_task",

            project_id=setup["project_id"],

        )


def test_invalid_task_id(setup):

    with pytest.raises(UsageError):

        setup["manager"].validate_task_id(
            "../../outside"
        )


def test_session_not_initialized(setup):

    manager = UsageManager(

        config=setup["config"],

        workspace_manager=(
            setup["workspace_manager"]
        ),

    )

    with pytest.raises(UsageError):

        manager.get_session()


# =========================================
# Budget validation tests
# =========================================

def test_budget_allows_valid_invocation(setup):

    setup["manager"].validate_budget(

        estimated_input_tokens=64000,

        reserved_output_tokens=8192,

    )


def test_token_budget_exceeded(setup):

    with pytest.raises(
        UsageBudgetExceededError
    ):

        setup["manager"].validate_budget(

            estimated_input_tokens=299000,

            reserved_output_tokens=8192,

        )


def test_cost_budget_exceeded(setup):

    with pytest.raises(
        UsageBudgetExceededError
    ):

        setup["manager"].validate_budget(

            estimated_input_tokens=1000,

            reserved_output_tokens=250000,

        )


def test_cumulative_budget(setup):

    manager = setup["manager"]

    manager.record_model_usage(

        stage="coding",

        operation="first_call",

        input_tokens=250000,

        output_tokens=1000,

    )

    with pytest.raises(
        UsageBudgetExceededError
    ):

        manager.validate_budget(

            estimated_input_tokens=50000,

            reserved_output_tokens=8192,

        )


def test_exact_token_budget_allowed(setup):

    manager = setup["manager"]

    manager.validate_budget(

        estimated_input_tokens=299000,

        reserved_output_tokens=1000,

    )


# =========================================
# Usage accounting tests
# =========================================

def test_record_model_usage(setup):

    manager = setup["manager"]

    manager.record_model_usage(

        stage="planning",

        operation="create_plan",

        input_tokens=1000,

        output_tokens=500,

    )

    session = manager.get_session()

    assert session.total_input_tokens == 1000

    assert session.total_output_tokens == 500

    assert session.total_tokens == 1500

    assert session.model_calls == 1

    assert (
        session.estimated_cost_usd
        == Decimal("0.007")
    )


def test_multiple_stage_accumulation(setup):

    manager = setup["manager"]

    manager.record_model_usage(

        stage="planning",

        operation="plan",

        input_tokens=1000,

        output_tokens=500,

    )

    manager.record_model_usage(

        stage="coding",

        operation="generate",

        input_tokens=2000,

        output_tokens=1000,

    )

    session = manager.get_session()

    assert session.total_tokens == 4500

    assert len(session.stages) == 2

    assert session.model_calls == 2


def test_stage_accumulation(setup):

    manager = setup["manager"]

    for index in range(2):

        manager.record_model_usage(

            stage="coding",

            operation=f"iteration_{index}",

            input_tokens=1000,

            output_tokens=500,

        )

    stage = manager.get_stage("coding")

    assert stage.calls == 2

    assert stage.total_tokens == 3000


def test_remaining_budget(setup):

    manager = setup["manager"]

    manager.record_model_usage(

        stage="coding",

        operation="generate",

        input_tokens=10000,

        output_tokens=5000,

    )

    session = manager.get_session()

    assert session.remaining_tokens == 285000

    assert (
        session.remaining_cost_usd
        == Decimal("1.93")
    )


def test_non_model_execution(setup):

    manager = setup["manager"]

    manager.record_execution(

        stage="build",

        operation="compile_tailwind",

        execution_seconds=0.5,

    )

    session = manager.get_session()

    assert session.total_tokens == 0

    assert session.model_calls == 0

    assert (
        manager.get_stage("build")
        .execution_seconds == 0.5
    )


def test_unknown_usage_blocks_next_call(setup):

    manager = setup["manager"]

    manager.record_model_usage(

        stage="coding",

        operation="failed_request",

        input_tokens=0,

        output_tokens=0,

        success=False,

        usage_known=False,

    )

    session = manager.get_session()

    assert session.unknown_usage_calls == 1

    assert session.estimated_cost_usd is None

    with pytest.raises(
        UsageBudgetExceededError
    ):

        manager.validate_budget(
            1000,
            1000,
        )


# =========================================
# Budget-controlled invocation tests
# =========================================

def test_successful_model_invocation(setup):

    manager = setup["manager"]

    callback = MagicMock(

        return_value={

            "input_tokens": 1000,

            "output_tokens": 500,

            "total_tokens": 1500,

        }

    )

    response = manager.invoke_model(

        stage="coding",

        operation="generate",

        estimated_input_tokens=1200,

        reserved_output_tokens=8192,

        callback=callback,

    )

    callback.assert_called_once()

    assert response["total_tokens"] == 1500

    assert (
        manager.get_session().total_tokens
        == 1500
    )


def test_budget_blocks_model_invocation(setup):

    manager = setup["manager"]

    callback = MagicMock()

    with pytest.raises(
        UsageBudgetExceededError
    ):

        manager.invoke_model(

            stage="coding",

            operation="generate",

            estimated_input_tokens=300000,

            reserved_output_tokens=8192,

            callback=callback,

        )

    callback.assert_not_called()

    assert manager.get_session().model_calls == 0


def test_model_invocation_failure(setup):

    manager = setup["manager"]

    callback = MagicMock(

        side_effect=RuntimeError(
            "API unavailable"
        )

    )

    with pytest.raises(RuntimeError):

        manager.invoke_model(

            stage="coding",

            operation="generate",

            estimated_input_tokens=1000,

            reserved_output_tokens=8192,

            callback=callback,

        )

    session = manager.get_session()

    assert session.failed_model_calls == 1

    assert session.unknown_usage_calls == 1


def test_actual_usage_exceeds_budget(setup):

    manager = setup["manager"]

    callback = MagicMock(

        return_value={

            "input_tokens": 300000,

            "output_tokens": 1000,

            "total_tokens": 301000,

        }

    )

    with pytest.raises(
        UsageBudgetExceededError
    ):

        manager.invoke_model(

            stage="coding",

            operation="generate",

            estimated_input_tokens=1000,

            reserved_output_tokens=8192,

            callback=callback,

        )

    session = manager.get_session()

    assert session.total_tokens == 301000

    assert session.budget_exceeded

    assert session.remaining_tokens == 0


# =========================================
# Finalization tests
# =========================================

def test_finish_task(setup):

    manager = setup["manager"]

    result = manager.finish_task(
        save_report=False
    )

    assert result.status == "completed"

    assert result.completed_at

    assert result.execution_seconds >= 0


def test_finished_session_rejects_new_usage(setup):

    manager = setup["manager"]

    manager.finish_task(
        save_report=False
    )

    with pytest.raises(UsageError):

        manager.record_model_usage(

            stage="coding",

            operation="generate",

            input_tokens=100,

            output_tokens=50,

        )


# =========================================
# Report and project history tests
# =========================================

def test_usage_report_saved(setup):

    manager = setup["manager"]

    result = manager.finish_task()

    assert Path(result.report_path).is_file()


def test_project_usage_aggregation(setup):

    manager = setup["manager"]

    project_id = setup["project_id"]

    manager.record_model_usage(

        stage="coding",

        operation="generate",

        input_tokens=1000,

        output_tokens=500,

    )

    manager.finish_task()

    manager.start_task(

        task_id=f"task_{uuid4().hex}",

        project_id=project_id,

        task_type="modification",

    )

    manager.record_model_usage(

        stage="modification",

        operation="modify",

        input_tokens=2000,

        output_tokens=1000,

    )

    manager.finish_task()

    result = manager.get_project_usage(
        project_id
    )

    assert result.total_tasks == 2

    assert result.completed_tasks == 2

    assert result.total_tokens == 4500

    assert result.model_calls == 2

    assert (
        result.estimated_cost_usd
        == Decimal("0.021")
    )


def test_empty_project_usage_history(setup):

    result = setup["manager"].get_project_usage(

        setup["project_id"]

    )

    assert result.total_tasks == 0

    assert result.total_tokens == 0

    assert result.tasks == []