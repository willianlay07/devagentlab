from operator import add
from typing import Annotated, Literal, TypedDict

from langchain_core.messages import AnyMessage
from langgraph.graph.message import add_messages
from pydantic import BaseModel, Field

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
# Graph Input State
# -----------------------------------------
class InputState(TypedDict):
    instruction: str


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