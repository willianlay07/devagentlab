from datetime import datetime, timezone
from time import monotonic
from uuid import uuid4

from langchain_core.messages import HumanMessage

from app.core.config import AgentConfig
from app.core.schemas import (
    AgentState,
    TaskStatus,
    ExecutionLog,
)
from app.core.exceptions import TaskError


class TaskManager:

    ALLOWED_TRANSITIONS: dict[
        TaskStatus,
        set[TaskStatus]
    ] = {
        "pending": {
            "planning",
            "failed",
            "cancelled",
        },
        "planning": {
            "running",
            "failed",
            "cancelled",
        },
        "running": {
            "completed",
            "failed",
            "cancelled",
        },
        "completed": set(),
        "failed": set(),
        "cancelled": set(),
    }

    def __init__(
        self, 
        config: AgentConfig
    ):
        self.config = config

    def generate_task_id(
        self
    ) -> str:
        return f"task_{uuid4().hex}"

    def generate_project_id(
        self
    ) -> str:
        return f"project_{uuid4().hex}"

    def create_task(
        self,
        instruction: str,
    ) -> AgentState:
        
        instruction = instruction.strip()

        if not instruction:
            raise TaskError("Task instruction cannot be empty.")

        task_id = self.generate_task_id()
        project_id = self.generate_project_id()

        initial_state: AgentState = {
            # Input
            "instruction": instruction,

            # Task information
            "task_id": task_id,
            "project_id": project_id,
            "status": "pending",

            # Workspace
            "workspace_path": "",
            "generated_files": [],

            # Planning
            "plan": None,

            # Messages
            "messages": [
                HumanMessage(content=instruction)
            ],

            # Execution
            "iteration": 0,
            "max_iterations": (
                self.config.agent_max_iterations
            ),
            "started_at": monotonic(),

            # Token management
            "estimated_input_tokens": 0,
            "total_input_tokens": 0,
            "total_output_tokens": 0,
            "total_tokens": 0,

            # Execution logs
            "logs": [
                self.create_log(
                    level="INFO",
                    message="Task initialized.",
                )
            ],

            # Result
            "final_answer": "",
            "error": "",
        }

        return initial_state

    def validate_transition(
        self,
        current_status: TaskStatus,
        next_status: TaskStatus,
    ) -> None:

        allowed = self.ALLOWED_TRANSITIONS.get(
            current_status,
            set(),
        )

        if next_status not in allowed:
            raise TaskError(
                f"Invalid task status transition: "
                f"{current_status} -> {next_status}"
            )

    def update_status(
        self,
        current_status: TaskStatus,
        next_status: TaskStatus,
    ) -> TaskStatus:
        self.validate_transition(
            current_status,
            next_status,
        )

        return next_status

    def create_log(
        self,
        level: str,
        message: str,
    ) -> ExecutionLog:

        if level not in {
            "INFO",
            "WARNING",
            "ERROR",
            "TOOL",
        }:
            raise TaskError(f"Invalid log level: {level}")

        return {
            "timestamp": datetime.now(
                timezone.utc
            ).isoformat(),
            "level": level,
            "component": "TaskManager",
            "message": message,
        }

    def get_elapsed_seconds(
        self,
        started_at: float,
    ) -> float:

        return round(
            monotonic() - started_at,
            3,
        )