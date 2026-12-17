from functools import lru_cache
from pathlib import Path

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict
from decimal import Decimal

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

    # Browser validation configuration
    browser_headless: bool = True

    browser_navigation_timeout_ms: int = Field(
        default=15000,
        gt=0,
        le=60000,
    )

    browser_screenshot_timeout_ms: int = Field(
        default=10000,
        gt=0,
        le=60000,
    )

    browser_settle_time_ms: int = Field(
        default=500,
        ge=0,
        le=5000,
    )

    browser_desktop_width: int = Field(
        default=1440,
        ge=320,
        le=3840,
    )

    browser_desktop_height: int = Field(
        default=900,
        ge=320,
        le=2160,
    )

    browser_mobile_width: int = Field(
        default=390,
        ge=320,
        le=768,
    )

    browser_mobile_height: int = Field(
        default=844,
        ge=320,
        le=1920,
    )

    browser_max_pages: int = Field(
        default=5,
        ge=1,
        le=5,
    )

    browser_max_issues_per_page: int = Field(
        default=50,
        ge=1,
        le=200,
    )

    browser_artifact_root: Path = Path(
        "reports/browser"
    )

    # Website evaluation configuration
    evaluation_pass_score: int = Field(
        default=90,
        ge=0,
        le=100,
    )

    evaluation_max_issues: int = Field(
        default=100,
        ge=1,
        le=500,
    )

    evaluation_artifact_root: Path = Path(
        "reports/evaluation"
    )

    # Automatic correction configuration
    correction_max_attempts: int = Field(
        default=3,
        ge=1,
        le=5,
    )

    correction_max_iterations: int = Field(
        default=8,
        ge=1,
        le=30,
    )

    correction_max_execution_seconds: int = Field(
        default=300,
        gt=0,
        le=900,
    )

    correction_max_context_issues: int = Field(
        default=20,
        ge=1,
        le=100,
    )

    correction_artifact_root: Path = Path(
        "reports/correction"
    )

    # Website modification configuration

    modification_max_iterations: int = Field(
        default=10,
        ge=1,
        le=30,
    )

    modification_max_execution_seconds: int = Field(
        default=300,
        gt=0,
        le=900,
    )

    modification_auto_correction: bool = True

    modification_artifact_root: Path = Path(
        "reports/modification"
    )

    # Centralized usage tracking
    usage_max_task_tokens: int = Field(
        default=300000,
        gt=0,
    )

    usage_max_task_cost_usd: Decimal = Field(
        default=Decimal("2.00"),
        gt=0,
    )

    usage_input_price_per_million: Decimal = Field(
        default=Decimal("0"),
        ge=0,
    )

    usage_output_price_per_million: Decimal = Field(
        default=Decimal("0"),
        ge=0,
    )

    usage_enforce_cost_limit: bool = False

    usage_artifact_root: Path = Path(
        "reports/usage"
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

    @property
    def browser_artifact_path(self) -> Path:

        path = self.browser_artifact_root

        if not path.is_absolute():

            path = PROJECT_ROOT / path

        return path.resolve()

    @property
    def evaluation_artifact_path(self) -> Path:

        path = self.evaluation_artifact_root

        if not path.is_absolute():

            path = PROJECT_ROOT / path

        return path.resolve()

    @property
    def correction_artifact_path(self) -> Path:
        path = self.correction_artifact_root

        if not path.is_absolute():
            path = PROJECT_ROOT / path

        return path.resolve()

    @property
    def modification_artifact_path(self) -> Path:

        path = self.modification_artifact_root

        if not path.is_absolute():
            path = PROJECT_ROOT / path

        return path.resolve()

    @property
    def usage_artifact_path(self) -> Path:

        path = self.usage_artifact_root

        if not path.is_absolute():

            path = PROJECT_ROOT / path

        return path.resolve()

@lru_cache(maxsize=1)
def get_config() -> AgentConfig:
    return AgentConfig()