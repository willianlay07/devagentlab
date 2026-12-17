from operator import add
from typing import Annotated, Literal, NotRequired, TypedDict

from langchain_core.messages import AnyMessage
from langgraph.graph.message import add_messages
from pydantic import BaseModel, Field
from decimal import Decimal

# -----------------------------------------
# Task Status
# -----------------------------------------
TaskStatus = Literal[
    "pending",
    "planning",
    "running",
    "completed",
    "failed",
    "cancelled",
]

# -----------------------------------------
# Plan Step Status
# -----------------------------------------
PlanStepStatus = Literal[
    "pending",
    "running",
    "completed",
    "failed",
]

# -----------------------------------------
# Execution Plan Schemas
# -----------------------------------------
class PlanStep(BaseModel):

    step_id: int = Field(ge=1)

    title: str

    description: str

    target_files: list[str] = Field(
        default_factory=list
    )

    status: PlanStepStatus = "pending"


class WebsitePlan(BaseModel):

    project_name: str

    description: str

    pages: list[str] = Field(
        min_length=1,
        max_length=5,
    )

    design_requirements: list[str] = Field(
        default_factory=list
    )

    steps: list[PlanStep] = Field(
        min_length=1
    )


# -----------------------------------------
# Execution Log Schema
# -----------------------------------------
class ExecutionLog(TypedDict):
    timestamp: str

    level: Literal[
        "INFO",
        "WARNING",
        "ERROR",
        "TOOL",
    ]

    component: str

    message: str



# -----------------------------------------
# Build Execution Result
# -----------------------------------------
class ExecutionResult(BaseModel):

    operation: str

    success: bool

    exit_code: int | None = None

    stdout: str = ""

    stderr: str = ""

    execution_seconds: float = Field(
        default=0,
        ge=0,
    )

    timed_out: bool = False

    error: str = ""

    # Build output information

    output_file: str = ""

    output_size_bytes: int = Field(
        default=0,
        ge=0,
    )

# -----------------------------------------
# Browser Validation Schemas
# -----------------------------------------

class BrowserIssue(BaseModel):

    category: Literal[
        "navigation",
        "console",
        "javascript",
        "network",
        "broken_link",
        "layout",
        "stylesheet",
        "security",
        "screenshot",
        "browser",
    ]

    severity: Literal[
        "error",
        "warning",
    ] = "error"

    message: str

    url: str = ""


class BrowserPageResult(BaseModel):

    page: str

    viewport: Literal[
        "desktop",
        "mobile",
    ]

    width: int

    height: int

    success: bool = False

    status_code: int | None = None

    title: str = ""

    screenshot_path: str = ""

    document_width: int = 0

    viewport_width: int = 0

    horizontal_overflow: bool = False

    stylesheet_loaded: bool = False

    issues: list[BrowserIssue] = Field(
        default_factory=list
    )

    dropped_issue_count: int = 0

    execution_seconds: float = Field(
        default=0,
        ge=0,
    )


class BrowserValidationResult(BaseModel):

    project_id: str

    success: bool = False

    total_pages: int = 0

    total_checks: int = 0

    passed_checks: int = 0

    failed_checks: int = 0

    total_errors: int = 0

    total_warnings: int = 0

    page_results: list[BrowserPageResult] = Field(
        default_factory=list
    )

    artifact_directory: str = ""

    execution_seconds: float = Field(
        default=0,
        ge=0,
    )

    error: str = ""

# -----------------------------------------
# Website Evaluation Schemas
# -----------------------------------------

class EvaluationIssue(BaseModel):

    category: Literal[
        "source",
        "build",
        "browser",
        "layout",
        "navigation",
        "security",
        "environment",
    ]

    severity: Literal[
        "error",
        "warning",
    ] = "error"

    priority: Literal[
        "critical",
        "high",
        "medium",
        "low",
    ] = "medium"

    message: str

    page: str = ""

    viewport: str = ""

    target_file: str = ""

    suggestion: str = ""

    correctable: bool = True


class EvaluationCheck(BaseModel):

    name: str

    passed: bool

    score: float = Field(
        default=0,
        ge=0,
    )

    max_score: int = Field(
        gt=0,
    )

    mandatory: bool = True

    skipped: bool = False

    details: str = ""


class WebsiteEvaluationResult(BaseModel):

    project_id: str

    passed: bool = False

    score: float = Field(
        default=0,
        ge=0,
        le=100,
    )

    pass_score: int = Field(
        default=90,
        ge=0,
        le=100,
    )

    status: Literal[
        "passed",
        "needs_correction",
        "failed",
    ] = "failed"

    requires_correction: bool = False

    total_errors: int = 0

    total_warnings: int = 0

    dropped_issue_count: int = 0

    checks: list[EvaluationCheck] = Field(
        default_factory=list
    )

    issues: list[EvaluationIssue] = Field(
        default_factory=list
    )

    generated_files: list[str] = Field(
        default_factory=list
    )

    build_result: ExecutionResult | None = None

    browser_result: BrowserValidationResult | None = None

    execution_seconds: float = Field(
        default=0,
        ge=0,
    )

    report_path: str = ""

    error: str = ""

# -----------------------------------------
# Automatic Correction Schemas
# -----------------------------------------

class CorrectionAttempt(BaseModel):

    attempt_number: int = Field(
        ge=1,
    )

    status: Literal[
        "passed",
        "needs_correction",
        "failed",
        "no_progress",
    ] = "failed"

    score_before: float = 0

    score_after: float | None = None

    errors_before: int = 0

    errors_after: int | None = None

    iterations: int = 0

    input_tokens: int = 0

    output_tokens: int = 0

    total_tokens: int = 0

    changed_files: list[str] = Field(
        default_factory=list
    )

    source_changed: bool = False

    agent_summary: str = ""

    execution_seconds: float = Field(
        default=0,
        ge=0,
    )

    evaluation_result: WebsiteEvaluationResult | None = None

    error: str = ""


class CorrectionResult(BaseModel):

    project_id: str

    success: bool = False

    status: Literal[
        "already_passed",
        "corrected",
        "max_attempts_reached",
        "no_progress",
        "timeout",
        "failed",
    ] = "failed"

    initial_score: float = 0

    final_score: float = 0

    attempts_used: int = 0

    total_iterations: int = 0

    total_input_tokens: int = 0

    total_output_tokens: int = 0

    total_tokens: int = 0

    initial_evaluation: WebsiteEvaluationResult | None = None

    final_evaluation: WebsiteEvaluationResult | None = None

    attempts: list[CorrectionAttempt] = Field(
        default_factory=list
    )

    execution_seconds: float = Field(
        default=0,
        ge=0,
    )

    report_path: str = ""

    error: str = ""

# -----------------------------------------
# Website Modification Schema
# -----------------------------------------

class ModificationResult(BaseModel):

    project_id: str

    instruction: str

    success: bool = False

    status: Literal[
        "modified",
        "modified_and_corrected",
        "no_changes",
        "timeout",
        "failed",
    ] = "failed"

    iterations: int = 0

    input_tokens: int = 0

    output_tokens: int = 0

    total_tokens: int = 0

    correction_input_tokens: int = 0

    correction_output_tokens: int = 0

    correction_total_tokens: int = 0

    combined_total_tokens: int = 0

    changed_files: list[str] = Field(
        default_factory=list
    )

    attempted_changed_files: list[str] = Field(
        default_factory=list
    )

    generated_files: list[str] = Field(
        default_factory=list
    )

    source_changed: bool = False

    rolled_back: bool = False

    rollback_error: str = ""

    agent_summary: str = ""

    initial_evaluation: WebsiteEvaluationResult | None = None

    final_evaluation: WebsiteEvaluationResult | None = None

    correction_result: CorrectionResult | None = None

    execution_seconds: float = Field(
        default=0,
        ge=0,
    )

    report_path: str = ""

    error: str = ""

# =========================================
# Centralized Usage Tracking Schemas
# =========================================

UsageStage = Literal[
    "planning",
    "coding",
    "correction",
    "modification",
    "build",
    "browser",
    "evaluation",
]


class ModelPricing(BaseModel):

    model: str

    input_price_per_million: Decimal = Field(
        default=Decimal("0"),
        ge=0,
    )

    output_price_per_million: Decimal = Field(
        default=Decimal("0"),
        ge=0,
    )

    configured: bool = False


class UsageEvent(BaseModel):

    event_id: str

    stage: UsageStage

    operation: str

    model: str = ""

    input_tokens: int = Field(
        default=0,
        ge=0,
    )

    output_tokens: int = Field(
        default=0,
        ge=0,
    )

    total_tokens: int = Field(
        default=0,
        ge=0,
    )

    estimated_cost_usd: Decimal | None = None

    execution_seconds: float = Field(
        default=0,
        ge=0,
    )

    success: bool = True

    usage_known: bool = True

    error: str = ""

    created_at: str


class StageUsage(BaseModel):

    stage: UsageStage

    calls: int = 0

    failed_calls: int = 0

    unknown_usage_calls: int = 0

    input_tokens: int = 0

    output_tokens: int = 0

    total_tokens: int = 0

    estimated_cost_usd: Decimal | None = None

    execution_seconds: float = 0


class TaskUsageResult(BaseModel):

    task_id: str

    project_id: str

    task_type: Literal[
        "generation",
        "correction",
        "modification",
    ]

    model: str

    status: Literal[
        "running",
        "completed",
        "failed",
        "budget_exceeded",
        "timeout",
    ] = "running"

    pricing: ModelPricing

    total_input_tokens: int = 0

    total_output_tokens: int = 0

    total_tokens: int = 0

    estimated_cost_usd: Decimal | None = None

    max_task_tokens: int

    max_task_cost_usd: Decimal

    cost_limit_enabled: bool = False

    remaining_tokens: int = 0

    remaining_cost_usd: Decimal | None = None

    model_calls: int = 0

    failed_model_calls: int = 0

    unknown_usage_calls: int = 0

    budget_exceeded: bool = False

    execution_seconds: float = 0

    stages: list[StageUsage] = Field(
        default_factory=list
    )

    events: list[UsageEvent] = Field(
        default_factory=list
    )

    started_at: str

    completed_at: str = ""

    report_path: str = ""

    error: str = ""


class ProjectUsageResult(BaseModel):

    project_id: str

    total_tasks: int = 0

    completed_tasks: int = 0

    failed_tasks: int = 0

    total_input_tokens: int = 0

    total_output_tokens: int = 0

    total_tokens: int = 0

    estimated_cost_usd: Decimal | None = None

    model_calls: int = 0

    unknown_usage_calls: int = 0

    total_execution_seconds: float = 0

    tasks: list[TaskUsageResult] = Field(
        default_factory=list
    )

# -----------------------------------------
# Graph Input State
# -----------------------------------------
class InputState(TypedDict):
    instruction: str
    existing_project_id: NotRequired[str]
    original_instruction: NotRequired[str]

# -----------------------------------------
# Graph Output State
# -----------------------------------------

class OutputState(TypedDict):
    task_id: str
    project_id: str
    status: TaskStatus
    workspace_path: str
    generated_files: list[str]
    iteration: int
    total_input_tokens: Annotated[int, add]
    total_output_tokens: Annotated[int, add]
    total_tokens: Annotated[int, add]
    final_answer: str
    error: str

    # Phase 2 workflow results
    task_type: NotRequired[
        Literal["generation", "modification"]
    ]

    evaluation_result: NotRequired[
        WebsiteEvaluationResult | None
    ]

    correction_result: NotRequired[
        CorrectionResult | None
    ]

    modification_result: NotRequired[
        ModificationResult | None
    ]

    usage: NotRequired[
        TaskUsageResult | None
    ]

# -----------------------------------------
# Internal Agent State
# -----------------------------------------
class AgentState(InputState, OutputState):

    plan: WebsitePlan | None

    messages: Annotated[
        list[AnyMessage],
        add_messages,
    ]

    logs: Annotated[
        list[ExecutionLog],
        add,
    ]

    estimated_input_tokens: int

    max_iterations: int

    started_at: float

    timed_out: NotRequired[bool]