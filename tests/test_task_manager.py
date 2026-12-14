import pytest

from langchain_core.messages import HumanMessage

from app.core.config import AgentConfig

from app.core.exceptions import TaskError

from app.managers.task_manager import TaskManager


@pytest.fixture
def task_manager():

    config = AgentConfig(
        _env_file=None,
        openai_api_key="test-key",
        agent_max_iterations=10,
    )

    return TaskManager(config)


def test_create_task(task_manager):

    state = task_manager.create_task(
        "Create a personal blog website"
    )

    assert state["instruction"] == (
        "Create a personal blog website"
    )

    assert state["status"] == "pending"

    assert state["iteration"] == 0

    assert state["max_iterations"] == 10

    assert state["total_tokens"] == 0

    assert state["plan"] is None

    assert state["generated_files"] == []

    assert isinstance(
        state["messages"][0],
        HumanMessage,
    )


def test_unique_task_ids(task_manager):

    first = task_manager.generate_task_id()

    second = task_manager.generate_task_id()

    assert first != second

    assert first.startswith("task_")


def test_unique_project_ids(task_manager):

    first = task_manager.generate_project_id()

    second = task_manager.generate_project_id()

    assert first != second

    assert first.startswith("project_")


def test_empty_instruction(task_manager):

    with pytest.raises(TaskError):

        task_manager.create_task("   ")


def test_valid_status_transition(task_manager):

    status = task_manager.update_status(
        "pending",
        "planning",
    )

    assert status == "planning"


def test_invalid_status_transition(task_manager):

    with pytest.raises(TaskError):

        task_manager.update_status(
            "pending",
            "completed",
        )


def test_completed_is_terminal(task_manager):

    with pytest.raises(TaskError):

        task_manager.update_status(
            "completed",
            "running",
        )


def test_create_log(task_manager):

    log = task_manager.create_log(
        level="INFO",
        message="Test log",
    )

    assert log["level"] == "INFO"

    assert log["component"] == "TaskManager"

    assert log["message"] == "Test log"

    assert log["timestamp"]