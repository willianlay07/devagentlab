from typing import Literal
from datetime import datetime
from typing import Annotated
from pydantic import StringConstraints
from pydantic import BaseModel, Field, SecretStr
from pydantic import ConfigDict


class HealthResponse(BaseModel):

    status: Literal["ok"] = "ok"

    service: Literal["devagent-lab"] = "devagent-lab"

class LoginRequest(BaseModel):
    username: str = Field(
        min_length=1,
        max_length=100,
    )
    password: SecretStr = Field(
        min_length=1,
        max_length=1024,
    )

class SessionResponse(BaseModel):
    username: str
    csrf_token: str

class LogoutResponse(BaseModel):
    status: Literal["ok"] = "ok"


ProjectName = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True,
        min_length=1,
        max_length=120,
    ),
]

ProjectInstruction = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True,
        min_length=1,
        max_length=20000,
    ),
]


class ProjectCreateRequest(BaseModel):
    name: ProjectName
    instruction: ProjectInstruction


class ProjectRenameRequest(BaseModel):
    name: ProjectName

class WebsiteModifyRequest(BaseModel):
    instruction: ProjectInstruction

class ProjectRecord(BaseModel):
    project_id: str
    owner: str
    name: ProjectName
    original_instruction: ProjectInstruction
    status: Literal[
        "draft",
        "ready",
        "needs_review",
    ] = "draft"
    workspace_id: str | None = None
    latest_task_id: str | None = None
    created_at: datetime
    updated_at: datetime
    archived_at: datetime | None = None

JobOperation = Literal[
    "generate",
    "modify",
]


JobStatus = Literal[
    "queued",
    "running",
    "completed",
    "failed",
    "cancelled",
    "interrupted",
]

class JobUsageSummary(BaseModel):

    model_config = ConfigDict(
        frozen=True,
        extra="ignore",
    )

    status: str | None = None

    total_input_tokens: int | None = None

    total_output_tokens: int | None = None

    total_tokens: int | None = None

    model_calls: int | None = None

    estimated_cost_usd: float | None = None

    execution_seconds: float | None = None

    max_task_tokens: int | None = None

    max_task_cost_usd: float | None = None

    budget_exceeded: bool | None = None


class JobEvaluationSummary(BaseModel):

    model_config = ConfigDict(
        frozen=True,
        extra="ignore",
    )

    status: str | None = None

    passed: bool | None = None

    score: float | None = None

    total_errors: int | None = None

    total_warnings: int | None = None

class JobResult(BaseModel):

    model_config = ConfigDict(frozen=True)

    workspace_id: str | None = None

    runtime_task_id: str | None = None

    summary: str = ""

    generated_files: tuple[str, ...] = ()

    usage: JobUsageSummary | None = None

    evaluation: JobEvaluationSummary | None = None

    correction_status: str | None = None

    modification_status: str | None = None

    rolled_back: bool | None = None


class JobRecord(BaseModel):

    model_config = ConfigDict(frozen=True)

    job_id: str

    project_id: str

    owner: str

    operation: JobOperation

    status: JobStatus = "queued"

    stage: str = "queued"

    message: str = "Waiting for execution."

    created_at: datetime

    updated_at: datetime

    started_at: datetime | None = None

    finished_at: datetime | None = None

    result: JobResult | None = None

    error: str | None = None

class PreviewURLResponse(BaseModel):

    preview_url: str

    expires_at: datetime

    expires_in_seconds: int