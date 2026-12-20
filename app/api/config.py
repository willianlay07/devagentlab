from functools import lru_cache
from pathlib import Path

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[2]

class APIConfig(BaseSettings):

    model_config = SettingsConfigDict(
        env_file=PROJECT_ROOT / ".env",
        env_file_encoding="utf-8",
        env_prefix="API_",
        case_sensitive=False,
        extra="ignore",
        frozen=True,
    )

    title: str = "DevAgent Lab API"

    version: str = "1.0.0"

    docs_enabled: bool = True

    # Admin authentication
    admin_username: str = "admin"

    admin_password_hash: SecretStr | None = None

    auth_session_ttl_seconds: int = Field(
        default=3600,
        ge=60,
        le=86400,
    )

    auth_cookie_secure: bool = True

    cors_origins: list[str] = Field(
        default_factory=lambda: [
            "http://localhost:5173",
            "http://127.0.0.1:5173",
        ]
    )

    # Project storage
    project_storage_root: Path = (
        PROJECT_ROOT / "data" / "projects"
    )

    # Background task execution
    job_storage_root: Path = (
        PROJECT_ROOT / "data" / "jobs"
    )

    job_max_active: int = Field(
        default=3,
        ge=1,
        le=20,
    )

    # Secure website preview
    preview_base_url: str = "http://localhost:8001"

    preview_workspace_root: Path = (
        PROJECT_ROOT / "workspaces"
    )

    preview_signing_secret: SecretStr | None = None

    preview_ttl_seconds: int = Field(
        default=300,
        ge=30,
        le=3600,
    )

    preview_max_file_bytes: int = Field(
        default=10 * 1024 * 1024,
        ge=1024,
        le=50 * 1024 * 1024,
    )

    preview_frame_ancestors: list[str] = Field(
        default_factory=lambda: [
            "http://127.0.0.1:5173",
        ]
    )
    
    @field_validator("cors_origins")
    @classmethod
    def validate_cors_origins(
        cls,
        origins: list[str],
    ) -> list[str]:

        if "*" in origins:
            raise ValueError("Wildcard CORS origins are not allowed.")

        return origins


@lru_cache
def get_api_config() -> APIConfig:
    return APIConfig()