class DevAgentError(Exception):
    """Base exception for DevAgent Lab."""
    pass


class ConfigurationError(DevAgentError):
    """Invalid application configuration."""
    pass


class TaskError(DevAgentError):
    """Task creation or execution failed."""
    pass


class WorkspaceError(DevAgentError):
    """Workspace operation failed."""
    pass


class WorkspaceAccessError(WorkspaceError):
    """Attempted access outside the workspace."""
    pass


class FileLimitExceededError(WorkspaceError):
    """Maximum project file count exceeded."""
    pass


class FileSizeExceededError(WorkspaceError):
    """Maximum file size exceeded."""
    pass


class ToolExecutionError(DevAgentError):
    """Tool execution failed."""
    pass


class PlanningError(DevAgentError):
    """Website planning failed."""
    pass


class ContextLimitExceededError(DevAgentError):
    """Maximum input context budget exceeded."""
    pass


class ExecutionLimitExceededError(DevAgentError):
    """Maximum agent iterations exceeded."""
    pass


class ExecutionTimeoutError(DevAgentError):
    """Maximum execution time exceeded."""
    pass

class CodingAgentError(DevAgentError):
    """Coding agent invocation or response failed."""
    pass

class BuildEnvironmentError(DevAgentError):
    """Required build environment is unavailable."""
    pass


class BuildExecutionError(DevAgentError):
    """Approved build operation could not execute."""
    pass

class BrowserValidationError(DevAgentError):
    """Browser validation could not be completed."""
    pass

class WebsiteEvaluationError(DevAgentError):
    """Website evaluation could not be completed."""
    pass

class CorrectionError(DevAgentError):
    """Website correction could not be completed."""
    pass


class CorrectionTimeoutError(CorrectionError):
    """Website correction exceeded its time budget."""
    pass

class ModificationError(DevAgentError):
    """Website modification could not be completed."""
    pass


class ModificationTimeoutError(ModificationError):
    """Website modification exceeded its time budget."""
    pass

class UsageError(DevAgentError):
    """Usage tracking operation failed."""
    pass


class UsageBudgetExceededError(UsageError):
    """Task token or estimated cost budget exceeded."""
    pass