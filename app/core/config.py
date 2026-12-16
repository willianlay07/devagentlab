from functools import lru_cache
from pathlib import Path

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[2]


class AgentConfig(BaseSettings):

    model_config = SettingsConfigDict(
        env_file=PROJECT_ROOT / ".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
        frozen=True,
    )

    # Application configuration
    app_name: str = "DevAgent Lab"
    app_version: str = "1.0.0"
    app_env: str = "development"

    # OpenAI configuration
    openai_api_key: SecretStr
    openai_model: str = "gpt-5.6"

    # Agent configuration
    agent_temperature: float = Field(
        default=0,
        ge=0,
        le=2,
    )

    agent_max_iterations: int = Field(
        default=10,
        ge=1,
        le=50,
    )

    agent_max_input_tokens: int = Field(
        default=64000,
        gt=0,
    )

    agent_max_output_tokens: int = Field(
        default=8192,
        gt=0,
    )

    agent_max_execution_seconds: int = Field(
        default=180,
        gt=0,
    )

    # Workspace configuration
    workspace_root: Path = Path("workspaces")

    max_project_files: int = Field(
        default=30,
        ge=1,
    )

    max_file_size_bytes: int = Field(
        default=262144,
        gt=0,
    )

    # Build environment configuration
    build_environment_root: Path = Path(
        "build_environment"
    )
    build_max_execution_seconds: int = Field(
        default=30,
        gt=0,
        le=300,
    )
    build_max_output_chars: int = Field(
        default=20000,
        gt=0,
        le=1000000,
    )


    @property
    def workspace_path(self) -> Path:

        path = self.workspace_root
        if not path.is_absolute():
            path = PROJECT_ROOT / path

        return path.resolve()

    @property
    def build_environment_path(self) -> Path:
        path = self.build_environment_root

        if not path.is_absolute():
            path = PROJECT_ROOT / path
        return path.resolve()

    @property
    def tailwind_cli_path(self) -> Path:
        return (
            self.build_environment_path
            / "node_modules"
            / ".bin"
            / "tailwindcss"
        )


@lru_cache(maxsize=1)
def get_config() -> AgentConfig:
    return AgentConfig()