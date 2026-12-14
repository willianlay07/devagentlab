import pytest
from pydantic import ValidationError
from app.core.config import AgentConfig

def test_default_configuration(monkeypatch):
    monkeypatch.delenv(
        "AGENT_MAX_ITERATIONS",
        raising=False,
    )

    monkeypatch.delenv(
        "MAX_PROJECT_FILES",
        raising=False,
    )

    config = AgentConfig(
        _env_file=None,
        openai_api_key="test-key",
    )

    assert config.agent_max_iterations == 10

    assert config.max_project_files == 30


def test_invalid_max_iterations():
    with pytest.raises(ValidationError):
        AgentConfig(
            _env_file=None,
            openai_api_key="test-key",
            agent_max_iterations=0,
        )


def test_invalid_file_size():
    with pytest.raises(ValidationError):
        AgentConfig(
            _env_file=None,
            openai_api_key="test-key",
            max_file_size_bytes=-1,
        )


def test_workspace_path(tmp_path):
    config = AgentConfig(
        _env_file=None,
        openai_api_key="test-key",
        workspace_root=tmp_path,
    )

    assert config.workspace_path == tmp_path.resolve()


def test_api_key_is_masked():
    config = AgentConfig(
        _env_file=None,
        openai_api_key="test-secret-key",
    )

    assert "test-secret-key" not in repr(config)